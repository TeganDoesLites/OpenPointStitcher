"""Surfaces as flat polygons: a synthetic room (four walls, one with a doorway and one with a window, floor, ceiling, a
box and stray points) gives one polygon per surface, the strays are dropped, the openings stay open, no two polygons
cross, the low level has fewer polygons than the mid one, and the OBJ and DXF hold the right faces."""

from __future__ import annotations

import functools

import numpy as np

from open_point_stitch.export_polygons import (
    LOW,
    MID,
    Patch,
    Polygon,
    Settings,
    _plane_axes,
    crossings,
    dxf_text,
    find_patches,
    mesh,
    obj_text,
    polygons,
    triangulate,
    untangle,
)

ROOM = (5.0, 4.0, 2.5)  # x, y, height
DOOR = (1.5, 2.4, 0.0, 2.0)  # on the y = 0 wall: x from, x to, z from, z to
WINDOW = (1.5, 2.5, 1.0, 2.0)  # on the x = 5 wall: y from, y to, z from, z to
BOX = (3.2, 3.8, 2.4, 3.0, 0.8)  # x from, x to, y from, y to, height
STAND = np.array([1.5, 2.0, 1.2])  # where the scan stood


def _sheet(rng, a, b, c, step=0.012):
    """Points on the rectangle from corner a spanned by vectors b - a and c - a, with 2 mm noise."""
    a, b, c = (np.asarray(x, float) for x in (a, b, c))
    nu = max(2, int(np.linalg.norm(b - a) / step))
    nv = max(2, int(np.linalg.norm(c - a) / step))
    s, t = np.meshgrid((np.arange(nu) + 0.5) / nu, (np.arange(nv) + 0.5) / nv)
    p = a + s.reshape(-1, 1) * (b - a) + t.reshape(-1, 1) * (c - a)
    return p + rng.normal(0, 0.002, p.shape)


def room_points(seed: int = 3) -> np.ndarray:
    rng = np.random.default_rng(seed)
    X, Y, H = ROOM
    parts = [
        _sheet(rng, [0, 0, 0], [X, 0, 0], [0, Y, 0]),  # floor
        _sheet(rng, [0, 0, H], [X, 0, H], [0, Y, H]),  # ceiling
        _sheet(rng, [0, Y, 0], [X, Y, 0], [0, Y, H]),  # far wall
        _sheet(rng, [0, 0, 0], [0, Y, 0], [0, 0, H]),  # left wall
        _sheet(rng, [X, 0, 0], [X, Y, 0], [X, 0, H]),  # right wall, window cut below
        _sheet(rng, [0, 0, 0], [X, 0, 0], [0, 0, H]),  # near wall, doorway cut below
    ]
    x0, x1, y0, y1, bh = BOX
    parts += [
        _sheet(rng, [x0, y0, bh], [x1, y0, bh], [x0, y1, bh]),
        _sheet(rng, [x0, y0, 0], [x1, y0, 0], [x0, y0, bh]),
        _sheet(rng, [x0, y1, 0], [x1, y1, 0], [x0, y1, bh]),
        _sheet(rng, [x0, y0, 0], [x0, y1, 0], [x0, y0, bh]),
        _sheet(rng, [x1, y0, 0], [x1, y1, 0], [x1, y0, bh]),
    ]
    p = np.concatenate(parts)
    d0, d1, dz0, dz1 = DOOR
    w0, w1, wz0, wz1 = WINDOW
    door = (np.abs(p[:, 1]) < 0.01) & (p[:, 0] > d0) & (p[:, 0] < d1) & (p[:, 2] < dz1)
    window = (np.abs(p[:, 0] - X) < 0.01) & (p[:, 1] > w0) & (p[:, 1] < w1) & (p[:, 2] > wz0) & (p[:, 2] < wz1)
    under_box = (np.abs(p[:, 2]) < 0.01) & (p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)
    p = p[~(door | window | under_box)]
    strays = np.concatenate([rng.normal([2.5, 1.0, 1.6], 0.03, (40, 3)), rng.uniform([0, 0, 0], ROOM, (60, 3))])
    return np.concatenate([p, strays])


@functools.lru_cache(maxsize=1)
def _found(seed: int = 3):
    pts = room_points(seed)
    rgb = np.full((len(pts), 3), 0.6)
    rgb[pts[:, 2] < 0.01] = [0.6, 0.4, 0.2]  # a brown floor
    return find_patches([("room", pts, rgb, STAND)], Settings(), floors=[(*STAND[:2], 0.0)])


