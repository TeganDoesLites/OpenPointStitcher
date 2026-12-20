"""Tests for align_from_anchors: pose composition maths and the link-seeded bootstrap."""

from __future__ import annotations


import numpy as np
import pytest
from anchor_scenes import payload_from_points as _payload_from_points
from anchor_scenes import true_local as _true_local
from rooms import corner_room as _room_points

from open_point_stitch.align_anchors import align_from_anchors
from open_point_stitch.lib.poses import ScanPose, pose_shift_m, yaw_matrix2
from open_point_stitch.placement import Anchor, AnchorMember


def _world_points(payload, pose):
    xy = np.asarray(payload["xy"])
    h = np.asarray(payload["h"])
    r = yaw_matrix2(pose.yaw_deg)
    wxy = xy @ r.T + [pose.x_m, pose.y_m]
    return np.column_stack([wxy, h + pose.z_m])


def _anchor(a_name, a_point_raw, b_name, b_point_raw, anchor_id="anchor-1"):
    """A minimal 2-member region anchor: one raw-frame point per scan, zero extent."""

    def member(name, pt):
        p = tuple(float(v) for v in pt)
        return AnchorMember(scan=name, points=[p], centroid=p, extent=(0.0, 0.0, 0.0), n_points=1)

    return Anchor(id=anchor_id, members=[member(a_name, a_point_raw), member(b_name, b_point_raw)])


def _true_and_wrong_pair(true_rel_yaw=10.0, true_rel_x=5.0, true_rel_y=-3.0, error_yaw=4.0, error_m=0.35, seed=3):
    """Build a same-room pair with a real relative pose to recover (B's frame is independent of A's). Do not derive
    local_b from the wrong pose."""
    rng = np.random.default_rng(seed)
    local = _room_points(rng)
    pose_a = ScanPose(yaw_deg=25.0, x_m=40.0, y_m=-18.0, z_m=0.3)
    true_world = _world_points(_payload_from_points(local), pose_a)

    pose_b_true = ScanPose(
        yaw_deg=pose_a.yaw_deg + true_rel_yaw, x_m=pose_a.x_m + true_rel_x, y_m=pose_a.y_m + true_rel_y, z_m=pose_a.z_m
    )
    r_true = yaw_matrix2(pose_b_true.yaw_deg)
    local_b_xy = (true_world[:, :2] - [pose_b_true.x_m, pose_b_true.y_m]) @ r_true
    local_b = np.column_stack([local_b_xy, true_world[:, 2] - pose_b_true.z_m])

    pose_b_wrong = ScanPose(
        yaw_deg=pose_b_true.yaw_deg + error_yaw, x_m=pose_b_true.x_m + error_m, y_m=pose_b_true.y_m, z_m=pose_b_true.z_m
    )

    payloads = {"A": _payload_from_points(local), "B": _payload_from_points(local_b)}
    poses = {"A": pose_a, "B": pose_b_wrong}
    anchors = [_anchor("A", local[0], "B", local_b[0])]
    return payloads, poses, anchors, true_world, error_m


def test_align_recovers_a_known_offset_far_from_origin():
    payloads, poses, anchors, true_world, error_m = _true_and_wrong_pair()

    # Confirm the test actually starts from a real mismatch, not the
    # degenerate zero-correction-needed case the old version of this test
    # silently had.
    starting_err = np.linalg.norm(_world_points(payloads["B"], poses["B"]) - true_world, axis=1)
    assert starting_err.mean() > 0.1, "test setup starts already-aligned; proves nothing"

    result = align_from_anchors(
        payloads,
        poses,
        anchors,
        locked={},
        subset=None,
        icp_distance_m=0.3,
        max_shift_m=2.0,
    )

    assert result.rows[0].applied, result.rows[0].reason
    assert result.rows[0].shift_max_m > 0.5 * error_m, "a real correction should have been reported, not a trivial one"
    # B's corrected pose, applied to B's own local points, should now land
    # very close to A's frame (the room is the same room).
    b_world_after = _world_points(payloads["B"], result.poses["B"])
    err = np.linalg.norm(b_world_after - true_world, axis=1)
    assert err.mean() < 0.05, f"mean error {err.mean():.3f} m, expected well under 5 cm"


