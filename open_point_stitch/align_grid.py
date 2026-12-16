"""Coarse-to-fine density-grid alignment (opt-in, `--grid-align`): a third way to propose starting poses.

The idea (Tegan, 2026-12-16): cut each scan into small boxes, count the points in each, compare the boxes of two
scans, and where they agree, cut finer boxes there and line those up.

  1. Both scans are levelled with their floors at 0, so only a turn about vertical and a plan shift are unknown
     (4 degrees of freedom; the height shift is 0).
  2. Each scan becomes a stack of plan images, one per height band (floor, low, middle, high), each pixel holding
     log(1 + points in that box). Bands keep a doorway lined up with a doorway, not just a wall with a wall.
  3. For every trial turn (COARSE_YAW_STEP_DEG apart) the source stack is drawn turned, and one FFT
     cross-correlation against the target stack gives the score of every plan shift at once. The best peaks over
     all turns are kept, several of them, far enough apart to be different answers (theatre seating repeats).
  4. Each kept guess is refined at finer boxes (REFINE_CELLS_M): both scans are cut down to where they overlap under
     the guess, the turn is tried a little either side, and the shift is re-found by correlation, only near the
     current answer.
  5. The result is a short list of 4x4 transforms (raw source frame -> raw target frame), best first, which
     align_pair judges like every other candidate. Nothing here is trusted on its own.

Scores are normalised cross-correlations (1.0 = the overlapping boxes match exactly), so they compare across guesses.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

from .align_gravity import estimate_level
from .align_keypoints import _compose
from .lib.groups import connected_groups
from .prepare import thin_rng

log = logging.getLogger(__name__)

BANDS_M = (0.0, 0.15, 1.0, 2.0, 99.0)    # floor | low | middle | high
BAND_WEIGHT = (0.5, 1.0, 1.0, 1.0)        # the floor's outline counts, but walls and above say more
COARSE_CELL_M = 0.40
COARSE_YAW_STEP_DEG = 2.0
REFINE_CELLS_M = (0.20, 0.10, 0.05)
REFINE_SHIFT_CELLS = 3                    # at each finer level, look this many boxes either side of the last answer
OVERLAP_MARGIN_M = 1.0
KEEP_PEAKS = 12                           # coarse guesses carried into refinement
DISTINCT_SHIFT_M = 1.0                    # two guesses this close in shift ...
DISTINCT_YAW_DEG = 6.0                    # ... and turn are the same answer
MAX_POINTS = 60000
MIN_POINTS = 200


@dataclass
class GridGuess:
    yaw: float            # radians, about vertical, applied to the levelled source
    shift: np.ndarray     # (2,) plan shift after the turn
    score: float          # normalised cross-correlation over the overlap


def _yaw2(a: float) -> np.ndarray:
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s], [s, c]])


def _bands(z: np.ndarray) -> np.ndarray:
    return np.clip(np.searchsorted(BANDS_M, z, side="right") - 1, 0, len(BAND_WEIGHT) - 1)


def _raster(xy: np.ndarray, band: np.ndarray, origin: np.ndarray, shape: tuple[int, int], cell: float) -> np.ndarray:
    """(bands, nx, ny) stack of weighted log(1 + count); points outside the grid are dropped."""
    ij = np.floor((xy - origin) / cell).astype(np.int64)
    ok = (ij[:, 0] >= 0) & (ij[:, 0] < shape[0]) & (ij[:, 1] >= 0) & (ij[:, 1] < shape[1])
    nb = len(BAND_WEIGHT)
    flat = (band[ok] * shape[0] + ij[ok, 0]) * shape[1] + ij[ok, 1]
    img = np.bincount(flat, minlength=nb * shape[0] * shape[1]).reshape(nb, shape[0], shape[1]).astype(np.float32)
    img = np.log1p(img)
    return img * np.asarray(BAND_WEIGHT, np.float32)[:, None, None]


def _ncc(a: np.ndarray, b: np.ndarray) -> float:
    """Normalised cross-correlation of two stacks over the boxes either of them fills."""
    m = (a > 0) | (b > 0)
    if not m.any():
        return 0.0
    av, bv = a[m], b[m]
    d = float(np.sqrt((av * av).sum() * (bv * bv).sum()))
    return float((av * bv).sum() / d) if d > 0 else 0.0


def _correlate(src_img: np.ndarray, tgt_fft: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    s = np.fft.rfft2(src_img, s=size, axes=(1, 2))
    return np.fft.irfft2((tgt_fft * np.conj(s)).sum(axis=0), s=size)


def _peaks(corr: np.ndarray, n: int, sep: int) -> list[tuple[int, int, float]]:
    """The n highest values, each at least sep boxes from the others (wrap-around grid)."""
    c = corr.copy()
    out = []
    for _ in range(n):
        k = int(np.argmax(c))
        i, j = divmod(k, c.shape[1])
        v = float(c[i, j])
        if v <= 0:
            break
        out.append((i, j, v))
        ii = np.arange(i - sep, i + sep + 1) % c.shape[0]
        jj = np.arange(j - sep, j + sep + 1) % c.shape[1]
        c[np.ix_(ii, jj)] = -np.inf
    return out


def _signed(k: int, n: int) -> int:
    return k - n if k > n // 2 else k


def _coarse(sp: np.ndarray, sb: np.ndarray, tp: np.ndarray, tb: np.ndarray, cell: float) -> list[GridGuess]:
    t_lo = tp[:, :2].min(axis=0)
    t_shape = tuple(np.ceil((tp[:, :2].max(axis=0) - t_lo) / cell).astype(int) + 1)
    r_src = float(np.linalg.norm(sp[:, :2], axis=1).max())
    s_n = int(np.ceil(2 * r_src / cell)) + 1                  # the turned source always fits a square this wide
    size = (t_shape[0] + s_n, t_shape[1] + s_n)
    tgt = _raster(tp[:, :2], tb, t_lo, t_shape, cell)
    tgt_fft = np.fft.rfft2(tgt, s=size, axes=(1, 2))
    s_lo = np.array([-r_src, -r_src])
    found = []
    sep = max(1, int(round(DISTINCT_SHIFT_M / cell)))
    for deg in np.arange(0.0, 360.0, COARSE_YAW_STEP_DEG):
        yaw = np.deg2rad(deg)
        xy = sp[:, :2] @ _yaw2(yaw).T
        img = _raster(xy, sb, s_lo, (s_n, s_n), cell)
        corr = _correlate(img, tgt_fft, size)
        for i, j, v in _peaks(corr, 3, sep):
            k = np.array([_signed(i, size[0]), _signed(j, size[1])])
            shift = t_lo - s_lo + k * cell
            found.append(GridGuess(yaw, shift, v))
    found.sort(key=lambda g: -g.score)
    kept: list[GridGuess] = []
    for g in found:
        if all(np.linalg.norm(g.shift - h.shift) > DISTINCT_SHIFT_M
               or abs((np.rad2deg(g.yaw - h.yaw) + 180) % 360 - 180) > DISTINCT_YAW_DEG for h in kept):
            kept.append(g)
        if len(kept) >= KEEP_PEAKS:
            break
    return kept


def _refine(g: GridGuess, sp: np.ndarray, sb: np.ndarray, tp: np.ndarray, tb: np.ndarray,
            yaw_step_deg: float) -> GridGuess:
    yaw, shift, step = g.yaw, g.shift.copy(), np.deg2rad(yaw_step_deg) / 2
    score = g.score
    for cell in REFINE_CELLS_M:
        best = None
        for dy in (-step, 0.0, step):
            y = yaw + dy
            xy = sp[:, :2] @ _yaw2(y).T + shift
            # only where the two scans overlap under the current guess: the finer boxes go where they agree
            lo = np.maximum(xy.min(axis=0), tp[:, :2].min(axis=0)) - OVERLAP_MARGIN_M
            hi = np.minimum(xy.max(axis=0), tp[:, :2].max(axis=0)) + OVERLAP_MARGIN_M
            if np.any(hi <= lo):
                continue
            shape = tuple(np.ceil((hi - lo) / cell).astype(int) + 1)
            if shape[0] * shape[1] > 4_000_000:
                continue
            a = _raster(xy, sb, lo, shape, cell)
            b = _raster(tp[:, :2], tb, lo, shape, cell)
            size = (shape[0] + 2 * REFINE_SHIFT_CELLS + 1, shape[1] + 2 * REFINE_SHIFT_CELLS + 1)
            corr = _correlate(a, np.fft.rfft2(b, s=size, axes=(1, 2)), size)
            r = REFINE_SHIFT_CELLS
            win = np.full_like(corr, -np.inf)
            ii = np.arange(-r, r + 1) % size[0]
            jj = np.arange(-r, r + 1) % size[1]
            win[np.ix_(ii, jj)] = corr[np.ix_(ii, jj)]
            i, j = np.unravel_index(int(np.argmax(win)), win.shape)
            k = np.array([_signed(int(i), size[0]), _signed(int(j), size[1])])
            new_shift = shift + k * cell
            s = _ncc(_raster(sp[:, :2] @ _yaw2(y).T + new_shift, sb, lo, shape, cell), b)
            if best is None or s > best[0]:
                best = (s, y, new_shift)
        if best is None:
            break
        score, yaw, shift = best
        step /= 2
    return GridGuess(yaw, shift, score)


def _thin(p: np.ndarray, n: int, rng) -> np.ndarray:
    return p if len(p) <= n else p[rng.choice(len(p), n, replace=False)]


def grid_guesses(sp: np.ndarray, tp: np.ndarray, top_k: int = 3, seed: int = 0) -> list[GridGuess]:
    """Best top_k (turn, shift) guesses taking levelled source points sp onto levelled target points tp.

    sp, tp: (n, 3) arrays, floors at 0. The source is turned about its own plan origin."""
    rng = np.random.default_rng(seed)
    sp, tp = _thin(np.asarray(sp, float), MAX_POINTS, rng), _thin(np.asarray(tp, float), MAX_POINTS, rng)
    if len(sp) < MIN_POINTS or len(tp) < MIN_POINTS:
        return []
    sb, tb = _bands(sp[:, 2]), _bands(tp[:, 2])
    coarse = _coarse(sp, sb, tp, tb, COARSE_CELL_M)
    refined = [_refine(g, sp, sb, tp, tb, COARSE_YAW_STEP_DEG) for g in coarse]
    refined.sort(key=lambda g: -g.score)
    out: list[GridGuess] = []
    for g in refined:
        if all(np.linalg.norm(g.shift - h.shift) > 0.3 or abs((np.rad2deg(g.yaw - h.yaw) + 180) % 360 - 180) > 2
               for h in out):
            out.append(g)
        if len(out) >= top_k:
            break
    return out


def _levelled(down):
    """(level, points): an open3d cloud's points turned level with the floor at 0."""
    lv = estimate_level(down)
    p = np.asarray(down.points) @ lv.rotation.T
    p[:, 2] -= lv.floor_z
    return lv, p


