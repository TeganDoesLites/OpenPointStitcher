"""Structure-first matching: the cloud used to find starting poses keeps the room and drops the furniture."""

from __future__ import annotations

import numpy as np
import open3d as o3d

from open_point_stitch.align_pair import _structure_cloud


def _room_with_furniture():
    rng = np.random.default_rng(3)
    n = 7000
    parts = [
        np.column_stack([rng.uniform(0, 5, n), np.zeros(n), rng.uniform(0, 2.6, n)]),
        np.column_stack([rng.uniform(0, 5, n), np.full(n, 4.0), rng.uniform(0, 2.6, n)]),
        np.column_stack([np.zeros(n), rng.uniform(0, 4, n), rng.uniform(0, 2.6, n)]),
        np.column_stack([np.full(n, 5.0), rng.uniform(0, 4, n), rng.uniform(0, 2.6, n)]),
        np.column_stack([rng.uniform(0, 5, 2 * n), rng.uniform(0, 4, 2 * n), np.zeros(2 * n)]),
        np.column_stack([rng.uniform(0, 5, 2 * n), rng.uniform(0, 4, 2 * n), np.full(2 * n, 2.6)]),
    ]
    structure = np.vstack(parts)
    furniture = np.vstack(
        [
            np.column_stack([rng.uniform(1.5, 3.5, 1500), np.full(1500, 2.0), rng.uniform(0.4, 0.9, 1500)]),
            np.column_stack([rng.uniform(1.5, 3.5, 1500), rng.uniform(1.4, 2.0, 1500), np.full(1500, 0.45)]),
            np.column_stack([rng.uniform(3.8, 4.4, 800), rng.uniform(0.6, 1.2, 800), np.full(800, 0.75)]),
        ]
    )
    pts = np.vstack([structure, furniture]) + rng.normal(0, 0.003, (len(structure) + len(furniture), 3))
    pts[:, 2] -= 1.3  # the scanner sits 1.3 m above the floor, so the floor is not at height 0
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(pts)
    pcd.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.15, max_nn=30))
    return pcd, len(structure)


def _kept_split(pcd, kept, n_structure):
    index = {tuple(p): i for i, p in enumerate(np.round(np.asarray(pcd.points), 9))}
    ids = np.array([index[tuple(p)] for p in np.round(np.asarray(kept.points), 9)])
    return (ids < n_structure).sum(), (ids >= n_structure).sum()


def test_the_matching_cloud_keeps_the_room_and_drops_the_furniture():
    pcd, n_structure = _room_with_furniture()
    kept = _structure_cloud(pcd, 0.2)
    room, furniture = _kept_split(pcd, kept, n_structure)
    n_furniture = len(pcd.points) - n_structure
    assert room / n_structure > 0.9, f"kept only {room} of {n_structure} room points"
    assert furniture / n_furniture < 0.1, f"kept {furniture} of {n_furniture} furniture points"
    print(f"    kept {room} of {n_structure} room points and {furniture} of {n_furniture} furniture points")


def test_a_scan_that_is_mostly_furniture_is_matched_whole():
    pcd, _ = _room_with_furniture()
    kept = _structure_cloud(pcd, 0.99)
    assert len(kept.points) == len(pcd.points), "a scan with little structure must keep every point"
