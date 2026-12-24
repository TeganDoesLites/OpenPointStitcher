"""A synthetic three-floor building as scan previews (walls and floor points), with known poses, for lining layers up.

Basement and ground floor share a 10 x 8 m outline; the basement's outside walls are thicker, so their inner faces sit
INSET metres further in. The top floor is smaller (6 x 8 m), so one of its outside walls stands over a room below. An
interior wall at x = 4 stacks on every floor. Each room is one scan, in its own turned and shifted frame."""

from __future__ import annotations

import copy
import math

import numpy as np

from open_point_stitch.lib.poses import ScanPose, carry_pose, rot2

INSET = 0.08
T = 0.12  # interior wall thickness
ROOMS = {
    "Basement": [((INSET, INSET), (4 - T / 2, 8 - INSET)), ((4 + T / 2, INSET), (10 - INSET, 8 - INSET))],
    "Ground": [((0, 0), (4 - T / 2, 8)), ((4 + T / 2, 0), (10, 5 - T / 2)), ((4 + T / 2, 5 + T / 2), (10, 8))],
    "Upper": [((0, 0), (4 - T / 2, 8)), ((4 + T / 2, 0), (6, 8))],
}
FLOOR_Z = {"Basement": 0.0, "Ground": 2.7, "Upper": 5.4}


def _room_payload(lo, hi, yaw_deg: float, at) -> dict:
    """A box room's four walls and its floor points, in a scan frame turned by yaw_deg and set at `at`."""
    r = rot2(-math.radians(yaw_deg))

    def local(p):
        return r @ (np.asarray(p, float) - np.asarray(at, float))

    (x0, y0), (x1, y1) = lo, hi
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    walls = []
    for k in range(4):
        a, b = local(corners[k]), local(corners[(k + 1) % 4])
        walls.append(
            {
                "i": k,
                "x1": float(a[0]),
                "y1": float(a[1]),
                "x2": float(b[0]),
                "y2": float(b[1]),
                "len": float(np.linalg.norm(b - a)),
                "h": 2.4,
                "kind": "full",
                "z_lo": 0.0,
                "z_hi": 2.4,
            }
        )
    gx, gy = np.meshgrid(np.arange(x0 + 0.025, x1, 0.05), np.arange(y0 + 0.025, y1, 0.05))
    xy = np.column_stack([gx.ravel(), gy.ravel()]) - np.asarray(at, float)
    xy = xy @ r.T
    return {"walls": walls, "xy": xy.round(4).tolist(), "h": [0.0] * len(xy), "floor_z": 0.0}


def building(rooms: dict | None = None, seed: int = 3) -> tuple[dict, dict]:
    """(placement, payloads) with every scan at its true pose; the first scan is the reference. Layers ROOMS lacks
    stand 2.7 m apart in the order given."""
    rooms = rooms or ROOMS
    rng = np.random.default_rng(seed)
    scans, payloads = [], {}
    for level, (layer, boxes) in enumerate(rooms.items()):
        for k, (lo, hi) in enumerate(boxes):
            name = f"{layer} {k + 1}"
            yaw = float(rng.uniform(0, 360))
            at = (np.asarray(lo) + np.asarray(hi)) / 2 + rng.uniform(-0.5, 0.5, 2)
            payloads[name] = {"name": name, **_room_payload(lo, hi, yaw, at)}
            scans.append(
                {
                    "name": name,
                    "layer": layer,
                    "yaw_deg": yaw,
                    "x_m": float(at[0]),
                    "y_m": float(at[1]),
                    "z_m": FLOOR_Z.get(layer, 2.7 * level),
                    "floor_z_local_m": 0.0,
                    "level_rotation": np.eye(3).tolist(),
                }
            )
    placement = {
        "layers": [{"name": n} for n in rooms],
        "scans": scans,
        "reference_scan": scans[0]["name"],
    }
    return placement, payloads


def nudged(placement: dict, layer: str, turn_deg: float, shift) -> dict:
    """A copy with one layer's scans turned about the world origin and shifted together."""
    out = copy.deepcopy(placement)
    for s in out["scans"]:
        if s["layer"] == layer:
            p = carry_pose(ScanPose.from_dict(s), turn_deg, np.array([shift[0], shift[1], 0.0]))
            s["yaw_deg"], s["x_m"], s["y_m"] = p.yaw_deg, p.x_m, p.y_m
    return out
