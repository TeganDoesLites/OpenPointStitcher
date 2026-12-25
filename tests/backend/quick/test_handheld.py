"""The handheld capture (tests/support/handheld.py): points come only from what the camera can see from where it is,
the phone's own pose wanders so one wall seen twice lands twice, every point carries a label and its true position,
and layouts scanned the older way come out byte for byte as before."""

from __future__ import annotations

import hashlib
import math

import numpy as np

import handheld
import layout_scan
from synthetic_venue import _Surface

LAYOUT = {
    "rooms": [{"name": "hall", "x": [0, 4], "y": [0, 3], "ceiling": 3.5}, {"name": "side", "x": [4, 6], "y": [0, 3], "ceiling": 2.5}],
    "walls": [{"from": [0, 0], "to": [6, 0]}, {"from": [6, 0], "to": [6, 3]}, {"from": [6, 3], "to": [0, 3]},
              {"from": [0, 3], "to": [0, 0]}, {"from": [4, 0], "to": [4, 3], "openings": [{"at": [1.0, 2.0]}]}],
    "furniture": [{"kind": "bar", "at": [2.0, 1.0], "turn": 0, "size": [2.0, 0.6, 1.1]}],
    "scans": [{"name": "a", "path": [[1.0, 2.0], [3.0, 2.2], [5.0, 1.5]], "range": 5.0}],
    "per_m2": 300.0,
}  # fmt: skip


def _still(n=30, yaw=0.0, pitch=0.0, pos=(0.0, 0.0, 1.0), hz=10.0):
    return handheld.Motion(np.arange(n) / hz, np.tile(pos, (n, 1)).astype(float), np.full(n, yaw), np.full(n, pitch),
                           np.zeros(n))  # fmt: skip


def _plain(**kw):
    """A sensor with nothing random but the depth noise: every pixel kept, no strays, no edge mixing."""
    base = dict(far_keep=1.0, far_drop_m=10.0, grazing_cos=0.0, dark_lum=0.0, stray_share=0.0, flying_share=0.0,
                patchy_share=0.0, noise_m=(0.001, 0.0), exposure_walk=0.0)  # fmt: skip
    base.update(kw)
    return handheld.Handheld(**base)


def _wall_and_blocker():
    wall = _Surface(
        np.array([3.0, -3.0, 0.0]), np.array([0.0, 6.0, 0.0]), np.array([0.0, 0.0, 3.0]), (0.8, 0.8, 0.8), label="wall"
    )
    block = _Surface(
        np.array([1.5, -0.5, 0.5]),
        np.array([0.0, 1.0, 0.0]),
        np.array([0.0, 0.0, 1.0]),
        (0.5, 0.3, 0.2),
        label="furniture",
    )
    return [wall, block]  # fmt: skip


def test_nothing_behind_what_is_in_front():
    got = handheld.capture(_wall_and_blocker(), _still(), _plain(), np.random.default_rng(0))
    wall = got["label"] == handheld.LABELS.index("wall")
    p = got["true"]
    # the blocker's shadow on the wall seen from (0, 0, 1): |y| < 1.0 and 0 < z < 2 at x = 3, shrunk a little
    shadow = wall & (np.abs(p[:, 1]) < 0.8) & (p[:, 2] > 0.2) & (p[:, 2] < 1.8)
    assert shadow.sum() == 0
    assert (got["label"] == handheld.LABELS.index("furniture")).sum() > 50
    assert (wall & (np.abs(p[:, 1]) > 1.2)).sum() > 50


def test_only_inside_the_view_and_range():
    hh = _plain(max_range_m=2.5, range_m=2.5)
    far = _Surface(
        np.array([3.0, -3.0, 0.0]), np.array([0.0, 6.0, 0.0]), np.array([0.0, 0.0, 3.0]), (0.8, 0.8, 0.8), label="wall"
    )
    assert len(handheld.capture([far], _still(), hh, np.random.default_rng(0))["points"]) == 0  # fmt: skip
    got = handheld.capture([far], _still(), _plain(), np.random.default_rng(0))
    rel = got["true"] - (0.0, 0.0, 1.0)
    across = np.degrees(np.arctan2(np.abs(rel[:, 1]), rel[:, 0]))
    up = np.degrees(np.arctan2(np.abs(rel[:, 2]), rel[:, 0]))
    assert across.max() <= handheld.Handheld().fov_deg[0] / 2 + 0.5
    assert up.max() <= handheld.Handheld().fov_deg[1] / 2 + 0.5
    behind = handheld.capture([far], _still(yaw=math.pi), _plain(), np.random.default_rng(0))
    assert len(behind["points"]) == 0  # nothing behind the operator


