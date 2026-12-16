"""Moves the collateral guard kept back are saved with the run (last_run.held_back) for the bench's A/B panel."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from open_point_stitch.server import _held_back_rows  # noqa: E402


def _report():
    return {"moves": [{"scan": "a", "moved_m": 0.06, "turned_deg": 0.4, "helped": [["b", 0.11, 0.52]],
                       "hurt": [["c", 0.51, 0.36]], "guarded": True},
                      {"scan": "d", "moved_m": 0.01, "turned_deg": 0.0, "helped": [], "hurt": [], "guarded": False}],
            "suggestions": {"a": {"yaw_deg": 26.5, "x_m": 0.03, "y_m": -3.9, "z_m": -0.02}}}


def test_row_has_kept_and_suggested_poses_and_fits():
    by_name = {"a": {"name": "a", "yaw_deg": 26.1, "x_m": 0.0, "y_m": -3.95, "z_m": -0.01},
               "d": {"name": "d", "yaw_deg": 0.0, "x_m": 1.0, "y_m": 1.0, "z_m": 0.0}}
    rows = _held_back_rows(_report(), by_name)
    assert len(rows) == 1, rows                      # only the guarded scan, not every scan that moved
    r = rows[0]
    assert r["scan"] == "a"
    assert r["kept"] == {"yaw_deg": 26.1, "x_m": 0.0, "y_m": -3.95, "z_m": -0.01}
    assert r["suggested"]["x_m"] == 0.03
    assert r["helped"] == [["b", 0.11, 0.52]] and r["hurt"] == [["c", 0.51, 0.36]]
    assert r["moved_m"] == 0.06 and r["turned_deg"] == 0.4


def test_scan_missing_from_placement_is_skipped():
    assert _held_back_rows(_report(), {}) == []


def test_no_suggestions_gives_empty_list():
    assert _held_back_rows({"moves": [], "suggestions": {}}, {"a": {}}) == []


if __name__ == "__main__":
    from support import run_tests
    raise SystemExit(run_tests(globals()))
