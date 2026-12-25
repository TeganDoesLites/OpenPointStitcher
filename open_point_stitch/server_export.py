"""The export jobs: merged cloud, plan view, 3D planes, surfaces and the wall thickness report."""

from __future__ import annotations

import concurrent.futures
import dataclasses
import functools
import json
import logging
import os
import time
from typing import TYPE_CHECKING

import numpy as np

from open_point_stitch import (
    export_3d,
    export_polygons,
    find_floors_ceilings,
    find_openings,
    find_walls,
    layers,
    limits,
    measurement_accuracy,
    project as project_mod,
    wall_checks,
)
from open_point_stitch.config import PipelineConfig
from open_point_stitch.exclusions import filter_scan, for_export
from open_point_stitch.export_plan import (
    UnderlaySettings,
    default_band,
    footprints_from_payloads,
    layer_bands,
    merge_openings,
    plan_cut,
    underlays,
    write_plan,
    write_underlays,
)
from open_point_stitch.lib.files import write_json_atomic
from open_point_stitch.lib.poses import levelled_points
from open_point_stitch.merge import place_merge
from open_point_stitch.placement import load_placements, world_boxes
from open_point_stitch.pts_file import load_folder
from open_point_stitch.server_jobs import _finish_cancelled, _job, _thread_cap
from open_point_stitch.server_measurements import project_layout
from open_point_stitch.server_placement import (
    _anchors_from_placement,
    _placement_path,
    _read_placement,
    _stamp_last_run,
    _stamped_path,
    _write_placement_merged,
)
from open_point_stitch.server_run_report import _bent_scan_report
from open_point_stitch.server_tools import build_workspace
from open_point_stitch.wall_checks import measure_walls, summarise as summarise_walls

if TYPE_CHECKING:
    from open_point_stitch.server_session import App

log = logging.getLogger(__name__)


def _export_path(out_dir: str, stem: str, ext: str) -> str:
    """A fresh timestamped file in exports/, so a new export never overwrites an earlier one."""
    folder = project_mod.exports_dir(out_dir)
    os.makedirs(folder, exist_ok=True)
    return _stamped_path(folder, stem, ext)


def _note_latest_export(out_dir: str, **paths: str) -> None:
    """Record the newest export of each kind in exports/latest.json (a pointer, not a copy)."""
    path = os.path.join(project_mod.exports_dir(out_dir), "latest.json")
    latest = {}
    if os.path.exists(path):
        with open(path) as fh:
            latest = json.load(fh)
    latest.update({k: os.path.basename(v) for k, v in paths.items() if v})
    write_json_atomic(path, latest, indent=1)


def _export_keeps_excluded(out_dir: str) -> bool:
    """The project's "Keep exclude-region points in the export" setting, on unless turned off."""
    return bool((_read_placement(out_dir) or {}).get("settings", {}).get("export_keeps_excluded", True))


def _clutter_layers_in_plan(out_dir: str) -> bool:
    """Whether the plan drawing puts furniture and clutter on their own layers (the project setting, on by default)."""
    return bool((_read_placement(out_dir) or {}).get("settings", {}).get("plan_clutter_layers", True))


def _underlay_settings(out_dir: str) -> UnderlaySettings | None:
    """The project's colour-picture settings for the plan export (on by default), or None when turned off."""
    s = (_read_placement(out_dir) or {}).get("settings", {})
    if not s.get("underlays", True):
        return None
    return UnderlaySettings(
        px_per_m=min(max(float(s.get("underlay_px_per_m", 100)), 10.0), 400.0),
        blur_m=min(max(float(s.get("underlay_blur_cm", 2)), 0.0), 20.0) / 100,
        clip_m=float(s.get("underlay_clip_m", 2.0)),
        transparent=bool(s.get("underlay_transparent", True)),
    )


def _may_compare(data: dict):
    """Which two scans' walls may be compared or joined: the same layer, or a drawn link (layers.joined_rule)."""
    return layers.joined_rule(data, _anchors_from_placement(data))


def _walls_for_underlays(out_dir: str, loaded, payloads: dict) -> list:
    """Every wall the workspace has (hand edits included), placed and joined across scans as the 3D export does."""
    with open(_placement_path(out_dir)) as fh:
        data = json.load(fh)
    walls = wall_checks.with_wall_edits(payloads, wall_checks.edits_by_scan(data))
    per_scan = {
        n: export_3d.scan_surfaces(n, [], walls[n].get("walls", []), p)
        for n, p in loaded.placements.items()
        if n in walls
    }
    return [s for s in export_3d.venue_surfaces(per_scan, _may_compare(data)) if s.kind == "wall"]


