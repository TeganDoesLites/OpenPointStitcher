"""Sharp edges in a scan: where two surfaces meet in a crease (a wall corner, the line where a wall meets the floor
or ceiling, the edge of a soffit), and for every point its surface normal and the distance and direction to the
nearest such edge.

These are the same three outputs an edge-regression network such as EdgeMovingNet learns (point-to-edge direction,
point-to-edge distance, normal), computed here from the local shape of the points instead of from a trained
network, so they need no weights and behave the same on every machine. A trained model can replace them through
open_point_stitch/ml/ when one exists; nothing here depends on it.

How it works:
  1. Each point's normal and how flat its neighbourhood is, from the covariance of its K nearest neighbours.
  2. A point is on a crease when the normals around it disagree: the mean |n . n_neighbour| drops below
     1 - CREASE_SPREAD. Thin noise on a flat wall keeps the normals agreeing, so noise alone does not make edges.
  3. Every point takes the few nearest crease points, fits a line through them, and measures its distance and
     direction to that line. The foot of the perpendicular is where the edge really is, which is sharper than any
     one noisy crease point ("moving" the point onto the edge).
  4. Vertical creases taller than CORNER_MIN_SPAN_M in the levelled frame are room corners.

Points are in metres. For corners the points must be levelled (z up). Suggestions only: nothing in alignment or
export reads them unless an opt-in setting asks for them (align_keypoints uses crease points as keypoints)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

K_NORMAL = 16              # neighbours for each point's normal
CREASE_SPREAD = 0.06       # mean (1 - |n . n_neighbour|) above this is a crease
EDGE_FIT_K = 8             # crease points used to fit the edge line near a point
CORNER_CELL_M = 0.10       # plan cells for gathering vertical crease points into corners
CORNER_MIN_SPAN_M = 1.0    # a corner's crease points must span at least this height
CORNER_MAX_TILT = 0.30     # a crease line counts as vertical when its direction's |z| is above 1 - this
_CHUNK = 20000


@dataclass
class EdgeFeatures:
    normals: np.ndarray        # (n, 3) unit surface normal per point (sign arbitrary)
    crease: np.ndarray         # (n,) bool, the point sits on a crease
    spread: np.ndarray         # (n,) mean 1 - |n . n_neighbour|: 0 flat, larger at creases
    distance: np.ndarray       # (n,) metres to the nearest edge line; 0 on it, inf when the scan has no creases
    direction: np.ndarray      # (n, 3) unit vector from the point towards the edge; 0 on the edge or with none
    edge_point: np.ndarray     # (n, 3) the point moved onto its nearest edge line
    edge_axis: np.ndarray      # (n, 3) unit direction of that edge line


@dataclass
class Corner:
    xy: np.ndarray             # plan position of the vertical crease
    z_low: float
    z_high: float
    n_points: int


def normals_and_spread(points: np.ndarray, k: int = K_NORMAL, tree: cKDTree | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(normals, spread) for every point; see the module notes."""
    pts = np.asarray(points, dtype=float)
    n = len(pts)
    if n < 4:
        return np.tile([0.0, 0.0, 1.0], (n, 1)), np.zeros(n)
    tree = tree or cKDTree(pts)
    k = min(k, n)
    normals = np.zeros((n, 3))
    idx_all = np.zeros((n, k), dtype=np.int64)
    for s in range(0, n, _CHUNK):
        _, idx = tree.query(pts[s:s + _CHUNK], k=k)
        idx_all[s:s + _CHUNK] = idx
        nb = pts[idx] - pts[idx].mean(axis=1, keepdims=True)
        cov = np.einsum("nki,nkj->nij", nb, nb) / k
        _, vec = np.linalg.eigh(cov)                       # ascending: column 0 is the normal
        normals[s:s + _CHUNK] = vec[:, :, 0]
    spread = np.zeros(n)
    for s in range(0, n, _CHUNK):
        idx = idx_all[s:s + _CHUNK]
        dots = np.abs(np.einsum("nj,nkj->nk", normals[s:s + _CHUNK], normals[idx]))
        spread[s:s + _CHUNK] = 1.0 - dots.mean(axis=1)
    return normals, spread


def edge_features(points: np.ndarray, k: int = K_NORMAL, crease_spread: float = CREASE_SPREAD,
                  fit_k: int = EDGE_FIT_K) -> EdgeFeatures:
    """Normals, crease points, and each point's distance and direction to the nearest edge line."""
    pts = np.asarray(points, dtype=float)
    n = len(pts)
    tree = cKDTree(pts) if n else None
    normals, spread = normals_and_spread(pts, k, tree)
    crease = spread > crease_spread
    distance = np.full(n, np.inf)
    direction = np.zeros((n, 3))
    edge_point = pts.copy()
    edge_axis = np.zeros((n, 3))
    cpts = pts[crease]
    if len(cpts) >= 2:
        ctree = cKDTree(cpts)
        m = min(fit_k, len(cpts))
        for s in range(0, n, _CHUNK):
            q = pts[s:s + _CHUNK]
            _, idx = ctree.query(q, k=m)
            idx = idx.reshape(len(q), m)
            nb = cpts[idx]
            centre = nb.mean(axis=1)
            d = nb - centre[:, None, :]
            cov = np.einsum("nki,nkj->nij", d, d)
            _, vec = np.linalg.eigh(cov)
            axis = vec[:, :, 2]                            # largest spread: along the edge
            rel = q - centre
            foot = centre + np.einsum("ni,ni->n", rel, axis)[:, None] * axis
            to = foot - q
            dist = np.linalg.norm(to, axis=1)
            safe = dist > 1e-9
            direction[s:s + _CHUNK][safe] = to[safe] / dist[safe, None]
            distance[s:s + _CHUNK] = dist
            edge_point[s:s + _CHUNK] = foot
            edge_axis[s:s + _CHUNK] = axis
    return EdgeFeatures(normals, crease, spread, distance, direction, edge_point, edge_axis)


