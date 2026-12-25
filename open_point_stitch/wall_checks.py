"""Checks on walls the scans found, once they are placed: wall thickness per wall (scans that agree read as one
sheet; only the wall's own surface is measured, not what stands near it), bent scans (one wall off while the others
agree), and walls corrected by hand in review, applied over what was detected."""

from __future__ import annotations

import math
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from collections.abc import Callable

import numpy as np

from .align_tilt import robust_plane
from .lib.geometry import fold_between
from .ml.clutter import structure_mask
from .placement import Placement
from .point_labels import thin
from .pts_file import Scan

INCH_M = 0.0254
SEARCH_M = 0.15  # a scan's face of a wall is looked for this far either side of its own detected line
LAYER_M = 0.03  # ... and its points are those this close to the fitted surface
CELL_ALONG_M, CELL_UP_M = 0.5, 0.4  # scans are compared patch by patch, so only where they saw the same stretch
CELL_MIN_POINTS = 30
BAND_ABOVE_FLOOR_M = (0.4, 2.0)
END_MARGIN_M = 0.2
MIN_POINTS = 200  # a scan needs this many points on the wall before it is quoted


@dataclass
class ScanOnWall:
    scan: str
    offset_in: float  # how far this scan's face of the wall sits from the typical one (+ is toward +normal)
    spread_in: float  # scatter of this scan's own points about its face (1.4826 x the median distance)
    points: int  # points on the surface itself
    side: int  # which face of the wall the scan saw (+1 toward +normal), read from its floor points


@dataclass
class WallReport:
    x_m: float
    y_m: float
    length_m: float
    angle_deg: float
    thickness_in: float  # how far apart the scans put this face, plus surface_scatter_in
    body_in: float | None  # the other face was seen too (its own report): the distance between the two faces,
    # which includes the wall itself
    points: int
    scans: list[ScanOnWall] = field(default_factory=list)
    surface_scatter_in: float = 0.0  # scatter of every scan's points about its own surface, pooled; all of
    # thickness_in when one scan saw the face
    body_pair: int | None = None  # the two faces whose body_in this is carry the same number


def _structure(levelled: np.ndarray) -> np.ndarray:
    """(n,) bool: walls, floor and ceiling rather than furniture, decided on a thinned copy and handed back to every
    point. Geometric only: on real rooms the learned classifier read no better here and took three times as long."""
    keep, owner = thin(levelled)
    return structure_mask(levelled[keep], use_learned=False)[0][owner]


def _densest(off: np.ndarray, half_m: float) -> float:
    """The middle of the fullest 1 cm bin of the distances within half_m of 0: where the points are densest."""
    hist, edges = np.histogram(off, bins=np.arange(-half_m, half_m + 0.01, 0.01))
    return float(edges[int(np.argmax(hist))] + 0.005)


def _sigma(r: np.ndarray) -> float:
    """Robust scatter (1.4826 x MAD) of distances."""
    return 1.4826 * float(np.median(np.abs(r - np.median(r))))


def _surface(off: np.ndarray, plan: np.ndarray):
    """(mask of the points on the wall's surface, their distances from the fitted plane), or None with too few.
    `off` is each point's distance from the scan's own detected line, `plan` its (along, up) on the wall. Starting at
    the densest thin layer, a plane (offset, and tilt along and up the wall) is fitted to the points within LAYER_M of
    the last one, so what stands off the face never pulls it."""
    near = np.abs(off) <= SEARCH_M
    if near.sum() < MIN_POINTS:
        return None
    res = off - _densest(off, SEARCH_M)
    for _ in range(3):
        sel = near & (np.abs(res) <= LAYER_M)
        if sel.sum() < MIN_POINTS:
            return None
        coef = robust_plane(plan[sel], off[sel], min_span_m=0.0)[0]
        res = off - coef[0] - plan @ coef[1:]
    sel = near & (np.abs(res) <= LAYER_M)
    return (sel, res[sel]) if sel.sum() >= MIN_POINTS else None


def _disagreement(layers: dict[str, tuple]) -> tuple[dict[str, float], float]:
    """({scan: metres from the typical face}, metres between the scans) from {scan: (dist, along, up)} surface points.
    Patches of wall seen by two or more scans are compared with each other, so a wall a little off the fitted direction
    does not read as disagreement between scans that saw different ends of it. A scan that shares no patch reads 0."""
    cells: dict[tuple, dict[str, float]] = {}
    for name, (dist, along, up) in layers.items():
        key = np.column_stack([np.floor(along / CELL_ALONG_M), np.floor(up / CELL_UP_M)])
        found, inv = np.unique(key, axis=0, return_inverse=True)
        for k, cell in enumerate(found):
            here = dist[inv.reshape(-1) == k]
            if len(here) >= CELL_MIN_POINTS:
                cells.setdefault(tuple(cell), {})[name] = float(np.median(here))
    shared = [c for c in cells.values() if len(c) >= 2]
    offsets: dict[str, list] = {name: [] for name in layers}
    for c in shared:
        middle = float(np.median(list(c.values())))
        for name, v in c.items():
            offsets[name].append(v - middle)
    between = float(np.median([max(c.values()) - min(c.values()) for c in shared])) if shared else 0.0
    return {name: float(np.mean(v)) if v else 0.0 for name, v in offsets.items()}, between


