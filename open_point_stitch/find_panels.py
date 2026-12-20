"""Doors and cabinets, for review: found by shape, judged by a model trained on review labels.

Two finders propose candidates without looking for handles (there are too many kinds):
  - find_panels: upright flat rectangles at any angle: an open door leaf, a cabinet or fridge front. The plane fit
    lets anything a few centimetres proud of a front pass as clutter, and small gaps are closed before its outline
    is taken.
  - find_closed_doors: a stretch of a wall stepping in from or out from the wall's own line fitted on each side of
    it, which takes out a twist in the wall's plane: a closed door, set in or proud, often at the back of a frame.
The rules in _kind name a few candidates; judge() with the trained forest (tools/train_panels.py) says door,
cabinet, wall, curtain, furniture or other for all of them, from size, height, depth, colour, the header above and
the wall beside. tools/suggest_panels.py writes the doors and cabinets into a project as suggested labels.
Candidates can come from one scan or from the scans stitched by their placement (project_cloud), which is denser
where they overlap. Levelled frame throughout (floor at height 0); nothing in alignment or export reads them."""

from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np

from .lib.files import TrainedModel

PLANE_TOL_M = 0.015  # inlier distance for a front's plane
CELL_M = 0.05  # the front seen face-on, in cells this size
MIN_POINTS = 150
MAX_PLANES = 60


@dataclass
class Panel:
    kind: str  # "door leaf", "tall cabinet or fridge", "base cabinet", "wall cabinet", "door-sized panel",
    # "closed door", or "candidate" (keep_all: no rule names it)
    centre: np.ndarray  # levelled frame
    normal: np.ndarray  # unit, horizontal, toward the side the scanner saw it from
    width: float
    bottom: float  # above the floor
    top: float
    depth: float  # how far its sides run back from its front (0 when none were seen)
    fill: float  # share of its outline that has points
    point_index: np.ndarray  # into the points it was found in
    offset: float = 0.0  # its plane: normal . xy = offset
    along: tuple = (0.0, 0.0)  # its left and right ends along the plane (unit vector: normal turned +90 degrees)
    step: float = 0.0  # closed doors: signed step from the wall's own line (+ toward the viewer)

    def describe(self) -> str:
        return (
            f"{self.kind}: {self.width:.2f} m wide, {self.bottom:.2f}-{self.top:.2f} m, "
            f"{self.depth * 100:.0f} cm deep, {self.fill:.0%} filled"
        )


def _vertical_points(levelled: np.ndarray, viewpoint: np.ndarray):
    """Indices of points on upright surfaces, and every point's unit normal turned toward the viewpoint."""
    import open3d as o3d

    pcd = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(levelled))
    pcd.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.10, max_nn=24))
    n = np.asarray(pcd.normals)
    flip = np.einsum("ij,ij->i", n, viewpoint - levelled) < 0
    n[flip] *= -1
    return np.flatnonzero(np.abs(n[:, 2]) < 0.25), n


def _components(occ: np.ndarray):
    from scipy import ndimage

    closed = ndimage.binary_closing(occ, structure=np.ones((3, 3)), iterations=2) | occ
    lab, n = ndimage.label(closed)
    return lab, n