def room_corners(levelled: np.ndarray, feats: EdgeFeatures | None = None, cell: float = CORNER_CELL_M,
                 min_span: float = CORNER_MIN_SPAN_M) -> list[Corner]:
    """Vertical creases at least min_span tall, in a levelled scan (z up): wall-to-wall corners, door jambs, column
    edges. Each is the crease points of one plan cell and its neighbours, placed at their moved-onto-edge middle."""
    pts = np.asarray(levelled, dtype=float)
    feats = feats or edge_features(pts)
    vertical = feats.crease & (np.abs(feats.edge_axis[:, 2]) > 1.0 - CORNER_MAX_TILT)
    if vertical.sum() < 10:
        return []
    ep = feats.edge_point[vertical]
    keys = np.floor(ep[:, :2] / cell).astype(np.int64)
    uniq, inv, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    order = np.argsort(-counts)
    taken = np.zeros(len(uniq), bool)
    lookup = {tuple(u): i for i, u in enumerate(uniq)}
    out: list[Corner] = []
    for c in order:
        if taken[c]:
            continue
        group = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                j = lookup.get((uniq[c][0] + dx, uniq[c][1] + dy))
                if j is not None and not taken[j]:
                    group.append(j)
        mask = np.isin(inv, group)
        z = ep[mask, 2]
        if z.max() - z.min() < min_span:
            continue
        taken[group] = True
        out.append(Corner(np.median(ep[mask, :2], axis=0), float(z.min()), float(z.max()), int(mask.sum())))
    return out


@dataclass
class Junction:
    xy: np.ndarray             # plan position where two walls meet (or would, extended to their ends)
    angle_deg: float           # angle between the two walls, 0..90 (90 a square corner); the same in every scan
    walls: tuple[int, int]     # indices into the wall list it came from


JUNCTION_MIN_DEG = 25.0        # walls closer to parallel than this do not make a corner
JUNCTION_REACH_M = 0.40        # the meeting point must be this close to an end of both walls


def wall_junctions(levelled: np.ndarray, normals: np.ndarray, walls: list[dict] | None = None) -> list[Junction]:
    """Corners where two walls found from above (find_walls.walls_from_above) meet. Far steadier on phone scans than
    point creases: a wall is fitted to thousands of points, so noise on its face does not move it, while a corner
    found from creases alone wanders with the noise. levelled: floor at 0, z up."""
    from .find_walls import walls_from_above

    walls = walls if walls is not None else walls_from_above(np.asarray(levelled, float), np.asarray(normals, float))
    segs = [(np.array([w["x1"], w["y1"]]), np.array([w["x2"], w["y2"]])) for w in walls]
    out: list[Junction] = []
    for i in range(len(segs)):
        a1, a2 = segs[i]
        da = a2 - a1
        la = np.linalg.norm(da)
        if la < 1e-6:
            continue
        for j in range(i + 1, len(segs)):
            b1, b2 = segs[j]
            db = b2 - b1
            lb = np.linalg.norm(db)
            if lb < 1e-6:
                continue
            cos = abs(float(da @ db) / (la * lb))
            ang = float(np.degrees(np.arccos(min(1.0, cos))))
            if ang < JUNCTION_MIN_DEG:
                continue
            m = np.column_stack([da, -db])
            s, _ = np.linalg.solve(m, b1 - a1)
            x = a1 + s * da
            if (min(np.linalg.norm(x - a1), np.linalg.norm(x - a2)) <= JUNCTION_REACH_M
                    and min(np.linalg.norm(x - b1), np.linalg.norm(x - b2)) <= JUNCTION_REACH_M):
                out.append(Junction(x, ang, (i, j)))
    return out


def edge_keypoints(points: np.ndarray, max_points: int, rng: np.random.Generator,
                   feats: EdgeFeatures | None = None) -> np.ndarray:
    """Indices of up to max_points crease points, most creased first with a random tie-break, no two closer than
    twice the median point spacing (non-maximum suppression). Used by align_keypoints as keypoints."""
    pts = np.asarray(points, dtype=float)
    feats = feats or edge_features(pts)
    idx = np.flatnonzero(feats.crease)
    if len(idx) == 0:
        return idx
    order = idx[np.lexsort((rng.random(len(idx)), -feats.spread[idx]))]
    d, _ = cKDTree(pts).query(pts[order[:2000]], k=2)
    radius = max(2.0 * float(np.median(d[:, 1])), 1e-3)
    grid: dict[tuple, list[int]] = {}
    kept: list[int] = []
    for i in order:
        p = pts[i]
        c = tuple(np.floor(p / radius).astype(np.int64))
        near = False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in grid.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                        if np.sum((pts[j] - p) ** 2) < radius * radius:
                            near = True
                            break
                    if near:
                        break
                if near:
                    break
            if near:
                break
        if near:
            continue
        grid.setdefault(c, []).append(int(i))
        kept.append(int(i))
        if len(kept) >= max_points:
            break
    return np.array(kept, dtype=np.int64)
