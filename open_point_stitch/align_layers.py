"""Lining layers (floors) up with each other: each layer turned and shifted in plan as one piece, so its full-height
walls sit over the walls of the layers already settled. Scans inside a layer never move relative to each other.

Only wall faces that stack count, so floors with different outlines still match on the walls they share. The search is
bounded by the user's placement (no flips), and a layer is left alone when too little wall agrees, when the walls agree
in only one direction, or when two answers fit about equally. Upper and lower faces of one outside wall need not
coincide (the walls can differ in thickness): one common inset per layer is measured with the move, never assumed."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.ndimage import binary_dilation, maximum_filter

from .layers import DEFAULT_LAYER, layer_names, scan_layers
from .lib.poses import ScanPose, carry_pose, raw_to_world_point, rot2
from .measurement_accuracy import Layout, clicked_copies, face_side, layout_from_project
from .placement import Anchor, Placement

MIN_FACE_M = 0.5  # shorter wall pieces are left out
SAMPLE_M = 0.05  # faces are compared at points this far apart
SEARCH_M = 1.0  # the placement may be off by this much ...
SEARCH_DEG = 5.0  # ... and turned by this much
STEP_DEG = 0.5
CELL_M = 0.05  # the coarse search's plan squares, which are also its shift steps
FACING_BIN_DEG = 10.0  # faces must face the same way: within about 1.5 of these bins
COARSE_TOL_M = 0.20  # a face this close to one below counts in the search (room for a wall thickness difference)
REFINE_TOLS_M = (0.20, 0.12, 0.08, 0.05, 0.04, 0.04)
AGREE_TOL_M = 0.05  # after the move, a face this close to one below (inset taken off) agrees
ROBUST_M = 0.02
MIN_AGREE_M = 6.0  # at least this much wall must agree ...
MIN_DIRECTION_M = 2.0  # ... with this much in each of two directions
DIRECTION_SPLIT_DEG = 30.0
DISTINCT_M = 0.30  # two answers moving the layer's walls this far apart (on average) are different answers
TIE_SHARE = 0.85  # a different answer fitting this well relative to the best one is a tie
DISTINCT_STEP_M = 0.10  # agreeing wall is counted in steps this long
NOISE_TIMES = 2.0  # a move no bigger than this many times the scatter of its answers is not made
BASIN_TURNS_DEG, BASIN_SHIFTS_M = (-1.0, -0.5, 0.0, 0.5, 1.0), (-0.1, 0.0, 0.1)  # starts around the fit
MAX_STARTS, START_SHARE = 6, 0.5  # coarse peaks refined, and how good one must be against the best
MIN_BASE_SCAN_M = 1.0  # a settled scan counts as a second witness with this much wall agreeing
MIN_SPREAD = 0.05  # the solve's weakest direction, relative to its strongest, below which it is not pinned down
ANCHOR_WEIGHT_M = 2.0  # a drawn link pulls like this much agreeing wall
TAPE_WEIGHT_M = 2.0  # ... and so does a site measurement


@dataclass
class Faces:
    """Wall faces as samples every SAMPLE_M (plan points, unit normal toward the room the scan saw, the length each
    stands for, the scan it came from), and the faces themselves (start, unit direction, length, normal)."""

    xy: np.ndarray
    facing: np.ndarray
    weight: np.ndarray
    scan: np.ndarray
    start: np.ndarray
    along: np.ndarray
    length: np.ndarray
    normal: np.ndarray
    face_scan: np.ndarray

    def without(self, name: str) -> Faces:
        """These faces less one scan's."""
        k, f = self.scan != name, self.face_scan != name
        return Faces(
            self.xy[k], self.facing[k], self.weight[k], self.scan[k],
            self.start[f], self.along[f], self.length[f], self.normal[f], self.face_scan[f],
        )  # fmt: skip


@dataclass
class LayerMove:
    layer: str
    scans: list[str]
    floor_z: float | None = None
    ceiling_h: float | None = None
    status: str = "left"  # "fixed", "moved", "left" (not moved, see reason) or "same" (moved by nothing worth doing)
    reason: str = ""
    turn_deg: float = 0.0
    shift_m: tuple[float, float] = (0.0, 0.0)
    lift_m: float = 0.0
    pivot: tuple[float, float] = (0.0, 0.0)
    wall_m: float = 0.0  # walls of this layer agreeing with the settled layers after the move
    wall_m_before: float = 0.0
    wall_m_by_direction: list[float] = field(default_factory=list)
    inset_m: float | None = None
    runner_up_share: float | None = None
    base_scans: int = 0  # settled scans whose walls agree with the moved layer
    uncertainty_m: float | None = None  # scatter of the fit from nearby starts or with a scan left out, RMS
    links: int = 0
    tapes: int = 0
    gap_below_m: float | None = None  # this layer's floor above the next layer down's floor
    slab_m: float | None = None  # ... less that layer's floor-to-ceiling height
    below: str | None = None

    def row(self) -> dict:
        r = {k: v for k, v in self.__dict__.items()}
        r["shift_m"] = [round(v, 3) for v in self.shift_m]
        r["pivot"] = [round(v, 3) for v in self.pivot]
        for k in (
            "turn_deg",
            "lift_m",
            "wall_m",
            "wall_m_before",
            "inset_m",
            "runner_up_share",
            "floor_z",
            "uncertainty_m",
        ):
            r[k] = None if r[k] is None else round(r[k], 3)
        for k in ("ceiling_h", "gap_below_m", "slab_m"):
            r[k] = None if r[k] is None else round(r[k], 3)
        r["wall_m_by_direction"] = [round(v, 2) for v in self.wall_m_by_direction]
        r["move_m"] = round(math.hypot(*self.shift_m), 3)
        return r


