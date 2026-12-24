"""The surfaces of the placed scans as flat polygons, written as a low- and a mid-detail OBJ and a DXF of 3D faces.

Planes are found without random sampling: surface points are grouped by the way they face, then by distance along
that direction, so the same scans always give the same polygons. Each patch of a plane becomes one polygon with its
holes; empty places stay empty. Polygons from different planes that pass through each other are cut at the line
where they meet, so none cross. Units are metres, in the same frame as the plan-view drawing.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import CancelledError
from dataclasses import dataclass, field

import cv2
import numpy as np
from scipy.spatial import cKDTree

from .exclusions import filter_scan
from .export_plan import point_colours
from .find_edges import normals_and_spread
from .lib.dxf import DxfWriter
from .lib.files import write_bytes_atomic, write_json_atomic, write_text_atomic
from .point_labels import thin

UP = np.array([0.0, 0.0, 1.0])
LAYERS = (("WALLS", 7), ("FLOORS", 5), ("CEILINGS", 30), ("OBJECTS", 3))


@dataclass
class Detail:
    """One level of detail: which patches are kept and how hard their outlines are straightened."""

    name: str
    min_area_m2: float
    simplify_m: float
    min_hole_m2: float


LOW = Detail("low", min_area_m2=0.5, simplify_m=0.12, min_hole_m2=0.3)
MID = Detail("mid", min_area_m2=0.04, simplify_m=0.03, min_hole_m2=0.02)


@dataclass
class Settings:
    voxel_m: float = 0.04  # points are pooled per voxel for finding planes; every point still counts toward its pool
    normal_k: int = 30  # pools each facing is measured over
    isolated_m: float = 0.12  # a pool with fewer than 4 others this close is a stray
    max_spread: float = 0.04  # find_edges spread below this: the point sits on a flat surface
    angle_tol_deg: float = 10.0  # a point belongs to a plane facing within this of its own facing
    dist_tol_m: float = 0.03  # ... and lying this close to it
    max_rms_m: float = 0.02  # a patch whose points sit further than this from its plane is not flat
    snap_deg: float = 2.0  # planes this close to level or plumb are made exactly so (the scans are levelled)
    merge_m: float = 0.05  # parallel planes this close are one surface (two scans' copies of a wall)
    cell_m: float = 0.05  # outline grid
    min_cell_points: int = 3  # a grid cell needs this many points before it counts as surface
    max_gap_m: float = 0.10  # gaps up to this are bridged; wider ones stay open
    min_plane_voxels: int = 20
    min_width_m: float = 0.06  # polygons narrower than this on average are slivers, not surfaces
    shave_m: float = 0.15  # a polygon reaching less than this through another is cut back; deeper ones are split
    touch_m: float = 0.02  # closer than this to another polygon's plane counts as touching it, not crossing


@dataclass
class Patch:
    """One connected surface patch on one plane, before outlining."""

    normal: np.ndarray  # unit, toward the side the scans saw it from
    offset: float  # normal . p = offset
    u: np.ndarray
    v: np.ndarray
    lo: np.ndarray  # (u, v) of grid cell (0, 0)
    mask: np.ndarray  # uint8 grid of this patch's cells
    points: int
    scans: dict  # scan name -> points
    colour: np.ndarray  # mean RGB 0..1
    rms_m: float
    kind: str = "OBJECTS"


@dataclass
class Polygon:
    """One flat polygon: an outer ring and its holes, 3D, on the patch's plane."""

    patch: Patch
    outer: np.ndarray  # (n, 3)
    holes: list = field(default_factory=list)
    cache: dict = field(default_factory=dict, init=False, repr=False)

    @property
    def rings(self) -> list[np.ndarray]:
        return [self.outer, *self.holes]

    def area(self) -> float:
        return sum(abs(_area2(self.to_2d(r))) * (1 if i == 0 else -1) for i, r in enumerate(self.rings))

    def width(self) -> float:
        """Typical width, twice the area over the outline's length: small for a sliver however long."""
        return (
            2
            * self.area()
            / max(float(np.linalg.norm(np.diff(self.outer, axis=0, append=self.outer[:1]), axis=1).sum()), 1e-9)
        )

    def to_2d(self, ring: np.ndarray) -> np.ndarray:
        return np.column_stack([ring @ self.patch.u, ring @ self.patch.v])


@dataclass
class Found:
    """What finding the surfaces measured, for the report beside the files."""

    points: int = 0
    pools: int = 0
    stray_pools: int = 0
    stray_points: int = 0
    flat_pools: int = 0
    planes: int = 0
    patches: int = 0
    patches_too_rough: int = 0
    seconds: dict = field(default_factory=dict)