def _segments(payloads: dict[str, dict], placements: dict[str, Placement]) -> list[dict]:
    """Every wall the workspace found in every scan as a plan line in the world frame: the plane lines (planes), or the
    hand-corrected walls where there are any."""
    out = []
    for name, payload in payloads.items():
        p = placements.get(name)
        if p is None:
            continue
        for w in payload.get("planes", payload.get("walls", [])):
            ends = p.pose.place(np.array([[w["x1"], w["y1"], 1.0], [w["x2"], w["y2"], 1.0]]))
            a, b = ends[0, :2], ends[1, :2]
            length = float(np.linalg.norm(b - a))
            if length < 0.5:
                continue
            u = (b - a) / length
            out.append(
                {
                    "scan": name,
                    "a": a,
                    "b": b,
                    "u": u,
                    "n": np.array([-u[1], u[0]]),
                    "length": length,
                    "behind_m": float(w.get("behind_m", 0.0)),
                }
            )
    return out


def _consensus(cluster: list[dict]):
    """(point on the wall, direction, normal, along-span) of the length-weighted line through a cluster."""
    ref = cluster[0]["u"]
    dirs = np.array([s["u"] if s["u"] @ ref >= 0 else -s["u"] for s in cluster])
    w = np.array([s["length"] for s in cluster])
    u = (dirs * w[:, None]).sum(axis=0)
    u /= np.linalg.norm(u)
    n = np.array([-u[1], u[0]])
    mids = np.array([(s["a"] + s["b"]) / 2 for s in cluster])
    offset = float(((mids @ n) * w).sum() / w.sum())
    origin = mids[0] - n * (mids[0] @ n - offset)
    ends = np.array([e for s in cluster for e in (s["a"], s["b"])])
    along = (ends - origin) @ u
    return origin, u, n, (float(along.min()) + END_MARGIN_M, float(along.max()) - END_MARGIN_M)