def _cross2(a, b) -> float:
    return float(a[0] * b[1] - a[1] * b[0])


def _covers(polys, xyz, normal_axis) -> bool:
    """Whether any polygon facing along normal_axis covers the point (its plane within 3 cm)."""
    for p in polys:
        n = p.patch.normal
        if abs(n[normal_axis]) < 0.99 or abs(xyz @ n - p.patch.offset) > 0.03:
            continue
        verts, tris = mesh(p)
        uv = p.to_2d(verts)
        q = p.to_2d(xyz[None])[0]
        for a, b, c in tris:
            t = uv[[a, b, c]]
            d = [_cross2(t[(k + 1) % 3] - t[k], q - t[k]) for k in range(3)]
            if min(d) >= 0:
                return True
    return False


def test_synthetic_room_gives_one_polygon_per_surface_and_drops_the_strays():
    patches, found = _found()
    mid, _ = polygons(patches, MID)
    kinds = sorted(p.patch.kind for p in mid)
    assert kinds.count("WALLS") == 4, kinds
    assert kinds.count("FLOORS") == 1 and kinds.count("CEILINGS") == 1, kinds
    assert kinds.count("OBJECTS") == 5, kinds  # the box: top and four sides, not its unseen bottom
    assert found.stray_pools > 0
    stray = np.array([2.5, 1.0, 1.6])
    for p in mid:
        assert abs(stray @ p.patch.normal - p.patch.offset) > 0.1 or not _covers(
            [p], stray, int(np.argmax(np.abs(p.patch.normal)))
        )
    floor = next(p for p in mid if p.patch.kind == "FLOORS")
    assert floor.patch.normal[2] > 0.99 and abs(floor.patch.offset) < 0.01  # faces up, on z = 0
    assert np.allclose(floor.patch.colour, [0.6, 0.4, 0.2], atol=0.05)
    assert floor.patch.scans == {"room": floor.patch.points}
    ceiling = next(p for p in mid if p.patch.kind == "CEILINGS")
    assert ceiling.patch.normal[2] < -0.99  # seen from below, the only side the scan saw
    assert abs(floor.area() - (ROOM[0] * ROOM[1] - 0.36)) < 0.6  # the floor under the box stays empty


def test_doorway_and_window_stay_open_and_walls_are_whole():
    mid, _ = polygons(_found()[0], MID)
    door_mid = np.array([(DOOR[0] + DOOR[1]) / 2, 0.0, 1.0])
    window_mid = np.array([ROOM[0], (WINDOW[0] + WINDOW[1]) / 2, 1.5])
    assert not _covers(mid, door_mid, 1)
    assert not _covers(mid, window_mid, 0)
    assert _covers(mid, np.array([0.7, 0.0, 1.0]), 1)  # the wall beside the doorway
    assert _covers(mid, np.array([ROOM[0], 0.7, 1.5]), 0)  # the wall beside the window
    assert _covers(mid, np.array([ROOM[0], 2.0, 2.3]), 0)  # above the window
    right = next(
        p
        for p in mid
        if p.patch.kind == "WALLS" and abs(p.patch.normal[0]) > 0.99 and p.patch.offset * p.patch.normal[0] > 4
    )
    assert len(right.holes) == 1  # the window is a hole in the wall


def test_no_two_polygons_cross_and_low_has_fewer_than_mid():
    patches, _ = _found()
    low, _ = polygons(patches, LOW)
    mid, stats = polygons(patches, MID)
    assert crossings(mid) == [] and crossings(low) == []
    assert 0 < len(low) < len(mid)
    assert all(p.patch.kind != "OBJECTS" or p.area() >= LOW.min_area_m2 / 4 for p in low)


def _square(normal, offset, corners):
    n = np.asarray(normal, float)
    u, v = _plane_axes(n)
    patch = Patch(n, offset, u, v, np.zeros(2), np.ones((1, 1), np.uint8), 100, {"a": 100}, np.ones(3) * 0.5, 0.0)
    return Polygon(patch, np.asarray(corners, float))


