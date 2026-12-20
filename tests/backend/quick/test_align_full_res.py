"""Tests for align_from_anchors on the full-resolution points inside each box: the scene builders, region growing,
the fall-backs when a scan file is missing, and the helpers that read a region."""

from __future__ import annotations

import logging
import os
import tempfile

import numpy as np
from anchor_scenes import payload_from_points as _payload_from_points
from anchor_scenes import true_local as _true_local
from rooms import corner_room as _room_points

from open_point_stitch.align_anchors import align_from_anchors
from open_point_stitch.lib.poses import ScanPose, pose_shift_m
from open_point_stitch.placement import Anchor, AnchorMember
from open_point_stitch.pts_file import write_pts


def _write_pts(folder, name, raw_points):
    """A grey .pts file, read the same way as a real scan."""
    write_pts(os.path.join(folder, f"{name}.pts"), raw_points, np.full((len(raw_points), 3), 128 / 255))


def _small_tilt(deg, axis=(1.0, 0.5, 0.0)):
    """A scan's own levelling: a small rotation about a horizontal axis (Rodrigues)."""
    k = np.asarray(axis, dtype=float) / np.linalg.norm(axis)
    kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    t = np.radians(deg)
    return np.eye(3) + np.sin(t) * kx + (1 - np.cos(t)) * (kx @ kx)


def _shared_corner_scene(folder, box_extent=(2.4, 2.4, 2.4), thin=12):
    """Two scans sharing one corner (two walls and a floor patch) and otherwise seeing different rooms, each with a
    hand-drawn box round the corner. Both are tilted in their raw frames with their own floor level, and B is placed
    wrong. Preview points are every thin-th full-resolution point. Returns payloads, poses, the link and B's true
    pose."""
    rng = np.random.default_rng(31)
    ox, oy = 40.0, -18.0
    fx, fy = ox + 2.0, oy + 1.0
    n = 2500
    corner = np.vstack(
        [
            np.column_stack([rng.uniform(fx, fx + 1.5, n), np.full(n, fy), rng.uniform(0, 1.2, n)]),
            np.column_stack([np.full(n, fx), rng.uniform(fy, fy + 1.5, n), rng.uniform(0, 1.2, n)]),
            np.column_stack([rng.uniform(fx, fx + 1.5, n), rng.uniform(fy, fy + 1.5, n), np.zeros(n)]),
        ]
    )

    def floor(x0, x1, y0, y1, m):
        return np.column_stack([rng.uniform(x0, x1, m), rng.uniform(y0, y1, m), np.zeros(m)])

    def wall_x(x, m):  # a long wall facing +x, and one facing +y below
        return np.column_stack([np.full(m, x), rng.uniform(oy - 8, oy + 8, m), rng.uniform(0, 2.5, m)])

    def wall_y(y, m):
        return np.column_stack([rng.uniform(ox - 8, ox + 8, m), np.full(m, y), rng.uniform(0, 2.5, m)])

    # Decoys: each scan sees a DIFFERENT wall in the same direction 35 to 40 cm from the other scan's (a wall and the
    # partition beside it). Matching whole scans pairs them up and is dragged toward closing that gap.
    only_a = np.vstack([floor(ox - 8, ox + 8, oy - 8, oy + 8, 6000), wall_x(ox - 6.0, 5000), wall_y(oy + 7.0, 5000)])
    only_b = np.vstack([floor(ox - 8, ox + 8, oy - 8, oy + 8, 6000), wall_x(ox - 6.4, 5000), wall_y(oy + 7.35, 5000)])
    world = {"A": np.vstack([corner, only_a]), "B": np.vstack([corner, only_b])}
    truth = {
        "A": ScanPose(yaw_deg=25.0, x_m=ox, y_m=oy, z_m=0.3),
        "B": ScanPose(yaw_deg=100.0, x_m=ox + 3.0, y_m=oy + 4.0, z_m=0.3),
    }
    level = {"A": _small_tilt(2.0), "B": _small_tilt(-1.5, axis=(0.3, 1.0, 0.0))}
    floor_z = {"A": -1.5, "B": -1.2}
    centre = np.array([[fx + 0.75, fy + 0.75, 0.6]])  # the middle of the corner, in the world
    drawn_off = {"A": np.array([0.10, -0.10, 0.0]), "B": np.array([-0.15, 0.10, 0.05])}  # hand-drawn, not exact

    payloads, members = {}, []
    for name in ("A", "B"):
        local = _true_local(world[name], truth[name])  # leveled frame, height above this scan's floor
        raw = np.column_stack([local[:, :2], local[:, 2] + floor_z[name]]) @ level[name]
        _write_pts(folder, name, raw)
        payloads[name] = {
            "xy": local[::thin, :2].tolist(),
            "h": local[::thin, 2].tolist(),
            "level_rotation": level[name].tolist(),
            "floor_z": floor_z[name],
        }
        c_local = _true_local(centre, truth[name])[0] + drawn_off[name]
        c_raw = np.array([c_local[0], c_local[1], c_local[2] + floor_z[name]]) @ level[name]
        members.append(
            AnchorMember(scan=name, points=[tuple(c_raw)], centroid=tuple(c_raw), extent=tuple(box_extent), n_points=1)
        )
    poses = {
        "A": truth["A"],
        "B": ScanPose(
            yaw_deg=truth["B"].yaw_deg + 4.0, x_m=truth["B"].x_m + 0.35, y_m=truth["B"].y_m - 0.30, z_m=truth["B"].z_m
        ),
    }
    return payloads, poses, [Anchor(id="corner", members=members)], truth["B"]


