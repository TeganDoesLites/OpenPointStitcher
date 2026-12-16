"""Edge features (find_edges): normals, crease points, point-to-edge distance and direction, and room corners, on a
synthetic room corner with phone-like noise."""
from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from open_point_stitch.find_edges import edge_features, edge_keypoints, room_corners  # noqa: E402


def _corner(noise: float = 0.003, step: float = 0.03, seed: int = 0) -> np.ndarray:
    """Two walls meeting at x = y = 0 (wall A on y = 0 for x in 0..2, wall B on x = 0 for y in 0..2), 2.4 m tall,
    and a floor at z = 0 for x, y in 0..2."""
    rng = np.random.default_rng(seed)
    s = np.arange(step / 2, 2.0, step)
    z = np.arange(step / 2, 2.4, step)
    sx, sz = np.meshgrid(s, z)
    a = np.column_stack([sx.ravel(), np.zeros(sx.size), sz.ravel()])
    b = np.column_stack([np.zeros(sx.size), sx.ravel(), sz.ravel()])
    fx, fy = np.meshgrid(s, s)
    f = np.column_stack([fx.ravel(), fy.ravel(), np.zeros(fx.size)])
    pts = np.vstack([a, b, f])
    return pts + rng.normal(0, noise, pts.shape)


def test_flat_wall_has_no_creases():
    rng = np.random.default_rng(1)
    s = np.arange(0, 2, 0.03)
    x, z = np.meshgrid(s, s)
    wall = np.column_stack([x.ravel(), rng.normal(0, 0.003, x.size), z.ravel()])
    f = edge_features(wall)
    # Edges of the patch itself crease a little; the middle must not.
    middle = (np.abs(wall[:, 0] - 1) < 0.6) & (np.abs(wall[:, 2] - 1) < 0.6)
    assert f.crease[middle].mean() < 0.02
    assert np.median(np.abs(f.normals[middle, 1])) > 0.98


def test_point_to_edge_distance_and_direction():
    pts = _corner()
    f = edge_features(pts)
    assert f.crease.any()
    # A point on wall A, 0.4 m from the corner and well above the floor: nearest edge is the vertical corner line.
    i = np.argmin(np.linalg.norm(pts - [0.4, 0.0, 1.5], axis=1))
    assert abs(f.distance[i] - 0.4) < 0.05
    assert f.direction[i] @ np.array([-1.0, 0.0, 0.0]) > 0.95
    assert abs(f.edge_axis[i, 2]) > 0.95                        # the corner line is vertical
    # A wall point 0.25 m above the floor: nearest edge is the wall-floor line below it.
    j = np.argmin(np.linalg.norm(pts - [1.2, 0.0, 0.25], axis=1))
    assert abs(f.distance[j] - 0.25) < 0.05
    assert f.direction[j] @ np.array([0.0, 0.0, -1.0]) > 0.95


def test_room_corner_found_where_walls_meet():
    pts = _corner()
    corners = room_corners(pts)
    assert corners, "the vertical crease where the walls meet should be a corner"
    c = corners[0]
    assert np.linalg.norm(c.xy) < 0.05
    assert c.z_high - c.z_low > 1.5


def test_no_corner_without_creases():
    rng = np.random.default_rng(2)
    s = np.arange(0, 2, 0.03)
    x, z = np.meshgrid(s, s)
    wall = np.column_stack([x.ravel(), rng.normal(0, 0.002, x.size), z.ravel()])
    assert room_corners(wall) == [] or all(np.linalg.norm(c.xy - [1, 0]) > 0.8 for c in room_corners(wall))


def test_keypoints_are_creases_and_spread_out():
    pts = _corner()
    f = edge_features(pts)
    kp = edge_keypoints(pts, 200, np.random.default_rng(0), f)
    assert 0 < len(kp) <= 200
    assert f.crease[kp].all()
    d = np.linalg.norm(pts[kp][:, None] - pts[kp][None], axis=2)
    np.fill_diagonal(d, np.inf)
    assert d.min() > 0.02


if __name__ == "__main__":
    from support import run_tests
    raise SystemExit(run_tests(globals()))