def layer_faces(layout: Layout, names: set[str]) -> Faces:
    """The full-height wall faces of the named scans, placed, as samples. A face whose room side is not known is left
    out."""
    xy, facing, scan, start, along, length, normal, face_scan = [], [], [], [], [], [], [], []
    for s in layout.scans.values():
        if s.name not in names:
            continue
        for k, w in enumerate(s.walls):
            if (w.get("kind") or "full") != "full":
                continue
            side, sure = face_side(s, k)
            if not sure:
                continue
            a, b = np.array(s.place((w["x1"], w["y1"]))), np.array(s.place((w["x2"], w["y2"])))
            n_len = float(np.linalg.norm(b - a))
            if n_len < MIN_FACE_M:
                continue
            d = (b - a) / n_len
            n = side * np.array([-d[1], d[0]])
            k_n = max(2, int(round(n_len / SAMPLE_M)))
            t = (np.arange(k_n) + 0.5) * (n_len / k_n)
            xy.append(a + t[:, None] * d)
            facing.append(np.tile(n, (k_n, 1)))
            scan += [s.name] * k_n
            start.append(a)
            along.append(d)
            length.append(n_len)
            normal.append(n)
            face_scan.append(s.name)
    z = np.zeros((0, 2))
    out = Faces(
        np.vstack(xy) if xy else z,
        np.vstack(facing) if xy else z,
        np.full(sum(len(v) for v in xy), SAMPLE_M),
        np.array(scan, dtype=object),
        np.array(start).reshape(-1, 2),
        np.array(along).reshape(-1, 2),
        np.array(length, dtype=float),
        np.array(normal).reshape(-1, 2),
        np.array(face_scan, dtype=object),
    )
    return out


def _bins(facing: np.ndarray) -> np.ndarray:
    n_bins = int(round(360 / FACING_BIN_DEG))
    return (np.floor(np.degrees(np.arctan2(facing[:, 1], facing[:, 0])) % 360 / FACING_BIN_DEG).astype(int)) % n_bins


def _moved(xy: np.ndarray, pivot: np.ndarray, turn: float, shift: np.ndarray) -> np.ndarray:
    return (xy - pivot) @ rot2(turn).T + pivot + shift


def _wall_grid_scores(moving: Faces, base: Faces, pivot: np.ndarray):
    """Agreeing wall length (m) over a grid of turns and shifts: (scores [turn, sx, sy], turns in radians, shifts)."""
    n_bins = int(round(360 / FACING_BIN_DEG))
    k = int(round(SEARCH_M / CELL_M))
    pad = SEARCH_M + COARSE_TOL_M + 1.0
    lo = base.xy.min(axis=0) - pad
    shape = tuple(np.ceil((base.xy.max(axis=0) + pad - lo) / CELL_M).astype(int) + 1)
    grid = np.zeros((n_bins, *shape), bool)
    ij = np.floor((base.xy - lo) / CELL_M).astype(int)
    b = _bins(base.facing)
    for db in (-1, 0, 1):
        grid[(b + db) % n_bins, ij[:, 0], ij[:, 1]] = True
    r = int(math.ceil(COARSE_TOL_M / CELL_M))
    yy, xx = np.mgrid[-r : r + 1, -r : r + 1]
    disk = (xx**2 + yy**2) <= (COARSE_TOL_M / CELL_M) ** 2
    for i in range(n_bins):
        if grid[i].any():
            grid[i] = binary_dilation(grid[i], structure=disk)
    turns = np.radians(np.arange(-SEARCH_DEG, SEARCH_DEG + 1e-9, STEP_DEG))
    scores = np.zeros((len(turns), 2 * k + 1, 2 * k + 1))
    for g, th in enumerate(turns):
        q = _moved(moving.xy, pivot, th, np.zeros(2))
        mb = _bins(moving.facing @ rot2(th).T)
        qi = np.floor((q - lo) / CELL_M).astype(int)
        ok = (qi[:, 0] - k >= 0) & (qi[:, 1] - k >= 0) & (qi[:, 0] + k < shape[0]) & (qi[:, 1] + k < shape[1])
        acc = scores[g]
        for (x, y), bb, w in zip(qi[ok], mb[ok], moving.weight[ok]):
            acc += w * grid[bb, x - k : x + k + 1, y - k : y + k + 1]
    shifts = np.arange(-k, k + 1) * CELL_M
    return scores, turns, shifts