def test_locked_scan_is_never_moved():
    rng = np.random.default_rng(1)
    local = _room_points(rng)
    payloads = {"A": _payload_from_points(local), "B": _payload_from_points(local)}
    poses = {"A": ScanPose(), "B": ScanPose(x_m=5.0)}
    anchors = [_anchor("A", local[0], "B", local[0])]

    result = align_from_anchors(payloads, poses, anchors, locked={"B": True}, subset=None)
    by_scan = {r.scan: r for r in result.rows}
    assert not by_scan["B"].applied and "locked" in by_scan["B"].reason
    assert result.poses["B"].x_m == 5.0
    # A is free, and the anchor says the two are the same place, so A comes to B.
    assert by_scan["A"].applied and abs(result.poses["A"].x_m - 5.0) < 0.05, result.poses["A"]


def test_subset_restricts_which_scan_may_move():
    rng = np.random.default_rng(2)
    local = _room_points(rng)
    payloads = {"A": _payload_from_points(local), "B": _payload_from_points(local)}
    poses = {"A": ScanPose(), "B": ScanPose(x_m=5.0, yaw_deg=3.0)}
    anchors = [_anchor("A", local[0], "B", local[0])]

    result = align_from_anchors(payloads, poses, anchors, locked={}, subset={"A"})
    # B is not in the subset, so it gets no row and stays; A, which is, moves to it.
    assert [r.scan for r in result.rows] == ["A"] and result.rows[0].applied
    assert (
        result.poses["B"].x_m == 5.0
        and abs(result.poses["A"].x_m - 5.0) < 0.1
        and abs(result.poses["A"].yaw_deg - 3.0) < 0.5
    )


@pytest.mark.parametrize("lonely", [False, True], ids=["unknown_scan_in_anchor", "anchor_with_a_single_member"])
def test_an_anchor_that_cannot_be_solved_is_skipped_not_fatal(lonely):
    """A link naming a scan that is not there, or with one member alone (nothing to align against), must not crash
    the run."""
    payloads = {"A": _payload_from_points(_room_points(np.random.default_rng(0)))}
    anchor = _anchor("A", (0, 0, 0), "Nonexistent", (0, 0, 0))
    if lonely:
        anchor.members = anchor.members[:1]
    result = align_from_anchors(payloads, {"A": ScanPose()}, [anchor], locked={}, subset=None)
    assert result.rows == []
    assert len(result.skipped) == 1
    assert lonely or "Nonexistent" in result.skipped[0]


def _good_pair(offset_m=0.35, offset_deg=4.0):
    """A known-GOOD case (real mismatch, cleanly recoverable), for the gate
    tests below to reuse and only vary the gate under test."""
    payloads, poses, anchors, _, _ = _true_and_wrong_pair(error_yaw=offset_deg, error_m=offset_m)
    return payloads, poses, anchors


def test_large_but_confident_correction_is_applied_not_rejected_by_distance():
    """A large, confident, level correction from a rough hand placement is the normal case and must not be rejected
    just for being a few metres."""
    payloads, poses, anchors = _good_pair(offset_m=3.0, offset_deg=6.0)
    result = align_from_anchors(payloads, poses, anchors, locked={}, subset=None, icp_distance_m=1.0)
    assert result.rows[0].applied, result.rows[0].reason
    assert result.rows[0].shift_max_m > 1.0  # genuinely a multi-metre correction


@pytest.mark.parametrize(
    "gate, word",
    [({"max_tilt_deg": -1.0}, "tip"), ({"min_fitness": 2.0}, "fitness"), ({"max_shift_m": 0.01}, "backstop")],
    ids=["tilt_gate", "fitness_gate", "distance_backstop"],
)
def test_a_gate_rejects_even_a_good_fit_and_says_why(gate, word):
    """An impossible threshold must reject a known-good correction, and the reason names the gate."""
    payloads, poses, anchors = _good_pair()
    result = align_from_anchors(payloads, poses, anchors, locked={}, subset=None, **gate)
    assert not result.rows[0].applied
    assert word in result.rows[0].reason


