"""Doors standing open or ajar in one scan, so alignment can leave them out and use the door frame instead: an open
door is easily bumped between two scans, its frame is not.

A doorway is a stretch of wall with wall above it (the header) and none below. An open door is an upright flat sheet
of door size that starts at one side of such a doorway, turned away from the wall line, and stops at door height.
Levelled frame throughout (floor at height 0). The leaf is handed on as an exclude region that is never saved, so
alignment does not see its points while the scan and every export keep them."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

from .find_panels import label_shape
from .lib.geometry import true_runs
from .placement import Exclusion

log = logging.getLogger(__name__)

THIN_M = 0.025  # looked for on one point per cube this size
CELL_M = 0.05
WALL_M = 0.035  # a point this close to the wall's own line (read off the wall above the door) is wall
HEADER_M = (1.95, 2.60)  # the header starts somewhere in this range of heights...
HEADER_TALL_M = 0.15  # ...and is at least this tall
BODY_M = (0.60, 1.80)  # heights where a doorway has no wall and a leaf has points
GAP_WIDTH_M = (0.25, 2.60)  # an ajar door hides part of its doorway, a pair of doors doubles it
LEAF_WIDTH_M = (0.55, 1.20)
LEAF_TOP_M = (1.80, 2.60)
SHEET_M = 0.02  # a leaf's points are this close to its line in plan
MIN_SWING_DEG = 6.0  # closer to shut than this moves the latch side under 9 cm: treated as shut
HINGE_M = 0.22  # the leaf starts this close to the wall line and to the doorway's side
AJAR_HIDES_M = 0.45  # a nearly shut leaf can pass for wall this far in from its hinge
MIN_FILL = 0.55  # share of the leaf's outline with points
SLAB_M = 0.07  # points this far either side of the leaf's face go with it: thickness, handles, hinges' play
WALL_THICK_M = 0.25  # the two faces of the wall a door hangs in are at most this far apart
FRAME_M = 0.06  # the frame: never cut this close to the hinge side, nor this close to the wall's face


@dataclass
class OpenDoor:
    hinge: np.ndarray  # plan position of the leaf's hinge side
    along: np.ndarray  # unit plan vector from the hinge to the leaf's free edge
    width: float
    top: float
    swing_deg: float  # 0 shut, 90 square to the wall, 180 folded back against it
    wall_side: np.ndarray  # unit plan vector off the wall, toward the side the leaf stands on
    wall_offset: float  # the wall face: wall_side . xy

    def describe(self) -> str:
        return f"door {self.width:.2f} m wide, open {self.swing_deg:.0f} degrees"


def _gaps(xy: np.ndarray, z: np.ndarray, a: np.ndarray, u: np.ndarray, n: np.ndarray, length: float) -> list[tuple]:
    """Doorways along one wall line: (start, end, wall face offset, wall beside the start, wall beside the end)."""
    t, d = (xy - a) @ u, (xy - a) @ n
    near = (t > -0.3) & (t < length + 0.3) & (np.abs(d) < 0.12)
    t, d, h = t[near] + 0.3, d[near], z[near]
    cols, rows = int(np.ceil((length + 0.6) / CELL_M)) + 1, int(3.0 / CELL_M)
    col = (t / CELL_M).astype(int)
    high = (h > HEADER_M[0]) & (h < HEADER_M[1] + 0.4)
    if high.sum() < 30:
        return []
    # The wall's own face, column by column, from the wall above door height: it takes out a bow or a small twist.
    face = np.full(cols, np.nan)
    for c in range(cols):
        mine = high & (np.abs(col - c) <= 6)
        if mine.sum() >= 8:
            face[c] = np.median(d[mine])
    on = np.abs(d - face[col]) < WALL_M  # False where the face is unknown
    grid = np.zeros((rows, cols), bool)
    keep = on & (h >= 0) & (h < 3.0)
    grid[(h[keep] / CELL_M).astype(int), col[keep]] = True
    body = grid[int(BODY_M[0] / CELL_M) : int(BODY_M[1] / CELL_M)].mean(axis=0)
    tall = int(HEADER_TALL_M / CELL_M)
    lo, hi = int(HEADER_M[0] / CELL_M), int(HEADER_M[1] / CELL_M)
    header = np.zeros(cols, bool)
    for r in range(lo, hi):
        header |= grid[r : r + tall].mean(axis=0) > 0.6
    gap = header & (body < 0.25)
    for start, stop in true_runs(~gap):  # one odd column does not split a doorway
        if stop - start == 1 and 0 < start and stop < cols:
            gap[start] = True
    out = []
    for start, stop in true_runs(gap):
        if not (GAP_WIDTH_M[0] <= (stop - start) * CELL_M <= GAP_WIDTH_M[1]):
            continue
        beside = [body[max(0, start - 8) : start], body[stop : stop + 8]]
        solid = [bool((side > 0.5).sum() >= 2) for side in beside]
        if any(solid):
            f = float(np.nanmedian(face[start:stop]))
            out.append((start * CELL_M - 0.3, stop * CELL_M - 0.3, f, *solid))
    return out


def _sheets(xy: np.ndarray, z: np.ndarray, rng, most: int = 6, tries: int = 400) -> list[tuple]:
    """Upright flat sheets in a few points round a doorway, strongest first: (one end, other end) in plan."""
    left = np.arange(len(xy))
    out = []
    for _ in range(most):
        if len(left) < 60:
            break
        p = xy[left]
        i, j = rng.integers(0, len(p), (2, tries))
        way = p[j] - p[i]
        size = np.linalg.norm(way, axis=1)
        i, way = i[size > 0.25], way[size > 0.25] / size[size > 0.25, None]
        if not len(i):
            break
        off = np.stack([-way[:, 1], way[:, 0]], axis=1)
        count = (np.abs(p @ off.T - np.einsum("ij,ij->i", p[i], off)) < SHEET_M).sum(axis=0)
        k = int(np.argmax(count))
        mine = np.abs((p - p[i[k]]) @ off[k]) < SHEET_M
        mid = p[mine].mean(axis=0)
        u = np.linalg.svd(p[mine] - mid, full_matrices=False)[2][0]
        mine = np.abs((p - mid) @ [-u[1], u[0]]) < SHEET_M
        s = (p[mine] - mid) @ u
        c = ((s - s.min()) / CELL_M).astype(int)
        r = (z[left][mine] / CELL_M).astype(int)
        cells = np.zeros((c.max() + 1, int(BODY_M[1] / CELL_M) + 1), bool)
        cells[c, r] = True
        full = cells[:, int(BODY_M[0] / CELL_M) :].mean(axis=1) > 0.35
        for start, stop in true_runs(~full):
            if stop - start <= 2 and 0 < start and stop < len(full):
                full[start:stop] = True
        for start, stop in true_runs(full):
            if (stop - start) * CELL_M >= LEAF_WIDTH_M[0] - CELL_M:
                in_run = (c >= start) & (c < stop)
                out.append((mid + u * s[in_run].min(), mid + u * s[in_run].max()))
        left = left[~mine]
    return out


def _leaf_top(xy, z, hinge, along, width) -> tuple[float, float, float]:
    """(top, share filled below it, share filled in the 30 cm above it) of an upright sheet, seen face on."""
    s, off = (xy - hinge) @ along, (xy - hinge) @ [-along[1], along[0]]
    on = (np.abs(off) < SHEET_M * 1.5) & (s > 0.1) & (s < width) & (z > 0.05) & (z < 3.2)
    cells = np.zeros((int(3.2 / CELL_M) + 1, int(width / CELL_M) + 1), bool)
    cells[(z[on] / CELL_M).astype(int), (s[on] / CELL_M).astype(int)] = True
    cells = cells[:, 2:]
    full = cells.mean(axis=1) > 0.4
    if not full[int(1.2 / CELL_M) :].any():
        return 0.0, 0.0, 1.0
    rows = np.flatnonzero(full)
    # The top of the sheet that carries on up from 1.2 m: a gap of 15 cm ends it.
    top = int(1.2 / CELL_M)
    for r in rows[rows >= top]:
        if r - top > 3:
            break
        top = r
    above = cells[top + 2 : top + 8]
    return (
        float((top + 1) * CELL_M),
        float(cells[int(0.3 / CELL_M) : top + 1].mean()),
        float(above.mean()) if above.size else 1.0,
    )


def find_open_doors(levelled: np.ndarray, seed: int = 0) -> list[OpenDoor]:
    """Every open or ajar door in one scan's levelled points (floor at 0)."""
    import open3d as o3d

    from .find_walls import walls_from_above
    from .point_labels import thin

    pts = np.asarray(levelled, float)
    pts = pts[(pts[:, 2] > -0.1) & (pts[:, 2] < 3.4)]
    if len(pts) < 500:
        return []
    pts = pts[thin(pts, THIN_M)[0]]
    cloud = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts))
    cloud.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.10, max_nn=24))
    xy, z = pts[:, :2], pts[:, 2]
    rng = np.random.default_rng(seed)
    found: list[tuple[float, OpenDoor]] = []
    for w in walls_from_above(pts, np.asarray(cloud.normals)):
        a, b = np.array([w["x1"], w["y1"]], float), np.array([w["x2"], w["y2"]], float)
        length = float(np.linalg.norm(b - a))
        if length < 0.3:
            continue
        u = (b - a) / length
        n = np.array([-u[1], u[0]])
        for start, stop, face, *solid in _gaps(xy, z, a, u, n, length):
            t, d = (xy - a) @ u, (xy - a) @ n - face
            reach = LEAF_WIDTH_M[1] + 0.1
            local = (
                (t > start - reach)
                & (t < stop + reach)
                & (np.abs(d) < reach + 0.1)
                & (np.abs(d) > WALL_M)
                & (z > BODY_M[0])
                & (z < BODY_M[1])
            )
            for ends in _sheets(xy[local], z[local], rng):
                door = _as_door(xy, z, ends, a + n * face, u, n, start, stop, solid)
                if door:
                    found.append(door)
    kept: list[OpenDoor] = []
    for _, door in sorted(found, key=lambda f: -f[0]):  # the same leaf is met from both faces of its wall
        middle = door.hinge + door.along * door.width / 2
        if all(np.linalg.norm(middle - (k.hinge + k.along * k.width / 2)) > 0.25 for k in kept):
            kept.append(door)
    return kept