def _starts(scores, turns, shifts, moving: Faces, pivot: np.ndarray) -> list[tuple[float, np.ndarray]]:
    """Up to MAX_STARTS coarse peaks, best first, each moving the layer's walls more than DISTINCT_M (on average) from
    every one kept before it. A flat top of the search is one answer, so peaks are judged after refining."""
    peaks = (scores == maximum_filter(scores, size=3, mode="constant")) & (scores >= START_SHARE * scores.max())
    kept: list[tuple[float, np.ndarray, np.ndarray]] = []
    for g, i, j in sorted(zip(*np.nonzero(peaks)), key=lambda p: -scores[p]):
        shift = np.array([shifts[i], shifts[j]])
        q = _moved(moving.xy, pivot, turns[g], shift)
        if all(_apart(q, k[2]) > DISTINCT_M for k in kept):
            kept.append((float(turns[g]), shift, q))
        if len(kept) >= MAX_STARTS:
            break
    return [(t, sh) for t, sh, _ in kept]


def _apart(q1: np.ndarray, q2: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.sum((q1 - q2) ** 2, axis=1))))


def _nearest_faces(q: np.ndarray, qf: np.ndarray, base: Faces, tol: float, inset: float = 0.0):
    """For each moved sample, the nearest settled face facing the same way, within tol of the inset across and on it
    lengthwise: (sample index, face index, signed offset along the face's normal)."""
    cos_f = math.cos(math.radians(1.5 * FACING_BIN_DEG))
    rows_i, rows_j, rows_s = [], [], []
    for c0 in range(0, len(q), 2048):  # chunks keep the sample-by-face table small
        qc, fc = q[c0 : c0 + 2048], qf[c0 : c0 + 2048]
        rel = qc[:, None, :] - base.start[None, :, :]
        s = np.einsum("ijk,jk->ij", rel, base.normal)
        t = np.einsum("ijk,jk->ij", rel, base.along)
        ok = (fc @ base.normal.T > cos_f) & (np.abs(s - inset) < tol)
        ok &= (t > -SAMPLE_M) & (t < base.length[None, :] + SAMPLE_M)
        d = np.where(ok, np.abs(s - inset), np.inf)
        j = np.argmin(d, axis=1) if d.shape[1] else np.zeros(len(qc), int)
        hit = np.isfinite(d[np.arange(len(qc)), j]) if d.shape[1] else np.zeros(len(qc), bool)
        rows_i.append(np.flatnonzero(hit) + c0)
        rows_j.append(j[hit])
        rows_s.append(s[np.flatnonzero(hit), j[hit]] if d.shape[1] else np.zeros(0))
    if not rows_i:
        return np.zeros(0, int), np.zeros(0, int), np.zeros(0)
    return np.concatenate(rows_i), np.concatenate(rows_j), np.concatenate(rows_s)