def _flats_for_drawing(app: App, loaded, payloads: dict, job_id: str) -> list:
    """Each floor and ceiling piece the scans agree on, as (layer, plan outline, label with its height). Empty when
    they cannot be found: a plan is never held up by this."""
    try:
        with open(_placement_path(app.out_dir)) as fh:
            data = json.load(fh)
        names = [n for n in loaded.placements if n in payloads]
        pieces = find_floors_ceilings.pieces_for_scans(
            app.scans_dir,
            build_workspace.cache_dir_for(app.out_dir),
            payloads,
            data,
            names,
            progress=lambda i, n, name: app.jobs.set_progress(
                job_id, "finding floors and ceilings", f"{i + 1}/{n}: {name}"
            ),
        )
        per_scan = {n: export_3d.scan_surfaces(n, pieces.get(n, []), [], loaded.placements[n]) for n in names}
        layers = {"floor": "FLOORS", "ceiling": "CEILINGS"}
        return [
            (layers[s.kind], o[:, :2], s.label)
            for s in export_3d.venue_surfaces(per_scan)
            if s.kind in layers
            for o in s.outlines
        ]
    except Exception:  # noqa: BLE001
        log.exception("floors and ceilings left out of the plan")
        return []


def _faces_and_openings_for_drawing(app: App, loaded, payloads: dict, scans: list, job_id: str) -> tuple[list, list]:
    """(wall faces, openings) for the plan: each face the scans saw, whether its other side was seen too, and the
    doors and windows found in each scan's walls at full resolution, merged across scans. ([], []) when they
    cannot be found: a plan is never held up by this."""
    try:
        with open(_placement_path(app.out_dir)) as fh:
            data = json.load(fh)
        payloads = wall_checks.with_wall_edits(dict(payloads), wall_checks.edits_by_scan(data))
        todo = [s for s in scans if s.name in loaded.placements and s.name in payloads]
        floors, runs, found = {}, {}, []
        for i, scan in enumerate(todo):
            app.jobs.set_progress(job_id, "finding doors and windows", f"{i + 1}/{len(todo)}: {scan.name}")
            pay, pose = payloads[scan.name], loaded.placements[scan.name].pose
            s = filter_scan(scan, find_floors_ceilings.scan_exclusions(data, scan.name))
            pts = levelled_points(s.points, pay["level_rotation"], pay["floor_z"])
            floors[scan.name] = pose.place(pts[np.abs(pts[:, 2]) < 0.3])  # all group_walls reads a face from
            runs[scan.name] = {"walls": find_walls.wall_runs(pts, pay.get("walls", []))}  # where the wall really is
            front = functools.partial(wall_checks.face_from_points, pts=pts, floor_z=0.0)
            for o in find_openings.row_openings(pts, pay.get("walls", []), front):
                ends = pose.place(np.array([[*o["mid"], 0.0], [*(o["mid"] + o["u"]), 0.0]]))[:, :2]
                found.append(
                    {
                        **o,
                        "scan": scan.name,
                        "mid": ends[0],
                        "u": (ends[1] - ends[0]) / np.linalg.norm(ends[1] - ends[0]),
                    }
                )
            del pts, s
        app.jobs.set_progress(job_id, "checking which walls were seen from both sides", "")
        return wall_checks.wall_faces(runs, loaded.placements, floors, _may_compare(data)), merge_openings(found)
    except Exception:  # noqa: BLE001
        log.exception("one-sided walls and openings left out of the plan")
        return [], []


def _tape_lines_for_drawing(out_dir: str) -> list:
    """The project's site measurements as drawable lines; empty when there are none or they cannot be read."""
    try:
        return measurement_accuracy.tape_lines(project_layout(out_dir)[0])
    except Exception:  # noqa: BLE001 - a drawing is never held up by its measurement lines
        log.exception("measurement lines left out of the plan")
        return []


def _landmarks_for_drawings(out_dir: str) -> list[dict]:
    """The named landmarks the drawings show: all of them, unless the project's "Named landmarks in the drawings"
    setting is off."""
    data = _read_placement(out_dir) or {}
    return data.get("landmarks", []) if data.get("settings", {}).get("landmarks_in_drawings", True) else []


