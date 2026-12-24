"""Learning from the user's choices: recorded choices and hand moves."""

from __future__ import annotations

import json
import logging
import math
import os
from typing import TYPE_CHECKING

from open_point_stitch import learn_choices, measurement_accuracy, project as project_mod
from open_point_stitch.server_measurements import project_layout

if TYPE_CHECKING:
    from open_point_stitch.server_session import App

log = logging.getLogger(__name__)


def _measured_at(out_dir: str, scan: str, entry: dict | None) -> dict | None:
    """How far the site measurements touching scan read from the tape (summed, m) with it at A and at B, or None when
    none touch it or they cannot be read."""
    if not entry:
        return None
    try:
        layout, _ = project_layout(out_dir)
        mine = [m for m in layout.measurements if scan in (m["a"]["scan"], m["b"]["scan"])]
        me = layout.scans.get(scan)
        if not mine or me is None:
            return None
        out = {"n": len(mine), "target_m": measurement_accuracy.ACCURACY_TARGET_M}
        for side, p in (("A", entry["start"]), ("B", entry["end"])):
            me.x, me.y, me.yaw = p["x_m"], p["y_m"], math.radians(p["yaw_deg"])
            got = [measurement_accuracy.reading(layout, m) for m in mine]
            got = [abs(r["diff_m"]) for r in got if not r["gone"]]
            out[side] = sum(got) if got else None
        return out
    except Exception:  # noqa: BLE001 - an answer is kept without it
        log.warning("site measurements for a choice could not be read", exc_info=True)
        return None


def _run_clues(out_dir: str) -> dict | None:
    try:
        with open(os.path.join(out_dir, learn_choices.RUN_CLUES_FILE)) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _record_choice(app: App, body: dict) -> dict:
    """One answer from the held-back panel: written with the run's clues for that scan, then the model refitted."""
    scan, answer = body.get("scan"), body.get("answer")
    if not isinstance(scan, str) or learn_choices.label(answer) is None:
        raise ValueError("a choice needs a scan and an answer: A, B, tie or a number from 0 to 1")
    if not learn_choices.learning_on(learn_choices.user_dir(app.out_dir)):
        return {**learn_choices.status(app.out_dir), "recorded": False}
    entry = ((_run_clues(app.out_dir) or {}).get("scans") or {}).get(scan)
    entry = entry if entry and entry.get("kind") == "held_back" else None
    if entry and not all(
        learn_choices.same_pose(entry[k], body.get(w)) for k, w in (("start", "kept"), ("end", "suggested"))
    ):
        entry = None  # the clues are from another run than the panel's row
    project = os.path.basename(os.path.abspath(app.out_dir))
    line = learn_choices.choice_line(project, scan, answer, entry, _measured_at(app.out_dir, scan, entry))
    learn_choices.record(app.out_dir, line)
    learn_choices.retrain(app.out_dir)
    return {**learn_choices.status(app.out_dir), "recorded": True, "with_clues": bool(entry)}


def _learn_from_hand_moves(app: App, moves: list) -> int:
    """Hand moves that take back a recent run's move, recorded as weak answers. Returns how many."""
    udir = learn_choices.user_dir(app.out_dir)
    if not learn_choices.learning_on(udir):
        return 0
    clean = [m for m in (project_mod.clean_hand_move(x) for x in (moves if isinstance(moves, list) else [])) if m]
    project = os.path.basename(os.path.abspath(app.out_dir))
    lines = learn_choices.undone_runs(project, _run_clues(app.out_dir), clean)
    for line in lines:
        learn_choices.record(app.out_dir, line)
    if lines:
        learn_choices.retrain(app.out_dir)
    return len(lines)
