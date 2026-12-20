"""Ceilings, curved walls and openings found from the slice stack (slice_stack.py): each plan cell's height profile
read like a CT scan. New detectors beside the existing ones, so their answers can be compared on the same scans
(tools/compare_detectors.py); nothing in alignment or export reads them.

  ceiling_features   the main ceiling height, and where the ceiling differs from it:
                       dropped ceiling      a lower ceiling over an area
                       soffit or duct run   a lower ceiling that is long and narrow (boxed ducts, bulkheads)
                       hanging              something with air above it and nothing under it: a duct, pipe, beam
                                            or truss hanging below the ceiling
                       sloped               a ceiling plane tilted more than SLOPE_MIN_DEG
                       vault (pitched)      two sloped planes rising towards each other to a ridge
                       vault (curved)       a ceiling that a curved surface fits far better than a plane
  curved_walls       walls that bend: an arc fits their plan outline far better than a line (lobbies, theatres)
  openings           gaps in walls, from the profile along each wall line: doorway (floor to head), window (sill
                     to head); whether a door leaf is in it (closed, set in or proud of the wall) or beside it
                     (open); and what is beyond: closet (shallow space behind), patio or deck (outside: points
                     beyond with no ceiling over them), room, or unknown (nothing seen beyond)

All in the levelled frame, floor at 0, metres. Heuristics, not a trained model: the thresholds are listed at the
top of each section and are the knobs to tune."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

from .slice_stack import SliceStack, close_gaps, runs

# --- ceilings -------------------------------------------------------------------------------------------------
DROP_MIN_M = 0.15  # a ceiling this far below the main ceiling is a drop
DROP_MIN_AREA_M2 = 0.25
RUN_ASPECT = 3.0  # a drop this many times longer than wide ...
RUN_MAX_WIDTH_M = 1.5  # ... and at most this wide is a soffit or duct run
HANG_GAP_M = 0.10  # air between a hanging thing and the ceiling above it
HANG_MIN_AREA_M2 = 0.10
HANG_MIN_LENGTH_M = 0.8  # shorter hanging things (a light, a speaker, scan noise) are left out
SLOPE_MIN_DEG = 3.0
SLOPE_MIN_AREA_M2 = 1.0
SLOPE_MAX_RMS_M = 0.05  # a slope fits its plane this closely (a step in the ceiling does not)
SLOPE_MIN_WIDTH_M = 1.0  # and is at least this wide both ways (a step's gradient is a thin strip)
VAULT_OPPOSED_DOT = -0.6  # two slopes facing each other this much make a pitched vault
VAULT_NEAR_M = 0.6  # ... when they come this close
CURVED_GAIN = 0.5  # a curved fit whose rms is below this share of the plane's is a curved vault


@dataclass
class CeilingFeature:
    kind: str
    centre: np.ndarray  # plan xy
    height_m: float  # median underside height
    below_main_m: float  # how far below the main ceiling (0 for slopes and vaults)
    area_m2: float
    length_m: float
    width_m: float
    slope_deg: float = 0.0
    axis_deg: float = 0.0  # plan direction of the long side, or of the slope's rise
    cells: np.ndarray | None = field(default=None, repr=False)  # (k, 2) plan cell indices


def _main_level(cm: np.ndarray, bin_m: float = 0.05) -> float:
    v = cm[np.isfinite(cm)]
    if v.size == 0:
        return float("nan")
    counts, edges = np.histogram(v, bins=np.arange(v.min(), v.max() + 2 * bin_m, bin_m))
    i = int(np.argmax(counts))
    return float((edges[i] + edges[i + 1]) / 2)


def _shape(stack: SliceStack, cells: np.ndarray) -> tuple[np.ndarray, float, float, float]:
    """(centre xy, length, width, long-side direction in degrees) of a set of plan cells."""
    xs, ys = stack.centres()
    xy = np.column_stack([xs[cells[:, 0]], ys[cells[:, 1]]])
    c = xy.mean(axis=0)
    if len(xy) < 3:
        return c, stack.cell, stack.cell, 0.0
    _, vec = np.linalg.eigh(np.cov((xy - c).T))
    u = vec[:, 1]
    t = (xy - c) @ u
    w = (xy - c) @ vec[:, 0]
    return (
        c,
        float(np.ptp(t) + stack.cell),
        float(np.ptp(w) + stack.cell),
        float(np.degrees(np.arctan2(u[1], u[0])) % 180),
    )


def _smooth(cm: np.ndarray) -> np.ndarray:
    """3 x 3 median of the finite values (nan stays nan)."""
    filled = np.where(np.isfinite(cm), cm, -1e9)
    med = ndimage.median_filter(filled, size=3, mode="nearest")
    out = np.where(np.isfinite(cm) & (med > -1e8), med, np.nan)
    return out


def _plane_fit(xy: np.ndarray, h: np.ndarray) -> tuple[np.ndarray, float]:
    a = np.column_stack([xy, np.ones(len(xy))])
    coef, *_ = np.linalg.lstsq(a, h, rcond=None)
    return coef, float(np.sqrt(np.mean((a @ coef - h) ** 2)))


def _quad_fit_rms(xy: np.ndarray, h: np.ndarray) -> float:
    x, y = xy[:, 0] - xy[:, 0].mean(), xy[:, 1] - xy[:, 1].mean()
    a = np.column_stack([x * x, y * y, x * y, x, y, np.ones(len(x))])
    coef, *_ = np.linalg.lstsq(a, h, rcond=None)
    return float(np.sqrt(np.mean((a @ coef - h) ** 2)))


def ceiling_features(stack: SliceStack) -> tuple[float, list[CeilingFeature]]:
    """(main ceiling height, features). See the module notes."""
    cell_area = stack.cell**2
    cm = _smooth(stack.ceiling_map())
    main = _main_level(cm)
    out: list[CeilingFeature] = []
    if not np.isfinite(main):
        return main, out
    xs, ys = stack.centres()
    gx, gy = np.meshgrid(xs, ys, indexing="ij")

    # Slopes: cells whose ceiling rises steadily (gradient over 2 cells), grouped and fitted with a plane each.
    gxh = (np.roll(cm, -2, 0) - np.roll(cm, 2, 0)) / (4 * stack.cell)
    gyh = (np.roll(cm, -2, 1) - np.roll(cm, 2, 1)) / (4 * stack.cell)
    grad = np.hypot(gxh, gyh)
    steep = np.isfinite(grad) & (grad > np.tan(np.radians(SLOPE_MIN_DEG))) & (grad < np.tan(np.radians(60)))
    steep = ndimage.binary_opening(steep, iterations=1)
    lab, n = ndimage.label(steep)
    slopes = []
    for k in range(1, n + 1):
        cells = np.argwhere(lab == k)
        if len(cells) * cell_area < SLOPE_MIN_AREA_M2:
            continue
        xy = np.column_stack([gx[lab == k], gy[lab == k]])
        h = cm[lab == k]
        coef, rms = _plane_fit(xy, h)
        g = np.hypot(coef[0], coef[1])
        if np.degrees(np.arctan(g)) < SLOPE_MIN_DEG:
            continue
        c, length, width, _ = _shape(stack, cells)
        if width < SLOPE_MIN_WIDTH_M or (rms > SLOPE_MAX_RMS_M and _quad_fit_rms(xy, h) > SLOPE_MAX_RMS_M):
            steep[lab == k] = False
            continue
        rise = float(np.degrees(np.arctan2(coef[1], coef[0])) % 360)
        f = CeilingFeature(
            "sloped",
            c,
            float(np.nanmedian(h)),
            0.0,
            len(cells) * cell_area,
            length,
            width,
            float(np.degrees(np.arctan(g))),
            rise,
            cells,
        )
        q = _quad_fit_rms(xy, h)
        if rms > 0.03 and q < CURVED_GAIN * rms:
            f.kind = "vault (curved)"
        slopes.append((f, coef[:2] / g, xy))
        out.append(f)
    for i in range(len(slopes)):
        for j in range(i + 1, len(slopes)):
            (fi, di, xi), (fj, dj, xj) = slopes[i], slopes[j]
            if fi.kind != "sloped" or fj.kind != "sloped" or float(di @ dj) > VAULT_OPPOSED_DOT:
                continue
            # rising towards each other: the high side of each faces the other
            if float((fj.centre - fi.centre) @ di) <= 0:
                continue
            gap = np.min(
                np.linalg.norm(xi[:: max(1, len(xi) // 400), None] - xj[None, :: max(1, len(xj) // 400)], axis=2)
            )
            if gap <= VAULT_NEAR_M:
                fi.kind = fj.kind = "vault (pitched)"

    sloped_mask = steep.copy()
    # Drops: lower than the main ceiling by DROP_MIN_M, not part of a slope.
    drop = np.isfinite(cm) & (cm < main - DROP_MIN_M) & ~ndimage.binary_dilation(sloped_mask, iterations=2)
    lab, n = ndimage.label(drop)
    for k in range(1, n + 1):
        cells = np.argwhere(lab == k)
        if len(cells) * cell_area < DROP_MIN_AREA_M2:
            continue
        h = float(np.median(cm[lab == k]))
        c, length, width, axis = _shape(stack, cells)
        kind = "soffit or duct run" if length >= RUN_ASPECT * width and width <= RUN_MAX_WIDTH_M else "dropped ceiling"
        out.append(CeilingFeature(kind, c, h, main - h, len(cells) * cell_area, length, width, 0.0, axis, cells))

    # Hanging: a column with the ceiling at its top and, below an air gap, something that does not reach the floor.
    f = stack.filled
    top_band = stack.band_index(1.8)
    gap_bands = max(1, int(round(HANG_GAP_M / stack.band)))
    hang = np.zeros(f.shape[:2], bool)
    under = np.full(f.shape[:2], np.nan)
    cand = np.argwhere(f[:, :, top_band:].any(axis=2))
    for i, j in cand:
        col = close_gaps(f[i, j], 1)
        r = [(s, e) for s, e in runs(col) if e > top_band]
        if len(r) < 2:
            continue
        (s0, e0), (s1, _) = r[-2], r[-1]
        if s1 - e0 >= gap_bands and s0 >= top_band:
            hang[i, j] = True
            under[i, j] = (s0 + 0.5) * stack.band
    lab, n = ndimage.label(hang)
    for k in range(1, n + 1):
        cells = np.argwhere(lab == k)
        if len(cells) * cell_area < HANG_MIN_AREA_M2:
            continue
        h = float(np.nanmedian(under[lab == k]))
        c, length, width, axis = _shape(stack, cells)
        if length < HANG_MIN_LENGTH_M:
            continue
        out.append(
            CeilingFeature(
                "hanging (duct, pipe or beam)", c, h, main - h, len(cells) * cell_area, length, width, 0.0, axis, cells
            )
        )
    return main, out


# --- curved walls ---------------------------------------------------------------------------------------------
WALL_FILL = 0.5  # a cell is wall when its upright points fill this share of the wall bands
CURVE_MIN_CELLS = 15
CURVE_MAX_RMS_M = 0.06  # the arc must fit the wall this closely ...
CURVE_GAIN = 0.5  # ... and its rms be below this share of the best line's
CURVE_RADIUS_M = (0.8, 60.0)
CURVE_MIN_ARC_DEG = 20.0


@dataclass
class CurvedWall:
    centre: np.ndarray  # plan xy of the arc's centre
    radius_m: float
    start_deg: float  # arc from start to end, counter-clockwise, degrees in plan
    end_deg: float
    length_m: float
    rms_m: float


def wall_bands(stack: SliceStack, ceiling: float | None = None) -> tuple[float, float]:
    """The heights walls are read between: above seats and furniture when the room is tall enough (2.2 m up in a
    space over 3.2 m), otherwise from 0.3 m; up to 0.2 m below the ceiling."""
    if ceiling is None or not np.isfinite(ceiling):
        ceiling = float(np.nanpercentile(stack.highest(), 95))
    lo = 2.2 if ceiling > 3.2 else 0.3
    return lo, max(lo + 0.3, ceiling - 0.2)


def wall_mask(stack: SliceStack, ceiling: float | None = None) -> np.ndarray:
    lo, hi = wall_bands(stack, ceiling)
    a, b = stack.band_index(lo), stack.band_index(hi) + 1
    src = stack.upright if stack.upright.any() else stack.counts
    return (src[:, :, a:b] >= 1).mean(axis=2) >= WALL_FILL


def _circle(xy: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Algebraic (Kasa) circle fit: centre, radius, rms distance to the circle."""
    x, y = xy[:, 0], xy[:, 1]
    a = np.column_stack([x, y, np.ones(len(x))])
    b = x * x + y * y
    (p, q, r), *_ = np.linalg.lstsq(a, b, rcond=None)
    c = np.array([p / 2, q / 2])
    rad = float(np.sqrt(max(r + c @ c, 1e-12)))
    rms = float(np.sqrt(np.mean((np.linalg.norm(xy - c, axis=1) - rad) ** 2)))
    return c, rad, rms