def measure_walls(
    scans: list[Scan],
    placements: dict[str, Placement],
    payloads: dict[str, dict],
    progress_cb=None,
    should_cancel: Callable[[], bool] | None = None,
    may_compare=None,
) -> list[WallReport]:
    """One report per face of a wall that at least one scan detected, worst first. Detections are grouped as in
    group_walls: the face each scan saw is read from its floor points, so a wall seen from both rooms is two reports,
    one per face, and each of them carries body_in, the distance between the two faces. `should_cancel`, if given, is
    checked once per scan (placing every point at full resolution) and once per wall face.

    Only the face itself is measured: clutter is dropped first (ml.clutter), then each scan's surface is found
    (_surface) and the scans' surfaces are compared (_disagreement). A scan whose wall that leaves nothing of is
    measured with all its points. may_compare as in group_walls."""
    world: dict[str, np.ndarray] = {}
    solid: dict[str, np.ndarray] = {}
    for i, scan in enumerate(scans):
        if should_cancel and should_cancel():
            raise CancelledError(f"cancelled after placing {i}/{len(scans)} scan(s)")
        p = placements.get(scan.name)
        if p is not None:
            m = p.matrix()
            world[scan.name] = (scan.points @ m[:3, :3].T + m[:3, 3]).astype(np.float32)
            solid[scan.name] = _structure(world[scan.name] - np.array([0.0, 0.0, p.tz], np.float32))
    groups = group_walls(_segments(payloads, placements), placements, world, may_compare)
    reports: list[WallReport] = []
    faces: dict[int, tuple[WallReport, np.ndarray]] = {}  # group -> (its report, a point on the face it measured)
    for k, group in enumerate(groups):
        if should_cancel and should_cancel():
            raise CancelledError(f"cancelled after measuring {k}/{len(groups)} wall(s)")
        if progress_cb:
            progress_cb("measuring walls", f"{k + 1}/{len(groups)}")
        origin, u, n, (s0, s1) = _consensus(group)
        if s1 - s0 < 0.5:
            continue
        layers: dict[str, tuple] = {}  # scan -> (distance from the group's line, along, height)
        spread: dict[str, np.ndarray] = {}  # scan -> distances from its own fitted surface
        longest = {s["scan"]: s for s in sorted(group, key=lambda s: s["length"])}
        for name, own in sorted(longest.items()):
            pts = world.get(name)
            if pts is None:
                continue
            up = pts[:, 2] - placements[name].tz
            along = (pts[:, :2] - origin) @ u
            band = np.flatnonzero(
                (along >= s0) & (along <= s1) & (up >= BAND_ABOVE_FLOOR_M[0]) & (up <= BAND_ABOVE_FLOOR_M[1])
            )
            off = (pts[band, :2] - own["a"]) @ own["n"]
            found = None
            for use in (solid[name][band], np.ones(len(band), bool)):
                found = _surface(off[use], np.column_stack([along[band][use], up[band][use]]))
                if found:
                    idx = band[use][found[0]]
                    layers[name] = ((pts[idx, :2] - origin) @ n, along[idx], up[idx])
                    spread[name] = found[1]
                    break
        if not layers:
            continue
        offsets, between = _disagreement(layers)
        centre = float(np.median([np.median(d) for d, _, _ in layers.values()]))
        rows = []
        for name, res in spread.items():
            own = longest[name]
            side = 1 if (own["n"] * own["side"]) @ n >= 0 else -1  # the face this scan saw, as group_walls read it
            rows.append(
                ScanOnWall(name, round(offsets[name] / INCH_M, 2), round(_sigma(res) / INCH_M, 2), int(len(res)), side)
            )
        every = np.concatenate([res - np.median(res) for res in spread.values()])
        scatter = _sigma(every) / INCH_M
        thickness = between / INCH_M + scatter
        mid = origin + u * (s0 + s1) / 2
        report = WallReport(
            x_m=round(float(mid[0]), 2),
            y_m=round(float(mid[1]), 2),
            length_m=round(s1 - s0, 2),
            angle_deg=round(float(np.degrees(np.arctan2(u[1], u[0])) % 180), 1),
            thickness_in=round(thickness, 2),
            body_in=None,
            points=int(sum(r.points for r in rows)),
            scans=rows,
            surface_scatter_in=round(scatter, 2),
        )
        reports.append(report)
        faces[k] = (report, origin + n * centre)
    # The wall's body: two face groups that are the two sides of one wall (as wall_thicknesses pairs them), measured
    # between where their points put each face. A face paired more than once keeps the nearest.
    for pair, (i, j, _) in enumerate(_face_pairs(groups, may_compare=may_compare)):
        if i in faces and j in faces:
            (ri, pi), (rj, pj) = faces[i], faces[j]
            ni = groups[i][0]["n"]
            body = round(abs(float((pi - pj) @ ni)) / INCH_M, 2)
            for r in (ri, rj):
                if r.body_in is None or body < r.body_in:
                    r.body_in, r.body_pair = body, pair
    return sorted(reports, key=lambda r: -r.thickness_in)


def summarise(reports: list[WallReport]) -> dict:
    """The headline numbers: how many walls, how thick a typical one reads, and how many are too thick to draw from."""
    if not reports:
        return {"walls": 0}
    t = np.array([r.thickness_in for r in reports])
    return {
        "walls": len(reports),
        "median_in": round(float(np.median(t)), 1),
        "p90_in": round(float(np.percentile(t, 90)), 1),
        "over_2_in": int((t > 2).sum()),
        "over_4_in": int((t > 4).sum()),
        "over_6_in": int((t > 6).sum()),
    }


# -------------------------------------------------------------------------------------------------------------------
# Bent scans: a scan whose tracking drifted during capture, so one wall reads well off while its other walls agree
# with the scans around it. Reports in plain words; moves nothing and changes no result. Also reports a scan that is
# off on most of its walls together, which is a placement problem, not a bend.
# -------------------------------------------------------------------------------------------------------------------

SAME_M, SAME_DEG = 0.25, 4.0  # detections this close in place and angle, seen from the same side, are one wall
OFF_M = 0.10  # a wall this far from where the other scans put it is "off"
AGREE_M = 0.03  # ... and this close is "agrees"
SAME_HEIGHT_M = 0.05  # an off wall whose height bands differ by more than this ...
SAME_HEIGHT_FRAC = 0.5  # ... and by more than this share of its offset is a curtain or recess, not a bend
PARALLEL_DEG = 20.0  # an agreeing wall this near parallel to the off wall rules out a sideways shift
BANDS = ((0.2, 0.9), (0.9, 1.6), (1.6, 2.2), (2.2, 9.0))  # height above the scan's own floor, metres
MIN_BAND_POINTS = 80
BAND_WINDOW_M = 0.25  # height bands look this far either side of the scan's own detected wall
FACE_NEAR_M, FACE_FAR_M = 0.10, 0.80  # a scan's points this far in front of its wall show which face it saw ...
FACE_RATIO, FACE_MIN_POINTS = 3.0, 100  # ... when one side has this many times the other, and at least this many
FACE_FLOOR_M = 0.12  # ... counting only points this close to the scan's own floor
THICK_MIN_M, THICK_MAX_M = 0.05, 0.30  # two opposite faces this far apart, overlapping, are one wall's two sides
THICK_DEFAULT_M = (0.08, 0.14)  # used when the project has no measured wall