def _wall_directions(facing: np.ndarray, weight: np.ndarray) -> list[float]:
    """Agreeing wall length in its main direction and in all directions at least DIRECTION_SPLIT_DEG away from it."""
    if not len(weight):
        return [0.0, 0.0]
    ang = np.degrees(np.arctan2(facing[:, 1], facing[:, 0])) % 180.0
    hist = np.bincount((ang // 5).astype(int) % 36, weights=weight, minlength=36)
    main = (np.argmax(np.convolve(np.r_[hist[-1], hist, hist[0]], [1, 1, 1], "valid")) + 0.5) * 5.0
    off = np.abs((ang - main + 90.0) % 180.0 - 90.0)
    return [float(weight[off < DIRECTION_SPLIT_DEG].sum()), float(weight[off >= DIRECTION_SPLIT_DEG].sum())]


@dataclass
class _Extra:
    """Cross-layer constraints: point pairs from drawn links (moving point, settled point) and site measurements as
    callables giving the tape error for a trial move."""

    pairs: list[tuple[np.ndarray, np.ndarray]] = field(default_factory=list)
    tapes: list = field(default_factory=list)
    lifts: list[float] = field(default_factory=list)


def _solve(
    moving: Faces, base: Faces, pivot, turn, shift, extra: _Extra, use_walls: bool, inset=0.0, tols=REFINE_TOLS_M
):
    """Gauss-Newton with robust weights from a starting move and inset, matching walls within each of tols in turn:
    (turn, shift, inset, agreeing samples' mask, pinned)."""
    inset = inset or 0.0
    idx = np.zeros(0, int)
    pinned = True
    lever = max(float(np.sqrt(np.mean(np.sum((moving.xy - pivot) ** 2, axis=1)))) if len(moving.xy) else 1.0, 1.0)
    for tol in tols if use_walls else (None,) * 4:
        rows, rhs, wts = [], [], []
        if use_walls:
            q = _moved(moving.xy, pivot, turn, shift)
            qf = moving.facing @ rot2(turn).T
            i, j, s = _nearest_faces(q, qf, base, tol, inset)
            idx = i
            if len(i):
                f = base.normal[j]
                arm = q[i] - pivot - shift
                jac = f[:, 0] * -arm[:, 1] + f[:, 1] * arm[:, 0]
                rows.append(np.column_stack([jac * 1.0, f, -np.ones(len(i))]))
                res = s - inset
                rhs.append(-res)
                wts.append(moving.weight[i] / np.maximum(1.0, np.abs(res) / ROBUST_M))
        for p, target in extra.pairs:
            pm = _moved(p[None, :], pivot, turn, shift)[0]
            arm = pm - pivot - shift
            for axis in (0, 1):
                e = np.zeros(2)
                e[axis] = 1.0
                rows.append(np.array([[e[0] * -arm[1] + e[1] * arm[0], e[0], e[1], 0.0]]))
                rhs.append(np.array([target[axis] - pm[axis]]))
                wts.append(np.array([ANCHOR_WEIGHT_M]))
        for tape in extra.tapes:
            r0 = tape(turn, shift)
            if r0 is None:
                continue
            grad = []
            for dv in ((1e-4, 0, 0), (0, 1e-4, 0), (0, 0, 1e-4)):
                r1 = tape(turn + dv[0], shift + np.array(dv[1:]))
                grad.append(0.0 if r1 is None else (r1 - r0) / 1e-4)
            rows.append(np.array([[grad[0], grad[1], grad[2], 0.0]]))
            rhs.append(np.array([-r0]))
            wts.append(np.array([TAPE_WEIGHT_M]))
        if not rows:
            return turn, shift, None, idx, False
        a = np.vstack(rows)
        b = np.concatenate(rhs)
        w = np.sqrt(np.concatenate(wts))
        if not use_walls or not len(idx):
            a = a[:, :3]
        scale = np.r_[lever, 1.0, 1.0, 1.0][: a.shape[1]]
        aw = (a / scale) * w[:, None]
        sv = np.linalg.svd(aw, compute_uv=False)
        if len(sv) < a.shape[1] or sv[-1] < MIN_SPREAD * sv[0]:
            pinned = False
            break
        x = np.linalg.lstsq(aw, b * w, rcond=None)[0] / scale
        turn, shift = turn + x[0], shift + x[1:3]
        if a.shape[1] == 4:
            inset = inset + x[3]
    return turn, shift, (inset if use_walls and len(idx) else None), idx, pinned


def _agreeing(moving: Faces, base: Faces, pivot, turn, shift, inset: float) -> tuple[float, list[float]]:
    """Metres of the moving layer's walls on a settled wall after the move, and how that splits between the main
    direction and the others. Counted in DISTINCT_STEP_M steps along each facing, so a wall several scans saw
    counts once."""
    q = _moved(moving.xy, pivot, turn, shift)
    qf = moving.facing @ rot2(turn).T
    i, _, s = _nearest_faces(q, qf, base, COARSE_TOL_M, inset)
    good = i[np.abs(s - inset) < AGREE_TOL_M]
    q, f = q[good], qf[good]
    b = _bins(f)
    ang = np.radians((b + 0.5) * FACING_BIN_DEG)
    across = np.floor((q[:, 0] * np.cos(ang) + q[:, 1] * np.sin(ang)) / DISTINCT_STEP_M)
    lengthwise = np.floor((q[:, 1] * np.cos(ang) - q[:, 0] * np.sin(ang)) / DISTINCT_STEP_M)
    first = np.unique(np.column_stack([b, across, lengthwise]), axis=0, return_index=True)[1]
    w = np.full(len(first), DISTINCT_STEP_M)
    return float(w.sum()), _wall_directions(f[first], w)


def _settled_fit(moving: Faces, base: Faces, pivot, fit: dict, extra: _Extra) -> tuple[dict, float]:
    """The fit re-run from a spread of starts around it: (the one with the most agreeing wall, how far the answers
    that stay near it scatter, RMS over the layer's walls). Floors whose own scans disagree a little settle in
    slightly different places from different starts; that scatter is what the walls cannot tell apart."""
    found = [fit]
    for dt in np.radians(BASIN_TURNS_DEG):
        for dx in BASIN_SHIFTS_M:
            for dy in BASIN_SHIFTS_M:
                if dt == 0 and dx == 0 and dy == 0:
                    continue
                start = fit["shift"] + np.array([dx, dy])
                turn, shift, inset, _, pinned = _solve(moving, base, pivot, fit["turn"] + dt, start, extra, True)
                if not pinned:
                    continue
                q = _moved(moving.xy, pivot, turn, shift)
                if _apart(q, fit["q"]) > DISTINCT_M:
                    continue
                wall_m, dirs = _agreeing(moving, base, pivot, turn, shift, inset or 0.0)
                found.append({"turn": turn, "shift": shift, "inset": inset, "wall_m": wall_m, "dirs": dirs, "q": q})
    best = max(found, key=lambda f: f["wall_m"])
    spread = float(np.sqrt(np.mean([_apart(f["q"], best["q"]) ** 2 for f in found])))
    return best, spread


def _base_scans(moving: Faces, base: Faces, pivot, fit: dict) -> int:
    """How many settled scans have at least MIN_BASE_SCAN_M of wall agreeing with the moved layer."""
    q = _moved(moving.xy, pivot, fit["turn"], fit["shift"])
    qf = moving.facing @ rot2(fit["turn"]).T
    i, j, s = _nearest_faces(q, qf, base, AGREE_TOL_M, fit["inset"] or 0.0)
    names, counts = np.unique(base.face_scan[j], return_counts=True)
    return int((counts * SAMPLE_M >= MIN_BASE_SCAN_M).sum())


def _left_out_spread(moving: Faces, base: Faces, pivot, fit: dict, extra: _Extra) -> float:
    """How far the answer moves (RMS over the layer's walls) when one scan on either side is left out, over the
    left-out fits that would still be accepted on their own: the scans' own disagreement, which a fit against few
    walls hides from the restarts."""
    gaps = []
    for name in sorted(set(moving.scan) | set(base.face_scan)):
        m, b = moving.without(name), base.without(name)
        if not len(m.xy) or not len(b.start):
            continue
        # from the fit itself, so only walls already matched count: a wide first look would grab neighbours
        turn, shift, inset, _, pinned = _solve(
            m, b, pivot, fit["turn"], fit["shift"], extra, True, fit["inset"], REFINE_TOLS_M[-3:]
        )
        if not pinned:
            continue
        wall_m, dirs = _agreeing(m, b, pivot, turn, shift, inset or 0.0)
        if wall_m < MIN_AGREE_M or min(dirs) < MIN_DIRECTION_M:
            continue
        gaps.append(_apart(_moved(moving.xy, pivot, turn, shift), fit["q"]))
    n = len(gaps)
    return float(np.sqrt((n - 1) / n * np.sum(np.square(gaps)))) if n > 1 else 0.0


def layer_heights(layout: Layout, placement: dict, pieces: dict[str, list[dict]] | None) -> dict[str, tuple]:
    """Per layer: (floor height, floor-to-ceiling) from each scan's biggest floor and ceiling piece, the median over
    its scans; the scan's placed floor height when it has no pieces, and no ceiling then."""
    pieces = pieces or {}
    z_of = {s["name"]: float(s.get("z_m", 0.0)) for s in placement.get("scans", [])}
    floors: dict[str, list[float]] = {}
    ceilings: dict[str, list[float]] = {}
    for s in layout.scans.values():
        rows = pieces.get(s.name) or []
        fl = max((p for p in rows if p.get("kind") == "floor"), key=lambda p: p.get("area_m2", 0), default=None)
        ce = max((p for p in rows if p.get("kind") == "ceiling"), key=lambda p: p.get("area_m2", 0), default=None)
        f = z_of.get(s.name, 0.0) + (float(fl["h"]) if fl else 0.0)
        floors.setdefault(s.layer, []).append(f)
        if ce is not None:
            ceilings.setdefault(s.layer, []).append(z_of.get(s.name, 0.0) + float(ce["h"]) - f)
    return {
        ly: (float(np.median(v)), float(np.median(ceilings[ly])) if ly in ceilings else None)
        for ly, v in floors.items()
    }


def _fixed_layers(layout: Layout, placement: dict, by_layer: dict[str, list[str]]) -> tuple[set[str], dict[str, str]]:
    ref = placement.get("reference_scan")
    fixed, why = set(), {}
    for ly, names in by_layer.items():
        if ref in names:
            fixed.add(ly)
            why[ly] = "holds the reference scan"
        elif any(layout.scans[n].locked for n in names):
            fixed.add(ly)
            why[ly] = "holds a locked scan"
    if not fixed and by_layer:
        ly = max(by_layer, key=lambda k: (len(by_layer[k]), k == DEFAULT_LAYER))
        fixed.add(ly)
        why[ly] = "has the most scans, so the others line up with it"
    return fixed, why


def _poses(placement: dict) -> dict[str, Placement]:
    return {s["name"]: Placement.from_dict(s) for s in placement.get("scans", []) if not s.get("deleted")}


def _link_pairs(anchors: list[Anchor], poses: dict[str, Placement], moving: set[str], settled: set[str]):
    """(moving point, settled point) in world xyz, one per drawn link joining the moving layer to a settled one: the
    mean of each side's members."""
    out = []
    for a in anchors:
        mine = [m for m in a.members if m.scan in moving and m.scan in poses]
        theirs = [m for m in a.members if m.scan in settled and m.scan in poses]
        if not mine or not theirs:
            continue

        def world(ms):
            return np.mean(
                [
                    raw_to_world_point(
                        m.centroid, poses[m.scan].level_rotation, poses[m.scan].floor_z, poses[m.scan].pose
                    )
                    for m in ms
                ],
                axis=0,
            )

        out.append((world(mine), world(theirs)))
    return out


def _tape_fns(layout: Layout, moving: set[str], settled: set[str], pivot: np.ndarray) -> list:
    """For each site measurement with one end in the moving layer and the other in a settled one, a function giving
    the layout's error against the tape for a trial move of the moving layer (None when it cannot be read)."""
    out = []
    for m in layout.measurements:
        a, b = m.get("a", {}).get("scan"), m.get("b", {}).get("scan")
        if not ((a in moving and b in settled) or (b in moving and a in settled)):
            continue

        def fn(turn, shift, m=m):
            keep = {n: (layout.scans[n].x, layout.scans[n].y, layout.scans[n].yaw) for n in moving}
            try:
                for n in moving:
                    s = layout.scans[n]
                    s.x, s.y = _moved(np.array([[s.x, s.y]]), pivot, turn, shift)[0]
                    s.yaw += turn
                c = clicked_copies(layout, m)
                return None if c is None else abs(c["d"]) - float(m["site_m"])
            finally:
                for n, (x, y, yaw) in keep.items():
                    layout.scans[n].x, layout.scans[n].y, layout.scans[n].yaw = x, y, yaw

        out.append(fn)
    return out


def stack_layers(
    placement: dict,
    payloads: dict[str, dict],
    anchors: list[Anchor] = (),
    pieces: dict[str, list[dict]] | None = None,
) -> dict:
    """What lining the layers up would move, layer by layer: {"layers": [LayerMove rows], "summary": text}. Moves
    nothing; apply_layer_moves applies the result."""
    layout = layout_from_project(placement, payloads)
    by_layer: dict[str, list[str]] = {}
    for n, ly in scan_layers(placement).items():
        if n in layout.scans:
            by_layer.setdefault(ly, []).append(n)
    order = [ly for ly in layer_names(placement) if ly in by_layer]
    if len(order) < 2:
        return {"layers": [], "summary": "Only one layer has scans, so there is nothing to line up."}
    heights = layer_heights(layout, placement, pieces)
    fixed, why = _fixed_layers(layout, placement, by_layer)
    poses = _poses(placement)
    moves = {
        ly: LayerMove(layer=ly, scans=sorted(by_layer[ly]), floor_z=heights[ly][0], ceiling_h=heights[ly][1])
        for ly in order
    }
    for ly in fixed:
        moves[ly].status, moves[ly].reason = "fixed", f"Stays where it is: it {why[ly]}."
    settled = set(fixed)
    while len(settled) < len(order):
        # the layer sharing the most wall with those placed goes next, so a layer lines up on the most evidence
        # there is; nearest in height breaks a tie
        theirs = {n for x in settled for n in by_layer[x]}
        ly = max(
            (x for x in order if x not in settled),
            key=lambda x: (
                _shared_wall(layout, set(by_layer[x]), theirs),
                -min(abs(heights[x][0] - heights[s][0]) for s in settled),
            ),
        )
        _line_up(moves[ly], layout, by_layer, settled, anchors, poses)
        if moves[ly].status == "moved":
            _shift_layout(layout, by_layer[ly], moves[ly])
        settled.add(ly)
    for ly in order:  # the floor-to-floor gap to the next layer down, as placed after the move
        mv = moves[ly]
        lower = [x for x in order if moves[x].floor_z is not None and moves[x].floor_z < mv.floor_z - 0.5]
        if lower:
            b = max(lower, key=lambda x: moves[x].floor_z)
            mv.below = b
            mv.gap_below_m = mv.floor_z + mv.lift_m - moves[b].floor_z - moves[b].lift_m
            if moves[b].ceiling_h is not None:  # shown only: a slab thickness is never assumed or applied
                mv.slab_m = mv.gap_below_m - moves[b].ceiling_h
    rows = [moves[ly].row() for ly in order]
    n_moved = sum(r["status"] == "moved" for r in rows)
    return {"layers": rows, "summary": f"{n_moved} of {len(rows)} layers would move."}


def _shared_wall(layout: Layout, mine: set[str], theirs: set[str]) -> float:
    """The most wall (m) of one layer the coarse search can line up with the given scans' walls, rounded to 1 m so
    near-equal layers tie."""
    moving, base = layer_faces(layout, mine), layer_faces(layout, theirs)
    if not len(moving.xy) or not len(base.xy):
        return 0.0
    return float(np.round(_wall_grid_scores(moving, base, moving.xy.mean(axis=0))[0].max()))


def _shift_layout(layout: Layout, names: list[str], mv: LayerMove) -> None:
    pivot, turn, shift = np.array(mv.pivot), math.radians(mv.turn_deg), np.array(mv.shift_m)
    for n in names:
        s = layout.scans[n]
        s.x, s.y = _moved(np.array([[s.x, s.y]]), pivot, turn, shift)[0]
        s.yaw += turn


MIN_MOVE_M, MIN_TURN_DEG = 0.005, 0.05  # smaller moves are not worth making
MAX_LIFT_M = 0.5  # links asking for more height change than this are taken to be mistaken


def _line_up(mv: LayerMove, layout: Layout, by_layer, settled: set[str], anchors, poses) -> None:
    """Fills in mv: how the layer turns and shifts onto the settled layers, or why it stays."""
    mine = set(by_layer[mv.layer])
    theirs = {n for ly in settled for n in by_layer[ly]}
    moving = layer_faces(layout, mine)
    base = layer_faces(layout, theirs)
    if len(moving.xy):
        pivot = moving.xy.mean(axis=0)
    else:
        pivot = np.mean([[layout.scans[n].x, layout.scans[n].y] for n in mine], axis=0)
    mv.pivot = (float(pivot[0]), float(pivot[1]))
    links = _link_pairs(list(anchors), poses, mine, theirs)
    extra = _Extra(pairs=[(p[:2], q[:2]) for p, q in links], lifts=[float(q[2] - p[2]) for p, q in links])
    extra.tapes = _tape_fns(layout, mine, theirs, pivot)
    mv.links, mv.tapes = len(extra.pairs), len(extra.tapes)
    fits, reason = [], "no full-height walls with a known room side to compare"
    tie = False
    if len(moving.xy) and len(base.xy):
        mv.wall_m_before = _agreeing(moving, base, pivot, 0.0, np.zeros(2), 0.0)[0]
        scores, turns, shifts = _wall_grid_scores(moving, base, pivot)
        reason = (
            f"only {scores.max():.1f} m of wall lines up with the layers already placed (needs {MIN_AGREE_M:.0f} m)"
        )
        if scores.max() >= MIN_AGREE_M:
            fits = _refined(moving, base, pivot, _starts(scores, turns, shifts, moving, pivot), extra)
            reason = (
                "the walls that agree run mostly one way, or all face one way, so the floor could slide or the wall "
                "thickness difference cannot be told from a shift"
            )
    if fits:
        best = fits[0]
        mv.runner_up_share = fits[1]["wall_m"] / best["wall_m"] if len(fits) > 1 and best["wall_m"] > 0 else 0.0
        dirs = best["dirs"]
        if best["wall_m"] < MIN_AGREE_M or min(dirs) < MIN_DIRECTION_M:
            reason = (
                f"after the fit {best['wall_m']:.1f} m of wall agrees, {dirs[0]:.1f} m one way and {dirs[1]:.1f} m "
                f"the other (needs {MIN_AGREE_M:.0f} m, at least {MIN_DIRECTION_M:.0f} m each way)"
            )
            fits = []
        elif mv.runner_up_share >= TIE_SHARE:
            reason = (
                f"two different positions fit about equally well ({fits[1]['wall_m']:.1f} m and "
                f"{best['wall_m']:.1f} m of wall agree)"
            )
            fits, tie = [], True
    walls_ok = bool(fits)
    if walls_ok:
        fit, scatter = _settled_fit(moving, base, pivot, fits[0], extra)
        mv.uncertainty_m = max(scatter, _left_out_spread(moving, base, pivot, fit, extra))
        turn, shift, inset = fit["turn"], fit["shift"], fit["inset"]
        mv.wall_m, mv.wall_m_by_direction = fit["wall_m"], fit["dirs"]
        moved_by = _apart(fit["q"], moving.xy)
        mv.base_scans = _base_scans(moving, base, pivot, fit)
    elif (
        extra.pairs or extra.tapes
    ):  # from the user's placement; the walls that agree count, unless they fit two places
        use_walls = not tie and len(moving.xy) > 0 and len(base.start) > 0
        turn, shift, inset, _, pinned = _solve(moving, base, pivot, 0.0, np.zeros(2), extra, use_walls)
        if not pinned:
            reason += ", and the links and site measurements do not pin it down on their own"
    if not walls_ok and not ((extra.pairs or extra.tapes) and pinned):
        mv.status, mv.reason = "left", f"Left where it is: {reason}."
        return
    if abs(math.degrees(turn)) > SEARCH_DEG + STEP_DEG or float(np.max(np.abs(shift))) > SEARCH_M + CELL_M:
        mv.status = "left"
        mv.reason = (
            f"Left where it is: the best fit is {math.hypot(*shift):.2f} m and {math.degrees(turn):.1f} degrees away, "
            "further than the search allows. Check the layer's rough placement."
        )
        return
    mv.inset_m = inset
    mv.turn_deg, mv.shift_m = math.degrees(turn), (float(shift[0]), float(shift[1]))
    mv.lift_m = float(np.median(extra.lifts)) if extra.lifts else 0.0
    if abs(mv.lift_m) > MAX_LIFT_M:
        mv.status, mv.lift_m = "left", 0.0
        mv.reason = (
            f"Left where it is: the links to the layers already placed ask for a height change of "
            f"{float(np.median(extra.lifts)):+.2f} m, more than {MAX_LIFT_M:.1f} m. Check that each link marks the "
            "same thing in both scans."
        )
        return
    small = math.hypot(*mv.shift_m) < MIN_MOVE_M and abs(mv.turn_deg) < MIN_TURN_DEG and abs(mv.lift_m) < MIN_MOVE_M
    mv.status = "same" if small else "moved"
    if walls_ok and not small and not extra.pairs and not extra.tapes:
        if mv.base_scans < 2:
            mv.status = "left"
            mv.reason = (
                "Left where it is: only one scan of the layers already placed shares walls with it, so the fit "
                "cannot be checked against a second scan. Put that scan's layer with others, or draw a link."
            )
            return
        if mv.wall_m <= mv.wall_m_before:
            mv.status = "same"
            mv.reason = (
                f"Already lined up as well as the walls show: {mv.wall_m_before:.1f} m of wall agrees as placed and "
                f"{mv.wall_m:.1f} m after the best fit."
            )
            return
        if moved_by <= NOISE_TIMES * mv.uncertainty_m:
            mv.status = "same"
            mv.reason = (
                f"Already lined up within what the walls can tell: the best fit moves its walls {moved_by * 100:.1f} cm "
                f"on average, but starting it from nearby places, or leaving any one scan out, moves it by about {mv.uncertainty_m * 100:.1f} cm."
            )
            return
    basis = []
    if walls_ok:
        basis.append(f"{mv.wall_m:.1f} m of wall agrees")
    if mv.links:
        basis.append(f"{mv.links} drawn link{'s' * (mv.links != 1)}")
    if mv.tapes:
        basis.append(f"{mv.tapes} site measurement{'s' * (mv.tapes != 1)}")
    mv.reason = ("Already lined up: " if small else "Lines up on ") + ", ".join(basis) + "."


def _refined(moving: Faces, base: Faces, pivot, starts, extra: _Extra) -> list[dict]:
    """Each coarse start refined; starts that end at the same answer count once. Best (most agreeing wall) first."""
    fits: list[dict] = []
    for t0, s0 in starts:
        turn, shift, inset, _, pinned = _solve(moving, base, pivot, t0, s0, extra, True)
        if not pinned:
            continue
        wall_m, dirs = _agreeing(moving, base, pivot, turn, shift, inset or 0.0)
        q = _moved(moving.xy, pivot, turn, shift)
        fit = {"turn": turn, "shift": shift, "inset": inset, "wall_m": wall_m, "dirs": dirs, "q": q}
        same = [f for f in fits if _apart(q, f["q"]) <= DISTINCT_M]
        if not same:
            fits.append(fit)
        elif wall_m > same[0]["wall_m"]:
            fits[fits.index(same[0])] = fit
    return sorted(fits, key=lambda f: -f["wall_m"])


def apply_layer_moves(placement: dict, result: dict) -> list[str]:
    """Moves each layer the result says to move, in place, as one piece; returns the scans moved. Locked scans are
    never in a moved layer (their layer stays fixed)."""
    moved = []
    by_name = {s["name"]: s for s in placement.get("scans", [])}
    for r in result.get("layers", []):
        if r["status"] != "moved":
            continue
        pivot, turn = np.array(r["pivot"], float), float(r["turn_deg"])
        shift = np.array(r["shift_m"], float)
        # a turn about the pivot is a turn about the origin plus the pivot's own displacement
        carry = pivot + shift - rot2(math.radians(turn)) @ pivot
        for n in r["scans"]:
            s = by_name.get(n)
            if s is None or s.get("locked"):
                continue
            p = carry_pose(ScanPose.from_dict(s), turn, np.array([carry[0], carry[1], float(r["lift_m"])]))
            s["yaw_deg"], s["x_m"], s["y_m"], s["z_m"] = p.yaw_deg % 360.0, p.x_m, p.y_m, p.z_m
            moved.append(n)
    return moved