def _error_m(payloads, result, true_pose):
    return pose_shift_m(payloads["B"], result.poses["B"], true_pose)


def _floor_patch(seed, ox=40.0, oy=-18.0, n=40000):
    """(ox, oy, points): a 6 x 6 m patch of flat floor centred on (ox, oy)."""
    rng = np.random.default_rng(seed)
    return ox, oy, np.column_stack([rng.uniform(ox - 3, ox + 3, n), rng.uniform(oy - 3, oy + 3, n), np.zeros(n)])


def _row_b(result):
    """B's row (A is locked in these scenes, so its own "locked" row comes first)."""
    return next(r for r in result.rows if r.scan == "B")


def test_the_match_runs_on_the_boxes_full_resolution_points_and_ignores_the_rest_of_each_scan():
    """The link boxes are the region that gets matched. The corner is all the two scans share; everything else each
    sees must not pull the answer."""
    with tempfile.TemporaryDirectory() as folder:
        payloads, poses, anchors, truth_b = _shared_corner_scene(folder)
        kw = dict(locked={"A": True}, subset=None, max_shift_m=2.0)
        start_err = pose_shift_m(payloads["B"], poses["B"], truth_b)
        boxed = align_from_anchors(payloads, poses, anchors, scans_folder=folder, **kw)
        whole = align_from_anchors(payloads, poses, anchors, **kw)  # no scans folder: the old whole-scan match
        assert start_err > 0.2, f"B starts only {start_err:.3f} m out; proves nothing"
        assert _error_m(payloads, whole, truth_b) > 0.2, (
            "the whole-scan match also gets this scene right, so it does not show the boxes doing anything"
        )
        assert _row_b(boxed).applied, _row_b(boxed).reason
        assert "full resolution" in _row_b(boxed).matched_on, _row_b(boxed).matched_on
        assert "matching moved the boxes" in _row_b(boxed).matched_on, _row_b(boxed).matched_on
        err = _error_m(payloads, boxed, truth_b)
        assert err < 0.03, f"boxed match left B {err:.3f} m out (started {start_err:.3f} m)"


