"""Lining layers (floors) up: each layer turned and shifted as one piece onto the layers already placed, from the
full-height walls they share; left alone, with the reason, when the walls cannot tell."""

from __future__ import annotations

import copy
import math

import numpy as np
from stacked_floors import INSET, ROOMS, building, nudged

from open_point_stitch import align_layers
from open_point_stitch.placement import Anchor, AnchorMember


def _row(result: dict, layer: str) -> dict:
    return next(r for r in result["layers"] if r["layer"] == layer)


def _pose_error(a: dict, b: dict) -> tuple[float, float]:
    """(metres, degrees) between two placement entries of one scan."""
    return math.hypot(a["x_m"] - b["x_m"], a["y_m"] - b["y_m"]), abs((a["yaw_deg"] - b["yaw_deg"] + 180) % 360 - 180)


def test_three_floors_with_different_outlines_are_recovered_as_rigid_pieces():
    truth, payloads = building()
    start = nudged(nudged(truth, "Ground", 1.5, (0.25, -0.15)), "Upper", -2.0, (-0.3, 0.2))
    result = align_layers.stack_layers(start, payloads)
    assert _row(result, "Basement")["status"] == "fixed"
    for layer in ("Ground", "Upper"):
        row = _row(result, layer)
        assert row["status"] == "moved", row["reason"]
        assert row["wall_m"] > row["wall_m_before"]
        assert min(row["wall_m_by_direction"]) >= align_layers.MIN_DIRECTION_M
    # the ground floor's outside walls are thinner than the basement's: measured, not assumed zero
    assert abs(abs(_row(result, "Ground")["inset_m"]) - INSET) < 0.005
    assert _row(result, "Upper")["gap_below_m"] == 2.7
    moved = copy.deepcopy(start)
    assert sorted(align_layers.apply_layer_moves(moved, result)) == sorted(
        s["name"] for s in start["scans"] if s["layer"] != "Basement"
    )
    for want, got in zip(truth["scans"], moved["scans"]):
        metres, degrees = _pose_error(want, got)
        assert metres < 0.002 and degrees < 0.02, (want["name"], metres, degrees)


def test_a_layer_sharing_too_little_wall_is_left_alone_with_a_reason():
    rooms = {**ROOMS, "Loft": [((6.6, 1.6), (8.0, 2.8))], "Bay": [((0.0, 1.2), (1.5, 7.7))]}
    truth, payloads = building(rooms)
    start = nudged(nudged(truth, "Loft", 1.0, (0.2, 0.1)), "Bay", 1.0, (0.2, 0.1))
    result = align_layers.stack_layers(start, payloads)
    loft, bay = _row(result, "Loft"), _row(result, "Bay")
    assert loft["status"] == "left" and "only" in loft["reason"] and "m of wall" in loft["reason"]
    # only its outside wall stands over a wall below, so it could slide along it
    assert bay["status"] == "left" and "one way" in bay["reason"]
    moved = copy.deepcopy(start)
    align_layers.apply_layer_moves(moved, result)
    for a, b in zip(start["scans"], moved["scans"]):
        if a["layer"] in ("Loft", "Bay"):
            assert a == b


def test_two_positions_that_fit_equally_are_not_chosen_between():
    rooms = {"Below": [((0, 0), (3, 4)), ((0.6, 0), (3.6, 4))], "Above": [((0.3, 0), (3.3, 4))]}
    truth, payloads = building(rooms)
    result = align_layers.stack_layers(truth, payloads)
    row = _row(result, "Above")
    assert row["status"] == "left" and "about equally" in row["reason"], row