def curved_walls(stack: SliceStack, ceiling: float | None = None) -> list[CurvedWall]:
    """Walls whose plan outline an arc fits far better than a line. See the module notes."""
    mask = wall_mask(stack, ceiling)
    lab, n = ndimage.label(mask, structure=np.ones((3, 3)))
    xs, ys = stack.centres()
    out = []
    for k in range(1, n + 1):
        cells = np.argwhere(lab == k)
        if len(cells) < CURVE_MIN_CELLS:
            continue
        xy = np.column_stack([xs[cells[:, 0]], ys[cells[:, 1]]])
        m = xy.mean(axis=0)
        _, vec = np.linalg.eigh(np.cov((xy - m).T))
        line_rms = float(np.sqrt(np.mean(((xy - m) @ vec[:, 0]) ** 2)))
        c, rad, rms = _circle(xy)
        if not (CURVE_RADIUS_M[0] <= rad <= CURVE_RADIUS_M[1]) or rms > CURVE_MAX_RMS_M or rms > CURVE_GAIN * line_rms:
            continue
        ang = np.arctan2(xy[:, 1] - c[1], xy[:, 0] - c[0])
        # the arc's extent: the largest empty angular gap is outside it
        s = np.sort(ang)
        gaps = np.diff(np.r_[s, s[0] + 2 * np.pi])
        g = int(np.argmax(gaps))
        start, end = s[(g + 1) % len(s)], s[g]
        span = (end - start) % (2 * np.pi)
        if np.degrees(span) < CURVE_MIN_ARC_DEG:
            continue
        out.append(
            CurvedWall(c, rad, float(np.degrees(start) % 360), float(np.degrees(end) % 360), float(rad * span), rms)
        )
    return out