def test_no_real_overlap_is_rejected_on_fitness():
    """Two rooms with no shared geometry: the fitness gate must catch it rather than return a confident-looking but
    meaningless answer."""
    rng = np.random.default_rng(9)
    local_a = _room_points(rng)
    local_b = _room_points(np.random.default_rng(10))
    payloads = {"A": _payload_from_points(local_a), "B": _payload_from_points(local_b)}
    # Placed 500 m apart: no plausible correspondence within any sane threshold.
    poses = {"A": ScanPose(), "B": ScanPose(x_m=500.0)}
    anchors = [_anchor("A", local_a[0], "B", local_b[0])]
    result = align_from_anchors(payloads, poses, anchors, locked={}, subset=None)
    assert not result.rows[0].applied
    assert "fitness" in result.rows[0].reason
    assert result.poses["B"].x_m == 500.0


def test_duplicate_anchors_naming_the_same_mover_produce_one_row_not_two():
    """Two links naming the same rejected scan still produce exactly one row."""
    payloads, poses, anchors = _good_pair()
    local_a_pt, local_b_pt = anchors[0].members[0].centroid, anchors[0].members[1].centroid
    anchors = [anchors[0], _anchor("A", local_a_pt, "B", local_b_pt, anchor_id="anchor-2")]
    result = align_from_anchors(payloads, poses, anchors, locked={}, subset=None, max_tilt_deg=-1.0)
    assert len(result.rows) == 1


def test_agreement_weights_change_the_result():
    """Per-point agreement weights change the solve."""
    payloads, poses, anchors = _good_pair()
    true_pose_b = ScanPose(
        yaw_deg=poses["B"].yaw_deg - 4.0, x_m=poses["B"].x_m - 0.35, y_m=poses["B"].y_m, z_m=poses["B"].z_m
    )
    _world_points(payloads["B"], true_pose_b)

    n = len(payloads["B"]["xy"])
    rng = np.random.default_rng(5)
    half = n // 2
    noisy_local = dict(payloads["B"])
    xy = np.asarray(noisy_local["xy"], dtype=float).copy()
    xy[half:] += rng.uniform(-2.0, 2.0, size=(n - half, 2))  # scramble the noisy half
    noisy_local["xy"] = xy.tolist()
    payloads_noisy = {"A": payloads["A"], "B": noisy_local}

    uniform = align_from_anchors(payloads_noisy, poses, anchors, locked={}, subset=None, icp_distance_m=1.0)

    payloads_weighted = {"A": payloads["A"], "B": dict(noisy_local)}
    agreement = np.ones(n)
    agreement[half:] = 0.001  # de-emphasise the scrambled half, do not drop it
    payloads_weighted["B"]["agreement"] = agreement.tolist()
    weighted = align_from_anchors(payloads_weighted, poses, anchors, locked={}, subset=None, icp_distance_m=1.0)

    assert uniform.rows[0].applied and weighted.rows[0].applied
    err_uniform = pose_shift_m(payloads_noisy["B"], uniform.poses["B"], true_pose_b)
    err_weighted = pose_shift_m(payloads_weighted["B"], weighted.poses["B"], true_pose_b)
    assert err_weighted < err_uniform, (
        f"weighting the clean half higher should recover the true pose better: "
        f"uniform error {err_uniform:.3f} m, weighted error {err_weighted:.3f} m"
    )


