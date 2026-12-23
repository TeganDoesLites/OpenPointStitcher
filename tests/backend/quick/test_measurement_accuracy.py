"""Tests for measurement_accuracy: reading site tape measurements against a layout, the settle, and leave-one-out."""

from __future__ import annotations

import numpy as np

from open_point_stitch import measurement_accuracy as ma
from open_point_stitch.measurement_accuracy import Layout, Scan, accuracy_report, floor_faces, reading, settle

ROOM = 4.0  # a square room, its walls 2 m either side of the middle


def _walls(dx: float, dy: float) -> list[dict]:
    """The four walls of the room as a scan standing dx, dy from the room's middle sees them (its own plan frame)."""
    h = ROOM / 2
    corners = [(-h - dx, -h - dy), (h - dx, -h - dy), (h - dx, h - dy), (-h - dx, h - dy)]
    return [
        {"x1": a[0], "y1": a[1], "x2": b[0], "y2": b[1]}
        for a, b in zip(corners, corners[1:] + corners[:1], strict=True)
    ]


def _tape(a: Scan, wa: int, b: Scan, wb: int, site_m: float) -> dict:
    def end(s: Scan, k: int) -> dict:
        w = s.walls[k]
        return {
            "scan": s.name,
            "wall": [w["x1"], w["y1"], w["x2"], w["y2"]],
            "at": [(w["x1"] + w["x2"]) / 2, (w["y1"] + w["y2"]) / 2],
        }

    return {"a": end(a, wa), "b": end(b, wb), "site_m": site_m}


def _room(off_m: float = 0.0) -> Layout:
    """Three scans in the room. The third is placed off_m too far east; everything else is exact."""
    a = Scan("a", 0.0, 0.0, 0.0, _walls(0.0, 0.0), [None] * 4)
    b = Scan("b", 0.5, 0.0, 0.0, _walls(0.5, 0.0), [None] * 4)
    c = Scan("c", -0.3 + off_m, 0.4, 0.0, _walls(-0.3, 0.4), [None] * 4)
    scans = {s.name: s for s in (a, b, c)}
    # walls 0 south, 1 east, 2 north, 3 west
    tapes = [_tape(a, 3, c, 1, ROOM), _tape(b, 1, c, 3, ROOM), _tape(a, 0, b, 2, ROOM)]
    return Layout(scans, tapes, reference="a")


def test_a_correct_layout_reads_zero_everywhere():
    layout = _room()
    assert all(abs(reading(layout, m)["diff_m"]) < 1e-9 for m in layout.measurements)
    got = accuracy_report(layout)
    assert got["as_placed"]["n"] == 3 and got["left_out"]["n"] == 3
    assert got["as_placed"]["median_m"] < 1e-9 and got["left_out"]["median_m"] < 1e-6


def test_a_scan_placed_off_reads_off_as_placed_and_less_with_each_tape_left_out():
    layout = _room(0.02)
    got = accuracy_report(layout)
    placed = {r["k"]: abs(r["diff_m"]) for r in got["rows"]}
    assert abs(placed[0] - 0.02) < 1e-9 and abs(placed[1] - 0.02) < 1e-9 and placed[2] < 1e-9
    left_out = {r["k"]: abs(r["loo_m"]) for r in got["rows"]}
    assert all(left_out[k] < placed[k] for k in (0, 1)), (placed, left_out)
    assert all(v < 0.0125 for v in left_out.values()), left_out


def test_accuracy_moves_nothing_and_settle_returns_new_poses_without_applying_them():
    layout = _room(0.02)
    before = {n: (s.x, s.y, s.yaw) for n, s in layout.scans.items()}
    accuracy_report(layout)
    assert {n: (s.x, s.y, s.yaw) for n, s in layout.scans.items()} == before
    poses = settle(layout)
    assert set(poses) == {"b", "c"}, "the reference scan stays still"
    assert poses["c"][0] < before["c"][0], "the scan placed too far east is brought back west"
    assert {n: (s.x, s.y, s.yaw) for n, s in layout.scans.items()} == before