@_job("export job failed", needs="exporting")
def _run_export(app: App, job_id: str, params: dict) -> None:
    placement_path = _placement_path(app.out_dir)
    gpu_requested = bool(params.get("gpu", False))
    cfg = PipelineConfig(
        use_gpu=limits.resolve_use_gpu(gpu_requested),
        outlier_nb_neighbors=(20 if params.get("remove_strays") else None),
        outlier_std_ratio=float(params.get("stray_std_ratio") or 2.0),
    )

    def progress_cb(phase, detail):
        app.jobs.set_progress(job_id, phase, detail)

    output_path = _export_path(app.out_dir, "merged", "pts")
    # Written under a .partial name and renamed only when complete, so a stopped export never leaves a file that
    # looks finished.
    partial_path = output_path[: -len(".pts")] + ".partial.pts"
    cap = _thread_cap(params)
    try:
        with cap:
            outcome = place_merge(
                scans_folder=app.scans_dir,
                placements_path=placement_path,
                output_path=partial_path,
                cfg=cfg,
                refine=bool(params.get("refine", False)),
                refine_max_shift_m=float(params.get("refine_max_shift_m", 0.5)),
                progress_cb=progress_cb,
                should_cancel=lambda: app.jobs.is_cancel_requested(job_id),
                keep_excluded=_export_keeps_excluded(app.out_dir),
                layer=params.get("layer") or None,
            )
    except concurrent.futures.CancelledError as exc:
        # Nothing has been written yet: place_merge writes output_path only after merging finishes, and
        # should_cancel is only checked before that.
        _finish_cancelled(app, job_id, "export", exc)
        return

    def _apply(fresh: dict) -> None:
        _stamp_last_run(
            fresh,
            "export",
            {
                "points": outcome.merged.n_points,
                "n_skipped_no_placement": len(outcome.skipped_no_placement),
            },
        )

    app.jobs.commit(job_id)  # writing results from here; Cancel waits
    os.replace(partial_path, output_path)
    _write_placement_merged(app.out_dir, _apply)
    _note_latest_export(app.out_dir, merged=output_path)

    app.jobs.finish(
        job_id,
        {
            "output_path": output_path,
            "points": outcome.merged.n_points,
            "skipped_no_placement": outcome.skipped_no_placement,
            "layer": params.get("layer") or None,
            "other_layers": outcome.other_layers,
            "refine_log": outcome.refine_log,
        },
    )