def _near_face(across: np.ndarray) -> float:
    """How far off the found wall face the wall's face on the leaf's side is (0 when they are the same): a wall found by
    its far face has the door hung on the near one. across: distances toward the leaf of points beside the doorway."""
    count, edges = np.histogram(across, bins=np.arange(-0.05, WALL_THICK_M + 0.011, 0.01))
    if count.max() < 20:
        return 0.0
    return max(0.0, float(edges[np.flatnonzero(count >= 0.25 * count.max())[-1] + 1]))


def _as_door(xy, z, ends, a, u, n, start, stop, solid) -> tuple[float, OpenDoor] | None:
    """The sheet between two plan points as an open door of the doorway start..stop along the wall face through a, with
    its share filled, or None when it does not hang from either side of it."""
    best = None
    for hinge, free in (ends, ends[::-1]):
        across, out = float((hinge - a) @ n), float((free - a) @ n)
        width = float(np.linalg.norm(free - hinge))
        along = (free - hinge) / max(width, 1e-9)
        for side, (jamb, into) in enumerate(((start, 1.0), (stop, -1.0))):  # into: the way across the doorway
            if not solid[side]:
                continue
            swing = float(np.degrees(np.arccos(np.clip(into * (along @ u), -1, 1))))
            inside = into * ((hinge - a) @ u - jamb)  # + inside the doorway, - behind its side
            behind = AJAR_HIDES_M if swing < 30 else HINGE_M
            # The sheet starts WALL_M off the face when nearly shut, so its hinge is where it meets the wall.
            if swing < MIN_SWING_DEG or abs(across) > HINGE_M or not (-behind <= inside <= HINGE_M):
                continue
            if abs(out) < 0.05 or not (LEAF_WIDTH_M[0] <= width <= LEAF_WIDTH_M[1]):
                continue
            doorway = (stop - start) - min(inside, 0.0)
            if not (0.75 * width <= doorway <= 2.4 * width):
                continue
            top, fill, above = _leaf_top(xy, z, hinge, along, width)
            if not (LEAF_TOP_M[0] <= top <= LEAF_TOP_M[1]) or fill < MIN_FILL or above > 0.25:
                continue
            wall_side = n * np.sign(out)
            t = into * ((xy - a) @ u - (start if into < 0 else stop))  # + past the latch side of the doorway
            latch = (t > 0.02) & (t < 0.50) & (z > BODY_M[0]) & (z < BODY_M[1])
            offset = float(wall_side @ a) + _near_face((xy[latch] - a) @ wall_side)
            door = OpenDoor(hinge, along, width, top, swing, wall_side, offset)
            # Nearly shut, both ends pass for the hinge: it is the one on the wall.
            if best is None or abs(across) < best[0]:
                best = (abs(across), fill, door)
    return best and best[1:]