def find_panels(
    levelled: np.ndarray,
    viewpoint=None,
    ceiling: float | None = None,
    seed: int = 0,
    keep_all: bool = False,
    max_planes: int = MAX_PLANES,
) -> list[Panel]:
    """Door leaves and cabinets in levelled points (floor at 0): one scan's, or several placed scans merged.
    viewpoint: where the phone was, one point or one per point (default the raw origin, which levelling leaves at
    x = y = 0); ceiling: its height (default estimated). keep_all: every upright rectangle of a plausible size, kind
    "candidate" where the rules name none, for a trained model to judge."""
    from .point_labels import ceiling_height

    levelled = np.asarray(levelled, float)
    if len(levelled) < MIN_POINTS:
        return []
    viewpoint = np.zeros(3) if viewpoint is None else np.asarray(viewpoint, float)
    ceiling = ceiling_height(levelled) if ceiling is None else float(ceiling)
    up_idx, normals = _vertical_points(levelled, viewpoint)
    work = up_idx[(levelled[up_idx, 2] > 0.03) & (levelled[up_idx, 2] < ceiling - 0.05)]
    rng = np.random.default_rng(seed)
    panels: list[Panel] = []
    for _ in range(max_planes):
        if len(work) < MIN_POINTS:
            break
        found = _best_upright_plane(levelled[work], normals[work], rng)
        if found is None:
            break
        nrm, inl = found
        idx = work[inl]
        work = np.delete(work, inl)
        off = float(np.median(levelled[idx] @ nrm))
        along_v = np.array([-nrm[1], nrm[0], 0.0])
        al = levelled[idx] @ along_v
        z = levelled[idx, 2]
        a0, z0 = al.min(), 0.0
        cols = int(np.ceil((al.max() - a0) / CELL_M)) + 1
        rows = int(np.ceil(ceiling / CELL_M)) + 1
        ci = np.clip(((al - a0) / CELL_M).astype(int), 0, cols - 1)
        ri = np.clip(((z - z0) / CELL_M).astype(int), 0, rows - 1)
        occ = np.zeros((rows, cols), bool)
        occ[ri, ci] = True
        lab, n = _components(occ)
        for k in range(1, n + 1):
            cells = lab == k
            rr, cc = np.nonzero(cells)
            if rr.size < 20:
                continue
            width = (cc.max() - cc.min() + 1) * CELL_M
            bottom, top = rr.min() * CELL_M, (rr.max() + 1) * CELL_M
            fill = float(occ[rr.min() : rr.max() + 1, cc.min() : cc.max() + 1].mean())
            mine = idx[cells[ri, ci]]
            if fill < (0.5 if keep_all else 0.55) or len(mine) < MIN_POINTS // 2:
                continue
            if top > ceiling - 0.10 and width > 1.2:
                continue  # a wall
            if keep_all and not (0.3 <= width <= 3.0 and top - bottom >= 0.4):
                continue
            lo_a, hi_a = a0 + cc.min() * CELL_M, a0 + (cc.max() + 1) * CELL_M
            depth = _depth_behind(levelled, nrm, off, along_v, lo_a, hi_a, bottom, top)
            kind = _kind(width, bottom, top, depth, ceiling)
            if kind is None:
                if not keep_all:
                    continue
                kind = "candidate"
            mid_a = (lo_a + hi_a) / 2.0
            centre = nrm * off + along_v * mid_a
            centre[2] = (bottom + top) / 2.0
            panels.append(
                Panel(
                    kind,
                    centre,
                    nrm,
                    float(width),
                    float(bottom),
                    float(top),
                    float(depth),
                    fill,
                    mine,
                    off,
                    (float(lo_a), float(hi_a)),
                )
            )
    return panels


def _best_upright_plane(pts: np.ndarray, nrm: np.ndarray, rng, tries: int = 300):
    """The upright plane with the most points: seeded from single points' own horizontal normals, so it is upright
    by construction and a tilted fit through several surfaces never takes their points. Inliers are within
    PLANE_TOL_M of it and face its way. (unit normal, inlier indices) or None."""
    h = nrm[:, :2] / np.maximum(np.linalg.norm(nrm[:, :2], axis=1, keepdims=True), 1e-9)
    best = None
    for k in rng.choice(len(pts), size=min(tries, len(pts)), replace=False):
        n2 = h[k]
        dist = np.abs(pts[:, :2] @ n2 - pts[k, :2] @ n2)
        inl = np.flatnonzero((dist < PLANE_TOL_M) & (h @ n2 > 0.9))
        if best is None or len(inl) > len(best[1]):
            best = (n2, inl)
    if best is None or len(best[1]) < MIN_POINTS:
        return None
    n2, inl = best
    n2 = np.linalg.svd(pts[inl, :2] - pts[inl, :2].mean(axis=0), full_matrices=False)[2][1]  # refit on the inliers
    if n2 @ best[0] < 0:
        n2 = -n2
    dist = np.abs(pts[:, :2] @ n2 - pts[inl, :2].mean(axis=0) @ n2)
    inl = np.flatnonzero((dist < PLANE_TOL_M) & (h @ n2 > 0.9))
    return np.array([n2[0], n2[1], 0.0]), inl


