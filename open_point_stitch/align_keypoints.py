"""Starting poses from matched keypoints and a robust 4-degree-of-freedom solver, for pairs that share little surface.

Off by default (PipelineConfig.use_keypoint_solver). When on, its poses join the other candidates in register_pair
and are refined and scored exactly like them, so it can add a right answer but cannot by itself overrule the
placement or the gates.

  1. Both scans are levelled (align_gravity.estimate_level), so what is left between them is a turn about the
     vertical and a shift: 4 degrees of freedom.
  2. Keypoints are wall corners: where two walls found from above meet (find_edges.wall_junctions). Walls are
     permanent structure, so furniture that moved between scans is not matched. Each corner is paired with every
     corner of the other scan whose walls meet at about the same angle. Most pairings are wrong; that is expected.
  3. A scan with fewer than MIN_JUNCTIONS corners falls back to crease points (find_edges.edge_keypoints) on
     structure (ml.clutter), matched to their nearest KEYPOINT_MATCH_K in FPFH descriptor space. On real phone scans
     creases are noisy (noise on a flat wall reads as a crease), which is why corners come first.
  4. Robust solve in the style of TEASER++ (Yang, Shi, Carlone 2020), specialised to levelled scans:
       - pairwise invariants: for two right matches (a_i, b_i), (a_j, b_j) the height difference and the plan
         distance are the same in both scans whatever the turn and shift. Pairs of matches that disagree by more
         than twice the noise bound cannot both be right. The largest set of mutually consistent matches (a greedy
         maximum clique) is kept.
       - turn by truncated-least-squares voting: every consistent pair votes for the turn between its two plan
         directions; the densest window of votes wins and its votes are averaged.
       - shift the same way, one axis at a time.
     Unlike TEASER++ this does not prove its answer optimal (there is no certificate); it is a robust estimator,
     and the usual ICP, scoring and gates decide whether its answer is kept.

No learned descriptor (D3Feat, MDGAT and the like) is used: none is trained on phone scans, and the rest of the
pipeline already computes FPFH. A trained descriptor could replace step 3 through open_point_stitch/ml/."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from .align_gravity import estimate_level
from .find_edges import edge_features, edge_keypoints
from .ml.clutter import geometric_structure

log = logging.getLogger(__name__)

KEYPOINT_MATCH_K = 2        # descriptor neighbours each source keypoint is matched to
MAX_MATCHES = 1500          # cap on correspondences going into the clique search
CLIQUE_SEEDS = 6            # highest-degree matches each grown into a clique
MIN_INLIERS = 5             # fewer consistent matches than this is not an answer
YAW_BIN_DEG = 0.5


@dataclass
class Solve4:
    yaw: float                 # radians, turn about +z taking a onto b
    t: np.ndarray              # (3,) shift after the turn
    inliers: np.ndarray        # indices of the matches in the consistent set
    yaw_votes: int             # pairs that voted inside the winning yaw window


def _yaw(rad: float) -> np.ndarray:
    c, s = np.cos(rad), np.sin(rad)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def consistency_graph(a: np.ndarray, b: np.ndarray, noise: float) -> np.ndarray:
    """(m, m) bool: matches i and j can both be right (height difference and plan distance agree within 2 noise)."""
    dz = np.abs((a[:, None, 2] - a[None, :, 2]) - (b[:, None, 2] - b[None, :, 2]))
    da = np.linalg.norm(a[:, None, :2] - a[None, :, :2], axis=2)
    db = np.linalg.norm(b[:, None, :2] - b[None, :, :2], axis=2)
    ok = (dz <= 2 * noise) & (np.abs(da - db) <= 2 * noise)
    np.fill_diagonal(ok, False)
    return ok


def greedy_clique(adj: np.ndarray, seeds: int = CLIQUE_SEEDS) -> list[np.ndarray]:
    """Cliques grown greedily from the highest-degree vertices, largest first. Each step adds the candidate with the
    most neighbours among the remaining candidates."""
    deg = adj.sum(axis=1)
    out = []
    for s in np.argsort(-deg)[:seeds]:
        clique = [int(s)]
        cand = np.flatnonzero(adj[s])
        while len(cand):
            sub = adj[np.ix_(cand, cand)]
            v = int(cand[np.argmax(sub.sum(axis=1))])
            clique.append(v)
            cand = cand[adj[v, cand]]
        out.append(np.array(sorted(clique)))
    out.sort(key=len, reverse=True)
    return out


def _densest(values: np.ndarray, width: float) -> tuple[float, int]:
    """Truncated-least-squares vote in one dimension: the mean of the densest window of the given width."""
    v = np.sort(values)
    if len(v) == 0:
        return 0.0, 0
    hi = np.searchsorted(v, v + width, side="right")
    i = int(np.argmax(hi - np.arange(len(v))))
    window = v[i:hi[i]]
    return float(window.mean()), len(window)


def solve_4dof(a: np.ndarray, b: np.ndarray, noise: float, clique: np.ndarray | None = None,
               min_inliers: int = MIN_INLIERS) -> Solve4 | None:
    """Turn about z and shift taking a onto b, robust to most matches being wrong. a, b: (m, 3) matched points
    (levelled frames). noise: how far a right match may be off, in metres."""
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    if clique is None:
        if len(a) < min_inliers:
            return None
        cliques = greedy_clique(consistency_graph(a, b, noise))
        clique = cliques[0] if cliques else np.zeros(0, int)
    if len(clique) < min_inliers:
        return None
    ai, bi = a[clique], b[clique]
    i, j = np.triu_indices(len(clique), 1)
    va = ai[j, :2] - ai[i, :2]
    vb = bi[j, :2] - bi[i, :2]
    long = np.linalg.norm(va, axis=1) > 3 * noise
    if long.sum() < min(3, len(va)):
        return None
    ang = np.arctan2(vb[long, 1], vb[long, 0]) - np.arctan2(va[long, 1], va[long, 0])
    ang = (ang + np.pi) % (2 * np.pi) - np.pi
    width = np.radians(max(YAW_BIN_DEG, np.degrees(2 * noise / np.median(np.linalg.norm(va[long], axis=1)))))
    # Vote on the circle: shift so the densest window cannot straddle the +-pi seam.
    best = None
    for shift in (0.0, np.pi):
        moved = (ang + shift + np.pi) % (2 * np.pi) - np.pi
        mean, votes = _densest(moved, width)
        if best is None or votes > best[1]:
            best = (mean - shift, votes)
    yaw = (best[0] + np.pi) % (2 * np.pi) - np.pi
    r = _yaw(yaw)
    t_all = bi - ai @ r.T
    t = np.array([_densest(t_all[:, k], 2 * noise)[0] for k in range(3)])
    resid = np.linalg.norm(bi - (ai @ r.T + t), axis=1)
    keep = clique[resid <= 2 * noise]
    if len(keep) < min_inliers:
        return None
    return Solve4(float(yaw), t, keep, int(best[1]))


def _match(fa: np.ndarray, fb: np.ndarray, k: int = KEYPOINT_MATCH_K) -> tuple[np.ndarray, np.ndarray]:
    """(src index, tgt index) pairs: each source descriptor to its k nearest target descriptors."""
    k = min(k, len(fb))
    _, idx = cKDTree(fb).query(fa, k=k)
    idx = idx.reshape(len(fa), k)
    return np.repeat(np.arange(len(fa)), k), idx.ravel()


def _keypoints(levelled: np.ndarray, floor_z: float, max_points: int, structure_only: bool,
               rng: np.random.Generator) -> np.ndarray:
    feats = edge_features(levelled)
    kp = edge_keypoints(levelled, max_points * 3, rng, feats)
    if structure_only and len(kp):
        lifted = levelled.copy()
        lifted[:, 2] -= floor_z
        struct = geometric_structure(lifted, feats.normals)
        kp = kp[struct[kp]]
    return kp[:max_points]


JUNCTION_ANGLE_TOL_DEG = 8.0   # a corner matches only a corner whose walls meet at about the same angle
MIN_JUNCTIONS = 3


def _compose(sl, tl, yaw: float, t: np.ndarray) -> np.ndarray:
    """Raw source -> raw target from a turn and shift between the two floor-at-0 levelled frames."""
    ls = np.eye(4)
    ls[:3, :3] = sl.rotation
    ls[2, 3] = -sl.floor_z
    lt = np.eye(4)
    lt[:3, :3] = tl.rotation
    lt[2, 3] = -tl.floor_z
    y4 = np.eye(4)
    y4[:3, :3] = _yaw(yaw)
    y4[:3, 3] = t
    return np.linalg.inv(lt) @ y4 @ ls


def _levelled(down, level) -> tuple[np.ndarray, np.ndarray]:
    pts = np.asarray(down.points) @ level.rotation.T
    pts[:, 2] -= level.floor_z
    nrm = np.asarray(down.normals) @ level.rotation.T if down.has_normals() else None
    if nrm is None:
        from .find_edges import normals_and_spread
        nrm, _ = normals_and_spread(pts)
    return pts, nrm


def _junction_matches(ja, jb) -> tuple[np.ndarray, np.ndarray]:
    """Every corner of a paired with every corner of b whose walls meet at about the same angle."""
    aa = np.array([j.angle_deg for j in ja])
    ab = np.array([j.angle_deg for j in jb])
    ia, ib = np.nonzero(np.abs(aa[:, None] - ab[None, :]) <= JUNCTION_ANGLE_TOL_DEG)
    return ia, ib


def keypoint_candidates(src_down, tgt_down, src_fpfh: np.ndarray, tgt_fpfh: np.ndarray, noise: float,
                        max_keypoints: int = 800, structure_only: bool = True, top_k: int = 3,
                        seed: int = 0) -> list[np.ndarray]:
    """Up to top_k 4x4 transforms taking the source's raw frame into the target's, best first.

    Keypoints are wall corners (find_edges.wall_junctions) when both scans have at least MIN_JUNCTIONS of them:
    every corner is paired with every corner of the other scan meeting at a similar angle, and the solver keeps the
    largest set whose plan distances agree. Both scans' floors are at 0, so the height shift is 0. Otherwise crease
    points matched by FPFH are used (see the module notes); on phone scans these are noisy, so corners are preferred.

    src_down / tgt_down: open3d clouds (raw frames); *_fpfh: (33, n) or (n, 33) descriptors for their points."""
    from .find_edges import wall_junctions

    rng = np.random.default_rng(seed)
    sl, tl = estimate_level(src_down), estimate_level(tgt_down)
    sp, sn = _levelled(src_down, sl)
    tp, tn = _levelled(tgt_down, tl)

    ja, jb = wall_junctions(sp, sn), wall_junctions(tp, tn)
    if len(ja) >= MIN_JUNCTIONS and len(jb) >= MIN_JUNCTIONS:
        ia, ib = _junction_matches(ja, jb)
        a = np.array([[ja[i].xy[0], ja[i].xy[1], 0.0] for i in ia]).reshape(-1, 3)
        b = np.array([[jb[i].xy[0], jb[i].xy[1], 0.0] for i in ib]).reshape(-1, 3)
        corner_noise = max(noise, 0.10)          # a corner is fitted to 5 cm plan squares: allow 10 cm
        need = MIN_JUNCTIONS
        how = f"{len(ja)} and {len(jb)} wall corners"
    else:
        fa = np.asarray(src_fpfh)
        fb = np.asarray(tgt_fpfh)
        if fa.shape[0] != len(sp):
            fa = fa.T
        if fb.shape[0] != len(tp):
            fb = fb.T
        ka = _keypoints(sp, 0.0, max_keypoints, structure_only, rng)
        kb = _keypoints(tp, 0.0, max_keypoints, structure_only, rng)
        if len(ka) < MIN_INLIERS or len(kb) < MIN_INLIERS:
            log.info("keypoints: too few keypoints (%d, %d)", len(ka), len(kb))
            return []
        ia, ib = _match(fa[ka], fb[kb])
        a, b = sp[ka][ia], tp[kb][ib]
        corner_noise = noise
        need = MIN_INLIERS
        how = f"{len(ka)} and {len(kb)} crease points"
    if len(a) > MAX_MATCHES:
        pick = rng.choice(len(a), MAX_MATCHES, replace=False)
        a, b = a[pick], b[pick]
    if len(a) < need:
        return []
    cliques = greedy_clique(consistency_graph(a, b, corner_noise))
    out, seen = [], []
    for clique in cliques:
        sol = solve_4dof(a, b, corner_noise, clique, need)
        if sol is None:
            continue
        if any(abs((sol.yaw - y + np.pi) % (2 * np.pi) - np.pi) < np.radians(2) and np.linalg.norm(sol.t - t) < 0.2
               for y, t in seen):
            continue
        seen.append((sol.yaw, sol.t))
        out.append(_compose(sl, tl, sol.yaw, sol.t))
        log.info("keypoints (%s): yaw %.1f deg, %d consistent matches of %d", how, np.degrees(sol.yaw),
                 len(sol.inliers), len(a))
        if len(out) >= top_k:
            break
    return out
