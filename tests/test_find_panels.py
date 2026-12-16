"""The door and cabinet finder (open_point_stitch/find_panels.py): a closet door set 2.5 cm into a slightly twisted
wall is found by its step from the wall's own line, an open door leaf standing at an angle is proposed, a suggested
label's outline selects the panel's points in its scan's raw frame, and the forest runs as stored."""
from __future__ import annotations

import os
import sys
from types import SimpleNamespace

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from open_point_stitch import find_panels as fp  # noqa: E402
from open_point_stitch.exclusions import shape_mask  # noqa: E402


def _sheet(rng, n, origin, u, v, lu, lv):
    a = rng.random((n, 2))
    return np.asarray(origin) + np.outer(a[:, 0] * lu, u) + np.outer(a[:, 1] * lv, v)


def _twisted_wall_with_closet(rng, set_in=0.025, twist_deg=0.6):
    """A 5 m wall along x, 2.5 m high, whose plane turns twist_deg across its length, with a 0.8 x 2.05 m door set
    `set_in` back from it at x 2.0-2.8. The wall faces +y; the viewer is at y = 2."""
    x = rng.random(60000) * 5
    z = rng.random(60000) * 2.5
    y = np.tan(np.radians(twist_deg)) * x
    door = (x > 2.0) & (x < 2.8) & (z < 2.05)
    y = y - np.where(door, set_in, 0.0) + rng.normal(0, 0.002, len(x))
    floor = np.column_stack([rng.random(20000) * 5, rng.random(20000) * 2, np.zeros(20000)])
    return np.concatenate([np.column_stack([x, y, z]), floor])


def test_a_closet_door_set_into_a_twisted_wall_is_found_by_its_step():
    rng = np.random.default_rng(1)
    pts = _twisted_wall_with_closet(rng)
    wall = SimpleNamespace(normal=np.array([0.0, 1.0]), offset=float(np.tan(np.radians(0.6)) * 2.5))   # a whole-wall fit
    found = fp.find_closed_doors(pts, [wall], ceiling=2.5)
    assert len(found) == 1, [(p.width, p.bottom, p.top, p.step) for p in found]
    p = found[0]
    lo, hi = sorted(-a for a in p.along)        # along runs the normal turned +90 degrees: -x for a wall facing +y
    assert abs(p.step + 0.025) < 0.006, f"step {p.step * 100:.1f} cm, set in 2.5 cm"
    assert abs(lo - 2.0) <= 0.1 and abs(hi - 2.8) <= 0.1 and abs(p.top - 2.05) <= 0.1 and p.bottom <= 0.1, \
        (lo, hi, p.bottom, p.top)
    # The same wall flush: nothing.
    assert fp.find_closed_doors(_twisted_wall_with_closet(rng, set_in=0.0), [wall], ceiling=2.5) == []
    print(f"    closet door found {p.step * 100:+.1f} cm from a wall twisted 0.6 degrees, {lo:.2f}-{hi:.2f} m along")


def test_an_open_door_leaf_at_an_angle_is_proposed():
    rng = np.random.default_rng(2)
    ang = np.radians(35)
    u = np.array([np.cos(ang), np.sin(ang), 0.0])
    leaf = _sheet(rng, 6000, [1.0, 0.0, 0.0], u, [0, 0, 1], 0.8, 2.0)
    wall = _sheet(rng, 30000, [0.0, -0.02, 0.0], [1, 0, 0], [0, 0, 1], 4.0, 2.5)
    floor = _sheet(rng, 30000, [0.0, -0.02, 0.0], [1, 0, 0], [0, 1, 0], 4.0, 3.0)
    ceil = floor + [0, 0, 2.5]
    pts = np.concatenate([leaf, wall, floor, ceil]) + rng.normal(0, 0.002, (len(leaf) + 90000, 3))
    found = fp.find_panels(pts, viewpoint=np.array([2.0, 2.0, 1.2]), ceiling=2.5, keep_all=True)
    near = [p for p in found if abs(abs(p.normal[:2] @ [-u[1], u[0]]) - 1) < 0.02]
    assert near, [(p.kind, p.width, p.top, p.normal) for p in found]
    p = near[0]
    assert abs(p.width - 0.8) < 0.15 and abs(p.top - 2.0) < 0.1 and p.bottom < 0.1, (p.width, p.bottom, p.top)
    print(f"    leaf at 35 degrees proposed: {p.width:.2f} m wide, {p.bottom:.2f}-{p.top:.2f} m, kind {p.kind}")


