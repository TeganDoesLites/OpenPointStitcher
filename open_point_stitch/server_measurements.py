"""Taped site measurements: the project's layout, the accuracy entry and holding a run to them."""

from __future__ import annotations

import logging
import math
import os

from open_point_stitch import measurement_accuracy, project as project_mod
from open_point_stitch.server_placement import _read_placement, _write_placement_merged
from open_point_stitch.server_reprocess import _preview_options_for, _reprocessed_exclusions
from open_point_stitch.server_tools import build_workspace

log = logging.getLogger(__name__)


def project_layout(out_dir: str) -> tuple[measurement_accuracy.Layout, list[str]]:
    """The project's saved placement with each scan's saved preview, and the names of scans with no saved preview (the
    workspace builds one when the project is opened)."""
    saved = _read_placement(out_dir) or {}
    cache_dir, options = build_workspace.cache_dir_for(out_dir), _preview_options_for(saved)
    paths = build_workspace.find_scans(os.path.join(out_dir, project_mod.SCANS_RAW_DIRNAME))
    payloads, missing = {}, []
    for path in paths:
        name = os.path.splitext(os.path.basename(path))[0]
        payload = build_workspace.load_cached_payload(
            path,
            cache_dir,
            _reprocessed_exclusions(saved, name),
            _reprocessed_exclusions(saved, name, "stairs"),
            options,
        )
        if payload is None:
            missing.append(name)
        else:
            payloads[name] = payload
    return measurement_accuracy.layout_from_project(saved, payloads), missing


def _measurement_accuracy_entry(out_dir: str) -> dict:
    """{"measurement_accuracy": ...} for a run report when the project has site measurements; {} when it has none or
    they cannot be read (a report is never held up by this)."""
    try:
        layout, _ = project_layout(out_dir)
        if not layout.measurements:
            return {}
        got = measurement_accuracy.accuracy_report(layout)
        return (
            {"measurement_accuracy": {**got, "target_m": measurement_accuracy.ACCURACY_TARGET_M}} if got["rows"] else {}
        )
    except Exception:  # noqa: BLE001
        log.exception("measurement accuracy for the run report failed (the report is written without it)")
        return {}


def _hold_site_measurements(out_dir: str, enabled: bool) -> dict | None:
    """After a run, settle the new layout to the project's site measurements (the Measurements tab's settle), so a run
    cannot undo a layout that reads true. Returns what it did, or None when it is off or there is nothing to hold."""
    if not enabled:
        return None
    try:
        layout, _ = project_layout(out_dir)
        got = measurement_accuracy.hold(layout)
        if got is None:
            return None
        if got["poses"]:

            def _apply(fresh: dict) -> None:
                for s in fresh.get("scans", []):
                    pose = got["poses"].get(s["name"])
                    if pose:
                        s["x_m"], s["y_m"], s["yaw_deg"] = (
                            round(pose[0], 6),
                            round(pose[1], 6),
                            math.degrees(pose[2]) % 360,
                        )

            _write_placement_merged(out_dir, _apply)
        return {k: v for k, v in got.items() if k != "poses"}
    except Exception:  # noqa: BLE001
        log.exception("holding the site measurements after a run failed (the run's own answer stands)")
        return None