def test_one_wall_seen_twice_lands_twice():
    wall = [
        _Surface(
            np.array([2.0, -3.0, 0.0]),
            np.array([0.0, 6.0, 0.0]),
            np.array([0.0, 0.0, 3.0]),
            (0.8, 0.8, 0.8),
            label="wall",
        )
    ]
    motion = _still(40)
    err = np.zeros((40, 6))
    err[20:, 3] = 0.12  # the tracker jumped 12 cm halfway
    got = handheld.capture(wall, motion, _plain(), np.random.default_rng(0), err)
    x = got["points"][:, 0]
    early, late = x[got["frame"] < 20], x[got["frame"] >= 20]
    assert abs(np.median(early) - 2.0) < 0.01 and abs(np.median(late) - 2.12) < 0.01
    assert np.allclose(got["true"][:, 0], 2.0, atol=0.01)  # the truth stays put


def test_drift_starts_at_zero_and_spins_make_it_worse():
    hh = handheld.Handheld(gyro_scale_sd=0.02, jump_per_s=0.0, correction_per_s=0.0)
    n, hz = 600, 10.0
    spin = _still(n, hz=hz)
    spin.yaw = np.linspace(0, 6 * math.pi, n)  # three turns on the spot
    still, turned = [], []
    for seed in range(40):
        e_still = handheld.dead_reckoning(_still(n, hz=hz), hh, np.random.default_rng(seed))
        e_spin = handheld.dead_reckoning(spin, hh, np.random.default_rng(seed))
        assert not e_still[0].any() and not e_spin[0].any()
        still.append(abs(e_still[-1, 0]))
        turned.append(abs(e_spin[-1, 0]))
    assert np.median(turned) > 2 * np.median(still)


def test_luck_scales_drift():
    hh = handheld.Handheld()
    walk = _still(300)
    walk.pos[:, 0] = np.linspace(0, 10, 300)
    a = handheld.dead_reckoning(walk, hh, np.random.default_rng(5), luck=1.0)
    b = handheld.dead_reckoning(walk, hh, np.random.default_rng(5), luck=0.0)
    assert np.abs(a[:, 3:]).max() > 0 and np.abs(b[:, [0, 3, 4, 5]]).max() == 0


def test_scan_kinds_are_planned_and_recorded(tmp_path):
    rooms = [{"name": "big", "x": [0, 10], "y": [0, 8]}, {"name": "small", "x": [10, 13], "y": [0, 3]}]
    jobs = handheld.plan_scans(rooms, np.random.default_rng(1))
    kinds = {j["kind"] for j in jobs}
    assert kinds == set(handheld.SCAN_KINDS)
    assert all(j["kind"] == "room" for j in jobs if j["room"] == "small" and j["kind"] != "corner")


def test_write_handheld_labels_and_truth(tmp_path):
    from open_point_stitch.pts_file import read_pts

    layout = dict(LAYOUT, handheld_scans=[{"name": "c", "kind": "corner", "room": "hall", "corner": [0, 0]}])
    truth = layout_scan.write(layout, str(tmp_path), seed=2, own_frames=False, handheld={"frame_hz": 4.0})
    info = truth["scans"]["c"]
    assert info["kind"] == "corner" and info["points"] > 1000 and "drift_luck" in info
    scan = read_pts(str(tmp_path / "c.pts"))
    rec = np.load(tmp_path / "truth" / "c.npz")
    assert len(rec["true"]) == scan.n_points == len(rec["label"]) == len(rec["frame"])
    motion = handheld.Motion(rec["t"], rec["pos"], rec["yaw"], rec["pitch"], rec["roll"])
    placed = handheld.place(rec["true"].astype(float), rec["frame"], motion, rec["err"])
    assert np.abs(placed - scan.points).max() < 2e-3  # the file is the truth moved by the recorded pose error
    labels = [truth["labels"][i] for i in np.unique(rec["label"])]
    assert {"wall", "floor"} <= set(labels)
    floor = rec["label"] == truth["labels"].index("floor")
    assert np.percentile(np.abs(rec["true"][floor, 2]), 99) < 0.05  # depth noise and edge mixing aside


def test_older_layout_scans_unchanged(tmp_path):
    scene = layout_scan.build(LAYOUT)
    assert not any(s.glass or s.tri for s in scene["surfaces"])
    layout_scan.write(LAYOUT, str(tmp_path), seed=3, own_frames=False)
    digest = hashlib.sha256((tmp_path / "a.pts").read_bytes()).hexdigest()
    assert digest == "81e8c18da7424a4a12b6ff80fb759e8ffde2d3a6a97a4f6c8a7e55eb2bfc92e8"  # before the handheld capture


if __name__ == "__main__":
    import tempfile
    from pathlib import Path

    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            if "tmp_path" in fn.__code__.co_varnames[: fn.__code__.co_argcount]:
                with tempfile.TemporaryDirectory() as d:
                    fn(Path(d))
            else:
                fn()
            print("PASS", name, flush=True)