def test_points_as_drawn_include_hand_tilt_and_match_the_placement_matrix():
    """The heatmap's points sit where the workspace draws them: tilt included, identical to Placement.matrix()."""
    from open_point_stitch.lib.poses import world_cloud_points, world_cloud_points_as_drawn
    from open_point_stitch.placement import Placement

    rng = np.random.default_rng(3)
    payload = {"xy": rng.uniform(-6, 6, (400, 2)).tolist(), "h": rng.uniform(0, 4, 400).tolist()}
    pose = ScanPose(yaw_deg=37.0, x_m=2.5, y_m=-1.0, z_m=0.4, pitch_deg=2.0, roll_deg=-3.5)

    got = world_cloud_points_as_drawn(payload, pose)
    m = Placement(name="t", yaw_deg=37.0, tx=2.5, ty=-1.0, tz=0.4, pitch_deg=2.0, roll_deg=-3.5).matrix()
    local = np.column_stack([np.asarray(payload["xy"]), np.asarray(payload["h"])])
    assert np.allclose(got, local @ m[:3, :3].T + m[:3, 3], atol=1e-9), "not where Placement.matrix() puts them"

    flat = ScanPose(yaw_deg=37.0, x_m=2.5, y_m=-1.0, z_m=0.4)
    assert np.allclose(world_cloud_points_as_drawn(payload, flat), world_cloud_points(payload, flat), atol=1e-9), (
        "with no tilt the two helpers must agree, or something else about the heatmap moved"
    )
    off = float(np.abs(got - world_cloud_points(payload, pose)).max())
    assert off > 0.05, f"the untilted helper is only {off:.3f} m off for a 2/-3.5 degree tilt: the test proves nothing"


def test_the_placement_matrix_puts_raw_points_where_the_workspace_draws_them_with_a_floor_level():
    """The export and the seeded align use Placement.matrix(), and the workspace draws height above the scan's own floor;
    the two must agree when the floor level is not zero."""
    from open_point_stitch.lib.poses import world_cloud_points_as_drawn
    from open_point_stitch.placement import Placement

    rng = np.random.default_rng(11)
    level = np.linalg.qr(np.eye(3) + 0.03 * rng.normal(size=(3, 3)))[0]
    raw = np.column_stack([rng.uniform(-6, 6, 300), rng.uniform(-6, 6, 300), rng.uniform(-2.8, 1.5, 300)])
    floor_z = -1.6
    levelled = raw @ level.T
    payload = {"xy": levelled[:, :2].tolist(), "h": (levelled[:, 2] - floor_z).tolist()}
    pose = ScanPose(yaw_deg=37.0, x_m=2.5, y_m=-1.0, z_m=0.4, pitch_deg=2.0, roll_deg=-3.5)
    workspace = world_cloud_points_as_drawn(payload, pose)
    m = Placement(
        name="t",
        level_rotation=level,
        floor_z=floor_z,
        yaw_deg=37.0,
        tx=2.5,
        ty=-1.0,
        tz=0.4,
        pitch_deg=2.0,
        roll_deg=-3.5,
    ).matrix()
    exported = raw @ m[:3, :3].T + m[:3, 3]
    assert np.allclose(workspace, exported, atol=1e-9), (
        f"export and workspace differ by up to {np.abs(workspace - exported).max():.3f} m"
    )


def _wall_room(rng, ox=40.0, oy=-18.0, n=3000, half=3.0):
    """World points of two walls (x = ox-3 and y = oy-3) and a floor, each its own array, `half` m either side."""
    wall1 = np.column_stack([np.full(n, ox - 3.0), rng.uniform(oy - half, oy + half, n), rng.uniform(0, 2.5, n)])
    wall2 = np.column_stack([rng.uniform(ox - half, ox + half, n), np.full(n, oy - 3.0), rng.uniform(0, 2.5, n)])
    floor = np.column_stack([rng.uniform(ox - half, ox + half, n), rng.uniform(oy - half, oy + half, n), np.zeros(n)])
    return wall1, wall2, floor