def _depth_behind(levelled, nrm, off, along_v, lo_a, hi_a, bottom, top) -> float:
    """How far back from the front its sides reach: points just outside or on its left and right edges, between its
    bottom and top, behind its plane. 0 when too few such points were seen."""
    s = levelled @ nrm - off  # + toward the viewer, - behind the front
    al = levelled @ along_v
    z = levelled[:, 2]
    band = (z > bottom + 0.1) & (z < top - 0.1)
    edge = ((np.abs(al - lo_a) < 0.06) | (np.abs(al - hi_a) < 0.06)) & band & (s < -0.01) & (s > -0.95)
    if edge.sum() < 25:
        return 0.0
    return float(np.percentile(-s[edge], 90))


def _kind(width, bottom, top, depth, ceiling):
    height = top - bottom
    on_floor = bottom < 0.20
    if on_floor and 0.45 <= width <= 1.10 and 1.80 <= height <= 2.30 and top < ceiling - 0.08:
        if depth < 0.12:
            return "door leaf" if depth > 0.0 else "door-sized panel"
    if 0.12 <= depth <= 0.95:
        if on_floor and 1.40 <= top <= 2.40 and 0.40 <= width <= 3.0:
            return "tall cabinet or fridge"
        if on_floor and 0.60 <= top <= 1.10 and 0.30 <= width <= 4.0:
            return "base cabinet"
        if bottom >= 1.10 and depth <= 0.65 and 0.30 <= width <= 4.0 and height >= 0.30:
            return "wall cabinet"
    return None


# ---- closed and closet doors, nearly flush with their wall ----
#
# A closed door sits a little in from or out from its wall: a closet door about 2.5 cm in, a flush door a few mm. The
# plane fitted to a whole wall is often a fraction of a degree twisted from the real wall, which turns that clean
# step into a slow ramp, so the wall's own line is fitted on each side of every candidate (which takes out the
# twist) and the door face is measured from that line.

STEP_M = 0.010  # the door face at least this far in from or out from the wall's own line...
MAX_STEP_M = 0.20  # ...and at most this (a door at the back of a deep frame sits about 15 cm in)
TRIM_COLS = 3  # cells right beside a candidate skipped: the trim round a door is not the wall
SIDE_COLS = 10  # cells of wall fitted on each side of a candidate beyond that (50 cm)
FLAT_M = 0.025  # the wall beside it, and the door face, this flat about their lines


def _wall_columns(levelled: np.ndarray, wall, lo: float = 0.5, hi: float = 1.8, slab: float = 0.20):
    """Per CELL_M column along the wall: median offset from the wall plane between two heights (nan where too few
    points), the column's start along the wall, the unit along-vector, and the face grid (count, offset) by row."""
    d = levelled[:, :2] @ wall.normal - wall.offset
    near = np.abs(d) < slab
    along_v = np.array([-wall.normal[1], wall.normal[0]])
    a = levelled[near, :2] @ along_v
    z = levelled[near, 2]
    d = d[near]
    if a.size < 300:
        return None
    a0 = a.min()
    cols = int(np.ceil((a.max() - a0) / CELL_M)) + 1
    rows = int(np.ceil(3.0 / CELL_M)) + 1
    ci = np.clip(((a - a0) / CELL_M).astype(int), 0, cols - 1)
    ri = np.clip((np.clip(z, 0, None) / CELL_M).astype(int), 0, rows - 1)
    flat = ri * cols + ci
    count = np.bincount(flat, minlength=rows * cols).reshape(rows, cols)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = (np.bincount(flat, d, rows * cols) / np.maximum(np.bincount(flat, minlength=rows * cols), 1)).reshape(
            rows, cols
        )
    mean[count < 2] = np.nan
    r = slice(int(lo / CELL_M), int(hi / CELL_M))
    with np.errstate(invalid="ignore"):
        col_d = np.nanmedian(mean[r], axis=0)
    col_d[(count[r] >= 2).mean(axis=0) < 0.4] = np.nan
    return col_d, a0, along_v, count, mean


