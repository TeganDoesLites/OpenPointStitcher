"""The coarse-to-fine density-grid aligner (align_grid) and its opt-in wiring."""
from __future__ import annotations

import os
import sys

import numpy as np
import open3d as o3d

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from open_point_stitch.align_grid import grid_candidates, grid_guesses  # noqa: E402
from open_point_stitch.config import PipelineConfig  # noqa: E402


def _yaw(deg):
    r = np.radians(deg)
    return np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1.0]])


def _wall(rng, x1, y1, x2, y2, h=2.6, n=2500):
    t = rng.random(n)
    return np.c_[x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, rng.random(n) * h]


def _room(seed=0):
    """An L-shaped room (no symmetry to fool the turn), a doorway gap, a column and a floor."""
    rng = np.random.default_rng(seed)
    parts = [_wall(rng, 0, 0, 8, 0), _wall(rng, 8, 0, 8, 4), _wall(rng, 8, 4, 4, 4), _wall(rng, 4, 4, 4, 7),
             _wall(rng, 4, 7, 0, 7), _wall(rng, 0, 7, 0, 4.2), _wall(rng, 0, 3.2, 0, 0)]
    floor = np.c_[rng.random(8000) * 8, rng.random(8000) * 7, np.zeros(8000)]
    floor = floor[~((floor[:, 0] > 4) & (floor[:, 1] > 4))]
    col = np.c_[6 + rng.normal(0, 0.1, 800), 2 + rng.normal(0, 0.1, 800), rng.random(800) * 2.6]
    pts = np.vstack(parts + [floor, col])
    return pts + rng.normal(0, 0.01, pts.shape)


def test_recovers_turn_and_shift():
    tgt = _room(0)
    src_world = _room(1)
    keep = src_world[:, 0] < 6.5                          # the source saw only part of the room
    src_world = src_world[keep]
    # source frame: world turned by -37 deg and moved, so source -> target is +37 deg and the opposite move
    src = (src_world - [2.0, 1.0, 0]) @ _yaw(-37).T
    g = grid_guesses(src, tgt, top_k=3)
    assert g, "no guesses"
    moved = src[:, :2] @ np.array([[np.cos(g[0].yaw), -np.sin(g[0].yaw)], [np.sin(g[0].yaw), np.cos(g[0].yaw)]]).T \
        + g[0].shift
    err = np.median(np.linalg.norm(moved - src_world[:, :2], axis=1))
    assert err < 0.06, f"median error {err:.3f} m, yaw {np.degrees(g[0].yaw):.1f}"


def test_scores_are_normalised_and_best_first():
    tgt = _room(0)
    src = _room(2) @ _yaw(90).T
    g = grid_guesses(src, tgt, top_k=3)
    assert all(0 < x.score <= 1.0 for x in g)
    assert [x.score for x in g] == sorted((x.score for x in g), reverse=True)


def test_too_few_points_gives_nothing():
    assert grid_guesses(np.zeros((10, 3)), _room(0)) == []


def test_candidates_are_raw_frame_transforms():
    tgt = _room(0)
    src = (_room(3) - [1.0, -0.5, 0]) @ _yaw(25).T
    a, b = o3d.geometry.PointCloud(), o3d.geometry.PointCloud()
    a.points = o3d.utility.Vector3dVector(src + [0, 0, 1.3])   # raw frames: floors not at 0
    b.points = o3d.utility.Vector3dVector(tgt + [0, 0, -0.4])
    c = grid_candidates(a, b, top_k=2)
    assert c and c[0].shape == (4, 4)
    moved = (src + [0, 0, 1.3]) @ c[0][:3, :3].T + c[0][:3, 3]
    truth = (src @ _yaw(-25).T + [1.0, -0.5, 0]) + [0, 0, -0.4]
    assert np.median(np.linalg.norm(moved - truth, axis=1)) < 0.08


def test_off_by_default():
    assert PipelineConfig().use_grid_aligner is False


if __name__ == "__main__":
    from support import run_tests
    raise SystemExit(run_tests(globals()))