# --- openings -------------------------------------------------------------------------------------------------
STEP_M = 0.05  # along-wall step
SLAB_M = 0.08  # points this close to the wall line are the wall
LEAF_MIN_STEP_M, LEAF_MAX_STEP_M = 0.02, 0.20  # a closed leaf set in or proud of the wall by this much
OPEN_LOW_M, OPEN_HIGH_M = 0.30, 1.80  # an opening is empty over this height range
WALL_SHARE = 0.5  # wall beside it filled in at least this share
OPENING_WIDTH_M = (0.5, 4.0)
SILL_MIN_M = 0.30  # a gap starting this high is a window
BEYOND_M = 3.0  # look this far past the opening
CLOSET_MAX_DEPTH_M = 1.2  # a wall this close behind the opening, and nothing past it: a closet
OUTSIDE_SHARE = 0.6  # this share of the points seen beyond with no ceiling over them: outside
DOOR_HEAD_M = (1.9, 2.6)  # a door or doorway has a head (header or wall above) in this range
LEAF_MIN_SHARE = 0.8  # a closed leaf fills at least this share of the levels from 0.3 m to its head
BACK_WALL_MIN_PTS = 60  # a closet's back wall: at least this many points at one depth ...
BACK_WALL_MIN_TALL_M = 1.2  # ... standing at least this tall