def leaf_shape(door: OpenDoor, raw_to_levelled: tuple) -> dict:
    """The leaf as a review-style outline (exclusions.shape_mask), stopping short of the frame and of the wall face."""
    m, c = raw_to_levelled
    normal = np.array([door.along[1], -door.along[0], 0.0])  # turned +90 degrees this is `along`, as label_shape has it
    start = float(door.hinge @ door.along)
    panel = _Leaf(normal, float(normal[:2] @ door.hinge), (start + FRAME_M, start + door.width + 0.04), 0.02, door.top)
    shape = label_shape(panel, (m, c), SLAB_M)
    side = np.r_[door.wall_side, 0.0]
    shape["b"][0] = [*(side @ m).tolist(), float(side @ c - door.wall_offset)]  # x: how far off the wall's face
    shape["clip"]["x"] = [FRAME_M, 10.0]
    return shape


@dataclass
class _Leaf:  # what label_shape reads of a find_panels.Panel
    normal: np.ndarray
    offset: float
    along: tuple
    bottom: float
    top: float


def open_door_regions(scans, payloads: dict, progress=None) -> tuple[list[Exclusion], list[dict]]:
    """(exclude regions for alignment only, one report row per door) for every scan with a preview, whose level the
    doors are found in. The regions are for the run that asked: they are never saved. A scan that cannot be searched
    just keeps its doors."""
    from .exclusions import excluded_mask
    from .lib.poses import levelled_points

    regions, rows = [], []
    for i, scan in enumerate(scans):
        payload = payloads.get(scan.name)
        if payload is None:
            continue
        if progress:
            progress(i + 1, len(scans), scan.name)
        try:
            rot, floor_z = np.asarray(payload["level_rotation"], float), float(payload["floor_z"])
            doors = find_open_doors(levelled_points(scan.points, rot, floor_z))
        except Exception:  # noqa: BLE001 - a missed door must never stop an align
            log.exception("could not look for open doors in %s", scan.name)
            continue
        for k, door in enumerate(doors):
            region = Exclusion(
                id=f"open-door-{scan.name}-{k}",
                scan=scan.name,
                points=[],
                centroid=(0.0, 0.0, 0.0),
                extent=(0.0, 0.0, 0.0),
                n_points=0,
                shapes=[leaf_shape(door, (rot, np.array([0.0, 0.0, -floor_z])))],
                source="open door",
            )
            region.n_points = int(excluded_mask(scan.points, [region]).sum())
            regions.append(region)
            rows.append(
                {
                    "scan": scan.name,
                    "text": door.describe(),
                    "width_m": round(door.width, 2),
                    "open_deg": round(door.swing_deg),
                    "n_points": region.n_points,
                }
            )
            log.info("%s: %s left out of alignment (%d points)", scan.name, door.describe(), region.n_points)
    return regions, rows