def find_closed_doors(
    levelled: np.ndarray, walls, ceiling: float | None = None, min_width: float = 0.50, max_width: float = 1.25
) -> list[Panel]:
    """Closed doors (and closet doors) in found walls: a stretch of the wall whose face steps STEP_M or more in from
    or out from the wall's own line fitted on both sides of it, flat across, from the floor up to below a header."""
    from .point_labels import ceiling_height

    ceiling = ceiling_height(levelled) if ceiling is None else float(ceiling)
    out: list[Panel] = []
    for wall in walls:
        got = _wall_columns(levelled, wall)
        if got is None:
            continue
        col_d, a0, along_v, count, mean = got
        n = len(col_d)
        cands = []
        for w in range(int(min_width / CELL_M), int(max_width / CELL_M) + 1):
            for i in range(1, n - w - 1):
                j = i + w - 1
                left = np.arange(max(i - TRIM_COLS - SIDE_COLS, 0), max(i - TRIM_COLS, 0))
                right = np.arange(min(j + 1 + TRIM_COLS, n), min(j + 1 + TRIM_COLS + SIDE_COLS, n))
                lk, rk = left[np.isfinite(col_d[left])], right[np.isfinite(col_d[right])]
                inner = np.arange(i + 1, j)
                okin = np.isfinite(col_d[inner])
                if okin.sum() < 0.7 * len(inner):
                    continue
                if len(lk) >= 4 and len(rk) >= 4:  # wall on both sides: its own line, twist and all
                    side = np.r_[lk, rk]
                    slope, icpt = np.polyfit(side, col_d[side], 1)
                elif max(len(lk), len(rk)) >= 6:  # wall on one side only (a door by a corner): its level
                    side = lk if len(lk) >= len(rk) else rk
                    slope, icpt = 0.0, float(np.median(col_d[side]))
                else:
                    continue
                if np.sqrt(np.mean((col_d[side] - (slope * side + icpt)) ** 2)) > FLAT_M:
                    continue
                res = col_d[inner][okin] - (slope * inner[okin] + icpt)
                step = float(np.median(res))
                if (
                    not (STEP_M <= abs(step) <= MAX_STEP_M)
                    or np.std(res) > max(FLAT_M, 0.35 * abs(step))
                    or np.mean(np.sign(res) == np.sign(step)) < 0.8
                ):
                    continue
                cands.append((abs(step) / max(np.std(res), 1e-3), i, j, step, slope, icpt))
        cands.sort(reverse=True)
        taken = np.zeros(n, bool)
        for _score, i, j, step, slope, icpt in cands:
            if taken[i : j + 1].any():
                continue
            # Grow out to the door's edges: the steadiest stretch is often narrower than the door.
            near_step = lambda c: np.isfinite(col_d[c]) and abs(col_d[c] - (slope * c + icpt) - step) < abs(step) / 2  # noqa: E731
            while i > 0 and not taken[i - 1] and (j - i + 2) * CELL_M <= max_width and near_step(i - 1):
                i -= 1
            while j < n - 1 and not taken[j + 1] and (j - i + 2) * CELL_M <= max_width and near_step(j + 1):
                j += 1
            # Height: rows where most of the door's columns sit at the stepped depth.
            cols = np.arange(i + 1, j)
            line = slope * cols + icpt
            at = np.abs(np.nan_to_num(mean[:, cols] - (line + step), nan=9.0)) < max(abs(step) / 2, 0.006)
            rows = np.flatnonzero(at.mean(axis=1) > 0.4)
            if rows.size == 0:
                continue
            bottom, top = rows[0] * CELL_M, (rows[-1] + 1) * CELL_M
            if bottom > 0.30 or not (1.75 <= top <= 2.45) or top > ceiling - 0.10:
                continue
            taken[i : j + 1] = True
            mid = a0 + (i + j + 1) / 2.0 * CELL_M
            centre = np.r_[wall.normal * (wall.offset + slope * (i + j) / 2 + icpt + step) + along_v * mid, top / 2]
            idx = np.flatnonzero(
                (np.abs(levelled[:, :2] @ wall.normal - wall.offset - (slope * (i + j) / 2 + icpt + step)) < 0.02)
                & (np.abs(levelled[:, :2] @ along_v - mid) < (j - i + 1) * CELL_M / 2)
                & (levelled[:, 2] < top)
            )
            plane = wall.offset + slope * (i + j) / 2 + icpt + step
            out.append(
                Panel(
                    "closed door",
                    centre,
                    np.r_[wall.normal, 0.0],
                    float((j - i + 1) * CELL_M),
                    float(bottom),
                    float(top),
                    abs(step),
                    float(at[rows[0] : rows[-1] + 1].mean()),
                    idx,
                    float(plane),
                    (float(a0 + i * CELL_M), float(a0 + (j + 1) * CELL_M)),
                    float(step),
                )
            )
    return out