def face_from_points(s: dict, pts: np.ndarray, floor_z: float) -> int:
    """+1 or -1: the side of the detection (along its own n) its scan's FLOOR points sit on; 0 when they do not say.
    Floor only: through a window a scan sees things behind a wall, but not the floor right behind it."""
    off = pts[:, :2] @ s["n"] - s["n"] @ s["a"]
    t = pts[:, :2] @ s["u"]
    lo, hi = sorted([s["a"] @ s["u"], s["b"] @ s["u"]])
    sel = (t > lo) & (t < hi) & (np.abs(pts[:, 2] - floor_z) < FACE_FLOOR_M)
    plus = int((sel & (off > FACE_NEAR_M) & (off < FACE_FAR_M)).sum())
    minus = int((sel & (off < -FACE_NEAR_M) & (off > -FACE_FAR_M)).sum())
    if max(plus, minus) >= FACE_MIN_POINTS and max(plus, minus) >= FACE_RATIO * max(min(plus, minus), 1):
        return 1 if plus > minus else -1
    return 0


def _comparable(a: list[dict], b: list[dict], may_compare) -> bool:
    """Whether some scan behind detections a may be compared with some scan behind b (layers.joined_rule): on one
    layer, or bridged by a drawn link."""
    if may_compare is None:
        return True
    return any(x == y or may_compare(x, y) for x in {s["scan"] for s in a} for y in {s["scan"] for s in b})


def group_walls(
    segments: list[dict],
    placements: dict[str, Placement],
    world: dict[str, np.ndarray] | None = None,
    may_compare=None,
) -> list[list[dict]]:
    """Real walls: each group grows around its longest detection only (no chaining through a third wall), and a wall
    seen from both faces is two groups. The face is read from the scan's points when world is given and they are
    clear (s["face_by"] = "points"), otherwise from where the scan started ("origin"). may_compare(a, b), if given,
    keeps scans that may not be compared (two floors, say) out of one group unless a drawn link bridges them."""
    for s in segments:
        p = placements[s["scan"]]
        s["side"] = 1 if s["n"] @ (np.array([p.tx, p.ty]) - s["a"]) >= 0 else -1
        s["face_by"] = "origin"
        if world is not None and s["scan"] in world:
            f = face_from_points(s, world[s["scan"]], p.tz)
            if f:
                s["side"], s["face_by"] = f, "points"
    left = sorted(segments, key=lambda s: -s["length"])
    groups = []
    while left:
        seed = left.pop(0)
        mid = (seed["a"] + seed["b"]) / 2
        g, rest = [seed], []
        for s in left:
            same_face = s["side"] * (s["n"] @ seed["n"]) * seed["side"] > 0
            ang = fold_between(s["u"], seed["u"])
            off = abs(seed["n"] @ ((s["a"] + s["b"]) / 2 - mid))
            t = sorted([(s["a"] - mid) @ seed["u"], (s["b"] - mid) @ seed["u"]])
            half = seed["length"] / 2
            overlap = min(t[1], half) - max(t[0], -half) > 0.3
            same = same_face and ang <= SAME_DEG and off <= SAME_M and overlap and _comparable(g, [s], may_compare)
            (g if same else rest).append(s)
        groups.append(g)
        left = rest
    return groups


def wall_thicknesses(groups: list[list[dict]], may_compare=None) -> list[float]:
    """Metres between the two faces of each wall seen from both sides."""
    return [gap for _, _, gap in _face_pairs(groups, may_compare=may_compare)]


def _face_pairs(
    groups: list[list[dict]], gap_m: tuple[float, float] = (THICK_MIN_M, THICK_MAX_M), may_compare=None
) -> list[tuple[int, int, float]]:
    """(group i, group j, metres apart) for each two groups that are the two faces of one wall: parallel, overlapping,
    facing away from each other and gap_m apart, measured between their longest detections. Groups whose scans may
    not be compared (may_compare, as in group_walls) are never paired."""
    seeds = [max(g, key=lambda s: s["length"]) for g in groups]
    out = []
    for i, a in enumerate(seeds):
        fa = a["n"] * a["side"]  # points from the wall towards whoever saw this face
        ma = (a["a"] + a["b"]) / 2
        for j in range(i + 1, len(seeds)):
            b = seeds[j]
            fb = b["n"] * b["side"]
            if fa @ fb > -np.cos(np.radians(SAME_DEG)):
                continue
            mb = (b["a"] + b["b"]) / 2
            gap = float((ma - mb) @ fa)  # positive when b sits behind a's face
            t = sorted([(b["a"] - ma) @ a["u"], (b["b"] - ma) @ a["u"]])
            half = a["length"] / 2
            if gap_m[0] <= gap <= gap_m[1] and min(t[1], half) - max(t[0], -half) > 0.3:
                if _comparable(groups[i], groups[j], may_compare):
                    out.append((i, j, gap))
    return out