def test_matching_is_only_taken_over_the_anchor_seed_when_it_lines_more_of_the_box_up():
    """Two flat patches of the same floor: the anchor seed already puts every point on the other patch, so no
    matching answer can beat it by the margin and the seed must stand, exactly. A patch of a WALL against the
    same wall 30 cm off is the opposite: the seed leaves it 30 cm out and matching must take over."""
    from open_point_stitch.align_anchors import SEED_KEEP_MARGIN, _MatchSet, _fit_pair

    rng = np.random.default_rng(12)
    floor = np.column_stack([rng.uniform(-2, 2, 30000), rng.uniform(-2, 2, 30000), np.zeros(30000)])
    seed = np.eye(4)
    flat = _fit_pair(_MatchSet(floor[:8000], np.ones(8000), floor, "boxes", True), seed, 0.5, 30)
    assert flat.kept_seed and np.array_equal(flat.transform, seed) and flat.fitness > 0.95, (flat.note, flat.fitness)

    wall = np.column_stack([rng.uniform(-2, 2, 20000), np.zeros(20000), rng.uniform(0, 2.5, 20000)])
    wall_near = wall[:6000] + [0.0, 0.3, 0.0]  # the same wall, 30 cm off in the direction it faces
    off_seed = np.eye(4)
    fixed = _fit_pair(_MatchSet(wall_near, np.ones(6000), wall, "boxes", True), off_seed, 0.5, 30)
    assert not fixed.kept_seed and abs(fixed.transform[1, 3] + 0.3) < 0.02, (fixed.note, fixed.transform[:3, 3])
    assert SEED_KEEP_MARGIN > 0


def test_flat_boxes_fix_the_height_and_the_run_says_the_placement_was_kept():
    """Two boxes on the same flat floor pin down height and nothing else."""
    with tempfile.TemporaryDirectory() as folder:
        ox, oy, floor = _floor_patch(8)
        truth = {
            "A": ScanPose(yaw_deg=25.0, x_m=ox, y_m=oy, z_m=0.3),
            "B": ScanPose(yaw_deg=100.0, x_m=ox + 3.0, y_m=oy + 4.0, z_m=0.3),
        }
        payloads, poses, anchors = _two_scans_one_link(
            folder, floor, truth, {"A": (ox, oy, 0.0), "B": (ox, oy, 0.0)}, start_dz=0.2, extent=(2.0, 2.0, 0.3)
        )
        result = align_from_anchors(
            payloads, poses, anchors, locked={"A": True}, subset=None, scans_folder=folder, max_shift_m=2.0
        )
        row = _row_b(result)
        assert row.applied, row.reason
        assert "did not line the boxes up better" in row.matched_on, row.matched_on
        assert abs(result.poses["B"].z_m - truth["B"].z_m) < 0.02, (result.poses["B"].z_m, truth["B"].z_m)


def _drawn_local(world_pts, pose):
    """Inverse of `world_cloud_points_as_drawn`: where world points sit in a tilted scan's own frame."""
    from open_point_stitch.lib.poses import tilt_matrix3

    rot = tilt_matrix3(pose.pitch_deg, pose.roll_deg, pose.yaw_deg)
    return (np.asarray(world_pts, dtype=float) - [pose.x_m, pose.y_m, pose.z_m]) @ rot


def test_links_on_hand_tilted_scans_land_where_the_scans_are_drawn():
    """The link solve uses hand pitch/roll, so link ends meet where the workspace draws them."""
    from open_point_stitch.lib.poses import world_cloud_points_as_drawn

    for preview_only in (False, True):
        with tempfile.TemporaryDirectory() as folder:
            ox, oy, floor = _floor_patch(9)
            truth = {
                "A": ScanPose(yaw_deg=25.0, x_m=ox - 6.0, y_m=oy, z_m=0.3, roll_deg=2.0),
                "B": ScanPose(yaw_deg=100.0, x_m=ox + 3.0, y_m=oy + 4.0, z_m=0.3, pitch_deg=-1.5),
            }
            payloads, poses, anchors = _two_scans_one_link(
                folder, floor, truth, {"A": (ox, oy, 0.0), "B": (ox, oy, 0.0)}, start_dz=0.2, extent=(2.0, 2.0, 0.3)
            )
            result = align_from_anchors(
                payloads,
                poses,
                anchors,
                locked={"A": True},
                subset=None,
                scans_folder=None if preview_only else folder,
                max_shift_m=2.0,
            )
            assert _row_b(result).applied, _row_b(result).reason
            got = world_cloud_points_as_drawn(payloads["B"], result.poses["B"])[:, 2]
            assert abs(float(np.median(got))) < 0.02, (preview_only, float(np.median(got)))