@_job("plan export failed", needs="exporting a plan view")
def _run_export_plan(app: App, job_id: str, params: dict) -> None:
    """The plan-view drawing: a horizontal cut through the placed scans at full resolution, as a DXF and a preview
    picture in the project folder. The band is the workspace's Z clip if the page sends one, otherwise 1.0 to 1.6 m
    above the typical floor of each layer, so every floor is cut at its own height."""
    placement_path = _placement_path(app.out_dir)
    loaded = load_placements(placement_path)
    saved = _read_placement(app.out_dir) or {}
    loaded.placements = layers.only_layer(loaded.placements, saved, params.get("layer"))
    layer_of = layers.scan_layers(saved)
    z_lo, z_hi = default_band(loaded.placements)
    own = layer_bands(loaded.placements, layer_of)
    if params.get("z_lo") is not None and params.get("z_hi") is not None:
        z_lo, z_hi = float(params["z_lo"]), float(params["z_hi"])
        own = {}
    scan_bands = {n: own[layer_of.get(n, layers.DEFAULT_LAYER)] for n in loaded.placements} if len(own) > 1 else None
    crop = None
    if params.get("crop"):
        c = params["crop"]
        crop = (
            float(c.get("x_lo", -1e9)),
            float(c.get("x_hi", 1e9)),
            float(c.get("y_lo", -1e9)),
            float(c.get("y_hi", 1e9)),
        )

    app.jobs.set_progress(job_id, "loading scans", "full resolution")
    app.wait_for_all()
    scans = load_folder(app.scans_dir)
    try:
        with _thread_cap(params):
            cut = plan_cut(
                scans,
                loaded.placements,
                for_export(loaded.exclusions, _export_keeps_excluded(app.out_dir)),
                z_lo,
                z_hi,
                crop,
                progress_cb=lambda phase, detail: app.jobs.set_progress(job_id, phase, detail),
                should_cancel=lambda: app.jobs.is_cancel_requested(job_id),
                split_clutter=_clutter_layers_in_plan(app.out_dir),
                scan_bands=scan_bands,
                layer_of=layer_of,
            )
    except concurrent.futures.CancelledError as exc:
        _finish_cancelled(app, job_id, "plan export", exc)
        return
    cut.layer_bands = own if scan_bands else {}
    with app._lock:
        payloads = dict(app.payloads)
    cut.footprints = footprints_from_payloads(payloads, loaded.placements)
    cut.landmarks = world_boxes(_landmarks_for_drawings(app.out_dir), loaded.placements)
    cut.tapes = _tape_lines_for_drawing(app.out_dir)
    app.jobs.set_progress(job_id, "finding floors and ceilings", "")
    cut.flats = _flats_for_drawing(app, loaded, payloads, job_id)
    cut.faces, cut.openings = _faces_and_openings_for_drawing(app, loaded, payloads, scans, job_id)
    stem = os.path.basename(_export_path(app.out_dir, "plan_view", "dxf"))[: -len(".dxf")]
    pictures = _underlay_settings(app.out_dir)
    if pictures is not None:
        started = time.monotonic()
        try:
            with _thread_cap(params):
                plan_pics, faces = underlays(
                    scans,
                    loaded.placements,
                    for_export(loaded.exclusions, _export_keeps_excluded(app.out_dir)),
                    _walls_for_underlays(app.out_dir, loaded, payloads),
                    pictures,
                    crop,
                    progress_cb=lambda phase, detail: app.jobs.set_progress(job_id, phase, detail),
                    should_cancel=lambda: app.jobs.is_cancel_requested(job_id),
                )
        except concurrent.futures.CancelledError as exc:
            _finish_cancelled(app, job_id, "plan export", exc)
            return
    app.jobs.commit(job_id)  # writing results from here; Cancel waits
    folder = project_mod.exports_dir(app.out_dir)
    extra = {}
    if pictures is not None:
        extra, cut.underlay = write_underlays(plan_pics, faces, folder, stem, pictures)
        extra["underlay_seconds"] = round(time.monotonic() - started, 1)
    info = {**write_plan(cut, folder, note="cropped" if crop else "", stem=stem), **extra}
    _note_latest_export(app.out_dir, plan_view_dxf=info["dxf_path"], plan_view_png=info["png_path"])
    app.jobs.finish(job_id, info)


@_job("3D export failed", needs="exporting")
def _run_export_3d(app: App, job_id: str, params: dict) -> None:
    """Floors, ceilings and walls of the placed scans as 3D planes in one DXF (and a top-down picture) in the
    project's exports folder."""
    placement_path = _placement_path(app.out_dir)
    loaded = load_placements(placement_path)
    with open(placement_path) as fh:
        data = json.load(fh)
    loaded.placements = layers.only_layer(loaded.placements, data, params.get("layer"))
    app.wait_for_all()
    with app._lock:
        payloads = wall_checks.with_wall_edits(dict(app.payloads), wall_checks.edits_by_scan(data))
    names = [n for n in loaded.placements if n in payloads]
    pieces = find_floors_ceilings.pieces_for_scans(
        app.scans_dir,
        build_workspace.cache_dir_for(app.out_dir),
        payloads,
        data,
        names,
        progress=lambda i, n, name: app.jobs.set_progress(
            job_id, "finding floors and ceilings", f"{i + 1}/{n}: {name}"
        ),
    )
    paths = {os.path.splitext(os.path.basename(p))[0]: p for p in build_workspace.find_scans(app.scans_dir)}
    walls = {}
    for i, n in enumerate(names):  # each wall cut to where the scan really has wall
        app.jobs.set_progress(job_id, "finding where each wall starts and stops", f"{i + 1}/{len(names)}: {n}")
        pts = find_floors_ceilings.levelled_scan(
            paths[n],
            payloads[n]["level_rotation"],
            payloads[n]["floor_z"],
            find_floors_ceilings.scan_exclusions(data, n),
        )
        walls[n] = find_walls.wall_runs(pts, payloads[n].get("walls", []))
    app.jobs.set_progress(job_id, "joining what several scans saw", "")
    per_scan = {n: export_3d.scan_surfaces(n, pieces.get(n, []), walls[n], loaded.placements[n]) for n in names}
    surfaces = export_3d.venue_surfaces(per_scan, _may_compare(data))
    stem = os.path.basename(_export_path(app.out_dir, "surfaces_3d", "dxf"))[: -len(".dxf")]
    app.jobs.commit(job_id)  # writing results from here; Cancel waits
    boxes = world_boxes(_landmarks_for_drawings(app.out_dir), loaded.placements)
    info = export_3d.write_3d(surfaces, project_mod.exports_dir(app.out_dir), stem=stem, landmarks=boxes)
    _note_latest_export(app.out_dir, surfaces_3d_dxf=info["dxf_path"], surfaces_3d_png=info["png_path"])
    app.jobs.finish(job_id, {**info, "scans_used": len(names), "scans_with_pieces": len(pieces)})