OTHER_SIDE_M = (-0.10, 0.60)  # an opposite face this far behind (a little in front: placement error) is the other side


def wall_faces(
    payloads: dict[str, dict],
    placements: dict[str, Placement],
    world: dict[str, np.ndarray] | None = None,
    may_compare=None,
) -> list[dict]:
    """Each wall face the scans found, as a plan line in the world frame: {"a", "b", "toward" (unit normal pointing
    to the side it was seen from), "scans", "both_sides" (the wall's other face was seen too, up to OTHER_SIDE_M
    behind), "face_by" ("points" when any scan's floor points said which side, else "origin")}. world and may_compare
    as group_walls."""
    groups = group_walls(_segments(payloads, placements), placements, world, may_compare)
    paired = {k for i, j, _ in _face_pairs(groups, OTHER_SIDE_M, may_compare) for k in (i, j)}
    out = []
    for k, group in enumerate(groups):
        origin, u, n, (s0, s1) = _consensus(group)
        s0, s1 = s0 - END_MARGIN_M, s1 + END_MARGIN_M  # the whole detected run, not the measuring span
        seed = max(group, key=lambda s: s["length"])
        out.append(
            {
                "a": origin + u * s0,
                "b": origin + u * s1,
                "toward": n if (seed["n"] * seed["side"]) @ n >= 0 else -n,
                "scans": sorted({s["scan"] for s in group}),
                "both_sides": k in paired,
                "face_by": "points" if any(s["face_by"] == "points" for s in group) else "origin",
            }
        )
    return out


def thickness_range(measured: list[float]) -> tuple[float, float]:
    """The band an offset must fall in to read as "maybe the other face": THICK_DEFAULT_M widened to cover the walls
    measured in this layout, 2 cm either side."""
    lo, hi = THICK_DEFAULT_M
    if measured:
        lo, hi = min(lo, min(measured) - 0.02), max(hi, max(measured) + 0.02)
    return max(THICK_MIN_M, lo), hi


THICK_AGREE_IN = 1.0  # a face whose scans agree this well (thickness_in) can calibrate the project's wall thickness


def wall_model(reports: list[WallReport]) -> dict:
    """The project's wall thickness, which the settle and the from-placement solve keep two faces of a wall apart by:
    the median body_in over walls whose two faces were each measured as one thin sheet, otherwise the middle of
    THICK_DEFAULT_M. Saved in the wall report and the project file."""
    bodies: dict[int, list[WallReport]] = {}
    for r in reports:
        if r.body_pair is not None:
            bodies.setdefault(r.body_pair, []).append(r)
    measured = sorted(
        rs[0].body_in * INCH_M
        for rs in bodies.values()
        if len(rs) == 2
        and all(r.thickness_in <= THICK_AGREE_IN for r in rs)
        and THICK_MIN_M <= rs[0].body_in * INCH_M <= THICK_MAX_M
    )
    t = float(np.median(measured)) if measured else sum(THICK_DEFAULT_M) / 2
    lo, hi = thickness_range(measured)
    return {
        "thickness_m": round(t, 4),
        "walls_used": len(measured),
        "measured_m": [round(m, 4) for m in measured],
        "band_m": [round(lo, 4), round(hi, 4)],
    }


def surface_faces(surfaces: list, points: np.ndarray) -> None:
    """Set each upright find_surfaces.Surface's face (+1 or -1 along its normal, 0 when unclear) from the scan's own
    floor points, as face_from_points reads it. points are the scan's in the frame the surfaces were found in, which
    is level; the floor is taken as the lowest 1 percent of them."""
    floor_z = float(np.percentile(points[:, 2], 1))
    floor = points[np.abs(points[:, 2] - floor_z) < FACE_FLOOR_M]
    for s in surfaces:
        h = np.asarray(s.normal[:2], float)
        if abs(float(s.normal[2])) >= 0.3 or np.linalg.norm(h) < 1e-6:
            continue
        n = h / np.linalg.norm(h)
        u = np.array([-n[1], n[0]])
        axis = s.u_axis if abs(float(s.u_axis[:2] @ u)) >= abs(float(s.v_axis[:2] @ u)) else s.v_axis
        half = (s.extent_u if axis is s.u_axis else s.extent_v) / 2
        mid = np.asarray(s.centroid[:2], float)
        seg = {"a": mid - u * half, "b": mid + u * half, "u": u, "n": n}
        s.face = face_from_points(seg, floor, floor_z)


@dataclass
class WallOffset:
    wall: int  # index of the real wall in this run's grouping
    at: list  # plan position of the wall's middle, metres
    angle_deg: float  # plan direction of the wall, 0 to 180
    off_cm: float  # this scan against the middle scan (three or more saw it) or the other scan (two)
    bands_cm: list  # this scan's offset in each height band that had enough points
    other_scans: int
    compared: list = field(default_factory=list)  # the other scans' names
    faces_sure: bool = True  # every detection here had its face read from its points, not from its start