def _two_scans_one_link(folder, world, truth, centres, start_dz=0.0, extent=(2.0, 2.0, 2.0)):
    """Both scans see `world`; one link whose box centres sit at `centres` (world), B starting `start_dz` high."""
    payloads, members = {}, []
    for name in ("A", "B"):
        local = _drawn_local(world, truth[name])
        _write_pts(folder, name, np.column_stack([local[:, :2], local[:, 2] - 1.5]))
        payloads[name] = {
            "xy": local[::12, :2].tolist(),
            "h": local[::12, 2].tolist(),
            "level_rotation": np.eye(3).tolist(),
            "floor_z": -1.5,
        }
        c = _drawn_local([centres[name]], truth[name])[0]
        c_raw = (float(c[0]), float(c[1]), float(c[2]) - 1.5)
        members.append(AnchorMember(scan=name, points=[c_raw], centroid=c_raw, extent=extent, n_points=1))
    poses = {"A": truth["A"], "B": ScanPose(**{**vars(truth["B"]), "z_m": truth["B"].z_m + start_dz})}
    return payloads, poses, [Anchor(id="link", members=members)]


def test_boxes_drawn_at_different_heights_do_not_move_a_scan_up_or_down():
    """Two boxes round the same wall, one drawn 40 cm higher: only a floor or ceiling may set height, not the box
    centres."""
    rng = np.random.default_rng(21)
    ox, oy, n = 40.0, -18.0, 20000
    walls = np.vstack(
        [
            np.column_stack([np.full(n, ox), rng.uniform(oy - 3, oy + 3, n), rng.uniform(0.5, 2.5, n)]),
            np.column_stack([rng.uniform(ox, ox + 3, n), np.full(n, oy + 3), rng.uniform(0.5, 2.5, n)]),
        ]
    )
    truth = {
        "A": ScanPose(yaw_deg=25.0, x_m=ox + 2, y_m=oy, z_m=0.3),
        "B": ScanPose(yaw_deg=100.0, x_m=ox + 2, y_m=oy + 1, z_m=0.3),
    }
    with tempfile.TemporaryDirectory() as folder:
        payloads, poses, anchors = _two_scans_one_link(
            folder, walls, truth, {"A": [ox, oy + 2, 1.0], "B": [ox, oy + 2, 1.4]}
        )
        result = align_from_anchors(
            payloads, poses, anchors, locked={"A": True}, subset=None, scans_folder=folder, max_shift_m=2.0
        )
        row = _row_b(result)
        assert "no floor or ceiling in the boxes" in row.matched_on, row.matched_on
        assert abs(result.poses["B"].z_m - truth["B"].z_m) < 0.02, (result.poses["B"].z_m, truth["B"].z_m)


def test_a_floor_in_the_boxes_sets_the_height_even_when_the_boxes_were_drawn_at_different_heights():
    rng = np.random.default_rng(22)
    ox, oy, n = 40.0, -18.0, 20000
    room = np.vstack(
        [
            np.column_stack([np.full(n, ox), rng.uniform(oy - 3, oy + 3, n), rng.uniform(0.0, 2.5, n)]),
            np.column_stack([rng.uniform(ox, ox + 3, n), rng.uniform(oy - 3, oy + 3, n), np.zeros(n)]),
        ]
    )
    truth = {
        "A": ScanPose(yaw_deg=25.0, x_m=ox + 2, y_m=oy, z_m=0.3),
        "B": ScanPose(yaw_deg=100.0, x_m=ox + 2, y_m=oy + 1, z_m=0.3),
    }
    with tempfile.TemporaryDirectory() as folder:
        payloads, poses, anchors = _two_scans_one_link(
            folder, room, truth, {"A": [ox, oy, 0.4], "B": [ox, oy, 1.0]}, start_dz=0.15
        )
        result = align_from_anchors(
            payloads, poses, anchors, locked={"A": True}, subset=None, scans_folder=folder, max_shift_m=2.0
        )
        row = _row_b(result)
        assert "where the floors and ceilings in the boxes meet" in row.matched_on, row.matched_on
        assert abs(result.poses["B"].z_m - truth["B"].z_m) < 0.02, (result.poses["B"].z_m, truth["B"].z_m)