def test_two_anchors_from_two_references_fix_a_scan_in_both_directions():
    """A scan named by two links must satisfy both. A sees only the x wall and B only the y wall, so each alone fixes
    one direction of C; together, with A and B locked, C comes right."""
    rng = np.random.default_rng(21)
    ox, oy = 40.0, -18.0
    big = _wall_room(rng, ox, oy, n=6000, half=8.0)  # what the reference scans see: more wall than C does
    wall1, wall2, floor = _wall_room(rng, ox, oy)
    truth = {
        "A": ScanPose(yaw_deg=25.0, x_m=ox, y_m=oy, z_m=0.3),
        "B": ScanPose(yaw_deg=100.0, x_m=ox + 3.0, y_m=oy + 4.0, z_m=0.3),
        "C": ScanPose(yaw_deg=-15.0, x_m=ox - 2.0, y_m=oy - 2.0, z_m=0.3),
    }
    seen = {"A": np.vstack([big[0], big[2]]), "B": np.vstack([big[1], big[2]]), "C": np.vstack([wall1, wall2, floor])}
    local = {n: _true_local(seen[n], truth[n]) for n in truth}
    payloads = {n: _payload_from_points(local[n]) for n in truth}
    poses = {
        "A": truth["A"],
        "B": truth["B"],
        "C": ScanPose(yaw_deg=truth["C"].yaw_deg + 3.0, x_m=truth["C"].x_m + 0.35, y_m=truth["C"].y_m - 0.30, z_m=0.3),
    }

    def raw(name, world_xyz):
        return _true_local(np.array([world_xyz]), truth[name])[0]

    # Each region on C sits 0.4 m along the wall from the region on the other scan: the seed error a wall cannot correct.
    anchor_x = _anchor("A", raw("A", (ox - 3.0, oy + 1.0, 1.0)), "C", raw("C", (ox - 3.0, oy + 1.4, 1.0)), "x-wall")
    anchor_y = _anchor("B", raw("B", (ox + 1.0, oy - 3.0, 1.0)), "C", raw("C", (ox + 0.6, oy - 3.0, 1.0)), "y-wall")
    locked = {"A": True, "B": True}
    kw = dict(icp_distance_m=0.6, max_shift_m=3.0)

    def error(result):
        return float(
            np.linalg.norm(
                _world_points(payloads["C"], result.poses["C"]) - _world_points(payloads["C"], truth["C"]), axis=1
            ).mean()
        )

    only_x = align_from_anchors(payloads, poses, [anchor_x], locked=locked, subset=None, **kw)
    both = align_from_anchors(payloads, poses, [anchor_x, anchor_y], locked=locked, subset=None, **kw)
    assert error(only_x) > 0.15, f"one wall cannot fix the other direction; error {error(only_x):.3f} m proves nothing"
    assert error(both) < 0.05, (
        f"both anchors should place C: error {error(both):.3f} m (one anchor alone {error(only_x):.3f} m)"
    )
    assert [r.scan for r in both.rows if r.applied] == ["C"], [(r.scan, r.applied) for r in both.rows]
    assert both.poses["A"] == poses["A"] and both.poses["B"] == poses["B"]


def test_a_chain_of_free_scans_is_recovered_when_the_anchors_agree():
    """A links B and B links C, nothing locked: C is matched against B's current (wrong) pose, so the joint solve
    has to move B and carry C with it."""
    rng = np.random.default_rng(4)
    ox, oy = 40.0, -18.0
    world = np.vstack(_wall_room(rng, ox, oy, n=6000, half=8.0))
    truth = {
        "A": ScanPose(25.0, ox, oy, 0.3),
        "B": ScanPose(100.0, ox + 3.0, oy + 4.0, 0.3),
        "C": ScanPose(-15.0, ox - 2.0, oy - 2.0, 0.3),
    }
    payloads = {n: _payload_from_points(_true_local(world, truth[n])) for n in truth}
    wrong = {
        "A": truth["A"],
        "B": ScanPose(truth["B"].yaw_deg + 3.0, truth["B"].x_m + 0.35, truth["B"].y_m - 0.2, truth["B"].z_m),
        "C": ScanPose(truth["C"].yaw_deg - 2.0, truth["C"].x_m - 0.4, truth["C"].y_m + 0.3, truth["C"].z_m),
    }

    def anchor(i, a, b, w):
        def member(n):
            p = tuple(float(v) for v in _true_local(np.array([w]), truth[n])[0])
            return AnchorMember(scan=n, points=[p], centroid=p, extent=(0.0, 0.0, 0.0), n_points=1)

        return Anchor(id=f"chain-{i}", members=[member(a), member(b)])

    anchors = [
        anchor(1, "A", "B", (ox - 3.0, oy + 1.0, 1.0)),
        anchor(2, "A", "B", (ox + 1.0, oy - 3.0, 1.0)),
        anchor(3, "B", "C", (ox - 3.0, oy - 1.0, 1.2)),
        anchor(4, "B", "C", (ox + 2.0, oy - 3.0, 0.8)),
    ]
    assert (
        pose_shift_m(payloads["B"], wrong["B"], truth["B"]) > 0.5
        and pose_shift_m(payloads["C"], wrong["C"], truth["C"]) > 0.3
    )
    result = align_from_anchors(payloads, wrong, anchors, locked={}, subset=None, icp_distance_m=0.6, max_shift_m=3.0)
    for name in ("B", "C"):
        err = pose_shift_m(payloads[name], result.poses[name], truth[name])
        assert err < 0.03, f"{name} is still {err:.3f} m out after the chain was solved"
    assert result.poses["A"] == wrong["A"], "the first-listed scan of a free group must stay where it is"


