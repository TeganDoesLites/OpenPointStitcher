"""Tests for the colour pictures under the plan (export_plan.underlays and lib/splat.py): a synthetic room with a red
door on one wall, an unscanned window and a blue column. The pictures must put each in the right place and colour,
leave unscanned patches clear, and land on the same coordinates as the plan drawing."""

from __future__ import annotations

import os
import tempfile

import cv2
import numpy as np
import pytest

from open_point_stitch.export_3d import Surface
from open_point_stitch.export_plan import (
    UnderlaySettings,
    dxf_text,
    plan_cut,
    underlays,
    write_plan,
    write_underlays,
)
from open_point_stitch.lib.splat import SplatGrid
from open_point_stitch.placement import Placement
from open_point_stitch.pts_file import Scan

W, D, H = 6.0, 4.0, 2.5  # room, x by y by height, metres
SHIFT = np.array([10.0, -3.0])  # where the placement puts the room
DOOR = (1.0, 2.0, 0.0, 2.0)  # on the south wall: x from, x to, z from, z to (room frame)
WINDOW = (3.5, 4.5, 1.0, 1.8)  # on the south wall: no points at all
COLUMN = (-1.5, -1.0, 0.5, 1.0)  # x0, x1, y0, y1 of a floor-to-ceiling column (room frame)
GREY, RED, BLUE, YELLOW = (0.7, 0.7, 0.7), (0.9, 0.1, 0.1), (0.1, 0.2, 0.9), (0.9, 0.9, 0.1)


def _sheet(rng, n, xr, yr, zr):
    return np.column_stack([rng.uniform(*xr, n), rng.uniform(*yr, n), rng.uniform(*zr, n)])


def _room() -> Scan:
    """Floor, ceiling, four walls, a column; the room is centred on the scan's origin, floor at z 0."""
    rng = np.random.default_rng(3)
    x0, x1, y0, y1 = -W / 2, W / 2, -D / 2, D / 2
    parts = [
        (_sheet(rng, 150_000, (x0, x1), (y0, y1), (0, 0)), GREY),
        (_sheet(rng, 150_000, (x0, x1), (y0, y1), (H, H)), YELLOW),
        (_sheet(rng, 60_000, (x0, x1), (y1, y1), (0, H)), GREY),
        (_sheet(rng, 40_000, (x0, x0), (y0, y1), (0, H)), GREY),
        (_sheet(rng, 40_000, (x1, x1), (y0, y1), (0, H)), GREY),
    ]
    south = _sheet(rng, 120_000, (x0, x1), (y0, y0), (0, H))
    sx = south[:, 0] - x0
    window = (sx >= WINDOW[0]) & (sx <= WINDOW[1]) & (south[:, 2] >= WINDOW[2]) & (south[:, 2] <= WINDOW[3])
    south = south[~window]
    sx = south[:, 0] - x0
    door = (sx >= DOOR[0]) & (sx <= DOOR[1]) & (south[:, 2] <= DOOR[3])
    parts += [(south[~door], GREY), (south[door], RED)]
    cx0, cx1, cy0, cy1 = COLUMN
    for xr, yr in (
        ((cx0, cx1), (cy0, cy0)),
        ((cx0, cx1), (cy1, cy1)),
        ((cx0, cx0), (cy0, cy1)),
        ((cx1, cx1), (cy0, cy1)),
    ):
        parts.append((_sheet(rng, 20_000, xr, yr, (0, H)), BLUE))
    parts.append((_sheet(rng, 20_000, (cx0, cx1), (cy0, cy1), (H - 0.01, H - 0.01)), BLUE))
    pts = np.vstack([p for p, _ in parts])
    cols = np.vstack([np.tile(c, (len(p), 1)) for p, c in parts])
    keep = ~((pts[:, 0] > cx0) & (pts[:, 0] < cx1) & (pts[:, 1] > cy0) & (pts[:, 1] < cy1) & (pts[:, 2] < H - 0.02))
    return Scan(name="room", path="room.pts", points=pts[keep], colors=cols[keep])


def _placement() -> Placement:
    return Placement(name="room", tx=float(SHIFT[0]), ty=float(SHIFT[1]))


def _south_wall() -> Surface:
    y = -D / 2 + SHIFT[1]
    quad = np.array([[-W / 2, y, 0], [W / 2, y, 0], [W / 2, y, H], [-W / 2, y, H]]) + [SHIFT[0], 0, 0]
    return Surface(kind="wall", normal=np.array([0.0, 1.0, 0.0]), offset=float(y), outlines=[quad], label="south")