@_job("surfaces export failed", needs="exporting")
def _run_export_surfaces(app: App, job_id: str, params: dict) -> None:
    """Every flat surface of the placed scans as polygons, low and mid detail, as OBJ and DXF in the exports folder."""
    loaded = load_placements(_placement_path(app.out_dir))
    app.jobs.set_progress(job_id, "loading scans", "full resolution")
    app.wait_for_all()
    scans = load_folder(app.scans_dir)
    tick = lambda phase, detail: app.jobs.set_progress(job_id, phase, detail)  # noqa: E731
    cancel = lambda: app.jobs.is_cancel_requested(job_id)  # noqa: E731
    try:
        with _thread_cap(params):
            keep = for_export(loaded.exclusions, _export_keeps_excluded(app.out_dir))
            parts, floors = export_polygons.venue_parts(scans, loaded.placements, keep, tick, cancel)
            del scans
            patches, found = export_polygons.find_patches(parts, floors=floors, progress=tick, should_cancel=cancel)
            del parts
            tick("outlining", "low and mid detail")
            levels = {
                d.name: export_polygons.polygons(patches, d)[0] for d in (export_polygons.LOW, export_polygons.MID)
            }
    except concurrent.futures.CancelledError as exc:
        _finish_cancelled(app, job_id, "surfaces export", exc)
        return
    stem = os.path.basename(_export_path(app.out_dir, "surfaces", "obj"))[: -len(".obj")]
    app.jobs.commit(job_id)  # writing results from here; Cancel waits
    info = export_polygons.write_surfaces(levels, found, project_mod.exports_dir(app.out_dir), stem)
    _note_latest_export(app.out_dir, surfaces_low_obj=info["low_obj"], surfaces_mid_obj=info["mid_obj"])
    app.jobs.finish(job_id, info)


@_job("wall thickness report failed", needs="measuring walls")
def _run_wall_report(app: App, job_id: str, params: dict) -> None:
    """How thick each wall reads on the placed scans, in inches, and which scan is off by how much."""
    placement_path = _placement_path(app.out_dir)
    loaded = load_placements(placement_path)
    app.jobs.set_progress(job_id, "loading scans", "full resolution")
    app.wait_for_all()
    scans = load_folder(app.scans_dir)
    with open(placement_path) as fh:
        saved = json.load(fh)
    hand_walls = wall_checks.edits_by_scan(saved)
    may_compare = _may_compare(saved)
    with app._lock:
        payloads = wall_checks.with_wall_edits(dict(app.payloads), hand_walls)
    try:
        with _thread_cap(params):
            reports = measure_walls(
                scans,
                loaded.placements,
                payloads,
                progress_cb=lambda phase, detail: app.jobs.set_progress(job_id, phase, detail),
                should_cancel=lambda: app.jobs.is_cancel_requested(job_id),
                may_compare=may_compare,
            )
    except concurrent.futures.CancelledError as exc:
        _finish_cancelled(app, job_id, "wall report", exc)
        return
    rows = [dataclasses.asdict(r) for r in reports]
    model = wall_checks.wall_model(reports)
    app.jobs.set_progress(job_id, "checking for bent scans", "")
    bent = _bent_scan_report(scans, loaded.placements, payloads, may_compare)
    app.jobs.commit(job_id)  # writing results from here; Cancel waits
    path = os.path.join(project_mod.reports_dir(app.out_dir), "wall_thickness.json")
    write_json_atomic(
        path,
        {"summary": summarise_walls(reports), "wall_model": model, "walls": rows, "bent_scans": bent},
        indent=1,
    )
    _write_placement_merged(app.out_dir, lambda fresh: fresh.update(wall_model=model), backup_first=False)
    app.jobs.finish(
        job_id,
        {
            "summary": summarise_walls(reports),
            "wall_model": model,
            "walls": rows[:40],
            "total_walls": len(rows),
            "bent_scans": bent,
            "path": path,
        },
    )