def test_a_locked_scan_does_not_move():
    layout = _room(0.02)
    layout.scans["c"].locked = True
    assert "c" not in settle(layout)


def test_one_tape_has_nothing_to_leave_out_against():
    layout = _room(0.02)
    layout.measurements = layout.measurements[:1]
    got = accuracy_report(layout)
    assert len(got["rows"]) == 1 and got["rows"][0]["loo_m"] is None and got["left_out"] is None


def test_a_tape_between_two_walls_of_one_scan_is_not_checked():
    layout = _room()
    a = layout.scans["a"]
    layout.measurements = [_tape(a, 3, a, 1, ROOM)]
    assert accuracy_report(layout)["rows"] == []


def test_floor_points_say_which_side_of_a_wall_a_scan_stood():
    walls = [{"x1": 0.0, "y1": 0.0, "x2": 4.0, "y2": 0.0}]
    rng = np.random.default_rng(1)
    in_front = np.column_stack([rng.uniform(0.2, 3.8, 300), rng.uniform(0.3, 0.7, 300)])
    assert floor_faces(walls, in_front, np.zeros(300)) == [1]
    assert floor_faces(walls, in_front * [1, -1], np.zeros(300)) == [-1]
    assert floor_faces(walls, in_front, np.full(300, 1.5)) == [None], "points off the floor say nothing"
    assert floor_faces(walls, None, None) == [None]


def test_the_run_report_entry_carries_the_accuracy_and_is_empty_without_measurements(monkeypatch):
    from open_point_stitch import server

    layout = _room(0.02)
    monkeypatch.setattr(server, "project_layout", lambda out_dir: (layout, []))
    entry = server._measurement_accuracy_entry("project")
    assert set(entry) == {"measurement_accuracy"}
    assert entry["measurement_accuracy"]["left_out"]["n"] == 3
    assert entry["measurement_accuracy"]["target_m"] == ma.ACCURACY_TARGET_M
    layout.measurements = []
    assert server._measurement_accuracy_entry("project") == {}


def test_holding_the_site_measurements_after_a_run_brings_a_slipped_scan_back_and_moves_nothing_itself():
    layout = _room(0.03)
    before = {n: (s.x, s.y, s.yaw) for n, s in layout.scans.items()}
    got = ma.hold(layout)
    assert got["applied"], got["why"]
    assert {n: (s.x, s.y, s.yaw) for n, s in layout.scans.items()} == before, "hold must not touch the layout"
    assert got["median_before_m"] > 0.02 and got["median_after_m"] < 0.005, got
    assert abs(got["poses"]["c"][0] - (before["c"][0] - 0.03)) < 0.005, "the slipped scan is brought back"
    print(
        f"    median {got['median_before_m'] * 1000:.1f} mm -> {got['median_after_m'] * 1000:.1f} mm, moved {got['moved_m'] * 100:.1f} cm"
    )


def test_holding_does_nothing_with_no_measurements_when_already_true_and_when_the_slide_is_too_big():
    assert ma.hold(Layout(_room().scans, [], reference="a")) is None
    already = ma.hold(_room(0.0))
    assert not already["applied"] and already["poses"] == {}, "a layout that already reads true is left alone"
    far = ma.hold(_room(0.6))
    assert not far["applied"] and far["poses"] == {} and "more than" in far["why"], far["why"]


def test_tape_lines_run_between_the_two_walls_and_say_tape_and_layout():
    lines = ma.tape_lines(_room(0.02))
    assert len(lines) == 3
    x1, y1, x2, y2, label = lines[0]
    assert abs(np.hypot(x2 - x1, y2 - y1) - (ROOM + 0.02)) < 1e-6, "the line is as long as the layout reads"
    assert label == "tape 4000 mm, layout 4020 mm", label
