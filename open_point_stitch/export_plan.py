"""The plan-view drawing: a horizontal cut through the placed scans at full resolution, traced into outlines and
written as a DXF to draw over. Units are metres."""

from __future__ import annotations

import logging
import os
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from types import SimpleNamespace
from collections.abc import Callable

import cv2
import numpy as np

from .exclusions import filter_scan
from .lib.dxf import DxfWriter
from .lib.files import write_bytes_atomic, write_drawing, write_json_atomic, write_text_atomic
from .layers import DEFAULT_LAYER
from .lib.splat import SplatGrid, png_rgba
from .find_edges import normals_and_spread
from .ml.clutter import CEILING_BAND_M, FLOOR_BAND_M, UPRIGHT_NZ, WALL_CELL_M, WALL_MIN_SPAN_M, WALL_REACH_M
from .point_labels import ceiling_height
from .placement import Exclusion, Placement, label_points
from .pts_file import Scan

log = logging.getLogger(__name__)

CELL_M = 0.02  # raster cell: the finest detail the outlines can show
MIN_POINTS_PER_CELL = 2  # a cell needs this many points in the cut before it counts as something there
CLOSE_CELLS = 2  # gaps this small (cells) are bridged so a wall is one shape
SIMPLIFY_M = 0.02  # outlines are straightened to within this
MIN_SHAPE_M = 0.30  # shapes smaller than this in both directions are specks, not architecture
MAX_CELLS = 60_000_000  # past this the cell grows rather than the raster
DEFAULT_ABOVE_FLOOR_M = (1.0, 1.6)
CLUTTER_BANDS = (
    ("CLUTTER_LOW", 0.10, 1.0),
    ("CLUTTER_MID", 1.0, 2.0),
    ("CLUTTER_HIGH", 2.0, 99.0),
)  # m above the floor
MIN_CLUTTER_M = 0.15  # clutter shapes smaller than this in both directions are specks


@dataclass
class PlanCut:
    polylines: list[np.ndarray] = field(default_factory=list)  # closed outlines, (n, 2) world metres
    footprints: list[np.ndarray] = field(default_factory=list)  # each scan's rough floor outline, world metres
    labels: list[tuple[str, float, float]] = field(default_factory=list)
    preview: np.ndarray | None = None  # uint8 image of the cut
    z_lo: float = 0.0
    z_hi: float = 0.0
    cell_m: float = CELL_M
    bounds: tuple = (0.0, 0.0, 0.0, 0.0)
    points_in_cut: int = 0
    scans_used: int = 0
    landmarks: list = field(default_factory=list)  # placement.LandmarkBox, named in review
    split: bool = False  # polylines are structure only, and the rest is in clutter
    clutter: dict[str, list[np.ndarray]] = field(default_factory=dict)  # layer name -> closed outlines
    tapes: list[tuple[float, float, float, float, str]] = field(default_factory=list)  # x1, y1, x2, y2, label
    flats: list[tuple[str, np.ndarray, str]] = field(default_factory=list)  # FLOORS or CEILINGS, outline (n, 2), label
    underlay: tuple | None = None  # (x0, y0, x1, y1, file names): where the colour pictures go, on UNDERLAY
    faces: list[dict] = field(default_factory=list)  # wall_checks.wall_faces
    openings: list[dict] = field(default_factory=list)  # merge_openings
    layer_bands: dict[str, tuple[float, float]] = field(default_factory=dict)  # each layer's own band


def default_band(placements: dict[str, Placement]) -> tuple[float, float]:
    """1.0 to 1.6 m above the typical scan's floor, in the workspace's world height."""
    floors = [p.tz for p in placements.values()]
    base = float(np.median(floors)) if floors else 0.0
    return base + DEFAULT_ABOVE_FLOOR_M[0], base + DEFAULT_ABOVE_FLOOR_M[1]


def layer_bands(placements: dict[str, Placement], layer_of: dict[str, str]) -> dict[str, tuple[float, float]]:
    """Each layer's own default_band, so every floor is cut at the same height above itself."""
    of = {n: layer_of.get(n, DEFAULT_LAYER) for n in placements}
    return {ly: default_band({n: p for n, p in placements.items() if of[n] == ly}) for ly in sorted(set(of.values()))}