def test_a_drawn_link_across_layers_pins_what_the_walls_cannot():
    rooms = {**ROOMS, "Bay": [((0.0, 1.6), (1.5, 6.4))]}
    truth, payloads = building(rooms)
    start = nudged(truth, "Bay", 1.0, (0.15, 0.1))
    by = {s["name"]: s for s in start["scans"]}
    world = np.array([0.8, 3.0, 5.6])  # a mark on the stair, seen from both floors

    def member(name: str, true_pose: dict) -> AnchorMember:
        th = math.radians(true_pose["yaw_deg"])
        rel = world[:2] - [true_pose["x_m"], true_pose["y_m"]]
        local = (
            math.cos(th) * rel[0] + math.sin(th) * rel[1],
            -math.sin(th) * rel[0] + math.cos(th) * rel[1],
            world[2] - true_pose["z_m"],
        )
        return AnchorMember(name, [], local, (0.1, 0.1, 0.1), 50)

    true_by = {s["name"]: s for s in truth["scans"]}
    link = Anchor("stair", [member("Bay 1", true_by["Bay 1"]), member("Ground 1", true_by["Ground 1"])])
    result = align_layers.stack_layers(start, payloads, [link])
    row = _row(result, "Bay")
    assert row["status"] == "moved" and row["links"] == 1 and row["lift_m"] == 0.0, row["reason"]
    align_layers.apply_layer_moves(start, result)
    metres, degrees = _pose_error(true_by["Bay 1"], by["Bay 1"])
    assert metres < 0.01 and degrees < 0.1, (metres, degrees)


def _local(pose: dict, xy) -> list[float]:
    th = math.radians(pose["yaw_deg"])
    rx, ry = xy[0] - pose["x_m"], xy[1] - pose["y_m"]
    return [math.cos(th) * rx + math.sin(th) * ry, -math.sin(th) * rx + math.cos(th) * ry]


def test_site_measurements_across_layers_pin_what_the_walls_cannot():
    rooms = {**ROOMS, "Bay": [((0.0, 1.6), (1.5, 6.4))]}
    truth, payloads = building(rooms)
    true_by = {s["name"]: s for s in truth["scans"]}

    def end(scan: str, wall: int, at) -> dict:
        w = payloads[scan]["walls"][wall]
        return {"scan": scan, "wall": [w["x1"], w["y1"], w["x2"], w["y2"]], "at": _local(true_by[scan], at)}

    # the bay's end wall to the outside wall below, and its inner side wall to the interior wall below
    truth["measurements"] = [
        {"a": end("Bay 1", 0, (0.75, 1.6)), "b": end("Ground 1", 0, (0.75, 0.0)), "site_m": 1.6},
        {"a": end("Bay 1", 1, (1.5, 4.0)), "b": end("Ground 1", 1, (3.94, 4.0)), "site_m": 4 - 0.06 - 1.5},
    ]
    start = nudged(truth, "Bay", 1.0, (0.15, 0.1))
    result = align_layers.stack_layers(start, payloads)
    row = _row(result, "Bay")
    assert row["status"] == "moved" and row["tapes"] == 2, row["reason"]
    align_layers.apply_layer_moves(start, result)
    metres, degrees = _pose_error(true_by["Bay 1"], next(s for s in start["scans"] if s["name"] == "Bay 1"))
    assert metres < 0.01 and degrees < 0.1, (metres, degrees)


def test_a_fit_on_one_settled_scan_alone_is_not_made():
    rooms = {"Below": [((0, 0), (5, 4))], "Above": [((0, 0), (5, 4))]}
    truth, payloads = building(rooms)
    start = nudged(truth, "Above", 1.0, (0.2, 0.1))
    row = _row(align_layers.stack_layers(start, payloads), "Above")
    assert row["status"] == "left" and "only one scan" in row["reason"], row


def test_one_layer_changes_nothing():
    truth, payloads = building()
    flat = copy.deepcopy(truth)
    flat.pop("layers")
    for s in flat["scans"]:
        s.pop("layer")
    before = copy.deepcopy(flat)
    result = align_layers.stack_layers(flat, payloads)
    assert result["layers"] == [] and "one layer" in result["summary"]
    assert align_layers.apply_layer_moves(flat, result) == [] and flat == before


def test_a_layer_holding_a_locked_scan_stays_put():
    truth, payloads = building()
    start = nudged(truth, "Ground", 1.0, (0.2, 0.0))
    start["reference_scan"] = None
    for s in start["scans"]:
        s["locked"] = s["name"] == "Ground 2"
    result = align_layers.stack_layers(start, payloads)
    assert _row(result, "Ground")["status"] == "fixed" and "locked" in _row(result, "Ground")["reason"]
    assert _row(result, "Basement")["status"] == "moved"
