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
    from open_point_stitch import server_measurements

    layout = _room(0.02)
    monkeypatch.setattr(server_measurements, "project_layout", lambda out_dir: (layout, []))
    entry = server_measurements._measurement_accuracy_entry("project")
    assert set(entry) == {"measurement_accuracy"}
    assert entry["measurement_accuracy"]["left_out"]["n"] == 3
    assert entry["measurement_accuracy"]["target_m"] == ma.ACCURACY_TARGET_M
    layout.measurements = []
    assert server_measurements._measurement_accuracy_entry("project") == {}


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


THICK = 0.11  # the wall between the two rooms
TWO_ROOMS = {  # world walls, each run with its room on its left; room A x 0..4, room B x 4.11..8.11, both 5 m deep
    "A": [((0, 0), (4, 0)), ((4, 0), (4, 5)), ((4, 5), (0, 5)), ((0, 5), (0, 0))],
    "B": [((4 + THICK, 0), (8 + THICK, 0)), ((8 + THICK, 0), (8 + THICK, 5)), ((8 + THICK, 5), (4 + THICK, 5))]
    + [((4 + THICK, 5), (4 + THICK, 0))],
}


def _seen(name: str, room: str, x: float, y: float, yaw_deg: float, off: tuple[float, float, float] = (0, 0, 0)):
    """A scan standing at x, y turned yaw_deg, seeing its room's walls (0 south, 1 east, 2 north, 3 west), placed off
    by (dx, dy, turn in degrees about the east wall's middle)."""
    t = np.radians(yaw_deg)
    c, s = np.cos(t), np.sin(t)
    walls = []
    for a, b in TWO_ROOMS[room]:
        la = (c * (a[0] - x) + s * (a[1] - y), -s * (a[0] - x) + c * (a[1] - y))
        lb = (c * (b[0] - x) + s * (b[1] - y), -s * (b[0] - x) + c * (b[1] - y))
        walls.append({"x1": la[0], "y1": la[1], "x2": lb[0], "y2": lb[1]})
    e = np.radians(off[2])
    px, py = (
        TWO_ROOMS[room][1][0][0],
        2.5,
    )  # turned about the east wall's middle, as a scan that only got that wall right
    qx, qy = x - px, y - py
    placed = (px + np.cos(e) * qx - np.sin(e) * qy + off[0], py + np.sin(e) * qx + np.cos(e) * qy + off[1])
    return Scan(name, float(placed[0]), float(placed[1]), float(t + e), walls, [1, 1, 1, 1])


def _tape_at(sa: Scan, wa: int, sb: Scan, wb: int, frac: float, site_m: float) -> dict:
    """A tape clicked frac of the way along sa's wall wa (from its first end) to sb's wall wb."""
    m, w = _tape(sa, wa, sb, wb, site_m), sa.walls[wa]
    m["a"]["at"] = [w["x1"] + frac * (w["x2"] - w["x1"]), w["y1"] + frac * (w["y2"] - w["y1"])]
    return m


def _two_rooms(turn_deg: float) -> tuple[Layout, dict]:
    """Two rooms either side of an 11 cm wall. Scan b2 got only room B's east wall right: it is turned turn_deg about
    that wall's middle, so its copy of the wall between the rooms sits about a wall's thickness off at its middle."""
    truth = {
        "a1": ("A", 1.5, 2.0, 0.0),
        "a2": ("A", 2.5, 3.5, 20.0),
        "b1": ("B", 5.5, 1.5, -15.0),
        "b2": ("B", 6.8, 3.6, 35.0),
    }
    scans = {n: _seen(n, *v, off=(0, 0, turn_deg if n == "b2" else 0)) for n, v in truth.items()}
    a1, a2, b1, b2 = (scans[n] for n in ("a1", "a2", "b1", "b2"))
    tapes = [
        _tape(a1, 3, a2, 1, 4.0),
        _tape_at(b1, 3, b2, 1, 0.8, 4.0),
        _tape(b1, 0, b2, 2, 5.0),
        _tape(b1, 1, b2, 3, 4.0),
    ]
    true_pose = {n: (v[1], v[2], np.radians(v[3])) for n, v in truth.items()}
    return Layout(scans, tapes, reference="a1"), true_pose