def point_features(scan: Scan, placement: Placement) -> SimpleNamespace:
    """Every point of a scan in world metres, with its height above the scan's floor and the two structure tests."""
    pts = np.asarray(scan.points, dtype=float)
    height = pts[:, 2] - np.percentile(pts[:, 2], 0.5)
    levelled = np.column_stack([pts[:, :2], height])
    normals, _ = normals_and_spread(levelled)
    ceiling = ceiling_height(levelled)
    m = placement.matrix()
    return SimpleNamespace(
        world=(pts @ m[:3, :3].T + m[:3, 3]).astype(np.float32),
        height=height.astype(np.float32),
        upright=np.abs(normals[:, 2]) < UPRIGHT_NZ,
        shell=(height < FLOOR_BAND_M) | (height > ceiling - CEILING_BAND_M),
        ceiling=float(ceiling),
    )


def structure_flags(feats: list[SimpleNamespace]) -> list[np.ndarray]:
    """Per scan, True for floor, ceiling and wall points. A wall is judged per plan cell over every scan together,
    so a wall one scan sees only partly is completed by the others."""
    keys = np.floor(np.concatenate([f.world[:, :2] for f in feats]) / WALL_CELL_M).astype(np.int64)
    _, inv = np.unique(keys, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    height = np.concatenate([f.height for f in feats])
    upright = np.concatenate([f.upright for f in feats])
    lo = np.full(inv.max() + 1, np.inf)
    hi = np.full(inv.max() + 1, -np.inf)
    np.minimum.at(lo, inv[upright], height[upright])
    np.maximum.at(hi, inv[upright], height[upright])
    ceiling = float(np.median([f.ceiling for f in feats]))
    tall = (hi - lo >= WALL_MIN_SPAN_M) | ((lo <= WALL_REACH_M) & (hi >= ceiling - WALL_REACH_M))
    flags = np.concatenate([f.shell for f in feats]) | tall[inv]
    return np.split(flags, np.cumsum([len(f.height) for f in feats])[:-1])


def in_crop(xy: np.ndarray, crop: tuple | None) -> np.ndarray:
    if crop is None:
        return np.ones(len(xy), bool)
    return (xy[:, 0] >= crop[0]) & (xy[:, 0] <= crop[1]) & (xy[:, 1] >= crop[2]) & (xy[:, 1] <= crop[3])


def cut_points(
    scan: Scan,
    placement: Placement,
    z_lo: float,
    z_hi: float,
    crop: tuple | None = None,
) -> np.ndarray:
    """The scan's points inside the band, as world x, y. Every point is considered, none are thinned."""
    m = placement.matrix()
    world = scan.points @ m[:3, :3].T + m[:3, 3]
    keep = (world[:, 2] >= z_lo) & (world[:, 2] <= z_hi)
    if crop is not None:
        x_lo, x_hi, y_lo, y_hi = crop
        keep &= (world[:, 0] >= x_lo) & (world[:, 0] <= x_hi) & (world[:, 1] >= y_lo) & (world[:, 1] <= y_hi)
    return world[keep, :2].astype(np.float32)


def trace_outlines(
    xy: np.ndarray,
    cell_m: float = CELL_M,
    min_points: int = MIN_POINTS_PER_CELL,
    close_cells: int = CLOSE_CELLS,
    simplify_m: float = SIMPLIFY_M,
    min_shape_m: float = MIN_SHAPE_M,
):
    """Raster the cut points, bridge tiny gaps, trace every shape's outline and straighten it.
    Returns (outlines in world metres, preview image, bounds, the cell size actually used)."""
    if len(xy) == 0:
        return [], np.zeros((1, 1), np.uint8), (0.0, 0.0, 0.0, 0.0), cell_m
    lo = xy.min(axis=0) - 0.2
    hi = xy.max(axis=0) + 0.2
    while ((hi - lo) / cell_m).prod() > MAX_CELLS:
        cell_m *= 1.5
    w, h = (np.ceil((hi - lo) / cell_m)).astype(int) + 1
    ix = np.clip(((xy[:, 0] - lo[0]) / cell_m).astype(np.int64), 0, w - 1)
    iy = np.clip(((xy[:, 1] - lo[1]) / cell_m).astype(np.int64), 0, h - 1)
    counts = np.bincount(iy * w + ix, minlength=w * h).reshape(h, w)
    occupied = (counts >= min_points).astype(np.uint8)
    if close_cells > 0:
        occupied = cv2.morphologyEx(occupied, cv2.MORPH_CLOSE, np.ones((close_cells * 2 + 1,) * 2, np.uint8))
    found, _ = cv2.findContours(occupied, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    outlines = []
    for c in found:
        c = cv2.approxPolyDP(c, max(simplify_m / cell_m, 0.75), True)[:, 0, :].astype(float)
        if len(c) < 3:
            continue
        world = np.column_stack([lo[0] + (c[:, 0] + 0.5) * cell_m, lo[1] + (c[:, 1] + 0.5) * cell_m])
        if max(np.ptp(world[:, 0]), np.ptp(world[:, 1])) >= min_shape_m:
            outlines.append(world)
    return outlines, occupied * 255, (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])), cell_m


