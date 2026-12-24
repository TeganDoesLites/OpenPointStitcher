"""Re-reading a project's scans with its saved options, and what a reprocess changed."""

from __future__ import annotations

import json
import logging

from open_point_stitch import __version__, wall_checks
from open_point_stitch.placement import Exclusion
from open_point_stitch.server_placement import _write_placement_merged
from open_point_stitch.server_tools import build_workspace

log = logging.getLogger(__name__)


def _reprocessed_exclusions(saved: dict, name: str, key: str = "exclusions") -> list | None:
    """The exclusions (or, with key="stairs", the marked stairs) a scan was last re-processed with (its
    `reprocessed_with` ids), or None for a plain build."""
    ids = next((s.get("reprocessed_with") for s in saved.get("scans", []) if s.get("name") == name), None)
    if not ids:
        return None
    return [Exclusion.from_dict(e) for e in saved.get(key, []) if e.get("scan") == name and e["id"] in ids] or None


def _preview_options_for(saved: dict) -> dict:
    """The preview options a project file asks for: its settings plus the scans that keep the scanner's level."""
    return build_workspace.preview_options(
        saved.get("settings", {}), [s["name"] for s in saved.get("scans", []) if s.get("keep_scanner_level")]
    )


def _freeze_wall_edits(out_dir: str, saved: dict, paths: dict, cache_dir: str) -> dict:
    """Freeze hand wall edits made on an older wall finder's walls (wall_checks.frozen) before the preview is rebuilt,
    so the user's walls come back exactly. Returns the placement as written, or saved unchanged."""
    options = _preview_options_for(saved)
    frozen = {}
    for s in saved.get("scans", []):
        edits = s.get("wall_edits") or []
        if not edits or edits[0].get("op") == "set" or s["name"] not in paths:
            continue
        _, cpath = build_workspace._cache_key_and_path(
            paths[s["name"]],
            cache_dir,
            _reprocessed_exclusions(saved, s["name"]),
            _reprocessed_exclusions(saved, s["name"], "stairs"),
            options,
        )
        try:
            with open(cpath) as fh:
                cached = json.load(fh)
        except (OSError, ValueError):
            continue
        if cached.get("_cache_key", {}).get("version", 0) >= build_workspace.WALL_FINDER_SINCE:
            continue
        frozen[s["name"]] = (
            edits,
            wall_checks.frozen(cached["payload"].get("walls", []), edits, f"wall finder changed in {__version__}"),
        )
    if not frozen:
        return saved

    def _apply(fresh: dict) -> None:
        for s in fresh.get("scans", []):
            if s["name"] in frozen and s.get("wall_edits") == frozen[s["name"]][0]:
                s["wall_edits"] = frozen[s["name"]][1]

    log.info("kept the hand-corrected walls of %d scan(s) as they were, before the new wall finder runs", len(frozen))
    return _write_placement_merged(out_dir, _apply)


def _describe_reprocess(before: dict, after: dict) -> dict:
    """What re-processing changed, as numbers and as plain sentences."""
    b_walls, a_walls = before.get("walls", []), after.get("walls", [])
    gone = [w for w in b_walls if wall_checks.find_wall(a_walls, [w["x1"], w["y1"], w["x2"], w["y2"]]) is None]
    new = [w for w in a_walls if wall_checks.find_wall(b_walls, [w["x1"], w["y1"], w["x2"], w["y2"]]) is None]
    out = {
        "points_before": before.get("points"),
        "points_after": after.get("points"),
        "walls_before": len(b_walls),
        "walls_after": len(a_walls),
        "walls_gone": len(gone),
        "walls_new": len(new),
        "floor_moved_cm": round((after.get("floor_z", 0.0) - before.get("floor_z", 0.0)) * 100, 1),
        "tilt_before_deg": before.get("tilt"),
        "tilt_after_deg": after.get("tilt"),
    }
    lines = []
    if out["points_before"] and out["points_after"] is not None:
        lines.append(
            f"{out['points_after']:,} of {out['points_before']:,} points kept "
            f"({out['points_before'] - out['points_after']:,} left out)."
        )

    def lengths(ws: list) -> str:
        return ", ".join(f"{w.get('len', 0):.1f} m long" for w in ws)

    wall_line = f"walls: {len(b_walls)} before, {len(a_walls)} now"
    if gone:
        wall_line += f"; {len(gone)} no longer found ({lengths(gone)})"
    if new:
        wall_line += f"; {len(new)} newly found ({lengths(new)})"
    lines.append(wall_line + ".")
    if abs(out["floor_moved_cm"]) >= 0.5:
        lines.append(
            f"the floor it found moved {abs(out['floor_moved_cm']):.0f} cm "
            f"{'up' if out['floor_moved_cm'] > 0 else 'down'}."
        )
    if (
        out["tilt_before_deg"] is not None
        and out["tilt_after_deg"] is not None
        and abs(out["tilt_after_deg"] - out["tilt_before_deg"]) >= 0.05
    ):
        lines.append(f"its levelling changed from {out['tilt_before_deg']:.2f} to {out['tilt_after_deg']:.2f} degrees.")
    out["lines"] = lines
    return out