def _to_world(grid: SplatGrid, col: float, row: float) -> tuple[float, float]:
    """A pixel's centre in metres, through the world file the picture is written with."""
    a, _, _, e, c, f = (float(v) for v in grid.world_file().split())
    return c + a * col, f + e * row


def test_world_file_matches_the_grid():
    g = SplatGrid((1.234, -2.0), (3.0, 1.0), 100.0)
    u0, v0, u1, v1 = g.extent
    assert u0 <= 1.234 and v0 <= -2.0 and u1 >= 3.0 and v1 >= 1.0
    x, y = _to_world(g, 0, 0)
    assert abs(x - (u0 + 0.005)) < 1e-9 and abs(y - (v1 - 0.005)) < 1e-9
    x, y = _to_world(g, g.w - 1, g.h - 1)
    assert abs(x - (u1 - 0.005)) < 1e-9 and abs(y - (v0 + 0.005)) < 1e-9


def test_sparse_points_are_spread_wider_but_a_real_gap_stays_clear():
    g = SplatGrid((0.0, 0.0), (2.0, 1.0), 100.0)
    xs, ys = np.meshgrid(np.arange(0.0, 0.8, 0.05), np.arange(0.0, 1.0, 0.05))  # 5 px apart, left part only
    pts = np.column_stack([xs.ravel(), ys.ravel()])
    g.add(pts, np.tile(RED, (len(pts), 1)))
    img = g.image(0.02)
    left, right = img[10:90, 5:75, 3], img[:, 120:, 3]
    assert (left == 255).all(), "gaps between sparse points are filled"
    assert (right == 0).all(), "a metre with no points stays clear"


def test_a_picture_bigger_than_one_tile_is_drawn_whole():
    g = SplatGrid((0.0, 0.0), (25.0, 12.0), 100.0)  # 2500 x 1200 pixels: several tiles each way
    xs, ys = np.meshgrid(np.arange(0.0, 25.0, 0.01), np.arange(0.0, 12.0, 0.01))
    pts = np.column_stack([xs.ravel(), ys.ravel()])
    g.add(pts, np.tile(BLUE, (len(pts), 1)))
    img = g.image(0.02)
    assert img.shape[:2] == (g.h, g.w) and (img[:, :, 3] == 255).mean() > 0.99


def test_plan_picture_puts_the_column_where_the_plan_drawing_does():
    scan = _room()
    settings = UnderlaySettings(blur_m=0.005)
    plan, _ = underlays([scan], {"room": _placement()}, [], [], settings)
    img = plan["all"].image(settings.blur_m)
    blue = (img[:, :, 2] > 150) & (img[:, :, 0] < 100) & (img[:, :, 3] == 255)
    rows, cols = np.nonzero(blue)
    xs = [_to_world(plan["all"], c, r)[0] for c, r in ((cols.min(), 0), (cols.max(), 0))]
    ys = [_to_world(plan["all"], 0, r)[1] for r in (rows.max(), rows.min())]
    truth = np.array(COLUMN) + [SHIFT[0], SHIFT[0], SHIFT[1], SHIFT[1]]
    px = plan["all"].px  # pixel centres, so an edge within one pixel is a centre within 1.5
    assert np.all(np.abs(np.array([*xs, *ys]) - truth) <= 1.5 * px + 1e-9), (xs, ys, truth)

    cut = plan_cut([scan], {"room": _placement()}, [], 1.0, 1.6)
    column = [p for p in cut.polylines if np.ptp(p[:, 0]) < 1.0]
    assert column, "the plan drawing has no column outline"
    lo, hi = column[0].min(axis=0), column[0].max(axis=0)
    drawn = np.array([lo[0], hi[0], lo[1], hi[1]])
    assert np.all(np.abs(drawn - truth) <= cut.cell_m + px), (drawn, truth)


def test_plan_picture_floor_band_leaves_out_the_ceiling_and_is_blurred_at_default():
    scan = _room()
    settings = UnderlaySettings()
    plan, _ = underlays([scan], {"room": _placement()}, [], [], settings)
    img = plan["floor"].image(settings.blur_m)
    centre = _to_world(plan["floor"], plan["floor"].w / 2, plan["floor"].h / 2)
    assert abs(centre[0] - SHIFT[0]) < 0.3 and abs(centre[1] - SHIFT[1]) < 0.3
    assert (img[:, :, 3] == 255).mean() > 0.9
    for key in ("floor", "all"):  # the ceiling (yellow) is above both the floor band and the 2 m clip
        pic = plan[key].image(settings.blur_m)
        assert not ((pic[:, :, 0] > 150) & (pic[:, :, 1] > 150) & (pic[:, :, 2] < 100)).any(), key