def plan_cut(
    scans: list[Scan],
    placements: dict[str, Placement],
    exclusions: list[Exclusion],
    z_lo: float,
    z_hi: float,
    crop: tuple | None = None,
    progress_cb=None,
    should_cancel: Callable[[], bool] | None = None,
    split_clutter: bool = False,
    scan_bands: dict[str, tuple[float, float]] | None = None,
    layer_of: dict[str, str] | None = None,
) -> PlanCut:
    """The whole cut: every placed scan, at full resolution, through the placement the workspace draws.
    `should_cancel`, if given, is checked once per scan - the loop below reads every one at full
    resolution, which is where a large plan export actually spends its time. scan_bands, if given, is each scan's
    own (z_lo, z_hi) in place of the shared one; layer_of, if given, keeps walls judged within each layer."""
    band_of = lambda name: (scan_bands or {}).get(name, (z_lo, z_hi))  # noqa: E731
    parts = []
    used: list[tuple[Scan, Placement]] = []
    result = PlanCut(z_lo=z_lo, z_hi=z_hi, split=split_clutter)
    for i, scan in enumerate(scans):
        if scan.name not in placements:
            continue
        if should_cancel and should_cancel():
            raise CancelledError(f"cancelled after cutting {i}/{len(scans)} scan(s)")
        if progress_cb:
            progress_cb("cutting", f"{i + 1}/{len(scans)}: {scan.name}")
        s = filter_scan(scan, exclusions) if exclusions else scan
        p = placements[scan.name]
        if split_clutter:
            used.append((s, p))
        else:
            xy = cut_points(s, p, *band_of(scan.name), crop)
            if len(xy):
                parts.append(xy)
                result.scans_used += 1
        result.labels.append((scan.name, p.tx, p.ty))
    clutter_parts: dict[str, list[np.ndarray]] = {name: [] for name, _, _ in CLUTTER_BANDS}
    if split_clutter and used:
        feats = []
        for i, (s, p) in enumerate(used):
            if should_cancel and should_cancel():
                raise CancelledError(f"cancelled after sorting {i}/{len(used)} scan(s)")
            if progress_cb:
                progress_cb("sorting", f"structure from clutter, {i + 1}/{len(used)}: {s.name}")
            feats.append(point_features(s, p))
        flags = [None] * len(feats)
        for ly in sorted({(layer_of or {}).get(s.name, DEFAULT_LAYER) for s, _ in used}):
            idx = [k for k, (s, _) in enumerate(used) if (layer_of or {}).get(s.name, DEFAULT_LAYER) == ly]
            for k, f in zip(idx, structure_flags([feats[k] for k in idx]), strict=True):
                flags[k] = f
        for (s, _), f, structure in zip(used, feats, flags, strict=True):
            xy = f.world[:, :2]
            inside = in_crop(xy, crop)
            z0, z1 = band_of(s.name)
            band = structure & inside & (f.world[:, 2] >= z0) & (f.world[:, 2] <= z1)
            if band.any():
                parts.append(xy[band])
                result.scans_used += 1
            for name, lo, hi in CLUTTER_BANDS:
                clutter_parts[name].append(xy[~structure & inside & (f.height >= lo) & (f.height < hi)])
        del feats
    xy_all = np.concatenate(parts) if parts else np.zeros((0, 2), np.float32)
    result.points_in_cut = int(len(xy_all))
    if progress_cb:
        progress_cb("tracing", f"{len(xy_all):,} points in the cut")
    result.polylines, result.preview, result.bounds, result.cell_m = trace_outlines(xy_all)
    for name, found in clutter_parts.items():
        xy = np.concatenate(found) if found else np.zeros((0, 2), np.float32)
        result.clutter[name] = trace_outlines(xy, min_shape_m=MIN_CLUTTER_M)[0]
    return result


def footprints_from_payloads(payloads: dict[str, dict], placements: dict[str, Placement]) -> list[np.ndarray]:
    """Each scan's rough floor outline (already found for the workspace), placed like the scan itself."""
    out = []
    for name, payload in payloads.items():
        p = placements.get(name)
        if p is None:
            continue
        for poly in payload.get("outline", []):
            pts = np.asarray(poly, dtype=float).reshape(-1, 2)
            out.append(p.pose.place(np.column_stack([pts, np.zeros(len(pts))]))[:, :2])
    return out