def test_a_group_of_free_scans_keeps_its_first_listed_scan_still():
    rng = np.random.default_rng(5)
    local = _room_points(rng)
    payloads = {"A": _payload_from_points(local), "B": _payload_from_points(local)}
    poses = {"A": ScanPose(x_m=1.0), "B": ScanPose(x_m=5.0)}
    result = align_from_anchors(payloads, poses, [_anchor("A", local[0], "B", local[0])], locked={}, subset=None)
    assert result.poses["A"].x_m == 1.0 and abs(result.poses["B"].x_m - 1.0) < 0.05, (
        result.poses["A"],
        result.poses["B"],
    )


def _two_independent_anchors():
    """Two unrelated room pairs (A<->B, C<->D) in one call, so cancelling after the first
    anchor cannot be confused with the second one simply never having been reachable."""
    payloads1, poses1, anchors1, _, _ = _true_and_wrong_pair(seed=11)
    payloads2, poses2, anchors2, _, _ = _true_and_wrong_pair(seed=12)
    payloads = {"A": payloads1["A"], "B": payloads1["B"], "C": payloads2["A"], "D": payloads2["B"]}
    poses = {"A": poses1["A"], "B": poses1["B"], "C": poses2["A"], "D": poses2["B"]}
    m1a, m1b = anchors1[0].members
    m2a, m2b = anchors2[0].members
    anchor2 = _anchor("C", m2a.points[0], "D", m2b.points[0], anchor_id="anchor-2")
    return payloads, poses, [anchors1[0], anchor2]


def test_progress_cb_runs_once_per_anchor_in_order():
    payloads, poses, anchors = _two_independent_anchors()
    calls = []
    align_from_anchors(
        payloads,
        poses,
        anchors,
        locked={},
        subset=None,
        icp_distance_m=0.3,
        max_shift_m=2.0,
        progress_cb=lambda done, total: calls.append((done, total)),
    )
    assert calls == [(1, 2), (2, 2)], calls


def test_should_cancel_stops_before_the_next_anchor_and_discards_everything():
    # Cancel discards everything, not just the unfinished part.
    payloads, poses, anchors = _two_independent_anchors()
    calls = []
    result = align_from_anchors(
        payloads,
        poses,
        anchors,
        locked={},
        subset=None,
        icp_distance_m=0.3,
        max_shift_m=2.0,
        progress_cb=lambda done, total: calls.append((done, total)),
        should_cancel=lambda: len(calls) >= 1,  # true only once anchor 1's own progress has fired
    )
    assert calls == [(1, 2)], "cancelled before anchor 2's progress_cb, not after it"
    assert result.cancelled is True
    assert result.n_anchors_completed == 1
    assert result.rows == []
    for name in ("A", "B", "C", "D"):
        assert vars(result.poses[name]) == vars(poses[name]), (
            f"{name} moved on a cancelled run, even though anchor 1 (A<->B) finished its own ICP solve "
            "before the cancel landed - the pose graph was never solved, so nothing should be applied"
        )