@dataclass
class OpeningB:
    kind: str  # "door" | "doorway" | "window"
    door: str  # "closed" | "open" | "none" | "n/a" (windows)
    leads_to: str  # "closet" | "patio or deck" | "room" | "unknown" | "n/a" (windows)
    centre: np.ndarray  # plan xy
    width_m: float
    sill_m: float
    head_m: float
    wall: int  # index of the wall line it is in
    summary: str = ""


def _wall_profile(pts: np.ndarray, a: np.ndarray, u: np.ndarray, n: np.ndarray, length: float, band: float, top: float):
    """Along-wall steps x height levels: points in the wall slab, and median offset of near-slab points per step."""
    rel = pts[:, :2] - a
    t = rel @ u
    off = rel @ n
    ns = int(np.ceil(length / STEP_M))
    nz = int(np.ceil(top / band))
    on = (t >= 0) & (t < length) & (np.abs(off) <= SLAB_M) & (pts[:, 2] >= 0) & (pts[:, 2] < top)
    grid = np.zeros((ns, nz), np.int32)
    np.add.at(grid, (np.floor(t[on] / STEP_M).astype(int), np.floor(pts[on, 2] / band).astype(int)), 1)
    return grid, t, off


def _beyond(pts, t, off, t0, t1, side, cm_fn) -> tuple[str, float]:
    """What is past an opening on the given side (+1 or -1 of the wall normal): closet, patio or deck, room or
    unknown, and the depth to the first wall-like band seen."""
    sel = (t >= t0) & (t < t1) & (side * off > SLAB_M) & (side * off < BEYOND_M) & (pts[:, 2] > 0.3) & (pts[:, 2] < 2.0)
    if sel.sum() < 30:
        return "unknown", float("nan")
    depth = side * off[sel]
    counts, edges = np.histogram(depth, bins=np.arange(SLAB_M, BEYOND_M + 0.1, 0.1))
    first = int(np.argmax(counts >= max(10, 0.25 * counts.max())))
    d = float(edges[first] + 0.05)
    far = (depth > d + 0.3).sum()
    at = np.abs(depth - d) <= 0.1
    back_wall = at.sum() >= BACK_WALL_MIN_PTS and np.ptp(pts[sel][at, 2]) >= BACK_WALL_MIN_TALL_M
    beyond = pts[sel]
    no_ceiling = np.mean([not np.isfinite(cm_fn(p[:2])) for p in beyond[:: max(1, len(beyond) // 200)]])
    if no_ceiling >= OUTSIDE_SHARE:
        return "patio or deck", d
    if d <= CLOSET_MAX_DEPTH_M and far < 0.1 * len(depth) and back_wall:
        return "closet", d
    if not back_wall and far < 30:
        return "unknown", d
    return "room", d


def openings(
    levelled: np.ndarray,
    walls: list[dict],
    stack: SliceStack | None = None,
    ceiling: float | None = None,
    viewpoint=(0.0, 0.0),
) -> list[OpeningB]:
    """Doors, doorways and windows in the given wall lines ({x1, y1, x2, y2}, e.g. find_walls.walls_from_above).
    viewpoint: where the scanner stood, in plan (the levelled raw origin); "beyond" is the side away from it."""
    from .slice_stack import build

    pts = np.asarray(levelled, dtype=float)
    stack = stack or build(pts)
    cm = stack.ceiling_map()

    def cm_at(xy):
        i, j = stack.cell_of(xy)
        if 0 <= i < cm.shape[0] and 0 <= j < cm.shape[1]:
            return cm[i, j]
        return np.nan

    if ceiling is None:
        ceiling = _main_level(_smooth(cm))
    top = float(min(ceiling, 3.5)) if np.isfinite(ceiling) else 2.6
    band = stack.band
    out: list[OpeningB] = []
    for wi, w in enumerate(walls):
        a = np.array([w["x1"], w["y1"]], float)
        b = np.array([w["x2"], w["y2"]], float)
        length = float(np.linalg.norm(b - a))
        if length < OPENING_WIDTH_M[0] + 0.4:
            continue
        u = (b - a) / length
        n = np.array([-u[1], u[0]])
        grid, t, off = _wall_profile(pts, a, u, n, length, band, top)
        filled = grid >= 1
        nzb = filled.shape[1]
        min_gap = int(round(0.6 / band))
        mid = int(1.3 / band)  # an opening is open at 1.3 m, the height people and windows share
        body_hi = min(nzb, int(min(2.0, top - 0.1) / band))
        # Per step: the empty run through 1.3 m (scan holes of one level closed first), as (sill, head) levels.
        sill_k = np.full(len(filled), -1)
        head_k = np.full(len(filled), -1)
        for st_i in range(len(filled)):
            col = close_gaps(filled[st_i], 1)
            for r0, r1 in runs(~col):
                if r0 <= mid < r1 and r1 - r0 >= min_gap and r1 < nzb:
                    sill_k[st_i], head_k[st_i] = r0, r1
        wall_here = filled[:, :body_hi].mean(axis=1) >= WALL_SHARE
        # closed leaves: the low part filled, but by points set in or proud of the wall line
        near = (
            (t >= 0)
            & (t < length)
            & (np.abs(off) <= LEAF_MAX_STEP_M + 0.02)
            & (pts[:, 2] > OPEN_LOW_M)
            & (pts[:, 2] < OPEN_HIGH_M)
        )
        step_i = np.floor(t[near] / STEP_M).astype(int)
        med = np.full(len(filled), np.nan)
        for s_ in np.unique(step_i):
            med[s_] = np.median(off[near][step_i == s_])
        body = np.nanmedian(med[wall_here]) if wall_here.any() else 0.0
        stepped = np.abs(med - body)
        leaf = (stepped >= LEAF_MIN_STEP_M) & (stepped <= LEAF_MAX_STEP_M) & (sill_k < 0)
        side = 1.0 if float((np.asarray(viewpoint, float) - a) @ n) < 0 else -1.0
        is_open = sill_k >= 0
        for mask, closed in ((close_gaps(is_open, 1), False), (close_gaps(leaf, 1), True)):
            for s0, e0 in runs(mask):
                width = (e0 - s0) * STEP_M
                if not (OPENING_WIDTH_M[0] <= width <= OPENING_WIDTH_M[1]):
                    continue
                if not (wall_here[max(0, s0 - 6) : s0].any() and wall_here[e0 : e0 + 6].any()):
                    continue
                centre = a + u * ((s0 + e0) / 2 * STEP_M)
                if closed:
                    sill = 0.0
                    # the leaf's top: where the stepped points stop; the head is the wall line above it
                    lf = (np.abs(t - (s0 + e0) / 2 * STEP_M) < width / 2) & (
                        np.abs(np.abs(off - body) - np.nanmedian(stepped[s0:e0])) < 0.02
                    )
                    head = float(np.percentile(pts[lf, 2], 98)) if lf.sum() > 20 else top
                    leaf_levels = filled[
                        s0:e0, int(OPEN_LOW_M / band) : max(int(OPEN_LOW_M / band) + 1, int(head / band))
                    ]
                    if leaf_levels.size == 0 or leaf_levels.mean() < LEAF_MIN_SHARE:
                        continue
                else:
                    ks = sill_k[s0:e0][sill_k[s0:e0] >= 0]
                    hs = head_k[s0:e0][head_k[s0:e0] >= 0]
                    sill = float(np.median(ks)) * band if len(ks) else 0.0
                    head = float(np.median(hs)) * band if len(hs) else top
                    if sill < 2 * band:
                        sill = 0.0
                if not closed and sill >= SILL_MIN_M:
                    out.append(
                        OpeningB(
                            "window",
                            "n/a",
                            "n/a",
                            centre,
                            width,
                            sill,
                            head,
                            wi,
                            f"window {width:.2f} m wide, sill {sill:.2f} m, head {head:.2f} m",
                        )
                    )
                    continue
                if not (DOOR_HEAD_M[0] <= head <= DOOR_HEAD_M[1]):
                    continue  # no header at door height: a gap in the scan, not a doorway
                t0, t1 = s0 * STEP_M, e0 * STEP_M
                leads, depth = _beyond(pts, t, off, t0, t1, side, cm_at)
                state = "closed" if closed else "none"
                if not closed:
                    # an open leaf: an upright strip at one end of the gap, standing out from the wall up to about
                    # the gap's width, about door height, and not running on into a wall behind (a closet's side)
                    for end in (t0, t1):
                        for sgn in (1.0, -1.0):
                            sel = (
                                (np.abs(t - end) < 0.12)
                                & (sgn * off > 0.15)
                                & (sgn * off < width + 0.1)
                                & (pts[:, 2] > 0.3)
                                & (pts[:, 2] < head)
                            )
                            if sel.sum() < 40 or np.ptp(pts[sel, 2]) < 1.2 or np.ptp(off[sel]) < 0.4:
                                continue
                            if sgn == side and np.isfinite(depth) and (sgn * off[sel]).max() >= depth - 0.1:
                                continue
                            state = "open"
                kind = "doorway" if state == "none" else "door"
                what = {
                    "closet": "a closet",
                    "patio or deck": "outside (patio or deck)",
                    "room": "another space",
                    "unknown": "somewhere not seen",
                }[leads]
                leaf_txt = {"none": "no door in it", "open": "door standing open", "closed": "door closed"}[state]
                out.append(
                    OpeningB(
                        kind,
                        state,
                        leads,
                        centre,
                        width,
                        0.0,
                        head,
                        wi,
                        f"{kind} {width:.2f} m wide, head {head:.2f} m, {leaf_txt}, leads to {what}",
                    )
                )
    return out
