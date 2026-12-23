"""The plan-view drawing: a horizontal cut through the placed scans at full resolution, traced into outlines and
written as a DXF to draw over. Units are metres."""

from __future__ import annotations

import logging
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from types import SimpleNamespace
from collections.abc import Callable

import cv2
import numpy as np

from .exclusions import filter_scan
from .lib.dxf import DxfWriter
from .lib.files import write_drawing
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


def default_band(placements: dict[str, Placement]) -> tuple[float, float]:
    """1.0 to 1.6 m above the typical scan's floor, in the workspace's world height."""
    floors = [p.tz for p in placements.values()]
    base = float(np.median(floors)) if floors else 0.0
    return base + DEFAULT_ABOVE_FLOOR_M[0], base + DEFAULT_ABOVE_FLOOR_M[1]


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
) -> PlanCut:
    """The whole cut: every placed scan, at full resolution, through the placement the workspace draws.
    `should_cancel`, if given, is checked once per scan - the loop below reads every one at full
    resolution, which is where a large plan export actually spends its time."""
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
            xy = cut_points(s, p, z_lo, z_hi, crop)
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
        for f, structure in zip(feats, structure_flags(feats), strict=True):
            xy = f.world[:, :2]
            inside = in_crop(xy, crop)
            band = structure & inside & (f.world[:, 2] >= z_lo) & (f.world[:, 2] <= z_hi)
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


# --- the DXF file itself -------------------------------------------------------------------------------
LAYERS = (
    ("PLAN_CUT", 7),
    ("WALLS", 7),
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
    ("INFO", 2),
)


def dxf_text(cut: PlanCut, note: str = "") -> str:
    """The DXF as text. Layers: PLAN_CUT (the traced outlines), SCAN_FOOTPRINTS, SCAN_NAMES, INFO."""
    used = {"WALLS" if cut.split else "PLAN_CUT", "SCAN_FOOTPRINTS", "SCAN_NAMES", "LANDMARKS", "INFO"}
    used |= {name for name, outlines in cut.clutter.items() if outlines} | {"NOTES"}
    if cut.tapes:
        used.add("MEASUREMENTS")
    used |= {layer for layer, _, _ in cut.flats}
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
    for x1, y1, x2, y2, label in cut.tapes:  # each site measurement, drawn between the two walls it was taken across
        polyline(np.array([[x1, y1], [x2, y2]]), "MEASUREMENTS", False)
        text((x1 + x2) / 2, (y1 + y2) / 2, 0.15, label, "MEASUREMENTS")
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
    text(
        x0,
        y0 - 1.0,
        0.4,
        f"Plan cut {cut.z_lo:.2f} to {cut.z_hi:.2f} m, units metres, {cut.scans_used} scans"
        + (f", {note}" if note else ""),
        "INFO",
    )
    return dxf.text()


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
        "footprints": len(cut.footprints),
        "points_in_cut": cut.points_in_cut,
        "scans_used": cut.scans_used,
        "z_lo": round(cut.z_lo, 3),
        "z_hi": round(cut.z_hi, 3),
        "cell_m": round(cut.cell_m, 4),
    }