# --- soft colour pictures to trace over (underlays) ------------------------------------------------------------
UNDERLAY_FLOOR_BAND_M = (-0.10, 0.50)  # m above each scan's floor: the floor and what stands on it
UNDERLAY_SOFT_TOP_M = 0.15  # all-heights picture: a point this much lower counts e times less, so tops show
WALL_BAND_M = 0.06  # points this close to a wall's plane are drawn on its picture
WALL_NUDGE_M = 0.005  # each face's quad sits this far out on its own side, so two faces of a wall never touch
MIN_FACE_POINTS = 500
SAME_FACE_M, SAME_FACE_DEG = 0.15, 3.0  # two faces this close and this parallel, seen one way, are one


@dataclass
class UnderlaySettings:
    px_per_m: float = 100.0
    blur_m: float = 0.02
    clip_m: float = 2.0  # all-heights picture: points higher than this above the floor are left out
    transparent: bool = True


@dataclass
class WallFace:
    """One side of a wall, as seen from that side: u runs to the viewer's right, v is height."""

    wall: object  # export_3d.Surface
    side: int  # +1 or -1: which way along wall.normal the viewer stands
    right: np.ndarray
    grid: object  # lib.splat.SplatGrid
    points: int = 0
    scans: set = field(default_factory=set)


def point_colours(scan: Scan) -> np.ndarray:
    """Each point's colour in 0..1; grey from intensity where the scan has no colour, mid grey with neither."""
    if scan.colors is not None:
        return np.asarray(scan.colors, np.float32)
    if scan.intensity is not None and np.ptp(scan.intensity) > 0:
        i = scan.intensity.astype(np.float32)
        g = (i - i.min()) / np.ptp(i)
        return np.repeat(g[:, None], 3, axis=1)
    return np.full((scan.n_points, 3), 0.5, np.float32)


def _scan_xy_box(scan: Scan, placement: Placement) -> np.ndarray:
    """The plan corners of the scan's bounding box, placed: a cheap outer bound for sizing the picture."""
    lo, hi = scan.bounds()
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    m = placement.matrix()
    return (corners @ m[:3, :3].T + m[:3, 3])[:, :2]


