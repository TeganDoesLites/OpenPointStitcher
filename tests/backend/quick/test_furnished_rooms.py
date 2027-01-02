"""Made-up furnished rooms (tests/support/furnished_rooms.py) and the training that uses them
(tools/train_on_made_up_rooms.py): every piece builds and stands on the floor, the mesh the phone sees agrees with the
plain ray caster, labels land on the right things, and the comparison trains and judges as it says."""

from __future__ import annotations

import json

import numpy as np
import pytest

import floor_plans
import furnished_rooms as fr
import handheld
import home_furniture
import room_fillers
import room_shapes
import venue_furniture
import layout_scan
import train_on_made_up_rooms as tm
import train_point_labels as tpl

MAKERS = [
    home_furniture.place_setting, home_furniture.centrepiece, home_furniture.paperwork, home_furniture.computer, home_furniture.odds_and_ends, home_furniture.table, home_furniture.high_top,
    home_furniture.coffee_table, home_furniture.desk, home_furniture.dining_chair, home_furniture.folding_chair, home_furniture.office_chair, home_furniture.stool, home_furniture.armchair, home_furniture.sofa,
    home_furniture.pew, home_furniture.bed, home_furniture.drawers, home_furniture.shelves, home_furniture.cupboard, home_furniture.fridge, home_furniture.oven, home_furniture.washer, home_furniture.island, home_furniture.vanity,
    home_furniture.toilet, home_furniture.tub, venue_furniture.floor_clutter, venue_furniture.bar, venue_furniture.dj_table, venue_furniture.television, venue_furniture.lectern,
    venue_furniture.booth, venue_furniture.round_booth, venue_furniture.island_bar, venue_furniture.pool_table, venue_furniture.piano, venue_furniture.altar, venue_furniture.barrel, venue_furniture.coat_rack, venue_furniture.steel_bench,
    venue_furniture.cook_line, venue_furniture.fireplace, venue_furniture.stairs,
]  # fmt: skip


@pytest.mark.parametrize("make", MAKERS, ids=lambda m: m.__name__)
def test_every_piece_stands_on_the_floor_at_a_real_size(make):
    for seed in range(6):
        v, f, colour, label = make(np.random.default_rng(seed)).arrays()
        assert np.isfinite(v).all() and f.min() >= 0 and f.max() < len(v)
        assert len(f) == len(colour) == len(label)
        assert -0.03 < v[:, 2].min() < 0.12
        assert 0.0 <= colour.min() and colour.max() <= 1.0
        assert np.ptp(v, axis=0).max() < 7.0