# ---- judging candidates with a model trained on review labels (tools/train_panels.py) ----


PANEL_FEATURES = (
    "width",
    "bottom",
    "top",
    "height",
    "fill",
    "depth_behind",
    "step",
    "closed_proposal",
    "log_points",
    "red",
    "green",
    "blue",
    "colour_spread",
    "aspect",
    "flatness",
    "below_ceiling",
    "angle_to_wall",
    "wall_distance",
    "header",
    "wall_beside",
    "behind_share",
)
PANEL_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel_model.json")
_PANEL_MODEL = TrainedModel(PANEL_MODEL_PATH, PANEL_FEATURES, "the door and cabinet model")
OPENING_CLASSES = {"doorway", "window"}


def _context(p: Panel, pts: np.ndarray, walls, ceiling: float) -> list[float]:
    """What is round a panel: its angle (degrees, 0-90) to the nearest found wall line that passes within 30 cm of
    its middle and that distance; how much of its own plane above it up to the ceiling is filled (a door's header);
    how much of its plane beside it at door height is filled (the wall a door sits in); and the share of points in
    its footprint that sit 5-100 cm behind it (a box's inside, or the room beyond an open leaf)."""
    mid = np.asarray(p.centre[:2], float)
    best = (90.0, 0.3)
    for w in walls:
        d = abs(mid @ w.normal - w.offset)
        if d < best[1] + 1e-9 or d < 0.3:
            ang = float(np.degrees(np.arccos(min(1.0, abs(float(np.dot(w.normal, p.normal[:2])))))))
            if d < 0.3 and (best[1] >= 0.3 or d < best[1]):
                best = (ang, d)
    n2, av = np.asarray(p.normal[:2], float), np.array([-p.normal[1], p.normal[0]])
    s = pts[:, :2] @ n2 - p.offset
    a = pts[:, :2] @ av
    z = pts[:, 2]
    lo, hi = p.along
    on = np.abs(s) < 0.05

    def filled(amask, zlo, zhi):
        if zhi - zlo < CELL_M:
            return 0.0
        sel = on & amask & (z >= zlo) & (z < zhi)
        cells = {(int(x / CELL_M), int(y / CELL_M)) for x, y in zip(a[sel], z[sel])}
        total = max(
            1,
            int(np.ceil((zhi - zlo) / CELL_M))
            * max(1, int(np.ceil((np.ptp(a[amask]) if amask.any() else 0) / CELL_M))),
        )
        return min(1.0, len(cells) / total)

    inside = (a >= lo) & (a <= hi)
    header = filled(inside, p.top + 0.03, ceiling - 0.03)
    beside = (
        filled((a >= lo - 0.4) & (a < lo - 0.05), max(p.bottom, 0.3), p.top - 0.1)
        + filled((a > hi + 0.05) & (a <= hi + 0.4), max(p.bottom, 0.3), p.top - 0.1)
    ) / 2
    foot = inside & (z > p.bottom) & (z < p.top)
    behind = float(((s[foot] < -0.05) & (s[foot] > -1.0)).sum() / max(1, (np.abs(s[foot]) < 0.02).sum()))
    return [best[0], best[1], header, beside, min(behind, 5.0)]