@dataclass
class ScanVerdict:
    scan: str
    kind: str  # "bent", "bent or shifted", "placed off", "other face" or "" (nothing to say)
    text: str
    off_walls: list = field(default_factory=list)
    walls: list = field(default_factory=list)


def _band_offsets(world: np.ndarray, floor_z: float, n, c, u, span) -> list[float]:
    """Where this scan's points are densest across its own detected wall, per height band, metres from that line."""
    off = world[:, :2] @ n - c
    t = world[:, :2] @ u
    h = world[:, 2] - floor_z
    sel = (np.abs(off) < BAND_WINDOW_M) & (t > span[0]) & (t < span[1])
    out = []
    for lo, hi in BANDS:
        b = sel & (h > lo) & (h < hi)
        if b.sum() < MIN_BAND_POINTS:
            continue
        out.append(_densest(off[b], BAND_WINDOW_M))
    return out


def _compass(angle_deg: float, at, centre) -> str:
    """Which side of the scan a wall is on, as a compass word (+x east, +y north)."""
    d = np.asarray(at, float) - np.asarray(centre, float)
    a = np.radians(angle_deg)
    n = np.array([-np.sin(a), np.cos(a)])
    side = n if n @ d >= 0 else -n
    return ["east", "north", "west", "south"][int(((np.degrees(np.arctan2(side[1], side[0])) + 45) % 360) // 90)]


def find_bent_scans(
    world: dict[str, np.ndarray],
    placements: dict[str, Placement],
    payloads: dict[str, dict],
    label=lambda name: name,
    info: dict | None = None,
    may_compare=None,
) -> list[ScanVerdict]:
    """One verdict per scan that shares at least one wall with another scan. `world` holds each scan's full-resolution
    points already placed in the layout. Read only. `info`, if given, receives the measured wall thicknesses.
    may_compare(a, b), if given, says which two scans' copies of a wall are compared (layers.joined_rule)."""
    groups = group_walls(_segments(payloads, placements), placements, world, may_compare)
    measured = wall_thicknesses(groups, may_compare)
    thick = thickness_range(measured)
    if info is not None:
        info["wall_thickness_cm"] = sorted(round(t * 100, 1) for t in measured)
        info["other_face_band_cm"] = [round(thick[0] * 100, 1), round(thick[1] * 100, 1)]
    per_scan: dict[str, list[WallOffset]] = {}
    for gi, g in enumerate(groups):
        names = sorted({s["scan"] for s in g} & set(world))
        if len(names) < 2:
            continue
        ref = max(g, key=lambda s: s["length"])
        n = np.array(ref["n"], float)
        u = np.array([-n[1], n[0]])
        own = {k: max((s for s in g if s["scan"] == k), key=lambda s: s["length"]) for k in names}
        level = {k: float(((s["a"] + s["b"]) / 2) @ n) for k, s in own.items()}  # where each scan detected the wall
        bands = {
            k: _band_offsets(world[k], placements[k].tz, n, level[k], u, sorted([s["a"] @ u, s["b"] @ u]))
            for k, s in own.items()
        }
        mid = np.mean([(s["a"] + s["b"]) / 2 for s in g], axis=0)
        angle = float(np.degrees(np.arctan2(u[1], u[0])) % 180)
        for k, v in level.items():
            peers = [j for j in names if j != k and (may_compare is None or may_compare(k, j))]
            if not peers:
                continue
            others = [level[j] for j in peers]
            sure = all(own[j]["face_by"] == "points" for j in (k, *peers))
            # Three or more scans: the middle one is the reference, so one bent scan cannot drag it. Two: the other.
            middle = float(np.median([v, *others])) if len(others) >= 2 else None
            per_scan.setdefault(k, []).append(
                WallOffset(
                    wall=gi,
                    at=[round(float(x), 2) for x in mid],
                    angle_deg=round(angle, 1),
                    off_cm=round((v - (others[0] if middle is None else middle)) * 100, 1),
                    bands_cm=[round(b * 100, 1) for b in bands[k]],
                    other_scans=len(others),
                    compared=peers,
                    faces_sure=sure,
                )
            )
    return [_verdict(name, walls, placements[name], label, thick) for name, walls in sorted(per_scan.items())]


def _verdict(
    name: str, walls: list[WallOffset], p: Placement, label, thick: tuple[float, float] = THICK_DEFAULT_M
) -> ScanVerdict:
    """Bent: one wall off by the same amount at every height while at least two other walls agree, one of them near
    parallel (so sliding the scan cannot explain it). Bent or shifted: the same, but no agreeing wall runs the same
    way. Placed off: most walls off together. Other face: the only off walls are about one wall thick and their faces
    could not be read, so they may be two sides of one wall."""

    def even(w):
        spread = max(w.bands_cm) - min(w.bands_cm) if len(w.bands_cm) >= 2 else float("inf")
        return spread <= max(SAME_HEIGHT_M * 100, SAME_HEIGHT_FRAC * abs(w.off_cm))

    def turn(a, b):
        d = abs(a - b) % 180
        return min(d, 180 - d)

    def maybe_other_face(w):
        return not w.faces_sure and thick[0] * 100 <= abs(w.off_cm) <= thick[1] * 100

    def against(ws):
        names = sorted({label(c) for w in ws for c in w.compared})
        return f" (compared with {', '.join(names)})" if names else ""

    off_all = [w for w in walls if abs(w.off_cm) > OFF_M * 100 and even(w)]
    two_faces = [w for w in off_all if maybe_other_face(w)]
    off = [w for w in off_all if not maybe_other_face(w)]
    agree = [w for w in walls if abs(w.off_cm) <= AGREE_M * 100]
    v = ScanVerdict(scan=name, kind="", text="", walls=walls)
    if not off and two_faces:
        w = max(two_faces, key=lambda w: abs(w.off_cm))
        v.kind, v.off_walls = "other face", two_faces
        v.text = (
            f"{label(name)} reads {abs(w.off_cm):.0f} cm off on its "
            f"{_compass(w.angle_deg, w.at, (p.tx, p.ty))} wall{against([w])}. That is about one wall's "
            f"thickness ({thick[0] * 100:.0f} to {thick[1] * 100:.0f} cm here), so it may be the other side "
            f"of the same wall rather than a drift."
        )
        return v
    if not off:
        return v
    if len(off) >= 2 and len(off) >= len(agree):
        v.kind, v.off_walls = "placed off", off
        v.text = (
            f"{label(name)} reads off on {len(off)} of its {len(walls)} shared walls together "
            f"({', '.join(f'{abs(w.off_cm):.0f} cm' for w in off)}). That looks like the scan is placed wrong, "
            f"not bent."
        )
        return v
    if len(agree) < 2:
        return v
    bent = [w for w in off if any(turn(a.angle_deg, w.angle_deg) <= PARALLEL_DEG for a in agree)]
    worst = max(bent or off, key=lambda w: abs(w.off_cm))
    within = max(abs(a.off_cm) for a in agree)
    side = _compass(worst.angle_deg, worst.at, (p.tx, p.ty))
    v.kind, v.off_walls = ("bent", bent) if bent else ("bent or shifted", off)
    v.text = (
        f"{label(name)} reads {abs(worst.off_cm):.0f} cm off on its {side} wall{against([worst])} while its "
        f"other walls agree within {max(within, 1):.0f} cm. "
    )
    if bent:
        v.text += "It may have drifted during the scan."
    else:
        across = "north-south" if side in ("north", "south") else "east-west"
        v.text += (
            f"Those other walls run the other way, so this could also be the whole scan sitting "
            f"{abs(worst.off_cm):.0f} cm out of place {across}: either it drifted during the scan, or it needs moving."
        )
    return v


def as_report(verdicts: list[ScanVerdict], info: dict | None = None) -> dict:
    """The run report's and wall report's section: only scans with something to say, plus how many were checked
    and, given `info` from find_bent_scans, the wall thicknesses measured in this layout."""
    flagged = [v for v in verdicts if v.kind]
    return {
        "checked": len(verdicts),
        **(info or {}),
        "flags": [
            {"scan": v.scan, "kind": v.kind, "text": v.text, "walls": [vars(w) for w in v.off_walls]} for v in flagged
        ],
    }


# -------------------------------------------------------------------------------------------------------------------
# Hand corrections to walls from the review view: delete a false wall, move one in or out, set its end points,
# add one the finder missed, say what it contains. Stored per scan as wall_edits in placement.json, in the scan's
# plan frame, and applied on top of whatever the finder found, so a re-detected scan keeps them. applyWallEdits in
# workspace.html applies the same rules.
# -------------------------------------------------------------------------------------------------------------------

MATCH_M = 0.15  # a stored wall and a detected one this close (across the wall) ...
MATCH_DEG = 5.0  # ... and this close in direction, overlapping along it, are the same wall


def _line(w: dict):
    dx, dy = w["x2"] - w["x1"], w["y2"] - w["y1"]
    length = math.hypot(dx, dy) or 1e-9
    return (w["x1"], w["y1"]), (dx / length, dy / length), length


def find_wall(walls: list[dict], at: list[float]) -> int | None:
    """Index of the wall in `walls` that is the wall stored as `at` = [x1, y1, x2, y2], or None."""
    ref = {"x1": at[0], "y1": at[1], "x2": at[2], "y2": at[3]}
    (rx, ry), (ux, uy), rlen = _line(ref)
    mid = (rx + ux * rlen / 2, ry + uy * rlen / 2)
    best, best_off = None, MATCH_M
    for k, w in enumerate(walls):
        (wx, wy), (vx, vy), wlen = _line(w)
        if fold_between((ux, uy), (vx, vy)) > MATCH_DEG:
            continue
        off = abs(-vy * (mid[0] - wx) + vx * (mid[1] - wy))
        t = sorted([(rx - wx) * vx + (ry - wy) * vy, (rx + ux * rlen - wx) * vx + (ry + uy * rlen - wy) * vy])
        if min(t[1], wlen) - max(t[0], 0.0) <= 0.1 or off > best_off:
            continue
        best, best_off = k, off
    return best


def apply_wall_edits(walls: list[dict], edits: list[dict]) -> tuple[list[dict], int]:
    """(the walls with the edits applied, how many delete/move edits found no wall to apply to). Edits apply in order."""
    out = [dict(w) for w in walls]
    missed = 0
    for e in edits or []:
        if e.get("op") == "set":  # the walls as they stood when the wall finder changed
            out = [
                {
                    "i": k,
                    "x1": w[0],
                    "y1": w[1],
                    "x2": w[2],
                    "y2": w[3],
                    "len": round(math.hypot(w[2] - w[0], w[3] - w[1]), 2),
                    "h": w[5] if len(w) > 5 else 2.5,
                    "pts": 0,
                    "behind_m": w[6] if len(w) > 6 else 0.0,
                    **({"source": w[4]} if len(w) > 4 and w[4] else {}),  # a wall as detected has no source
                    **({"contains": list(w[7])} if len(w) > 7 and w[7] else {}),
                }
                for k, w in enumerate(e["walls"])
            ]
            continue
        if e.get("op") == "add":
            x1, y1, x2, y2 = e["wall"]
            out.append(
                {
                    "i": -1,
                    "x1": x1,
                    "y1": y1,
                    "x2": x2,
                    "y2": y2,
                    "len": round(math.hypot(x2 - x1, y2 - y1), 2),
                    "h": e.get("h", 2.5),
                    "pts": 0,
                    "behind_m": 0.0,
                    "source": "hand",
                }
            )
            continue
        k = find_wall(out, e["at"])
        if k is None:
            missed += 1
            continue
        if e["op"] == "delete":
            out.pop(k)
        elif e["op"] == "move":
            w = out[k]
            (_, _), (ux, uy), _ = _line(w)
            nx, ny = -uy * e["by"], ux * e["by"]  # along the wall's left-hand normal
            out[k] = {
                **w,
                "x1": w["x1"] + nx,
                "y1": w["y1"] + ny,
                "x2": w["x2"] + nx,
                "y2": w["y2"] + ny,
                "source": "moved",
            }
        elif e["op"] == "ends":  # both end points set by hand
            x1, y1, x2, y2 = e["wall"]
            out[k] = {
                **out[k],
                "x1": x1,
                "y1": y1,
                "x2": x2,
                "y2": y2,
                "len": round(math.hypot(x2 - x1, y2 - y1), 2),
                "source": "moved",
            }
        elif e["op"] == "tag":  # what the wall has in it (door, window, ...), the whole list
            w = {k2: v for k2, v in out[k].items() if k2 != "contains"}
            out[k] = {**w, "contains": list(e["contains"])} if e["contains"] else w
    return out, missed


def frozen(walls: list[dict], edits: list[dict], why: str) -> list[dict]:
    """edits replaced by one "set" edit holding the walls they produce on walls, so the corrections survive a change
    to the wall finder."""
    final, _ = apply_wall_edits(walls, edits)
    return [
        {
            "op": "set",
            "why": why,
            "walls": [
                [
                    round(float(w["x1"]), 4),
                    round(float(w["y1"]), 4),
                    round(float(w["x2"]), 4),
                    round(float(w["y2"]), 4),
                    w.get("source", ""),
                    w.get("h", 2.5),
                    w.get("behind_m", 0.0),
                ]
                + ([list(w["contains"])] if w.get("contains") else [])
                for w in final
            ],
        }
    ]


def edits_by_scan(placement_data: dict) -> dict[str, list[dict]]:
    """{scan name: its wall edits} from a placement file's contents."""
    return {s["name"]: s["wall_edits"] for s in placement_data.get("scans", []) if s.get("wall_edits")}


def with_wall_edits(payloads: dict[str, dict], edits: dict[str, list[dict]]) -> dict[str, dict]:
    """The preview payloads with each edited scan's walls replaced by the corrected ones (copies; others unchanged).
    The wall reports measure these corrected walls too (planes)."""
    out = dict(payloads)
    for name, ed in edits.items():
        if name in out:
            fixed = apply_wall_edits(out[name].get("walls", []), ed)[0]
            out[name] = {**out[name], "walls": fixed, "planes": fixed}
    return out
