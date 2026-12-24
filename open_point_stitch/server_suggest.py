"""Quick answers the workspace asks for without a job: deviation, tilt suggestion and layer stacking."""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

import numpy as np

from open_point_stitch import align_layers, find_floors_ceilings
from open_point_stitch.align_tilt import apply_suggestions, full_resolution_inputs, near_share, suggest_tilt, summarise
from open_point_stitch.exclusions import payload_without_excluded
from open_point_stitch.lib.poses import ScanPose, world_cloud_points_as_drawn
from open_point_stitch.overlap import nearest_distances
from open_point_stitch.placement import Exclusion
from open_point_stitch.server_placement import _anchors_from_placement, _read_placement, _write_timestamped_report

if TYPE_CHECKING:
    from open_point_stitch.server_session import App


def _compute_deviation(app: App) -> dict:
    """Deviation heatmap: distance from each preview point to the nearest point of any other scan, in the world
    frame, from the saved placement."""
    data = _read_placement(app.out_dir)
    if data is None:
        return {"ready": False, "reason": "no saved placement yet"}

    poses: dict[str, ScanPose] = {}
    for s in data.get("scans", []):
        poses[s["name"]] = ScanPose.from_dict(s)

    with app._lock:
        payloads = {n: p for n, p in app.payloads.items() if n in poses}

    names = list(payloads.keys())
    if len(names) < 2:
        return {"ready": False, "reason": "need at least two placed, built scans"}

    # World-frame preview points per scan, hand tilt included, so the heatmap matches what the workspace draws.
    world = {n: world_cloud_points_as_drawn(payloads[n], poses[n]) for n in names}

    deviation_m: dict[str, list] = {}
    for n in names:
        others = [world[m] for m in names if m != n]
        target = np.concatenate(others, axis=0) if others else np.zeros((0, 3))
        dist = nearest_distances(world[n], target)
        deviation_m[n] = [None if not np.isfinite(v) else round(float(v), 3) for v in dist]

    return {"ready": True, "deviation_m": deviation_m}


def _tilt_inputs(app: App, payloads: dict, exclusions: list) -> dict:
    """Every point of each scan, not the thinned preview, exclusions and review removals cut; loaded once per open
    project and again for a scan whose exclusions changed. The tilt solve needs full resolution."""

    def cut_by(n: str) -> tuple:
        return tuple(sorted(e.id for e in exclusions if e.scan == n))

    with app._tilt_lock:
        missing = [n for n in payloads if app._tilt_inputs.get(n, (None,))[0] != cut_by(n)]
        if missing:
            for n, pts in full_resolution_inputs(app.scans_dir, payloads, missing, exclusions=exclusions).items():
                app._tilt_inputs[n] = (cut_by(n), pts)
        return {n: app._tilt_inputs[n][1] for n in payloads if n in app._tilt_inputs}


def _compute_tilt_suggestion(app: App, body: dict) -> dict:
    """Suggested height, pitch and roll per scan from floor and ceiling agreement, starting from the poses the page
    holds now (body["scans"]) or else the saved placement. Writes nothing."""
    saved = _read_placement(app.out_dir) or {}
    given = body.get("scans") or saved.get("scans", [])
    exclusions = [Exclusion.from_dict(e) for e in saved.get("exclusions", [])]
    poses: dict[str, ScanPose] = {}
    locked: dict[str, bool] = {}
    for s in given:
        poses[s["name"]] = ScanPose.from_dict(s)
        locked[s["name"]] = bool(s.get("locked", False))

    with app._lock:
        payloads = {n: p for n, p in app.payloads.items() if n in poses}
        failed = [n for n in poses if n in app.build_errors]
    waiting = [n for n in poses if n not in payloads and n not in failed]
    if waiting:
        return {"ready": False, "reason": f"{len(waiting)} scan preview(s) are still building; try again in a moment"}
    if len(payloads) < 2:
        return {"ready": False, "reason": "need at least two placed, built scans"}

    picked = body.get("scan_names")
    result = suggest_tilt(
        _tilt_inputs(app, payloads, exclusions), poses, locked=locked, subset=set(picked) if picked else None
    )
    cut = {n: payload_without_excluded(p, exclusions) for n, p in payloads.items()}
    near_before = near_share(cut, poses)
    near_after = near_share(cut, apply_suggestions(poses, result))
    return {
        "ready": True,
        "suggestions": [vars(s) for s in result.suggestions.values()],
        "skipped": result.skipped,
        "agreement": summarise(result.before, result.after),
        "near_5cm": {
            "mean_before": round(float(np.mean(list(near_before.values()))), 4),
            "mean_after": round(float(np.mean(list(near_after.values()))), 4),
            "per_scan": {n: [round(near_before[n], 4), round(near_after[n], 4)] for n in near_before},
        },
    }


LAYER_PLAN_KEYS = ("scans", "layers", "anchors", "landmarks", "measurements", "reference_scan")


def _compute_layer_stacking(app: App, body: dict) -> dict:
    """How lining the layers (floors) up would turn and shift each one, from the placement the page holds now (body)
    or else the saved one, with the poses it would give the moved scans. Writes a report; moves nothing (the page
    applies the poses, undoably)."""
    saved = _read_placement(app.out_dir) or {}
    data = {**saved, **{k: body[k] for k in LAYER_PLAN_KEYS if k in body}} if body.get("scans") else saved
    if "reference_scan" not in body and body.get("scans"):
        data.pop("reference_scan", None)
    names = [s["name"] for s in data.get("scans", []) if not s.get("deleted")]
    with app._lock:
        payloads = {n: app.payloads[n] for n in names if n in app.payloads}
        waiting = [n for n in names if n not in payloads and n not in app.build_errors]
    if waiting:
        return {"ready": False, "reason": f"{len(waiting)} scan preview(s) are still building; try again in a moment"}
    pieces = {}
    for n, p in payloads.items():  # heights only from pieces already found: this never waits on a full scan read
        if n in app._paths:
            pieces[n] = find_floors_ceilings.cached_pieces(
                app._paths[n],
                app._cache_dir,
                p["level_rotation"],
                p["floor_z"],
                find_floors_ceilings.scan_exclusions(data, n),
                compute=False,
            )
    result = align_layers.stack_layers(
        data, payloads, _anchors_from_placement(data), {n: v for n, v in pieces.items() if v}
    )
    after = copy.deepcopy(data)
    moved = set(align_layers.apply_layer_moves(after, result))
    result["poses"] = [
        {k: s[k] for k in ("name", "x_m", "y_m", "z_m", "yaw_deg")} for s in after["scans"] if s["name"] in moved
    ]
    result["path"] = _write_timestamped_report(app.out_dir, "line_up_layers", result)
    return {"ready": True, **result}