def test_the_mesh_answers_like_the_plain_ray_caster():
    layout = {
        "rooms": [{"name": "a", "x": [0, 4], "y": [0, 3], "ceiling": 2.5}],
        "walls": [{"from": [0, 0], "to": [4, 0], "openings": [{"at": [1, 2], "z": [0, 2.1]}, {"at": [2.5, 3.5], "z": [1, 2]}]},
                  {"from": [4, 0], "to": [4, 3]}, {"from": [4, 3], "to": [0, 3]}, {"from": [0, 3], "to": [0, 0]}],
    }  # fmt: skip
    surfaces = layout_scan.build(layout)["surfaces"]
    far = room_shapes.Piece().box(50, 51, 50, 51, 0, 1, (0.5, 0.5, 0.5), "bed")
    mesh, plain = fr.MeshScene(surfaces, far), handheld._Scene(surfaces)
    d = np.random.default_rng(0).normal(size=(4000, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    c = np.array([1.7, 1.4, 1.3])
    t, si, _, _ = mesh.cast(c, d, mesh.near(c, 9))
    t2, si2, _, _ = plain.cast(c, d, plain.near(c, 9))
    same = np.isclose(t, t2, atol=1e-4) | (np.isinf(t) & np.isinf(t2))
    assert same.mean() > 0.998  # a ray along an edge may fall either way
    hit = same & (si >= 0)
    assert (mesh.label[si[hit]] == plain.label[si2[hit]]).mean() > 0.998


def test_labels_land_on_what_was_put_there():
    room = room_fillers.Room(
        {"rooms": [{"name": "a", "x": [0, 5], "y": [0, 5], "ceiling": 2.5}],
         "walls": [{"from": a, "to": b} for a, b in (([0, 0], [5, 0]), ([5, 0], [5, 5]), ([5, 5], [0, 5]), ([0, 5], [0, 0]))]},
        room_shapes.Piece().put(room_shapes.Piece().box(-0.5, 0.5, -0.5, 0.5, 0, 0.5, (0.5, 0.5, 0.5), "bed"), (2.5, 4.0)),
        [(2.5, 4.0, 0.5, 0.5, 0.0, 0.0, 0.5)],
        ["a"],
    )  # fmt: skip
    motion = handheld.Motion(np.arange(30) / 10, np.tile([2.5, 1.0, 1.4], (30, 1)), np.full(30, np.pi / 2),
                             np.full(30, -0.3), np.zeros(30))  # fmt: skip
    got = handheld.capture(fr.scene_of(room), motion, handheld.Handheld(patchy_share=0.0), np.random.default_rng(0))
    bed = got["true"][got["label"] == room_shapes.LABELS.index("bed")]
    assert len(bed) > 300
    near = (np.abs(bed - [2.5, 4.0, 0.25]) < [0.56, 0.56, 0.31]).all(axis=1)
    assert near.mean() > 0.93  # the rest mix with the wall behind at the box's edges, as a real depth camera does


@pytest.mark.parametrize("use", list(room_fillers.USES))
def test_every_use_of_a_room_scans(use):
    rng = np.random.default_rng(3)
    scan = fr.scan_room(fr.furnish(rng, use), rng, frame_hz=2.0)
    assert len(scan["raw"]) == len(scan["label"]) == len(scan["colours"]) > 2000
    assert len(np.unique(scan["label"])) >= 4
    floor = scan["raw"][scan["label"] == room_shapes.LABELS.index("floor"), 2] - scan["floor_z"]
    if use not in ("theatre", "chapel", "bar", "stairs"):  # rows, a front or an end raised, or steps
        assert abs(np.median(floor)) < 0.08


@pytest.mark.parametrize("plan", list(floor_plans.PLANS))
def test_a_plan_is_a_real_building(plan):
    """Its rooms never overlap and its main furniture is there."""
    must = {"living": "sofa", "bedroom": "bed", "kitchen": "sink", "bathroom": "toilet", "dining": "table", "bar": "counter top",
            "island bar": "counter top", "banquet": "table", "theatre": "chair"}  # fmt: skip
    seen = {k: [] for k in must}
    for seed in range(8):
        room = fr.furnish(np.random.default_rng(seed), plan=plan)
        rooms = room.layout["rooms"]
        v, f, _, label = room.furniture.arrays()
        mid = v[f].mean(axis=1)
        for i, (r, kind) in enumerate(zip(rooms, room.kinds)):
            for q in rooms[:i]:
                over = [min(r[k][1], q[k][1]) - max(r[k][0], q[k][0]) for k in "xy"]
                assert min(over) < 1e-6, (r["name"], q["name"])
            if kind in must:
                here = (
                    (mid[:, 0] > r["x"][0])
                    & (mid[:, 0] < r["x"][1])
                    & (mid[:, 1] > r["y"][0])
                    & (mid[:, 1] < r["y"][1])
                )
                seen[kind].append((label[here] == room_shapes.LABELS.index(must[kind])).any())
    assert all(np.mean(got) > 0.8 for got in seen.values() if got), {k: np.mean(g) for k, g in seen.items() if g}


def test_half_walls_and_open_doorways_are_common():
    low, gaps = 0, 0
    for seed in range(40):
        room = fr.furnish(np.random.default_rng(seed))
        low += (room.furniture.arrays()[3] == room_shapes.LABELS.index("half wall")).any()
        gaps += any(j in ("gap", "wide", "arch") for j in room.joins.values())
    assert low > 10 and gaps > 20


def test_the_same_number_is_the_same_room(tmp_path):
    tm._start(None)
    folders = [tmp_path / "a", tmp_path / "b"]
    for f in folders:
        f.mkdir()
        tm.make_one((str(f), 5))
    a, b = (np.load(f / "room-000005.npz") for f in folders)
    np.testing.assert_array_equal(a["x"], b["x"])
    assert not {a["names"][i] for i in np.unique(a["y"])} & tm.NOT_LEARNED


def test_plain_furniture_takes_the_likeliest_kind():
    classes = ["wall", "furniture", "bed", "sofa"]
    model = {"mean": [0.0], "scale": [1.0], "layers": [[[[0.0, 0.0, 4.0, -4.0]], [9.0, 0.0, 0.0, 0.0]]],
             "fitted_classes": [0, 1, 2, 3]}  # fmt: skip
    y = tm.finer_furniture(np.array([[1.0], [-1.0], [1.0]]), np.array([1, 1, 0]), classes, model)
    assert y.tolist() == [2, 3, 0]  # never wall, however sure the network is, and a wall stays a wall


def test_training_compares_and_names_no_scan(tmp_path, monkeypatch, capsys):
    """Classes a network can tell apart by one feature: every way of learning gets them right, and the written model
    says how many scans it learned from but not which."""
    rng = np.random.default_rng(0)
    names = list(room_shapes.LABELS)
    use = ["wall", "floor", "furniture", "bed"]

    def points(labels, n):
        y = np.repeat([names.index(c) for c in labels], n)
        x = rng.normal(0, 0.05, (len(y), len(tm.pl.FEATURES)))
        x[:, :6] += y[:, None]
        return x, y

    for k in range(8):
        x, y = points(use, 300)
        np.savez(tmp_path / f"room-{k:06d}.npz", x=x, y=y, names=np.array(names))

    def table(project, work, skip):
        x, y = points(use[:3], 1500)
        return [{"scan": f"secret {project}", "project": project, "x": x, "y": y.tolist(), "classes": names}]

    monkeypatch.setattr(tpl, "scan_table", table)
    out = tmp_path / "model.json"
    monkeypatch.setattr("sys.argv", ["x", "train", str(tmp_path), "home", "hall", "--out", str(out), "--work",
                                     str(tmp_path / "w"), "--hidden", "24"])  # fmt: skip
    assert tm.make_or_train() == 0
    text = out.read_text()
    model = json.loads(text)
    assert not any(w in text for w in ("secret", "home", "hall"))
    assert model["trained_on"] == ["8 made-up rooms", "2 hand-labelled scans"]
    assert model["held_out_test"]["each_scan_left_out"]["both"]["accuracy"] > 0.9
    assert "bed" in model["classes"]