def test_the_two_faces_of_the_wall_between_two_rooms_are_never_joined():
    layout, _ = _two_rooms(0.0)
    by_member = ma.venue_walls(layout)[1]
    a_face, b_face = by_member["a1#1"], by_member["b1#3"]
    assert a_face is by_member["a2#1"] and b_face is by_member["b2#3"], "each face joins its own room's copies"
    assert a_face is not b_face and a_face.n[0] * b_face.n[0] + a_face.n[1] * b_face.n[1] < -0.99
    assert abs(abs(a_face.off + b_face.off) - THICK) < 1e-9, "the two faces stay a wall's thickness apart"


def test_a_copy_turned_off_its_wall_is_joined_where_it_meets_the_other_copies_not_at_its_own_middle():
    """A copy turned 2.5 degrees crosses the wall where it overlaps the others but is 11 cm off at its own middle,
    which is past their end: it is the same face. A copy 15 cm in front, parallel, is a different surface."""

    def scan(name, x1, y1, x2, y2):
        return Scan(name, 0.0, 0.0, 0.0, [{"x1": x1, "y1": y1, "x2": x2, "y2": y2}], [1])

    tilt = np.tan(np.radians(2.5))
    layout = Layout(
        {
            "s1": scan("s1", 0.0, 6.0, 0.0, 0.0),
            "s2": scan("s2", 0.0, 6.0, 0.0, 0.5),
            "turned": scan("turned", 5.4 * tilt, 10.9, -0.5 * tilt, 5.0),
            "front": scan("front", 0.15, 5.0, 0.15, 0.0),
        },
        [],
    )
    by_member = ma.venue_walls(layout)[1]
    assert by_member["turned#0"] is by_member["s1#0"], "the turned copy is that face"
    assert by_member["front#0"] is not by_member["s1#0"], "a surface 15 cm in front is not"


def test_the_settle_turns_a_turned_scan_back_rather_than_sliding_it():
    """b2 turned 1.5 degrees: its copies sit off by up to 10 cm, one tape reads 5 cm long. Holding to the tapes turns it
    most of the way back (the hold may move a scan only so far) and every tape, each left out in turn, then reads true."""
    layout, truth = _two_rooms(1.5)
    got = ma.hold(layout)
    assert got["applied"], got["why"]
    yaw_off = np.degrees(got["poses"]["b2"][2] - truth["b2"][2])
    assert 0 <= yaw_off < 0.75, f"b2 still turned {yaw_off:.2f} deg of 1.5"
    for n, (px, py, pyaw) in got["poses"].items():
        s = layout.scans[n]
        s.x, s.y, s.yaw = px, py, pyaw
    left_out = accuracy_report(layout)["left_out"]
    assert left_out["p90_m"] < 0.001, left_out
    print(f"    b2 turned 1.5 deg, held to {yaw_off:.2f} deg; left out worst {left_out['p90_m'] * 1000:.2f} mm")


def test_tape_lines_run_between_the_two_walls_and_say_tape_and_layout():
    lines = ma.tape_lines(_room(0.02))
    assert len(lines) == 3
    x1, y1, x2, y2, label = lines[0]
    assert abs(np.hypot(x2 - x1, y2 - y1) - (ROOM + 0.02)) < 1e-6, "the line is as long as the layout reads"
    assert label == "tape 4000 mm, layout 4020 mm", label


def test_the_accuracy_command_prints_each_tape_and_the_median(monkeypatch, capsys):
    from open_point_stitch import cli, server_measurements

    monkeypatch.setattr(server_measurements, "project_layout", lambda out_dir: (_room(0.02), []))
    assert cli.main(["accuracy", "project"]) == 0
    out = capsys.readouterr().out
    assert "left out of the settle: median" in out and out.count(f"{ROOM:8.4f}") == 3, out
