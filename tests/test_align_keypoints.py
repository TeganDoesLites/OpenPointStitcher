"""The keypoint aligner's robust 4-DOF solver (align_keypoints) and its opt-in wiring."""
from __future__ import annotations

import os
import sys

import numpy as np
import open3d as o3d

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from open_point_stitch.align_keypoints import (consistency_graph, greedy_clique, keypoint_candidates,  # noqa: E402
                                               solve_4dof)
from open_point_stitch.config import PipelineConfig  # noqa: E402


def _yaw(deg):
    r = np.radians(deg)
    return np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1.0]])


def test_solver_survives_mostly_wrong_matches():
    rng = np.random.default_rng(3)
    n_good, n_bad = 40, 160                      # 80% of matches wrong
    a = rng.uniform([-4, -4, 0], [4, 4, 2.5], (n_good + n_bad, 3))
    r, t = _yaw(37.0), np.array([1.2, -0.7, 0.05])
    b = a @ r.T + t + rng.normal(0, 0.01, a.shape)
    b[n_good:] = rng.uniform([-6, -6, 0], [6, 6, 2.5], (n_bad, 3))   # wrong matches land anywhere
    sol = solve_4dof(a, b, noise=0.03)
    assert sol is not None
    assert abs(np.degrees(sol.yaw) - 37.0) < 0.5
    assert np.linalg.norm(sol.t - t) < 0.03
    assert set(sol.inliers.tolist()) <= set(range(n_good))
    assert len(sol.inliers) >= 0.8 * n_good


def test_yaw_near_the_seam():
    rng = np.random.default_rng(4)
    a = rng.uniform([-3, -3, 0], [3, 3, 2], (30, 3))
    for deg in (179.6, -179.6):
        b = a @ _yaw(deg).T
        sol = solve_4dof(a, b, noise=0.02)
        assert sol is not None
        err = (np.degrees(sol.yaw) - deg + 180) % 360 - 180
        assert abs(err) < 0.5


def test_consistency_uses_height_difference():
    a = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 1.0]])
    b = np.array([[0, 0, 0], [0, 1, 0], [1, 0, 0.0]])    # third match: plan distance fine, height wrong
    g = consistency_graph(a, b, 0.02)
    assert g[0, 1] and not g[0, 2]
    assert len(greedy_clique(g)[0]) == 2


def test_too_few_matches_gives_no_answer():
    a = np.zeros((3, 3))
    assert solve_4dof(a, a, 0.02) is None


def _room(seed=0):
    """A 6 x 4 x 2.6 m room with an alcove, sampled like a phone scan, plus a box of furniture."""
    rng = np.random.default_rng(seed)
    pts = []
    for x0, x1, y0, y1 in ((0, 6, 0, 0), (0, 6, 4, 4), (0, 0, 0, 4), (6, 6, 0, 2.5), (6, 7, 2.5, 2.5),
                           (7, 7, 2.5, 4), (6, 7, 4, 4)):
        n = int(max(abs(x1 - x0), abs(y1 - y0)) * 900)
        u = rng.uniform(0, 1, n)
        pts.append(np.column_stack([x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, rng.uniform(0, 2.6, n)]))
    for z in (0.0, 2.6):
        xy = rng.uniform([0, 0], [7, 4], (6000, 2))
        pts.append(np.column_stack([xy, np.full(len(xy), z)]))
    box = rng.uniform([2, 1.5, 0], [3, 2.2, 0.8], (1500, 3))
    pts.append(box)
    p = np.vstack(pts)
    return p + rng.normal(0, 0.004, p.shape)


def _prep(points, voxel=0.05):
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(points))
    down = pc.voxel_down_sample(voxel)
    down.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=voxel * 2, max_nn=30))
    down.orient_normals_consistent_tangent_plane(k=10)
    fpfh = o3d.pipelines.registration.compute_fpfh_feature(
        down, o3d.geometry.KDTreeSearchParamHybrid(radius=voxel * 5, max_nn=100))
    return down, np.asarray(fpfh.data)


def test_keypoint_candidates_recover_a_turned_and_shifted_scan():
    room = _room()
    yaw, shift = 63.0, np.array([2.0, -1.0, 0.0])
    moved = room @ _yaw(yaw).T + shift
    src, sf = _prep(room)
    tgt, tf = _prep(moved)
    cands = keypoint_candidates(src, tgt, sf, tf, noise=0.05)
    assert cands, "the solver should find at least one pose"
    want = np.eye(4)
    want[:3, :3] = _yaw(yaw)
    want[:3, 3] = shift
    best = min(cands, key=lambda c: np.linalg.norm(c[:3, 3] - shift))
    ang = np.degrees(np.arctan2(best[1, 0], best[0, 0]))
    assert abs((ang - yaw + 180) % 360 - 180) < 2.0
    assert np.linalg.norm(best[:3, 3] - shift) < 0.15


def test_off_by_default():
    assert PipelineConfig().use_keypoint_solver is False


if __name__ == "__main__":
    from support import run_tests
    raise SystemExit(run_tests(globals()))
