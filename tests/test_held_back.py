"""Moves the collateral guard kept back are saved with the run (last_run.held_back) for the bench's A/B panel."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import numpy as np  # noqa: E402

from open_point_stitch.server import _held_back_rows, _held_back_sigma  # noqa: E402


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


def _sheet(seed: int, noise_m: float, x0: float = 0.0):
    """A 2 x 2 m patch of floor at 1 cm spacing, `noise_m` of scatter across it, as a prepared scan's down cloud."""
    import open3d as o3d
    rng = np.random.default_rng(seed)
    g = np.stack(np.meshgrid(np.arange(0, 2, 0.01), np.arange(0, 2, 0.01)), -1).reshape(-1, 2)
    g = g + rng.uniform(-0.003, 0.003, g.shape)
    pts = np.c_[g[:, 0] + x0, g[:, 1], rng.normal(0, noise_m, len(g)) if noise_m else np.zeros(len(g))]
    return o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts))


class _Prep:
    def __init__(self, name, down):
        self.name, self.down = name, down


class _Pose:
    def matrix(self):
        return np.eye(4)


def test_sigma_per_neighbour_tells_a_crisp_overlap_from_a_fuzzy_one():
    """Scan a (crisp) overlaps b (crisp) and c (2 cm of scatter). Each neighbour gets the thickness of the overlap:
    small for a-b, larger for a-c, and c's own side is the thick one."""
    from open_point_stitch.config import PipelineConfig
    cfg = PipelineConfig()
    prepared = [_Prep("hb-a", _sheet(1, 0.0)), _Prep("hb-b", _sheet(2, 0.0, 0.5)), _Prep("hb-c", _sheet(3, 0.02, -0.5))]
    report = {"moves": [{"scan": "hb-a", "helped": [["hb-b", 0.2, 0.6]], "hurt": [["hb-c", 0.6, 0.4]]}],
              "suggestions": {"hb-a": {"yaw_deg": 0.0, "x_m": 0.05, "y_m": 0.0, "z_m": 0.0}}}
    sigma = _held_back_sigma(report, prepared, {n: _Pose() for n in ("hb-a", "hb-b", "hb-c")}, cfg)
    b, c = sigma["hb-a"]["hb-b"], sigma["hb-a"]["hb-c"]
    print(f"    sigma a-b {b['sigma_m'] * 100:.2f} cm, a-c {c['sigma_m'] * 100:.2f} cm (c's side {c['other_m'] * 100:.2f} cm)")
    assert b["sigma_m"] < 0.005, b
    assert c["sigma_m"] > 2 * b["sigma_m"] and c["other_m"] > 0.01 and c["other_m"] > c["scan_m"], c
    rows = _held_back_rows(report, {"hb-a": {"yaw_deg": 0.0, "x_m": 0.0, "y_m": 0.0, "z_m": 0.0}}, sigma)
    assert rows[0]["sigma"] == sigma["hb-a"]


def test_sigma_is_left_out_when_not_measured():
    """Old runs and a failed thickness pass: no sigma key, and the bench falls back to equal weights."""
    by_name = {"a": {"yaw_deg": 0.0, "x_m": 0.0, "y_m": 0.0, "z_m": 0.0}}
    assert "sigma" not in _held_back_rows(_report(), by_name)[0]
    assert "sigma" not in _held_back_rows(_report(), by_name, {})[0]
    assert _held_back_sigma(_report(), [], {}, None) == {}


if __name__ == "__main__":
    from support import run_tests
    raise SystemExit(run_tests(globals()))