def panel_features(p: Panel, pts: np.ndarray, colors, ceiling: float, walls=()) -> np.ndarray:
    mine = pts[p.point_index]
    rgb = np.full(3, 0.5) if colors is None or not len(mine) else np.asarray(colors)[p.point_index].mean(axis=0)
    spread = 0.0 if colors is None or not len(mine) else float(np.asarray(colors)[p.point_index].std(axis=0).mean())
    dist = mine[:, :2] @ p.normal[:2] - p.offset if len(mine) else np.zeros(1)
    return np.array(
        [
            p.width,
            p.bottom,
            p.top,
            p.top - p.bottom,
            p.fill,
            p.depth,
            abs(p.step),
            float(p.kind == "closed door"),
            np.log(max(len(mine), 1)),
            *rgb,
            spread,
            (p.top - p.bottom) / max(p.width, 0.05),
            float(np.std(dist)),
            ceiling - p.top,
            *_context(p, pts, walls, ceiling),
        ]
    )


def load_panel_model(path=None) -> dict:
    return _PANEL_MODEL.load(path)


def judge(feats: np.ndarray, model: dict) -> np.ndarray:
    """(n, classes) probabilities from the trained forest: the mean of its trees' leaf class shares. Each tree is
    stored as parallel lists (feature, threshold, left, right, value); a leaf has feature -1."""
    x = np.atleast_2d(np.asarray(feats, float)).astype(np.float32).astype(float)  # as scikit-learn compares
    out = np.zeros((len(x), len(model["classes"])))
    for tree in model["trees"]:
        feat, thr = np.asarray(tree["feature"]), np.asarray(tree["threshold"])
        left, right, value = np.asarray(tree["left"]), np.asarray(tree["right"]), np.asarray(tree["value"])
        node = np.zeros(len(x), int)
        while True:
            inner = feat[node] >= 0
            if not inner.any():
                break
            ni = node[inner]
            go_left = x[np.flatnonzero(inner), feat[ni]] <= thr[ni]
            node[inner] = np.where(go_left, left[ni], right[ni])
        out += value[node]
    return out / max(len(model["trees"]), 1)


def candidates(
    pts: np.ndarray, viewpoints, colors=None, max_planes: int = MAX_PLANES
) -> tuple[list[Panel], np.ndarray, float]:
    """Every upright rectangle and closed-door step in levelled points (floor at 0), with its features."""
    import open3d as o3d
    from .find_walls import extract_walls
    from .point_labels import ceiling_height

    ceiling = ceiling_height(pts)
    walls = extract_walls(o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts)), level_rotation=np.eye(3))
    found = find_panels(
        pts, viewpoint=viewpoints, ceiling=ceiling, keep_all=True, max_planes=max_planes
    ) + find_closed_doors(pts, walls, ceiling=ceiling)
    feats = (
        np.array([panel_features(p, pts, colors, ceiling, walls) for p in found])
        if found
        else np.zeros((0, len(PANEL_FEATURES)))
    )
    return found, feats, ceiling