# --- finding the planes ---------------------------------------------------------------------------------------------
def _plane_axes(n: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """In-plane axes (u, v) with u x v = n: on a wall u runs level and v up; on a floor they are x and y."""
    if abs(n[2]) > 0.999:
        u = np.array([1.0, 0.0, 0.0]) if n[2] > 0 else np.array([-1.0, 0.0, 0.0])
    else:
        u = np.cross(UP, n)
        u /= np.linalg.norm(u)
    return u, np.cross(n, u)


def _snap(n: np.ndarray, deg: float) -> np.ndarray:
    """Exactly level or plumb when within `deg` of it."""
    n = n / np.linalg.norm(n)
    if abs(n[2]) >= np.cos(np.radians(deg)):
        return np.array([0.0, 0.0, np.sign(n[2])])
    if abs(n[2]) <= np.sin(np.radians(deg)):
        h = np.array([n[0], n[1], 0.0])
        return h / np.linalg.norm(h)
    return n


def _fit_weighted_plane(c: np.ndarray, w: np.ndarray, hint: np.ndarray, snap_deg: float) -> tuple[np.ndarray, float]:
    """Weighted plane through points c, its normal on the side of `hint`."""
    m = np.average(c, axis=0, weights=w)
    d = (c - m) * np.sqrt(w)[:, None]
    n = np.linalg.svd(d, full_matrices=False)[2][2]
    n = _snap(n if n @ hint >= 0 else -n, snap_deg)
    return n, float(n @ m)


def _directions(normals: np.ndarray, angle_tol_deg: float, min_count: int) -> list[np.ndarray]:
    """The ways the flat points face, most common first: a histogram picks a seed, its neighbours within the
    tolerance refine it (sign-free), and they are taken out before the next."""
    cos_tol = np.cos(np.radians(angle_tol_deg))
    canon = np.where(normals[:, 2:3] < 0, -normals, normals)
    k = np.round(canon * 20).astype(np.int64) + 20
    code = (k[:, 0] * 41 + k[:, 1]) * 41 + k[:, 2]
    left = np.ones(len(normals), bool)
    out = []
    while left.sum() >= min_count and len(out) < 200:
        counts = np.bincount(code[left], minlength=41**3)
        best = int(np.argmax(counts))
        if counts[best] < max(1, min_count // 4):
            break
        seed = canon[left & (code == best)].mean(axis=0)
        seed /= np.linalg.norm(seed)
        for _ in range(3):
            near = left & (np.abs(normals @ seed) >= cos_tol)
            nn = normals[near]
            seed = np.linalg.eigh(nn.T @ nn)[1][:, 2]
        near = left & (np.abs(normals @ seed) >= cos_tol)
        left &= ~(near | (code == best))
        if near.sum() >= min_count:
            out.append(seed if seed[2] >= 0 else -seed)
    return out


def find_planes(
    centres: np.ndarray, normals: np.ndarray, weight: np.ndarray, s: Settings, progress=None
) -> list[tuple[np.ndarray, float, np.ndarray]]:
    """(normal, offset, member pool indices) for every plane with enough flat pools on it. Within each facing the
    densest offset goes first; a pool belongs to the first plane that claims it, which takes pools facing up to twice
    the tolerance away so a noisy wall's stragglers cannot start a plane of their own through it."""
    cos_tol = np.cos(np.radians(s.angle_tol_deg))
    cos_wide = np.cos(np.radians(2 * s.angle_tol_deg))
    planes = []
    dirs = _directions(normals, s.angle_tol_deg, s.min_plane_voxels)
    free = np.ones(len(centres), bool)
    for di, d in enumerate(dirs):
        if progress:
            progress("finding planes", f"facing {di + 1}/{len(dirs)}, {len(planes)} planes so far")
        d = _snap(d, s.snap_deg)
        wide = np.flatnonzero(np.abs(normals @ d) >= cos_wide)  # every pool a plane of this facing could take
        pool = wide[free[wide] & (np.abs(normals[wide] @ d) >= cos_tol)]
        while pool.size >= s.min_plane_voxels:
            off = centres[pool] @ d
            b = np.floor(off / 0.01).astype(np.int64)
            hist = np.convolve(np.bincount(b - b.min(), weights=weight[pool]), np.ones(5), mode="same")
            peak = (b.min() + int(np.argmax(hist)) + 0.5) * 0.01
            band = np.abs(off - peak) < s.dist_tol_m
            cand = pool[band]
            n = d
            for _ in range(3):
                if cand.size < s.min_plane_voxels:
                    break
                n, o = _fit_weighted_plane(centres[cand], weight[cand], n, s.snap_deg)
                w = wide[free[wide]]
                cand = w[(np.abs(centres[w] @ n - o) < s.dist_tol_m) & (np.abs(normals[w] @ n) >= cos_wide)]
            if cand.size >= s.min_plane_voxels:
                planes.append((n, o, cand))
                free[cand] = False
            free[pool[band]] = False  # the peak's own pools are spent either way, so the loop always moves on
            pool = pool[free[pool]]
    return _merge_planes(planes, centres, weight, s)


def _merge_planes(planes: list, centres: np.ndarray, weight: np.ndarray, s: Settings) -> list:
    """Parallel planes within merge_m of each other become one, refitted through both sets of pools."""
    cos_tol = np.cos(np.radians(3.0))
    out = []
    for n, o, idx in sorted(planes, key=lambda p: -p[2].size):
        c = np.average(centres[idx], axis=0, weights=weight[idx])
        for k, (n2, o2, idx2) in enumerate(out):
            if abs(n @ n2) >= cos_tol and abs(c @ n2 - o2) < s.merge_m:
                both = np.concatenate([idx2, idx])
                out[k] = (*_fit_weighted_plane(centres[both], weight[both], n2, s.snap_deg), both)
                break
        else:
            out.append((n, o, idx))
    return out


# --- from planes to patches -----------------------------------------------------------------------------------------
@dataclass
class Pools:
    """Each scan's points pooled per voxel: a pool's centre and colour are means over every point in it. Facing and
    flatness are measured within each scan, since two scans' copies of a wall a few centimetres apart would blur them."""

    centres: np.ndarray
    colours: np.ndarray
    counts: np.ndarray
    scan: np.ndarray  # index into names
    normals: np.ndarray
    spread: np.ndarray  # find_edges spread: 0 on a flat surface
    names: list
    origins: np.ndarray  # where each scan stood, venue frame


def pool_points(
    parts: list[tuple[str, np.ndarray, np.ndarray, np.ndarray]], voxel_m: float, k: int, step=None
) -> Pools:
    """parts: (scan name, venue points, colours 0..1, where the scan stood) per scan."""
    out = []
    for i, (name, pts, rgb, _) in enumerate(parts):
        if step:
            step("pooling points", f"{i + 1}/{len(parts)}: {name}")
        _, inv = thin(np.asarray(pts, np.float64), voxel_m)
        cnt = np.bincount(inv).astype(np.float64)
        c = np.column_stack([np.bincount(inv, pts[:, j]) for j in range(3)]) / cnt[:, None]
        col = np.column_stack([np.bincount(inv, rgb[:, j]) for j in range(3)]) / cnt[:, None]
        nrm, spread = normals_and_spread(c, k=k)
        out.append((c, col, cnt, np.full(len(cnt), i, np.int32), nrm, spread))
    cols = [np.concatenate(x) for x in zip(*out)]
    return Pools(*cols, [p[0] for p in parts], np.array([p[3] for p in parts], float).reshape(-1, 3))


def _patches_on_plane(n, o, members, pools: Pools, keep: np.ndarray, s: Settings) -> list[Patch]:
    """The plane's connected patches: cells with enough points, from its own pools plus any nearby pool on the plane
    (corners and creases, whose facing is unclear), gaps up to max_gap_m bridged."""
    u, v = _plane_axes(n)
    near = np.flatnonzero(keep & (np.abs(pools.centres @ n - o) < s.dist_tol_m))
    uv = np.column_stack([pools.centres[near] @ u, pools.centres[near] @ v])
    own = np.isin(near, members)
    lo = uv[own].min(axis=0) - 4 * s.cell_m
    hi = uv[own].max(axis=0) + 4 * s.cell_m
    inside = np.all((uv >= lo) & (uv <= hi), axis=1)
    near, uv, own = near[inside], uv[inside], own[inside]
    ij = np.floor((uv - lo) / s.cell_m).astype(np.int64)
    w, h = (np.floor((hi - lo) / s.cell_m).astype(int) + 1).tolist()
    grow = max(1, int(round(s.max_gap_m / s.cell_m)))
    seen = np.zeros((h, w), np.uint8)
    seen[ij[own, 1], ij[own, 0]] = 1
    reach = cv2.dilate(seen, np.ones((2 * grow + 1, 2 * grow + 1), np.uint8))
    take = own | (reach[ij[:, 1], ij[:, 0]] > 0)
    near, ij = near[take], ij[take]
    cnt = np.zeros((h, w), np.float64)
    np.add.at(cnt, (ij[:, 1], ij[:, 0]), pools.counts[near])
    occ = (cnt >= s.min_cell_points).astype(np.uint8)
    k = (grow + 1) | 1  # closing with a k-cell square bridges gaps of up to k - 1 cells
    occ = cv2.morphologyEx(occ, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    ncomp, lab, box, _ = cv2.connectedComponentsWithStats(occ, connectivity=8)
    cell_lab = lab[ij[:, 1], ij[:, 0]]
    out = []
    for c in range(1, ncomp):
        sel = near[cell_lab == c]
        if sel.size == 0:
            continue
        x0, y0, bw, bh = box[c, :4]
        wts = pools.counts[sel]
        dist = pools.centres[sel] @ n - o
        out.append(
            Patch(
                normal=n,
                offset=o,
                u=u,
                v=v,
                lo=lo + np.array([x0, y0]) * s.cell_m,
                mask=(lab[y0 : y0 + bh, x0 : x0 + bw] == c).astype(np.uint8),
                points=int(wts.sum()),
                scans={pools.names[j]: int(x) for j, x in enumerate(np.bincount(pools.scan[sel], wts)) if x},
                colour=np.average(pools.colours[sel], axis=0, weights=wts),
                rms_m=float(np.sqrt(np.average(dist**2, weights=wts))),
            )
        )
    return out


def _face_the_scans(p: Patch, pools: Pools, cell_m: float) -> None:
    """Turn the patch to face the side its points' scans stood on, weighted by points. Turning round negates u and
    keeps v, so the grid only mirrors left to right."""
    c = p.normal * p.offset  # a point on the plane; only the side matters
    vote = sum(cnt * np.sign((pools.origins[pools.names.index(nm)] - c) @ p.normal) for nm, cnt in p.scans.items())
    if vote < 0:
        p.normal, p.offset, p.u = -p.normal, -p.offset, -p.u
        p.lo = np.array([-(p.lo[0] + p.mask.shape[1] * cell_m), p.lo[1]])
        p.mask = np.ascontiguousarray(p.mask[:, ::-1])


def _surface_kind(normal: np.ndarray, height: float, extent_up: float) -> str:
    """WALLS, FLOORS, CEILINGS or OBJECTS. height: the patch's middle above the nearest scan's floor."""
    nz = float(normal[2])
    if abs(nz) < np.sin(np.radians(15)):
        return "WALLS" if extent_up >= 1.5 else "OBJECTS"
    if nz > np.cos(np.radians(20)) and height < 0.3:
        return "FLOORS"
    if nz < -np.cos(np.radians(60)) and height > 1.8:
        return "CEILINGS"
    return "OBJECTS"


# --- outlines --------------------------------------------------------------------------------------------------------
def _area2(p: np.ndarray) -> float:
    """Signed area of a 2D ring (positive anticlockwise)."""
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(x @ np.roll(y, -1) - y @ np.roll(x, -1))


def _crosses_itself(r: np.ndarray) -> bool:
    """Whether any two non-neighbouring edges of a closed 2D ring cross."""
    a, b = r, np.roll(r, -1, axis=0)
    n = len(r)
    for i in range(n - 2):
        j = np.arange(i + 2, n - (1 if i == 0 else 0))
        if not j.size:
            continue
        c, d = a[j], b[j]

        def orient(p, q, x):
            return (q[..., 0] - p[..., 0]) * (x[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (x[..., 0] - p[..., 0])

        d1, d2 = orient(c, d, a[i]), orient(c, d, b[i])
        d3, d4 = orient(a[i], b[i], c), orient(a[i], b[i], d)
        if np.any((d1 * d2 < 0) & (d3 * d4 < 0)):
            return True
    return False


def outline(p: Patch, cell_m: float, detail: Detail) -> list[Polygon]:
    """The patch's polygons at this level of detail: each outer outline with the holes in it bigger than
    min_hole_m2, straightened to within simplify_m. Outlines run along the outer edge of the cells."""
    big = cv2.resize(p.mask, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)  # trace cell edges, not centres
    big = np.pad(big, 1)
    found, tree = cv2.findContours(big, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if tree is None:
        return []
    eps = detail.simplify_m / (cell_m / 2)

    def ring(c) -> np.ndarray | None:
        for e in (eps, eps / 2, eps / 4, 1.0):  # straightened less until the outline no longer crosses itself
            a = cv2.approxPolyDP(c, e, True).reshape(-1, 2).astype(float)
            if len(a) < 3:
                return None
            if not _crosses_itself(a):
                break
        uv = (a - 1 + 0.5) * (cell_m / 2) + p.lo  # pixel centres of the doubled grid; contours sit on edge cells
        return uv

    out = []
    for i, c in enumerate(found):
        if tree[0][i][3] != -1:
            continue
        o = ring(c)
        if o is None or abs(_area2(o)) < detail.min_area_m2:
            continue
        holes = []
        j = tree[0][i][2]
        while j != -1:
            hl = ring(found[j])
            if hl is not None and abs(_area2(hl)) >= detail.min_hole_m2:
                holes.append(hl if _area2(hl) < 0 else hl[::-1])
            j = tree[0][j][0]
        o = o if _area2(o) > 0 else o[::-1]
        out.append(Polygon(p, _to_3d(p, o), [_to_3d(p, hl) for hl in holes]))
    return out


def _to_3d(p: Patch, uv: np.ndarray) -> np.ndarray:
    return uv[:, :1] * p.u + uv[:, 1:2] * p.v + p.normal * p.offset


# --- no two polygons passing through each other ---------------------------------------------------------------------
def _side(poly: Polygon, other: Polygon) -> np.ndarray:
    """Signed distance of every vertex of poly from other's plane."""
    return np.concatenate(poly.rings) @ other.patch.normal - other.patch.offset


def _line_intervals(poly: Polygon, other: Polygon, x0: np.ndarray, d: np.ndarray) -> list[tuple[float, float]]:
    """Where other's plane cuts poly: intervals of t along the line x0 + t d."""
    ts = []
    for r in poly.rings:
        s = r @ other.patch.normal - other.patch.offset
        s2 = np.roll(s, -1)
        r2 = np.roll(r, -1, axis=0)
        cross = (s > 0) != (s2 > 0)
        f = s[cross] / (s[cross] - s2[cross])
        x = r[cross] + (r2[cross] - r[cross]) * f[:, None]
        ts += list((x - x0) @ d)
    ts.sort()
    return [(ts[i], ts[i + 1]) for i in range(0, len(ts) - 1, 2)]


def crossing(a: Polygon, b: Polygon, touch_m: float) -> float:
    """How far (metres along their meeting line) the interiors of a and b pass through each other; 0 when they only
    touch, lie apart or are parallel."""
    na, nb = a.patch.normal, b.patch.normal
    d = np.cross(na, nb)
    if np.linalg.norm(d) < 0.05:  # within 3 degrees of parallel: coplanar copies were merged when found
        return 0.0
    sa, sb = _side(a, b), _side(b, a)
    if not (sa.max() > touch_m and sa.min() < -touch_m and sb.max() > touch_m and sb.min() < -touch_m):
        return 0.0
    d /= np.linalg.norm(d)
    x0 = np.linalg.lstsq(np.array([na, nb, d]), np.array([a.patch.offset, b.patch.offset, 0.0]), rcond=None)[0]
    ia, ib = _line_intervals(a, b, x0, d), _line_intervals(b, a, x0, d)
    return sum(max(0.0, min(p1, q1) - max(p0, q0)) for p0, p1 in ia for q0, q1 in ib)


def _clip(poly: Polygon, other: Polygon, keep_positive: bool) -> Polygon | None:
    """poly with the part on one side of other's plane cut away (Sutherland-Hodgman on every ring)."""
    n, o = other.patch.normal, other.patch.offset
    sign = 1.0 if keep_positive else -1.0
    rings = []
    for r in poly.rings:
        s = sign * (r @ n - o)
        out = []
        for i in range(len(r)):
            j = (i + 1) % len(r)
            if s[i] >= 0:
                out.append(r[i])
            if (s[i] >= 0) != (s[j] >= 0):
                out.append(r[i] + (r[j] - r[i]) * (s[i] / (s[i] - s[j])))
        rings.append(np.array(out) if len(out) >= 3 else None)
    if rings[0] is None or abs(_area2(poly.to_2d(rings[0]))) < 1e-4:
        return None
    return Polygon(poly.patch, rings[0], [h for h in rings[1:] if h is not None and abs(_area2(poly.to_2d(h))) > 1e-4])


def _box(p: Polygon) -> np.ndarray:
    v = np.concatenate(p.rings)
    return np.concatenate([v.min(axis=0), v.max(axis=0)])


def _near(boxes: np.ndarray, i: int, tol: float) -> np.ndarray:
    """Indices after i whose boxes come within tol of box i."""
    b = boxes[i + 1 :]
    ok = np.all(b[:, :3] <= boxes[i, 3:] + tol, axis=1) & np.all(b[:, 3:] >= boxes[i, :3] - tol, axis=1)
    return np.flatnonzero(ok) + i + 1


def untangle(polys: list[Polygon], s: Settings, passes: int = 4) -> tuple[list[Polygon], dict]:
    """Cut polygons back where they pass through another: the one reaching less than shave_m through is shaved to
    the meeting line; when both reach further, the smaller is split in two along it. Returns the polygons and counts."""
    stats = {"shaved": 0, "split": 0}
    polys = list(polys)
    for _ in range(passes):
        changed = False
        boxes = np.array([_box(p) for p in polys]).reshape(-1, 6)
        i, again = 0, 0
        while i < len(polys):
            gone = redo = False
            todo = list(_near(boxes, i, s.touch_m))
            while todo:
                j = todo.pop(0)
                a, b = polys[i], polys[j]
                if crossing(a, b, s.touch_m) <= s.touch_m:
                    continue
                cut = None
                for k, (p, q) in enumerate(((a, b), (b, a))):
                    sd = _side(p, q)
                    shallow = min(sd.max(), -sd.min())
                    if shallow < s.shave_m and (cut is None or shallow < cut[2]):
                        cut = (k, bool(sd.max() > -sd.min()), shallow)
                if cut is not None:
                    idx, (p, q) = (i, (a, b)) if cut[0] == 0 else (j, (b, a))
                    pieces = [x for x in [_clip(p, q, cut[1])] if x is not None]
                    stats["shaved"] += 1
                else:
                    idx, (p, q) = (i, (a, b)) if a.area() <= b.area() else (j, (b, a))
                    pieces = [x for x in (_clip(p, q, True), _clip(p, q, False)) if x is not None]
                    stats["split"] += 1
                polys[idx : idx + 1] = pieces
                rows = np.array([_box(x) for x in pieces]).reshape(-1, 6)
                boxes = np.concatenate([boxes[:idx], rows, boxes[idx + 1 :]])
                changed = True
                if idx == i:
                    gone, redo = not pieces, bool(pieces)
                    break  # start this polygon over against everything after it
                shift = len(pieces) - 1
                todo = [t + shift if t > j else t for t in todo] + ([j] if pieces else [])
            if gone or (redo and again < 50):
                again = 0 if gone else again + 1
                continue
            i, again = i + 1, 0
        if not changed:
            break
    return polys, stats


def crossings(polys: list[Polygon], touch_m: float = 0.02) -> list[tuple[int, int, float]]:
    """Every pair of polygons whose interiors pass through each other, with how far along their meeting line."""
    boxes = np.array([_box(p) for p in polys]).reshape(-1, 6)
    out = []
    for i in range(len(polys)):
        for j in _near(boxes, i, touch_m):
            c = crossing(polys[i], polys[int(j)], touch_m)
            if c > touch_m:
                out.append((i, int(j), c))
    return out


# --- triangles, for OBJ and 3DFACE ----------------------------------------------------------------------------------
def _seg_cross(p1, p2, q1, q2) -> bool:
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    d1, d2 = orient(q1, q2, p1), orient(q1, q2, p2)
    d3, d4 = orient(p1, p2, q1), orient(p1, p2, q2)
    return (d1 * d2 < -1e-12) and (d3 * d4 < -1e-12)


def triangulate(outer: np.ndarray, holes: list[np.ndarray]) -> tuple[np.ndarray, list[tuple[int, int, int]]]:
    """Ear clipping of a 2D polygon with holes (outer anticlockwise, holes clockwise), each hole joined to the outline
    by a bridge to its nearest visible vertex. Returns (vertices, triangles as index triples)."""
    pts = [np.asarray(outer, float)] + [np.asarray(h, float) for h in holes]
    starts = np.cumsum([0] + [len(r) for r in pts])
    allp = np.concatenate(pts)
    ring = list(range(len(pts[0])))
    order = sorted(range(1, len(pts)), key=lambda k: -pts[k][:, 0].max())
    for k in order:
        h = list(range(starts[k], starts[k + 1]))
        m = h[int(np.argmax(allp[h, 0]))]
        edges = [(ring[i], ring[(i + 1) % len(ring)]) for i in range(len(ring))]
        for k2 in order:
            r2 = list(range(starts[k2], starts[k2 + 1]))
            edges += [(r2[i], r2[(i + 1) % len(r2)]) for i in range(len(r2))]
        best = None
        for pos in np.argsort(np.linalg.norm(allp[ring] - allp[m], axis=1)):
            c = ring[pos]
            if not any(_seg_cross(allp[m], allp[c], allp[e0], allp[e1]) for e0, e1 in edges if m not in (e0, e1)):
                best = int(pos)
                break
        if best is None:
            continue
        i0 = h.index(m)
        loop = h[i0:] + h[:i0] + [m]
        ring = ring[: best + 1] + loop + ring[best:]
    tris = []
    while len(ring) > 3:
        P = allp[ring]
        A, B, C = np.roll(P, 1, axis=0), P, np.roll(P, -1, axis=0)
        turn = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])
        flat = np.flatnonzero(np.abs(turn) < 1e-10)
        if flat.size:  # no area: a straight run or a bridge's turn, drop the vertex
            ring.pop(int(flat[0]))
            continue
        for i in np.flatnonzero(turn > 0):
            pa, pb, pc = A[i], B[i], C[i]
            q = P[~(np.all(P == pa, axis=1) | np.all(P == pb, axis=1) | np.all(P == pc, axis=1))]
            d1 = (pb[0] - pa[0]) * (q[:, 1] - pa[1]) - (pb[1] - pa[1]) * (q[:, 0] - pa[0])
            d2 = (pc[0] - pb[0]) * (q[:, 1] - pb[1]) - (pc[1] - pb[1]) * (q[:, 0] - pb[0])
            d3 = (pa[0] - pc[0]) * (q[:, 1] - pc[1]) - (pa[1] - pc[1]) * (q[:, 0] - pc[0])
            if not np.any((d1 >= 0) & (d2 >= 0) & (d3 >= 0)):
                tris.append((ring[i - 1], ring[i], ring[(i + 1) % len(ring)]))
                ring.pop(int(i))
                break
        else:
            break  # no ear left: the rest of a ring that crosses itself is left out
    if len(ring) == 3:
        pa, pb, pc = allp[ring]
        if (pb[0] - pa[0]) * (pc[1] - pa[1]) - (pb[1] - pa[1]) * (pc[0] - pa[0]) > 1e-10:
            tris.append(tuple(ring))
    return allp, tris


def mesh(poly: Polygon) -> tuple[np.ndarray, list[tuple[int, int, int]]]:
    """The polygon as 3D triangles wound anticlockwise seen from the side it faces (worked out once)."""
    if "mesh" not in poly.cache:
        uv, tris = triangulate(poly.to_2d(poly.outer), [poly.to_2d(h) for h in poly.holes])
        poly.cache["mesh"] = (_to_3d(poly.patch, uv), tris)
    return poly.cache["mesh"]


# --- the whole run ---------------------------------------------------------------------------------------------------
def venue_parts(scans, placements, exclusions, progress=None, should_cancel=None):
    """(parts, floors) for find_patches from every placed scan at full resolution, export removals cut. A scan's
    origin, placed, is where it stood."""
    parts, floors = [], []
    for i, scan in enumerate(scans):
        if scan.name not in placements:
            continue
        if should_cancel and should_cancel():
            raise CancelledError(f"cancelled after reading {i}/{len(scans)} scan(s)")
        if progress:
            progress("placing scans", f"{i + 1}/{len(scans)}: {scan.name}")
        sc = filter_scan(scan, exclusions) if exclusions else scan
        p = placements[scan.name]
        m = p.matrix()
        world = (sc.points @ m[:3, :3].T + m[:3, 3]).astype(np.float32)
        parts.append((scan.name, world, point_colours(sc), m[:3, 3].copy()))
        floors.append((p.tx, p.ty, p.tz))
    return parts, floors


def find_patches(
    parts: list[tuple[str, np.ndarray, np.ndarray, np.ndarray]],
    s: Settings | None = None,
    floors: list[tuple[float, float, float]] | None = None,
    progress: Callable[[str, str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[list[Patch], Found]:
    """Every flat surface patch in the placed scans. parts: (scan name, venue points, colours 0..1, where the scan
    stood) per scan, every point. floors: (x, y, floor height) per scan, to tell floors and ceilings from tabletops."""
    import time

    s = s or Settings()
    found = Found()
    t0 = time.monotonic()

    def step(name: str, detail: str = "") -> None:
        if should_cancel and should_cancel():
            raise CancelledError(f"cancelled while {name}")
        if progress:
            progress(name, detail)

    pools = pool_points(parts, s.voxel_m, s.normal_k, step)
    found.points, found.pools = int(pools.counts.sum()), len(pools.counts)
    step("dropping strays", f"{found.pools:,} pools")
    dist, _ = cKDTree(pools.centres).query(pools.centres, k=5, distance_upper_bound=s.isolated_m)
    keep = np.isfinite(dist[:, 4])
    found.stray_pools, found.stray_points = int((~keep).sum()), int(pools.counts[~keep].sum())
    del dist
    flat_idx = np.flatnonzero(keep & (pools.spread < s.max_spread))
    found.flat_pools = int(flat_idx.size)
    found.seconds["pool"] = round(time.monotonic() - t0, 1)
    normals = pools.normals
    planes = find_planes(pools.centres[flat_idx], normals[flat_idx], pools.counts[flat_idx], s, progress=step)
    found.planes = len(planes)
    found.seconds["planes"] = round(time.monotonic() - t0, 1)
    patches = []
    for k, (n, o, members) in enumerate(planes):
        if k % 10 == 0:
            step("outlining surfaces", f"plane {k + 1}/{len(planes)}")
        for p in _patches_on_plane(n, o, flat_idx[members], pools, keep, s):
            if p.rms_m > s.max_rms_m:
                found.patches_too_rough += 1
                continue
            _face_the_scans(p, pools, s.cell_m)
            ys, xs = np.nonzero(p.mask)
            mid_uv = p.lo + (np.array([xs.mean(), ys.mean()]) + 0.5) * s.cell_m
            mid = _to_3d(p, mid_uv[None])[0]
            extent_up = (ys.max() - ys.min() + 1) * s.cell_m * abs(float(p.v[2]))
            p.kind = _surface_kind(p.normal, float(mid[2] - _floor_under(mid, floors)), extent_up)
            patches.append(p)
    found.patches = len(patches)
    found.seconds["patches"] = round(time.monotonic() - t0, 1)
    return patches, found


def _floor_under(xyz: np.ndarray, floors: list[tuple[float, float, float]] | None) -> float:
    """The floor height of the nearest scan (in plan) whose floor is not above this point; 0 without scans."""
    if not floors:
        return 0.0
    f = np.array(floors, float)
    below = f[f[:, 2] <= xyz[2] + 0.3]
    f = below if len(below) else f
    return float(f[int(np.argmin(np.linalg.norm(f[:, :2] - xyz[:2], axis=1))), 2])


def polygons(patches: list[Patch], detail: Detail, s: Settings | None = None) -> tuple[list[Polygon], dict]:
    """The polygons at one level of detail, untangled so none cross."""
    s = s or Settings()
    polys = [q for p in patches for q in outline(p, s.cell_m, detail) if q.width() >= s.min_width_m]
    polys, stats = untangle(polys, s)
    polys = [q for q in polys if q.area() >= detail.min_area_m2 / 4 and q.width() >= s.min_width_m]
    return polys, stats


# --- writing ---------------------------------------------------------------------------------------------------------
def _material(c: np.ndarray) -> tuple[str, np.ndarray]:
    """Colours grouped in 16 steps per channel, so similar surfaces share one material."""
    q = np.clip(np.round(np.asarray(c) * 15), 0, 15).astype(int)
    return "c_" + "".join(f"{x:x}" for x in q), q / 15.0


def obj_text(polys: list[Polygon], mtl_name: str) -> tuple[str, str]:
    """(OBJ, MTL) text: one object per polygon, grouped by layer, one material per colour group."""
    obj = [f"mtllib {mtl_name}", "# metres, z up, same origin as the plan view"]
    mats = {}
    base, vn = 1, 0
    for k, p in enumerate(polys, start=1):
        verts, tris = mesh(p)
        if not tris:
            continue
        name, rgb = _material(p.patch.colour)
        mats[name] = rgb
        vn += 1
        obj += [f"o {p.patch.kind.lower()}_{k:04d}", f"g {p.patch.kind}", f"usemtl {name}"]
        obj += [f"v {x:.4f} {y:.4f} {z:.4f}" for x, y, z in verts]
        obj.append("vn {:.5f} {:.5f} {:.5f}".format(*p.patch.normal))
        obj += [f"f {a + base}//{vn} {b + base}//{vn} {c + base}//{vn}" for a, b, c in tris]
        base += len(verts)
    mtl = []
    for name, (r, g, b) in sorted(mats.items()):
        mtl += [f"newmtl {name}", f"Kd {r:.3f} {g:.3f} {b:.3f}", "Ka 0 0 0", "d 1", "illum 1", ""]
    return "\n".join(obj) + "\n", "\n".join(mtl)


def dxf_text(polys: list[Polygon]) -> str:
    """Each polygon as 3DFACE triangles on WALLS, FLOORS, CEILINGS or OBJECTS."""
    dxf = DxfWriter(LAYERS)
    for p in polys:
        verts, tris = mesh(p)
        for a, b, c in tris:
            dxf.face3d(verts[[a, b, c]], p.patch.kind)
    return dxf.text()


def preview_png(polys: list[Polygon], colours: list | None = None, px: int = 1600, ceilings: bool = False) -> bytes:
    """A view from above one corner (ceilings left out unless asked), each polygon filled with its own colour."""
    shown = [(i, p) for i, p in enumerate(polys) if ceilings or p.patch.kind != "CEILINGS"]
    if not shown:
        return b""
    view = np.array([1.0, 1.0, 1.2]) / np.linalg.norm([1.0, 1.0, 1.2])
    right = np.cross(UP, view)
    right /= np.linalg.norm(right)
    up = np.cross(view, right)
    allv = np.concatenate([p.outer for _, p in shown])
    xy = np.column_stack([allv @ right, allv @ up])
    lo, hi = xy.min(axis=0), xy.max(axis=0)
    scale = (px - 40) / max(float((hi - lo).max()), 1e-6)
    size = np.ceil((hi - lo) * scale).astype(int) + 40
    img = np.full((size[1], size[0], 3), 24, np.uint8)
    depth = np.full((size[1], size[0]), np.inf)
    for i, p in shown:
        verts, tt = mesh(p)
        col = colours[i] if colours is not None else tuple(int(255 * x) for x in p.patch.colour[::-1])
        col = np.array(col, float) * (0.55 + 0.45 * abs(float(p.patch.normal @ view)))
        q = np.column_stack([(verts @ right - lo[0]) * scale + 20, size[1] - 20 - (verts @ up - lo[1]) * scale])
        z = -(verts @ view)  # smaller is nearer
        for a, b, c in tt:  # a depth buffer, so big faces never paint over nearer small ones
            x0, y0 = np.floor(q[[a, b, c]].min(axis=0)).astype(int)
            x1, y1 = np.ceil(q[[a, b, c]].max(axis=0)).astype(int)
            xs, ys = np.meshgrid(
                np.arange(max(x0, 0), min(x1, size[0] - 1) + 1), np.arange(max(y0, 0), min(y1, size[1] - 1) + 1)
            )
            pa, pb, pc = q[a], q[b], q[c]
            den = (pb[1] - pc[1]) * (pa[0] - pc[0]) + (pc[0] - pb[0]) * (pa[1] - pc[1])
            if abs(den) < 1e-9 or xs.size == 0:
                continue
            w1 = ((pb[1] - pc[1]) * (xs - pc[0]) + (pc[0] - pb[0]) * (ys - pc[1])) / den
            w2 = ((pc[1] - pa[1]) * (xs - pc[0]) + (pa[0] - pc[0]) * (ys - pc[1])) / den
            w3 = 1 - w1 - w2
            inside = (w1 >= -1e-6) & (w2 >= -1e-6) & (w3 >= -1e-6)
            zz = w1 * z[a] + w2 * z[b] + w3 * z[c]
            win = inside & (zz < depth[ys, xs])
            depth[ys[win], xs[win]] = zz[win]
            img[ys[win], xs[win]] = col
    ok, png = cv2.imencode(".png", img)
    return png.tobytes() if ok else b""


def write_surfaces(levels: dict[str, list[Polygon]], found: Found, folder: str, stem: str) -> dict:
    """<stem>_<level>.obj/.mtl, <stem>_<level>.dxf and <stem>_<level>.png per level, and <stem>.json with every
    polygon's layer, area, points and scans."""
    info: dict = {"files": []}
    rows = {}
    for level, polys in levels.items():
        base = f"{stem}_{level}"
        obj, mtl = obj_text(polys, base + ".mtl")
        write_text_atomic(os.path.join(folder, base + ".obj"), obj)
        write_text_atomic(os.path.join(folder, base + ".mtl"), mtl)
        write_text_atomic(os.path.join(folder, base + ".dxf"), dxf_text(polys), encoding="ascii", newline="\r\n")
        png = preview_png(polys)
        if png:
            write_bytes_atomic(os.path.join(folder, base + ".png"), png)
        info["files"] += [base + ext for ext in (".obj", ".mtl", ".dxf")] + ([base + ".png"] if png else [])
        info[f"{level}_obj"] = os.path.join(folder, base + ".obj")
        info[f"n_{level}"] = len(polys)
        rows[level] = [
            {
                "layer": p.patch.kind,
                "area_m2": round(p.area(), 3),
                "points": p.patch.points,
                "scans": p.patch.scans,
                "colour": [round(float(c), 3) for c in p.patch.colour],
                "flatness_mm": round(p.patch.rms_m * 1000, 1),
            }
            for p in polys
        ]
    summary = {k: v for k, v in found.__dict__.items()}
    write_json_atomic(
        os.path.join(folder, stem + ".json"),
        {"units": "metres, z up, same origin as the plan view", "found": summary, "polygons": rows},
        indent=1,
    )
    info["found"] = summary
    return info