def test_no_height_limit_keeps_the_ceiling_on_top():
    settings = UnderlaySettings(clip_m=99.0)
    plan, _ = underlays([_room()], {"room": _placement()}, [], [], settings)
    pic = plan["all"].image(settings.blur_m)
    yellow = (pic[:, :, 0] > 150) & (pic[:, :, 1] > 150) & (pic[:, :, 2] < 100)
    assert yellow.mean() > 0.6, "with no limit the ceiling, highest, shows from above"


@pytest.mark.parametrize("stood_south", [False, True])
def test_wall_picture_has_the_door_in_red_and_the_window_clear(stood_south):
    """Seen from where the scan stood: inside the room, or (moved origin) south of the wall, which mirrors it. A
    shorter copy of the same wall adds no second picture."""
    scan, placement = _room(), _placement()
    if stood_south:  # same points in the venue, but the scan's own origin lands 3 m south of the wall
        scan.points = scan.points + [0.0, 5.0, 0.0]
        placement = Placement(name="room", tx=float(SHIFT[0]), ty=float(SHIFT[1]) - 5.0)
    copy = _south_wall()
    copy.outlines = [copy.outlines[0] * [1, 1, 1] + [0, 0.01, 0]]
    copy.outlines[0][[0, 3], 0] += 1.0
    copy.normal, copy.offset = -copy.normal, -copy.offset  # the same plane, its normal the other way round
    settings = UnderlaySettings()
    _, faces = underlays([scan], {"room": placement}, [], [copy, _south_wall()], settings)
    assert len(faces) == 1, "one face per wall: the copy is dropped and none is invented for the other side"
    face = faces[0]
    assert face.side == (-1 if stood_south else 1)
    img = face.grid.image(settings.blur_m)
    u0, v0, _, v1 = face.grid.extent
    px = face.grid.px

    def at(x_room: float, z: float) -> np.ndarray:
        u = (x_room + SHIFT[0]) * face.right[0]
        return img[int((v1 - z) / px), int((u - u0) / px)]

    door = at(-W / 2 + (DOOR[0] + DOOR[1]) / 2, 1.0)
    assert door[3] == 255 and door[0] > 180 and door[1] < 80, door
    wall = at(-W / 2 + 0.5, 1.0)
    assert wall[3] == 255 and abs(int(wall[0]) - int(wall[2])) < 20, wall
    window = at(-W / 2 + (WINDOW[0] + WINDOW[1]) / 2, (WINDOW[2] + WINDOW[3]) / 2)
    assert window[3] == 0, window
    assert (face.right[0] > 0) == stood_south  # looking south from inside, east is on the left

    opaque = face.grid.image(settings.blur_m, transparent=False)
    hole = opaque[int((v1 - 1.4) / px), int(((-W / 2 + 4.0 + SHIFT[0]) * face.right[0] - u0) / px)]
    assert tuple(int(v) for v in hole) == (255, 255, 255, 255)  # white paper where nothing was scanned


def test_written_files_place_the_pictures():
    scan = _room()
    settings = UnderlaySettings()
    plan, faces = underlays([scan], {"room": _placement()}, [], [_south_wall()], settings)
    with tempfile.TemporaryDirectory() as tmp:
        info, frame = write_underlays(plan, faces, tmp, "plan_view", settings)
        names = sorted(os.listdir(tmp))
        assert "plan_view_underlay_all.png" in names and "plan_view_underlay_all.pgw" in names
        assert "plan_view_underlay_floor.pgw" in names and "plan_view_walls.obj" in names
        png = cv2.imread(os.path.join(tmp, "plan_view_underlay_all.png"), cv2.IMREAD_UNCHANGED)
        assert png.shape[2] == 4 and png.shape[1] == plan["all"].w
        assert info["wall_underlays"] == 1
        obj = open(os.path.join(tmp, "plan_view_walls.obj")).read()
        assert "map_Kd plan_view_walls/face_01.png" in open(os.path.join(tmp, "plan_view_walls.mtl")).read()
        assert obj.count("\nv ") == 4 and "f 1/1 2/2 3/3 4/4" in obj
        assert os.path.exists(os.path.join(tmp, "plan_view_walls", "face_01.png"))
        cut = plan_cut([scan], {"room": _placement()}, [], 1.0, 1.6)
        cut.underlay = frame
        text = dxf_text(cut)
        assert "UNDERLAY" in text and "plan_view_underlay_all.png" in text
        assert write_plan(cut, tmp)["dxf_path"].endswith(".dxf")