def scan_clouds(project: str, voxel: float = 0.03, skip=frozenset(), placement: dict | None = None) -> list[dict]:
    """Each placed scan of a project, thinned to one point per voxel: levelled points (floor at 0), world points
    (its automatic placement), colours, the review label on each point (the last drawn wins; openings, suggestions
    and skipped labels left out), where its phone started, and its raw-to-levelled and raw-to-world maps."""
    import json
    from .exclusions import shape_mask
    from .lib.poses import ScanPose, levelled_points
    from .point_labels import thin
    from .pts_file import read_pts

    if placement is None:
        with open(os.path.join(project, "placement.json"), encoding="utf-8") as fh:
            placement = json.load(fh)
    labels = [
        lab
        for lab in placement.get("labels", [])
        if lab.get("source", "label") == "label" and lab["cls"] not in OPENING_CLASSES and lab["id"] not in skip
    ]
    out = []
    for s in placement["scans"]:
        path = os.path.join(project, "scans-raw", s["name"] + ".pts")
        if not os.path.exists(path) or "level_rotation" not in s:
            continue
        scan = read_pts(path)
        keep, _ = thin(scan.points, voxel)
        raw = scan.points[keep]
        lab = np.full(len(raw), "", dtype=object)
        for e in labels:
            if e["scan"] == s["name"]:
                hit = np.zeros(len(raw), bool)
                for shape in e["shapes"]:
                    hit |= shape_mask(raw, shape)
                lab[hit] = e["cls"]
        fz = s.get("floor_z_local_m")
        lev = levelled_points(raw, s["level_rotation"], fz)
        lev0 = levelled_points(np.zeros((1, 3)), s["level_rotation"], fz)[0]
        pose = ScanPose.from_dict(s)
        world, origin = pose.place(lev), pose.place(lev0[None])[0]
        lin_l = levelled_points(np.eye(3), s["level_rotation"], fz) - lev0
        lin_w = pose.place(levelled_points(np.eye(3), s["level_rotation"], fz)) - origin
        out.append(
            {
                "name": s["name"],
                "raw": raw,
                "levelled": lev,
                "world": world,
                "colors": np.full((len(raw), 3), 0.5) if scan.colors is None else scan.colors[keep],
                "label": lab,
                "start_levelled": lev0,
                "start_world": origin,
                "to_levelled": (lin_l.T, lev0),
                "to_world": (lin_w.T, origin),
            }
        )  # x = M @ raw + c
    return out


def project_cloud(scans: list[dict], voxel: float = 0.03) -> dict:
    """The scans stitched into one world cloud, thinned again: denser than any one scan where they overlap."""
    from .point_labels import thin

    pts = np.concatenate([s["world"] for s in scans])
    keep, _ = thin(pts, voxel)
    return {
        "points": pts[keep],
        "colors": np.concatenate([s["colors"] for s in scans])[keep],
        "label": np.concatenate([s["label"] for s in scans])[keep],
        "scan": np.concatenate([np.full(len(s["world"]), k) for k, s in enumerate(scans)])[keep],
        "view": np.concatenate([np.tile(s["start_world"], (len(s["world"]), 1)) for s in scans])[keep],
    }


def label_shape(p: Panel, raw_to_world: tuple, slab: float = 0.04) -> dict:
    """A review-label outline for one scan covering panel p: the workspace and shape_mask read it as they read a drawn
    one. a maps raw points to (along the panel, height), b to (along, out of its plane, height), clipped to slab."""
    m, c = raw_to_world
    av = np.array([-p.normal[1], p.normal[0], 0.0])
    nv = np.array([p.normal[0], p.normal[1], 0.0])
    ez = np.array([0.0, 0.0, 1.0])
    row = lambda v, shift=0.0: [*(v @ m).tolist(), float(v @ c - shift)]  # noqa: E731
    lo, hi = p.along
    return {
        "poly": [[lo, p.bottom], [hi, p.bottom], [hi, p.top], [lo, p.top]],
        "a": [row(av), row(ez)],
        "b": [row(av), row(nv, p.offset), row(ez)],
        "clip": {"y": [-slab, slab]},
    }
