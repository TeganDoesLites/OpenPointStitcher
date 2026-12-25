"""Room layouts as plain data (tests/support/layout_scan.py): furniture lands where its position and turn say, solid
pieces hide what is behind them, walls stop at their own room's ceiling, and a layout scans to .pts files."""

from __future__ import annotations

import numpy as np
import pytest

import layout_scan
from synthetic_apartment import _box_hides


def _extent(surfaces):
    corners = np.concatenate(
        [s.origin + np.array([[0, 0], [1, 0], [0, 1], [1, 1]]) @ np.stack([s.e1, s.e2]) for s in surfaces]
    )
    return corners.min(axis=0), corners.max(axis=0)


def test_table_lands_at_its_position_and_turn():
    surfaces, solid = layout_scan.place({"kind": "table", "at": [2.0, 3.0], "turn": 90})
    lo, hi = _extent(surfaces)
    np.testing.assert_allclose(lo, [2.0 - 0.375, 3.0 - 0.6, 0.0], atol=1e-9)
    np.testing.assert_allclose(hi, [2.0 + 0.375, 3.0 + 0.6, 0.75], atol=1e-9)
    assert solid == [pytest.approx((2.0, 3.0, 0.6, 0.375, 90.0, 0.71, 0.75))]  # only the top hides things


def test_turn_moves_the_back_and_z_lifts_the_piece():
    surfaces, solid = layout_scan.place({"kind": "chair", "at": [0.0, 0.0], "turn": 180})
    back = max(solid, key=lambda b: b[6])  # the back is the tallest solid part
    assert back[1] < -0.15  # turned half round, the back is on the -y side
    surfaces, _ = layout_scan.place({"kind": "pipe", "at": [1.0, 1.0], "size": [2.0, 0.05, 0.05], "z": 3.5})
    lo, hi = _extent(surfaces)
    assert lo[2] == pytest.approx(3.5) and hi[2] == pytest.approx(3.55)
    with pytest.raises(ValueError, match="unknown furniture kind"):
        layout_scan.place({"kind": "harpsichord", "at": [0, 0]})


def test_solid_box_hides_its_far_side_and_what_is_behind_it():
    box = [(2.0, 0.0, 0.5, 0.5, 30.0, 0.0, 1.0)]
    eye = np.array([0.0, 0.0, 0.5])
    p = np.array([[1.2, 0.0, 0.5], [2.6, 0.2, 0.5], [4.0, 0.0, 0.5], [4.0, 0.0, 3.0]])
    near_face = np.array([[2.0 - 0.5 / np.cos(np.radians(30)), 0.0, 0.5]])  # on the turned box's near face
    assert _box_hides(eye, p, box).tolist() == [False, True, True, False]
    assert not _box_hides(eye, near_face, box)[0]


LAYOUT = {
    "rooms": [
        {"name": "hall", "x": [0, 4], "y": [0, 3], "ceiling": 3.5},
        {"name": "side", "x": [4, 6], "y": [0, 3], "ceiling": 2.5},
    ],
    "walls": [
        {"from": [0, 0], "to": [6, 0]},
        {"from": [6, 0], "to": [6, 3]},
        {"from": [6, 3], "to": [0, 3]},
        {"from": [0, 3], "to": [0, 0]},
        {"from": [4, 0], "to": [4, 3], "openings": [{"at": [1.0, 2.0]}]},
    ],
    "furniture": [{"kind": "bar", "at": [2.0, 1.0], "turn": 0, "size": [2.0, 0.6, 1.1]}],
    "scans": [{"name": "a", "path": [[1.0, 2.0], [3.0, 2.2], [5.0, 1.5]], "range": 5.0}],
    "per_m2": 300.0,
}


def test_walls_stop_at_their_own_rooms_ceiling_and_doors_are_holes():
    scene = layout_scan.build(LAYOUT)
    split = [s for s in scene["surfaces"] if abs(s.origin[0] - 4.0) < 0.1 and abs(s.e1[1]) > 2 and abs(s.e2[2]) > 2]
    assert sorted(round(float(s.e2[2]), 3) for s in split) == [2.5, 3.5]
    for s in split:
        assert len(s.holes) == 1 and s.holes[0][:2] == pytest.approx((1 / 3, 2 / 3))


def test_layout_scans_to_pts_inside_the_room(tmp_path):
    from open_point_stitch.pts_file import read_pts

    truth = layout_scan.write(LAYOUT, str(tmp_path), seed=3, own_frames=False)
    scan = read_pts(str(tmp_path / "a.pts"))
    assert scan.n_points == truth["scans"]["a"]["points"] > 10_000
    inside = (
        (scan.points[:, 0] > -0.3) & (scan.points[:, 0] < 6.3) & (scan.points[:, 1] > -0.3) & (scan.points[:, 1] < 3.3)
    )
    assert inside.mean() > 0.98
    back = (scan.points[:, 2] > 0.3) & (scan.points[:, 2] < 0.9) & (np.abs(scan.points[:, 1] - 1.3) < 0.03)
    assert (back & (np.abs(scan.points[:, 0] - 2.0) < 0.9)).sum() > 50  # the bar's back, which faces the walk