def test_whole_scan_preview_match_is_still_what_you_get_without_the_scan_files():
    """No scans folder (or a box too thin to trust) keeps the old whole-scan preview match, and says so."""
    with tempfile.TemporaryDirectory() as folder:
        payloads, poses, anchors, truth_b = _shared_corner_scene(folder)
        result = align_from_anchors(payloads, poses, anchors, locked={"A": True}, subset=None, max_shift_m=2.0)
        assert _row_b(result).matched_on.startswith("the whole scan at preview resolution"), _row_b(result).matched_on
        assert "not available" in _row_b(result).matched_on


def test_a_small_box_is_grown_until_it_holds_enough_points_and_says_so():
    """A 15 cm cube round the middle of the corner holds a few dozen of its 7,500 points, under the minimum. It is
    grown into its neighbourhood and still matched at full resolution, not dropped for the whole scan."""
    with tempfile.TemporaryDirectory() as folder:
        payloads, poses, anchors, truth_b = _shared_corner_scene(folder, box_extent=(0.15, 0.15, 0.15))
        result = align_from_anchors(
            payloads, poses, anchors, locked={"A": True}, subset=None, scans_folder=folder, max_shift_m=2.0
        )
        said = _row_b(result).matched_on
        assert said.startswith("the boxes at full resolution") and "grown by" in said, said
        assert _row_b(result).applied, _row_b(result).reason
        assert _error_m(payloads, result, truth_b) < 0.05, said


def test_a_spot_with_almost_no_points_even_grown_falls_back_to_the_whole_scan_and_says_how_few():
    from open_point_stitch.align_anchors import MIN_REGION_POINTS, _BoxPoints, _points_to_match

    payload = _payload_from_points(_room_points(np.random.default_rng(0)))
    member = AnchorMember(scan="B", points=[], centroid=(0.0, 0.0, 0.0), extent=(0.2, 0.2, 0.2), n_points=0)
    got = _points_to_match(
        "A",
        payload,
        ScanPose(),
        _BoxPoints(np.zeros((5000, 3))),
        np.zeros((5000, 3)),
        "B",
        payload,
        ScanPose(),
        _BoxPoints(np.zeros((12, 3)), grown_m=1.0),
        member,
    )
    assert not got.used_regions
    assert got.matched_on.startswith("the whole scan at preview resolution"), got.matched_on
    assert (
        "too few full-resolution points even grown" in got.matched_on and f"needs {MIN_REGION_POINTS}" in got.matched_on
    )


def test_a_missing_scan_file_falls_back_and_is_logged_not_silent():
    with tempfile.TemporaryDirectory() as folder:
        payloads, poses, anchors, _ = _shared_corner_scene(folder)
        os.remove(os.path.join(folder, "B.pts"))
        result, logged = _capture_log(
            lambda: align_from_anchors(
                payloads, poses, anchors, locked={"A": True}, subset=None, scans_folder=folder, max_shift_m=2.0
            )
        )
        assert "not available" in _row_b(result).matched_on, _row_b(result).matched_on
        assert any(r.levelno >= logging.WARNING and "'B'" in r.getMessage() for r in logged), [
            r.getMessage() for r in logged
        ]


def test_an_unreadable_scan_file_falls_back_and_is_logged_once_however_many_anchors_name_it():
    with tempfile.TemporaryDirectory() as folder:
        payloads, poses, anchors, _ = _shared_corner_scene(folder)
        with open(os.path.join(folder, "B.pts"), "w") as fh:
            fh.write("this is not a point cloud\n")
        m_a, m_b = anchors[0].members
        two = anchors + [Anchor(id="corner-2", members=[m_a, m_b])]
        result, logged = _capture_log(
            lambda: align_from_anchors(
                payloads, poses, two, locked={"A": True}, subset=None, scans_folder=folder, max_shift_m=2.0
            )
        )
        assert "not available" in _row_b(result).matched_on, _row_b(result).matched_on
        errors = [r for r in logged if r.levelno >= logging.ERROR]
        assert len(errors) == 1, [r.getMessage() for r in logged]
        assert "B" in errors[0].getMessage() and "preview" in errors[0].getMessage()