def underlays(
    scans: list[Scan],
    placements: dict[str, Placement],
    exclusions: list[Exclusion],
    walls: list,
    settings: UnderlaySettings,
    crop: tuple | None = None,
    progress_cb=None,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[dict, list[WallFace]]:
    """Two plan pictures ({"floor": grid, "all": grid}, the same pixel grid) and one picture per wall face that has
    points, from every point of every placed scan. Each wall gets one face, seen from the side most of its points' scans
    started on (a scan's origin is where it stood)."""
    placed = [s for s in scans if s.name in placements]
    if not placed:
        return {}, []
    box = np.concatenate([_scan_xy_box(s, placements[s.name]) for s in placed])
    lo, hi = box.min(axis=0), box.max(axis=0)
    if crop is not None:
        lo, hi = np.maximum(lo, [crop[0], crop[2]]), np.minimum(hi, [crop[1], crop[3]])
    plan = {key: SplatGrid(tuple(lo), tuple(hi), settings.px_per_m) for key in ("floor", "all")}
    up = np.array([0.0, 0.0, 1.0])
    faces = []
    for wall in walls:  # built seen from +normal; flipped at the end if the scans stood behind
        right = np.cross(-np.asarray(wall.normal, float), up)
        right /= np.linalg.norm(right)
        quad = wall.outlines[0]
        u, z = quad @ right, quad[:, 2]
        faces.append(WallFace(wall, 1, right, SplatGrid((u.min(), z.min()), (u.max(), z.max()), settings.px_per_m)))
    votes = np.zeros(len(faces))
    for i, scan in enumerate(placed):
        if should_cancel and should_cancel():
            raise CancelledError(f"cancelled after drawing {i}/{len(placed)} scan(s)")
        if progress_cb:
            progress_cb("colour pictures", f"{i + 1}/{len(placed)}: {scan.name}")
        s = filter_scan(scan, exclusions) if exclusions else scan
        m = placements[scan.name].matrix()
        world = s.points @ m[:3, :3].T + m[:3, 3]
        height = world[:, 2] - np.percentile(world[:, 2], 0.5)
        rgb = point_colours(s)
        band = (height >= UNDERLAY_FLOOR_BAND_M[0]) & (height <= UNDERLAY_FLOOR_BAND_M[1])
        plan["floor"].add(world[band, :2], rgb[band])
        below = (height >= UNDERLAY_FLOOR_BAND_M[0]) & (height <= settings.clip_m)
        top = float(height[below].max()) if below.any() else 0.0  # weights relative to this, so none underflow
        weight = np.exp((height[below] - top) / UNDERLAY_SOFT_TOP_M)
        plan["all"].add(world[below, :2], rgb[below], weight)
        stood = m[:2, 3]  # where the scan's own origin lands: where it stood
        for k, face in enumerate(faces):
            n = np.asarray(face.wall.normal, float)
            near = np.abs(world @ n - face.wall.offset) <= WALL_BAND_M
            if near.sum() < MIN_FACE_POINTS:
                continue
            got = face.grid.add(np.column_stack([world[near] @ face.right, world[near, 2]]), rgb[near])
            if got:
                face.points += got
                face.scans.add(scan.name)
                votes[k] += got * (1 if float(stood @ n[:2]) >= face.wall.offset else -1)
        del world, height, rgb
    for face, vote in zip(faces, votes, strict=True):
        if vote < 0:
            face.side, face.right = -1, -face.right
            face.grid.mirror()
    return plan, distinct_faces([f for f in faces if f.points >= MIN_FACE_POINTS])


def distinct_faces(faces: list[WallFace]) -> list[WallFace]:
    """One picture per face: a face seen from the same side as a better-covered one, on nearly its plane (scans' copies
    of a wall can sit a few centimetres apart) and overlapping at least half its length, is dropped."""
    kept = []
    order = {id(f): i for i, f in enumerate(faces)}
    for face in sorted(faces, key=lambda f: -f.points):
        n = face.side * np.asarray(
            face.wall.normal, float
        )  # toward the viewer: walls' own normals may point either way
        u0, _, u1, _ = face.grid.extent
        for other in kept:
            m = other.side * np.asarray(other.wall.normal, float)
            if float(n @ m) < np.cos(np.radians(SAME_FACE_DEG)):
                continue
            if abs(float(face.wall.outlines[0].mean(axis=0) @ m) - other.side * other.wall.offset) > SAME_FACE_M:
                continue
            o0, _, o1, _ = other.grid.extent  # both measured along the same right-hand direction
            if min(u1, o1) - max(u0, o0) >= 0.5 * min(u1 - u0, o1 - o0):
                break
        else:
            kept.append(face)
    return sorted(kept, key=lambda f: order[id(f)])


def _face_corners(face: WallFace) -> np.ndarray:
    """The face picture's four corners in the venue, bottom-left, bottom-right, top-right, top-left as seen."""
    u0, v0, u1, v1 = face.grid.extent
    n = np.asarray(face.wall.normal, float)
    base = n * (face.wall.offset + face.side * WALL_NUDGE_M)
    return np.array(
        [base + face.right * u + np.array([0.0, 0.0, v]) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
    )


def write_underlays(
    plan: dict, faces: list[WallFace], folder: str, stem: str, settings: UnderlaySettings
) -> tuple[dict, tuple | None]:
    """Plan pictures as <stem>_underlay_<key>.png, each with a world file (.pgw) placing it in metres; wall pictures in
    <stem>_walls/, plus <stem>_walls.obj/.mtl (one picture-mapped quad per face) and <stem>_walls.json (corners).
    Returns (what was written, the plan frame for the DXF's UNDERLAY layer, or None)."""
    info: dict = {"plan_underlays": [], "wall_underlays": 0}
    frame = None
    names = []
    for key, grid in plan.items():
        if grid.empty:
            continue
        name = f"{stem}_underlay_{key}.png"
        write_bytes_atomic(os.path.join(folder, name), png_rgba(grid.image(settings.blur_m, settings.transparent)))
        write_text_atomic(os.path.join(folder, name[:-4] + ".pgw"), grid.world_file())
        names.append(name)
        info["plan_underlays"].append(os.path.join(folder, name))
        info["underlay_px_m"] = round(grid.px, 5)
        info["underlay_size_px"] = [grid.w, grid.h]
        frame = (*grid.extent, names)
    if not faces:
        return info, frame
    sub = f"{stem}_walls"
    os.makedirs(os.path.join(folder, sub), exist_ok=True)
    obj = [f"mtllib {sub}.mtl"]
    mtl, rows = [], []
    for k, face in enumerate(faces, start=1):
        img = f"{sub}/face_{k:02d}.png"
        write_bytes_atomic(os.path.join(folder, img), png_rgba(face.grid.image(settings.blur_m, settings.transparent)))
        corners = _face_corners(face)
        mtl += [f"newmtl face_{k:02d}", "Kd 1 1 1", f"map_Kd {img}", ""]
        obj += [f"o face_{k:02d}", f"usemtl face_{k:02d}"]
        obj += [f"v {x:.4f} {y:.4f} {z:.4f}" for x, y, z in corners]
        obj += ["vt 0 0", "vt 1 0", "vt 1 1", "vt 0 1"]
        b = 4 * (k - 1)
        obj.append(f"f {b + 1}/{b + 1} {b + 2}/{b + 2} {b + 3}/{b + 3} {b + 4}/{b + 4}")
        rows.append(
            {
                "image": img,
                "wall": face.wall.label,
                "seen_from": [round(float(v), 4) for v in face.side * np.asarray(face.wall.normal, float)],
                "corners_bl_br_tr_tl": np.round(corners, 4).tolist(),
                "pixel_m": round(face.grid.px, 5),
                "size_px": [face.grid.w, face.grid.h],
                "points": face.points,
                "scans": sorted(face.scans),
            }
        )
    write_text_atomic(os.path.join(folder, f"{sub}.obj"), "\n".join(obj) + "\n")
    write_text_atomic(os.path.join(folder, f"{sub}.mtl"), "\n".join(mtl))
    note = "metres, z up; each picture is seen from the side seen_from points to; corners as seen from there"
    write_json_atomic(os.path.join(folder, f"{sub}.json"), {"units": note, "faces": rows}, indent=1)
    info["wall_underlays"] = len(faces)
    info["walls_obj"] = os.path.join(folder, f"{sub}.obj")
    return info, frame


MIN_COHESION = 0.5  # how clear and wall-bounded a gap must read before it is drawn at all
SURE_THROUGH = 0.30  # an opening is drawn as sure when some scan saw this share of it through to beyond the wall ...
SURE_BLOCKED = 0.30  # ... with less than this share hidden by something in front of it
SAME_OPENING_ACROSS_M = 0.45  # two scans' openings this close across the wall (both rooms) ...
SAME_OPENING_COS = float(np.cos(np.radians(10.0)))  # ... on walls this near parallel are one opening


def merge_openings(found: list[dict]) -> list[dict]:
    """One entry per opening from every scan's find_openings.row_openings, already in world metres (mid, u) with
    "scan". Each has "scans", "sure" and a "label" saying what was seen. Openings below MIN_COHESION are left out."""
    left = [o for o in found if o["cohesion"] >= MIN_COHESION]
    left.sort(key=lambda o: -o["cohesion"])
    out = []
    while left:
        seed = left.pop(0)
        n = np.array([-seed["u"][1], seed["u"][0]])
        group, rest = [seed], []
        for o in left:
            gap = o["mid"] - seed["mid"]
            same = (
                abs(float(o["u"] @ seed["u"])) >= SAME_OPENING_COS
                and abs(float(gap @ n)) <= SAME_OPENING_ACROSS_M
                and abs(float(gap @ seed["u"])) <= max(0.3, 0.5 * min(o["width"], seed["width"]))
            )
            (group if same else rest).append(o)
        left = rest
        kinds = {o["kind"] for o in group}
        clear = [o for o in group if o["through"] >= SURE_THROUGH and o["blocked"] < SURE_BLOCKED]
        sure = bool(clear) and len(kinds) == 1
        width = float(np.median([o["width"] for o in group]))
        sill = float(np.median([o["sill"] for o in group]))
        scans = sorted({o["scan"] for o in group})
        kind = seed["kind"] if len(kinds) == 1 else "door or window"
        size = f"{width:.2f} m wide" + (f", sill {sill:.2f} m" if kind == "window" else "")
        seen = f"{len(scans)} scan{'s' if len(scans) > 1 else ''}"
        if sure:
            label = f"{kind} {size} ({seen})"
        else:
            why = "scans disagree on what it is" if len(kinds) > 1 else "nothing seen through it, may be a shadow"
            label = f"possible {kind} {size}: check ({why})"
        out.append(
            {
                "kind": kind,
                "mid": np.mean([o["mid"] for o in group], axis=0),
                "u": seed["u"],
                "width": width,
                "sill": sill,
                "scans": scans,
                "sure": sure,
                "label": label,
            }
        )
    return out


def _opening_lines(o: dict) -> list[np.ndarray]:
    """Plan symbol of an opening: a jamb across the wall face at each side, and for a window the glass as two lines
    between them. No door swing: which way a door opens is not known."""
    u, n = o["u"], np.array([-o["u"][1], o["u"][0]])
    p, q = o["mid"] - u * o["width"] / 2, o["mid"] + u * o["width"] / 2
    lines = [np.array([e - n * 0.15, e + n * 0.15]) for e in (p, q)]
    if o["kind"] == "window":
        lines += [np.array([p + n * s, q + n * s]) for s in (-0.03, 0.03)]
    return lines


def _one_side_marks(face: dict, step: float = 0.5, tick: float = 0.12) -> list[np.ndarray]:
    """A face seen from one side only: a line along it with short ticks into the side no scan saw."""
    a, b, away = face["a"], face["b"], -face["toward"]
    length = float(np.linalg.norm(b - a))
    lines = [np.array([a, b])]
    for s in np.arange(step / 2, length, step):
        p = a + (b - a) * (s / length)
        lines.append(np.array([p, p + away * tick]))
    return lines


# --- the DXF file itself -------------------------------------------------------------------------------
LAYERS = (
    ("PLAN_CUT", 7),
    ("WALLS", 7),
    ("ONE_SIDED", 6),
    ("OPENINGS", 1),
    ("OPENINGS_UNSURE", -8),  # a negative colour writes the layer switched off
    ("FLOORS", 5),
    ("CEILINGS", 30),
    ("CLUTTER_LOW", 30),
    ("CLUTTER_MID", 40),
    ("CLUTTER_HIGH", 50),
    ("MEASUREMENTS", 5),
    ("SCAN_FOOTPRINTS", 8),
    ("SCAN_NAMES", 3),
    ("LANDMARKS", 3),
    ("NOTES", 2),
    ("UNDERLAY", 8),
    ("INFO", 2),
)


def dxf_text(cut: PlanCut, note: str = "") -> str:
    """The DXF as text, one layer per kind of thing (LAYERS); a layer with nothing on it is left out."""
    used = {"WALLS" if cut.split else "PLAN_CUT", "SCAN_FOOTPRINTS", "SCAN_NAMES", "LANDMARKS", "INFO"}
    used |= {name for name, outlines in cut.clutter.items() if outlines} | {"NOTES"}
    if cut.tapes:
        used.add("MEASUREMENTS")
    used |= {layer for layer, _, _ in cut.flats}
    if cut.underlay:
        used.add("UNDERLAY")
    one_sided = [f for f in cut.faces if not f["both_sides"]]
    used |= {"ONE_SIDED"} if one_sided else set()
    used |= {"OPENINGS" if o["sure"] else "OPENINGS_UNSURE" for o in cut.openings}
    dxf = DxfWriter([layer for layer in LAYERS if layer[0] in used])
    polyline = dxf.polyline

    def text(x: float, y: float, height: float, value: str, layer: str) -> None:
        dxf.label(x, y, "0.0", height, value, layer)

    for poly in cut.polylines:
        polyline(poly, "WALLS" if cut.split else "PLAN_CUT", True)
    for name, outlines in cut.clutter.items():
        for poly in outlines:
            polyline(poly, name, True)
    for poly in cut.footprints:
        polyline(poly, "SCAN_FOOTPRINTS", True)
    for name, x, y in cut.labels:
        text(x, y, 0.35, name, "SCAN_NAMES")
    for box in cut.landmarks:  # each named landmark's box from above
        polyline(cv2.convexHull(box.corners[:, :2].astype(np.float32))[:, 0, :], "LANDMARKS", True)
    for label, c in label_points(cut.landmarks):
        text(float(c[0]), float(c[1]), 0.2, label, "LANDMARKS")
    for layer, outline, label in cut.flats:  # each floor and ceiling piece, with its height in the label
        polyline(outline, layer, True)
        text(float(outline[:, 0].mean()), float(outline[:, 1].mean()), 0.15, label, layer)
    for face in one_sided:
        for line in _one_side_marks(face):
            polyline(line, "ONE_SIDED", False)
        mid = (face["a"] + face["b"]) / 2 - face["toward"] * 0.3
        text(float(mid[0]), float(mid[1]), 0.1, "other side not scanned", "ONE_SIDED")
    for o in cut.openings:
        layer = "OPENINGS" if o["sure"] else "OPENINGS_UNSURE"
        for line in _opening_lines(o):
            polyline(line, layer, False)
        text(float(o["mid"][0]), float(o["mid"][1]), 0.1, o["label"], layer)
    for x1, y1, x2, y2, label in cut.tapes:  # each site measurement, drawn between the two walls it was taken across
        polyline(np.array([[x1, y1], [x2, y2]]), "MEASUREMENTS", False)
        text((x1 + x2) / 2, (y1 + y2) / 2, 0.15, label, "MEASUREMENTS")
    if cut.underlay:  # the colour pictures' outer edge, to snap an imported picture's corners to
        ux0, uy0, ux1, uy1, files = cut.underlay
        polyline(np.array([[ux0, uy0], [ux1, uy0], [ux1, uy1], [ux0, uy1]]), "UNDERLAY", True)
        text(ux0, uy1 + 0.1, 0.15, f"Colour pictures {', '.join(files)} fill this frame exactly", "UNDERLAY")
    x0, y0, _, _ = cut.bounds
    bar_y = y0 - 1.6  # a 1 m scale bar with end ticks, so the drawing's scale can be checked after import
    polyline(np.array([[x0, bar_y], [x0 + 1.0, bar_y]]), "NOTES", False)
    for tick_x in (x0, x0 + 1.0):
        polyline(np.array([[tick_x, bar_y - 0.05], [tick_x, bar_y + 0.05]]), "NOTES", False)
    text(x0 + 1.1, bar_y - 0.07, 0.15, "1 m", "NOTES")
    names = ", ".join(name for name, _, _ in cut.labels)
    text(x0, y0 - 2.0, 0.15, f"Scans: {names}", "NOTES")
    text(
        x0, y0 - 2.3, 0.15, "A gap in a wall line means that face was not scanned, not that there is no wall.", "NOTES"
    )
    if one_sided:
        text(x0, y0 - 2.6, 0.15, "ONE_SIDED: ticks point to the side of a wall no scan saw.", "NOTES")
    if any(not o["sure"] for o in cut.openings):
        text(x0, y0 - 2.9, 0.15, "OPENINGS_UNSURE is switched off: openings the scans could not confirm.", "NOTES")
    text(
        x0,
        y0 - 1.0,
        0.4,
        _cut_words(cut) + f", units metres, {cut.scans_used} scans" + (f", {note}" if note else ""),
        "INFO",
    )
    return dxf.text()


def _cut_words(cut: PlanCut) -> str:
    """Where the plan is cut, in words: one band, or each layer's own band above its floor."""
    if len(cut.layer_bands) < 2:
        return f"Plan cut {cut.z_lo:.2f} to {cut.z_hi:.2f} m"
    each = ", ".join(f"{name} {lo:.2f} to {hi:.2f} m" for name, (lo, hi) in cut.layer_bands.items())
    return f"Plan cut {DEFAULT_ABOVE_FLOOR_M[0]:.1f} to {DEFAULT_ABOVE_FLOOR_M[1]:.1f} m above each floor ({each})"


def preview_png(cut: PlanCut, max_side: int = 2400) -> bytes:
    """A picture of the cut with the traced outlines, to check by eye. North (+y) is up."""
    img = cut.preview
    if img is None or img.size < 4:
        return b""
    h, w = img.shape
    scale = min(1.0, max_side / max(h, w))
    x0, y0 = cut.bounds[0], cut.bounds[1]
    canvas = cv2.cvtColor(np.flipud(img), cv2.COLOR_GRAY2BGR)
    canvas[canvas[:, :, 0] > 0] = (70, 70, 70)
    for poly in cut.polylines:
        px = np.column_stack([(poly[:, 0] - x0) / cut.cell_m, h - 1 - (poly[:, 1] - y0) / cut.cell_m])
        cv2.polylines(canvas, [np.round(px).astype(np.int32).reshape(-1, 1, 2)], True, (255, 255, 255), 1)
    for name, x, y in cut.labels:
        cv2.putText(
            canvas,
            name.replace("Point Cloud ", "").replace("2026-", "", 1)[:28],
            (int((x - x0) / cut.cell_m), int(h - 1 - (y - y0) / cut.cell_m)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (80, 200, 120),
            1,
            cv2.LINE_AA,
        )
    if scale < 1.0:
        canvas = cv2.resize(canvas, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ok, png = cv2.imencode(".png", canvas)
    return png.tobytes() if ok else b""


def write_plan(cut: PlanCut, folder: str, note: str = "", stem: str = "plan_view") -> dict:
    """Write <stem>.dxf and <stem>.png into `folder`; returns what was written."""
    dxf_path, png_path = write_drawing(folder, stem, dxf_text(cut, note), preview_png(cut))
    return {
        "dxf_path": dxf_path,
        "png_path": png_path,
        "outlines": len(cut.polylines),
        "clutter_outlines": {name: len(o) for name, o in cut.clutter.items()},
        "measurements": len(cut.tapes),
        "floors": sum(1 for layer, _, _ in cut.flats if layer == "FLOORS"),
        "ceilings": sum(1 for layer, _, _ in cut.flats if layer == "CEILINGS"),
        "one_sided_faces": sum(1 for f in cut.faces if not f["both_sides"]),
        "wall_faces": len(cut.faces),
        "openings": sum(1 for o in cut.openings if o["sure"]),
        "openings_unsure": sum(1 for o in cut.openings if not o["sure"]),
        "footprints": len(cut.footprints),
        "points_in_cut": cut.points_in_cut,
        "scans_used": cut.scans_used,
        "z_lo": round(cut.z_lo, 3),
        "z_hi": round(cut.z_hi, 3),
        "layer_bands": {k: [round(lo, 3), round(hi, 3)] for k, (lo, hi) in cut.layer_bands.items()},
        "cell_m": round(cut.cell_m, 4),
    }
