"""Small helpers the anchor-alignment tests share: a scan payload built from world points, and the local points a scan
sees from its true pose."""

from __future__ import annotations

import numpy as np

from open_point_stitch.lib.poses import yaw_matrix2


def payload_from_points(pts):
    return {
        "xy": pts[:, :2].tolist(),
        "h": pts[:, 2].tolist(),
        "level_rotation": np.eye(3).tolist(),
        "floor_z": 0.0,
    }


def true_local(world, pose):
    """A scan's own local points for world points seen from its TRUE pose (yaw only, as these tests use)."""
    xy = (world[:, :2] - [pose.x_m, pose.y_m]) @ yaw_matrix2(pose.yaw_deg)
    return np.column_stack([xy, world[:, 2] - pose.z_m])