def test_a_suggested_label_outline_selects_the_panel_in_raw_coordinates():
    rng = np.random.default_rng(3)
    ang = np.radians(20)
    rot = np.array([[np.cos(ang), -np.sin(ang), 0], [np.sin(ang), np.cos(ang), 0], [0, 0, 1]])
    shift = np.array([3.0, -1.0, 1.4])
    nv, av = np.array([0.6, 0.8, 0.0]), np.array([-0.8, 0.6, 0.0])
    loc = rng.uniform([-0.8, -0.15, -0.3], [0.8, 0.15, 2.3], (40000, 3))        # along, out of plane, height
    world = np.outer(loc[:, 0], av) + np.outer(1.5 + loc[:, 1], nv) + np.outer(loc[:, 2], [0, 0, 1])
    raw = (world - shift) @ rot
    p = fp.Panel("closed door", np.zeros(3), np.array([0.6, 0.8, 0.0]), 0.8, 0.0, 2.0, 0.02, 1.0, np.zeros(0, int),
                 offset=1.5, along=(-0.4, 0.4))
    hit = shape_mask(raw, fp.label_shape(p, (rot, shift)))
    av = av[:2]
    want = (np.abs(world[:, :2] @ [0.6, 0.8] - 1.5) <= 0.04) & (world[:, :2] @ av >= -0.4) & \
        (world[:, :2] @ av <= 0.4) & (world[:, 2] >= 0) & (world[:, 2] <= 2.0)
    assert want.sum() > 100 and (hit == want).mean() > 0.999, (hit.sum(), want.sum())
    print(f"    outline selects {hit.sum()} of {want.sum()} points of the panel, no others")


def test_the_forest_runs_as_stored_and_the_shipped_one_matches_the_code():
    tree = {"feature": [0, -1, 1, -1, -1], "threshold": [0.5, 0, 2.0, 0, 0], "left": [1, -1, 3, -1, -1],
            "right": [2, -1, 4, -1, -1], "value": [[0, 0], [1, 0], [0, 0], [0.25, 0.75], [0, 1]]}
    model = {"classes": ["a", "b"], "trees": [tree, {**tree, "value": [[0, 0], [0, 1], [0, 0], [1, 0], [1, 0]]}]}
    got = fp.judge(np.array([[0.0, 9.0], [1.0, 1.0], [1.0, 3.0]]), model)
    assert np.allclose(got, [[0.5, 0.5], [0.625, 0.375], [0.5, 0.5]]), got
    shipped = fp.load_panel_model()
    assert shipped["features"] == list(fp.PANEL_FEATURES) and {"door", "cabinet"} <= set(shipped["classes"])
    print(f"    forest by hand right; shipped one has {len(shipped['trees'])} trees, held out: "
          + ", ".join(f"{c} {v['found']:.0%} found" for c, v in shipped["held_out"].items() if c in ("door", "cabinet")))


TESTS = [test_a_closet_door_set_into_a_twisted_wall_is_found_by_its_step, test_an_open_door_leaf_at_an_angle_is_proposed,
         test_a_suggested_label_outline_selects_the_panel_in_raw_coordinates,
         test_the_forest_runs_as_stored_and_the_shipped_one_matches_the_code]

if __name__ == "__main__":
    failed = 0
    for t in TESTS:
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {t.__name__}: {exc!r}")
    sys.exit(1 if failed else 0)