def grid_candidates(src_down, tgt_down, top_k: int = 3, seed: int = 0) -> list[np.ndarray]:
    """Up to top_k 4x4 transforms taking the source's raw frame into the target's, best first.

    src_down / tgt_down: open3d clouds in their raw frames (normals not needed)."""
    (sl, sp), (tl, tp) = _levelled(src_down), _levelled(tgt_down)
    guesses = grid_guesses(sp, tp, top_k=top_k, seed=seed)
    log.info("grid align: %d guesses, scores %s", len(guesses), [round(g.score, 3) for g in guesses])
    return [_compose(sl, tl, g.yaw, np.array([g.shift[0], g.shift[1], 0.0])) for g in guesses]


# --- Pair screen (OPS-09): which pairs are worth a full registration ----------------------------------------------
# Registering one pair takes minutes; this takes a second or two. The coarse search's best few guesses are refined at
# finer boxes and the best refined score is the pair's score. Coarse scores alone barely rank pairs: at 40 cm boxes,
# with every turn and shift tried, two unrelated rooms line up about as well as two halves of one room. At 5 cm a
# chance match falls apart and a true one holds.
SCREEN_REFINE = 4                         # coarse guesses refined per pair
SCREEN_MAX_POINTS = 30000


def screen_points(down, name: str = "") -> np.ndarray:
    """A scan's downsampled cloud levelled with its floor at 0 and thinned, ready for screen_score. Deterministic:
    the thinning is seeded by the scan's name."""
    return _thin(_levelled(down)[1], SCREEN_MAX_POINTS, thin_rng(name))