def test_crossing_checker_and_untangle_on_a_wall_through_a_floor():
    floor = _square([0, 0, 1], 0.0, [[0, 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0]])
    through = _square([1, 0, 0], 1.0, [[1, 0.5, -0.5], [1, 1.5, -0.5], [1, 1.5, 0.5], [1, 0.5, 0.5]])
    on_top = _square([1, 0, 0], 1.0, [[1, 0.5, 0.0], [1, 1.5, 0.0], [1, 1.5, 0.5], [1, 0.5, 0.5]])
    poking = _square([1, 0, 0], 1.0, [[1, 0.5, -0.05], [1, 1.5, -0.05], [1, 1.5, 0.5], [1, 0.5, 0.5]])
    assert [round(c, 3) for *_, c in crossings([floor, through])] == [1.0]
    assert crossings([floor, on_top]) == []
    fixed, stats = untangle([floor, through], Settings())
    assert crossings(fixed) == [] and stats["split"] == 1 and len(fixed) == 3  # the wall cut in two at the floor
    fixed, stats = untangle([floor, poking], Settings())
    assert crossings(fixed) == [] and stats["shaved"] == 1 and len(fixed) == 2
    assert min(np.concatenate(fixed[1].rings)[:, 2]) > -1e-9  # shaved back to the floor


def test_triangulate_keeps_a_hole_open():
    outer = np.array([[0, 0], [4, 0], [4, 3], [0, 3]], float)
    hole = np.array([[1, 1], [1, 2], [2, 2], [2, 1]], float)  # clockwise
    pts, tris = triangulate(outer, [hole])
    area = sum(abs(_cross2(pts[b] - pts[a], pts[c] - pts[a])) / 2 for a, b, c in tris)
    assert abs(area - 11.0) < 1e-6
    for a, b, c in tris:
        centre = (pts[a] + pts[b] + pts[c]) / 3
        assert not (1 < centre[0] < 2 and 1 < centre[1] < 2)


def test_obj_and_dxf_hold_every_face_on_its_layer():
    mid, _ = polygons(_found()[0], MID)
    obj, mtl = obj_text(mid, "room_mid.mtl")
    assert obj.startswith("mtllib room_mid.mtl")
    assert obj.count("\no ") == len(mid)
    assert "g WALLS" in obj and "g FLOORS" in obj and "g CEILINGS" in obj and "g OBJECTS" in obj
    used = {line.split()[1] for line in obj.splitlines() if line.startswith("usemtl")}
    assert used == {line.split()[1] for line in mtl.splitlines() if line.startswith("newmtl")}
    faces = sum(1 for line in obj.splitlines() if line.startswith("f "))
    dxf = dxf_text(mid)
    assert dxf.count("3DFACE") == faces
    for layer in ("WALLS", "FLOORS", "CEILINGS", "OBJECTS"):
        assert f"\n  8\n{layer}\n" in dxf


def test_export_job_writes_both_levels_into_the_exports_folder():
    import json
    import os
    import tempfile
    from types import SimpleNamespace

    from open_point_stitch.jobs import JobStore
    from open_point_stitch.placement import SCHEMA
    from open_point_stitch.pts_file import write_pts
    from open_point_stitch.server_export import _run_export_surfaces

    with tempfile.TemporaryDirectory() as tmp:
        scans, out = os.path.join(tmp, "scans"), os.path.join(tmp, "project")
        os.makedirs(scans)
        os.makedirs(out)
        pts = room_points()
        write_pts(os.path.join(scans, "room.pts"), pts - STAND, np.full((len(pts), 3), 0.5))
        entry = {"name": "room", "x_m": STAND[0], "y_m": STAND[1], "z_m": 0.0, "floor_z_local_m": -STAND[2]}
        with open(os.path.join(out, "placement.json"), "w") as fh:
            json.dump({"schema": SCHEMA, "scans": [entry]}, fh)
        app = SimpleNamespace(out_dir=out, scans_dir=scans, jobs=JobStore(), wait_for_all=lambda: None)
        job_id = app.jobs.create("export_surfaces")
        _run_export_surfaces(app, job_id, {"threads": 2})
        job = app.jobs.get(job_id)
        assert job["state"] == "done", job.get("error")
        info = job["result"]
        assert 0 < info["n_low"] < info["n_mid"]
        exports = os.path.join(out, "exports")
        with open(os.path.join(exports, "latest.json")) as fh:
            latest = json.load(fh)
        assert latest["surfaces_mid_obj"] == os.path.basename(info["mid_obj"])
        names = os.listdir(exports)
        for level in ("low", "mid"):
            for ext in (".obj", ".mtl", ".dxf", ".png"):
                assert any(n.endswith(f"_{level}{ext}") for n in names), (level, ext, names)
        assert not any(n.endswith(".tmp") for n in names)
