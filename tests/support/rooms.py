"""Small synthetic rooms the backend tests share: a floor and two walls meeting in a corner, plain or coloured, and the
.pts files the preview builder reads. Each draws from the rng in a fixed order, so a seed always gives the same room."""

from __future__ import annotations

import numpy as np
import open3d as o3d

from open_point_stitch.pts_file import write_pts


def corner_room(rng, n=800):
    """Floor (z = 0, 6 x 6 m) and two 2.5 m walls at x = -3 and y = -3: real geometry for ICP to lock onto."""
    floor = np.column_stack([rng.uniform(-3, 3, n), rng.uniform(-3, 3, n), np.zeros(n)])
    wall1 = np.column_stack([np.full(n // 2, -3.0), rng.uniform(-3, 3, n // 2), rng.uniform(0, 2.5, n // 2)])
    wall2 = np.column_stack([rng.uniform(-3, 3, n // 2), np.full(n // 2, -3.0), rng.uniform(0, 2.5, n // 2)])
    return np.vstack([floor, wall1, wall2])


def coloured_corner_room(rng, n=3000, floor_x=(-3, 3), floor_y=(-2, 2), grey=False):
    """(points, rgb): a floor and walls at x = -3 and y = -3, 3 mm of scatter, each surface its own colour (tan floor,
    blue and red walls) unless grey. The floor is not square, so the three normals are told apart."""
    floor = np.column_stack([rng.uniform(*floor_x, n), rng.uniform(*floor_y, n), rng.normal(0, 0.003, n)])
    wall_x = np.column_stack(
        [np.full(n, -3.0) + rng.normal(0, 0.003, n), rng.uniform(-3, 3, n), rng.uniform(0, 2.5, n)]
    )
    wall_y = np.column_stack(
        [rng.uniform(-3, 3, n), np.full(n, -3.0) + rng.normal(0, 0.003, n), rng.uniform(0, 2.5, n)]
    )
    pts = np.vstack([floor, wall_x, wall_y])
    if grey:
        rgb = np.full((len(pts), 3), 0.4)
    else:
        rgb = np.repeat([[0.75, 0.70, 0.60], [0.20, 0.25, 0.70], [0.70, 0.20, 0.20]], n, axis=0)
    return pts, np.clip(rgb + rng.normal(0, 0.02, rgb.shape), 0, 1)


def cloud(pts, rgb=None):
    """An Open3D point cloud of pts, coloured if rgb is given."""
    p = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(np.asarray(pts, dtype=float)))
    if rgb is not None:
        p.colors = o3d.utility.Vector3dVector(rgb)
    return p


def box_room_parts(rng, n=6000):
    """A 6 x 4 m room: floor and four 2.6 m walls, 4 mm of scatter. A list of point arrays, to add furniture to."""
    parts = [np.column_stack([rng.uniform(0, 6, n), rng.uniform(0, 4, n), rng.normal(0, 0.004, n)])]
    for x0, y0, x1, y1 in ((0, 0, 6, 0), (0, 4, 6, 4), (0, 0, 0, 4), (6, 0, 6, 4)):
        t = rng.uniform(0, 1, n)
        parts.append(
            np.column_stack(
                [
                    x0 + t * (x1 - x0) + rng.normal(0, 0.004, n),
                    y0 + t * (y1 - y0) + rng.normal(0, 0.004, n),
                    rng.uniform(0, 2.6, n),
                ]
            )
        )
    return parts


def write_corner_room(path: str, seed: int, drop: float = 0.0, tip_deg: float = 0.0) -> int:
    """A 6 x 4 m floor and two walls with random colours, written as a .pts file the previews are built from: the
    floor `drop` m below the scanner, then the whole room tipped tip_deg about x (as a raked floor looks). Returns how
    many points it wrote."""
    rng = np.random.default_rng(seed)
    floor = np.column_stack([rng.uniform(0, 6, 5000), rng.uniform(0, 4, 5000), rng.normal(0, 0.004, 5000)])
    wall_a = np.column_stack([rng.uniform(0, 6, 3000), rng.normal(0, 0.004, 3000), rng.uniform(0, 2.6, 3000)])
    wall_b = np.column_stack([rng.normal(0, 0.004, 3000), rng.uniform(0, 4, 3000), rng.uniform(0, 2.6, 3000)])
    pts = np.vstack([floor, wall_a, wall_b]) - [0.0, 0.0, drop]
    a = np.radians(tip_deg)
    pts = pts @ np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]]).T
    write_pts(path, pts, rng.integers(0, 256, size=(len(pts), 3)) / 255.0)
    return len(pts)