def screen_score(sp: np.ndarray, tp: np.ndarray) -> float:
    """How well the best turn and shift line up two levelled scans: the normalised cross-correlation (0 to 1) of the
    best of SCREEN_REFINE coarse guesses after refinement. The smaller scan is the one turned, so the score does not
    depend on the order of the two."""
    if len(sp) < MIN_POINTS or len(tp) < MIN_POINTS:
        return 0.0
    if (len(sp), sp[:, :2].sum()) > (len(tp), tp[:, :2].sum()):
        sp, tp = tp, sp
    sb, tb = _bands(sp[:, 2]), _bands(tp[:, 2])
    coarse = _coarse(sp, sb, tp, tb, COARSE_CELL_M)[:SCREEN_REFINE]
    best = max((_refine(g, sp, sb, tp, tb, COARSE_YAW_STEP_DEG).score for g in coarse), default=0.0)
    return round(float(best), 4)


def screen_pairs(points: list[np.ndarray], pairs: list[tuple[int, int]], k: int,
                 progress_cb=None) -> tuple[list[tuple[int, int]], dict[tuple[int, int], float]]:
    """Keep, for each scan, its k best-scoring partners among `pairs`, then add the best pairs that join any
    separate groups, so every scan the full pair list connects stays connected. Returns (kept pairs in the input's
    order, score of every screened pair). k <= 0 keeps every pair unscored."""
    if k <= 0 or not pairs:
        return list(pairs), {}
    scores: dict[tuple[int, int], float] = {}
    for n, (i, j) in enumerate(pairs, 1):
        scores[(i, j)] = screen_score(points[i], points[j])
        if progress_cb:
            progress_cb(n, len(pairs))
    ranked = sorted(pairs, key=lambda p: (-scores[p], p))       # ties broken by index: deterministic
    keep: set[tuple[int, int]] = set()
    per_scan: dict[int, list[tuple[int, int]]] = {}
    for p in ranked:
        for s in p:
            per_scan.setdefault(s, []).append(p)
    for s, ps in per_scan.items():
        keep.update(ps[:k])

    # Best bridging pair first, until the kept pairs join everything the full list joins.
    scans = sorted(per_scan)
    pos = {sc: n for n, sc in enumerate(scans)}
    while True:
        groups = connected_groups(len(scans), ((pos[i], pos[j]) for i, j in keep))
        if len(groups) == 1:
            break
        group_of = {scans[m]: g for g, members in enumerate(groups) for m in members}
        bridge = next((p for p in ranked if group_of[p[0]] != group_of[p[1]]), None)
        if bridge is None:                                     # the full list itself is in pieces
            break
        keep.add(bridge)
    return [p for p in pairs if p in keep], scores


__all__ = ["GridGuess", "grid_guesses", "grid_candidates", "screen_points", "screen_score", "screen_pairs"]