def _capture_log(run):
    """Run `run()` and return (its result, the log records `open_point_stitch.align_anchors` emitted meanwhile)."""
    records: list[logging.LogRecord] = []

    class _Grab(logging.Handler):
        def emit(self, record):
            records.append(record)

    logger = logging.getLogger("open_point_stitch.align_anchors")
    handler, old_level = _Grab(), logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    try:
        return run(), records
    finally:
        logger.removeHandler(handler)
        logger.setLevel(old_level)


def test_full_res_region_returns_exactly_the_points_in_the_box_and_reads_each_file_once():
    from open_point_stitch.align_anchors import full_res_region

    with tempfile.TemporaryDirectory() as folder:
        pts = np.array([[0.0, 0.0, 0.0], [0.4, 0.0, 0.0], [0.6, 0.0, 0.0], [0.0, -0.5, 0.0], [5.0, 5.0, 5.0]])
        _write_pts(folder, "S", pts)
        member = AnchorMember(scan="S", points=[], centroid=(0.0, 0.0, 0.0), extent=(1.0, 1.0, 1.0), n_points=0)
        cache: dict = {}
        got = full_res_region(folder, member, cache)
        assert got.tolist() == [[0.0, 0.0, 0.0], [0.4, 0.0, 0.0], [0.0, -0.5, 0.0]], (
            got
        )  # 0.5 m half-width is inclusive
        os.remove(os.path.join(folder, "S.pts"))  # gone from disk, still in the cache
        assert len(full_res_region(folder, member, cache, margin_m=0.2)) == 4  # 0.6 m is inside once grown by 0.2
        assert (
            full_res_region(
                folder, AnchorMember(scan="nope", points=[], centroid=(0, 0, 0), extent=(1, 1, 1), n_points=0), cache
            )
            is None
        )


def test_raw_to_world_points_agrees_with_the_preview_convention_and_the_single_point_form():
    """The full-resolution points are moved to the world by the same rule the preview points are, or the two paths
    would disagree about where a scan sits."""
    from open_point_stitch.lib.poses import raw_to_world_point, raw_to_world_points, world_cloud_points_as_drawn

    rng = np.random.default_rng(4)
    level, floor_z = _small_tilt(2.5, axis=(0.2, 1.0, 0.0)), -1.6
    raw = np.column_stack([rng.uniform(-6, 6, 50), rng.uniform(-6, 6, 50), rng.uniform(-2.8, 1.5, 50)])
    leveled = raw @ level.T
    payload = {"xy": leveled[:, :2].tolist(), "h": (leveled[:, 2] - floor_z).tolist()}
    pose = ScanPose(yaw_deg=37.0, x_m=2.5, y_m=-1.0, z_m=0.4, pitch_deg=1.5, roll_deg=-2.0)
    many = raw_to_world_points(raw, level, floor_z, pose)
    assert np.allclose(many, world_cloud_points_as_drawn(payload, pose), atol=1e-9)
    assert np.allclose(many[7], raw_to_world_point(raw[7], level, floor_z, pose), atol=1e-12)


def test_points_in_box_is_inclusive_and_never_narrower_than_the_floor():
    from open_point_stitch.lib.geometry import MIN_HALF_EXTENT_M, points_in_box

    pts = np.array(
        [[0.5, 0.0, 0.0], [0.5001, 0.0, 0.0], [MIN_HALF_EXTENT_M, 0.0, 0.0], [MIN_HALF_EXTENT_M + 0.01, 0.0, 0.0]]
    )
    assert points_in_box(pts, (0, 0, 0), (1.0, 1.0, 1.0)).tolist() == [True, False, True, True]
    assert points_in_box(pts, (0, 0, 0), (0.0, 0.0, 0.0)).tolist() == [
        False,
        False,
        True,
        False,
    ]  # a click still gets a margin
