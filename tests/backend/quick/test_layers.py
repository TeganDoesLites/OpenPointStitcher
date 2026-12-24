"""Layers: which scans are meant to line up. A file without layers is one layer; the pair planner, the height settle
and the exports keep to one layer unless a drawn link joins two."""

from __future__ import annotations

import numpy as np
from rooms import corner_room

from open_point_stitch import layers
from open_point_stitch.align_graph import build_and_optimize
from open_point_stitch.config import PipelineConfig
from open_point_stitch.find_floors_ceilings import pair_gaps
from open_point_stitch.pair_filter import placed_pairs
from open_point_stitch.pipeline import run_pairwise
from open_point_stitch.placement import Anchor, AnchorMember, Placement
from open_point_stitch.prepare import preprocess_scan
from open_point_stitch.pts_file import Scan

TWO_FLOORS = {
    "layers": [{"name": "Basement", "color": [80, 160, 255]}, {"name": "Ground", "color": [255, 170, 60]}],
    "scans": [
        {"name": "b1", "layer": "Basement"},
        {"name": "b2", "layer": "Basement"},
        {"name": "g1", "layer": "Ground"},
        {"name": "loose"},
    ],
}


def _link(*names):
    return Anchor(id="stairs", members=[AnchorMember(n, [], (0, 0, 0), (0, 0, 0), 1) for n in names])


def test_a_file_without_layers_is_one_layer_and_plans_every_pair_unchanged():
    data = {"scans": [{"name": n} for n in "abc"]}
    assert layers.layer_names(data) == ["All"]
    assert set(layers.scan_layers(data).values()) == {"All"}
    pairs = [(0, 1), (0, 2), (1, 2)]
    kept, skipped = layers.same_layer_pairs(pairs, list("abc"), layers.scan_layers(data))
    assert kept == pairs and skipped == []


def test_layer_names_and_unknown_layers():
    data = {**TWO_FLOORS, "layers": TWO_FLOORS["layers"] + [{"name": "Ground"}, {"name": " "}, {"name": "All"}]}
    assert layers.layer_names(data) == ["All", "Basement", "Ground"]
    stray = {"layers": [], "scans": [{"name": "x", "layer": "Attic"}]}
    assert layers.scan_layers(stray) == {"x": "All"}, "a layer the list lacks reads as the default"


def test_cross_layer_pairs_are_skipped_unless_a_drawn_link_joins_them():
    names = ["b1", "b2", "g1", "loose"]
    pairs = [(i, j) for i in range(4) for j in range(i + 1, 4)]
    layer_of = layers.scan_layers(TWO_FLOORS)
    kept, skipped = layers.same_layer_pairs(pairs, names, layer_of)
    assert kept == [(0, 1)] and len(skipped) == 5
    kept, _ = layers.same_layer_pairs(pairs, names, layer_of, layers.linked_scan_pairs([_link("b2", "g1")]))
    assert kept == [(0, 1), (1, 2)], "a link drawn across floors lets that one pair run"


def test_report_lists_layers_and_flags_cross_layer_links_and_pairs():
    rep = layers.layer_report(TWO_FLOORS, [_link("b2", "g1"), _link("b1", "b2")], skipped=4)
    assert rep["layers"][0] == {"name": "All", "scans": ["loose"]}
    assert rep["layers"][1] == {"name": "Basement", "scans": ["b1", "b2"]}
    assert rep["n_cross_layer_pairs_skipped"] == 4
    assert rep["cross_layer_links"] == [{"link": "stairs", "scans": ["b2", "g1"], "layers": ["Basement", "Ground"]}]
    rows = layers.mark_cross_layer(
        [{"source_name": "b2", "target_name": "g1"}, {"source_name": "b1", "target_name": "b2"}],
        layers.scan_layers(TWO_FLOORS),
    )
    assert rows[0]["cross_layer"] is True and "cross_layer" not in rows[1]


def test_only_layer_cuts_placements_for_an_export():
    placements = {n: Placement(name=n) for n in ("b1", "b2", "g1", "loose")}
    assert set(layers.only_layer(placements, TWO_FLOORS, "Basement")) == {"b1", "b2"}
    assert layers.only_layer(placements, TWO_FLOORS, "") is placements


def test_height_settle_compares_floors_only_within_a_layer():
    rng = np.random.default_rng(3)
    floor = np.column_stack([rng.uniform(0, 4, 3000), rng.uniform(0, 4, 3000), np.zeros(3000)])
    world = {"b1": floor, "g1": floor + [0, 0, 0.02]}
    assert pair_gaps(world), "the two floors overlap, so without layers they are compared"
    assert pair_gaps(world, layer_of={"b1": "Basement", "g1": "Ground"}) == {}


def test_two_identical_floors_keep_their_heights_only_because_the_floors_are_not_mixed():
    """A basement room and the same room straight above it, 3 m up: matching across floors finds a perfect fit at
    the wrong height, and the solve pulls the upper floor down onto the lower one. Kept to its layer, it stays put."""
    cfg = PipelineConfig()
    shift = np.array([0.3, 0.2, 0.0])
    scans = [
        Scan(name="b1", path="b1.pts", points=corner_room(np.random.default_rng(1), 5000)),
        Scan(name="b2", path="b2.pts", points=corner_room(np.random.default_rng(2), 5000) + shift),
        Scan(name="g1", path="g1.pts", points=corner_room(np.random.default_rng(3), 5000)),
    ]
    placements = {
        "b1": Placement(name="b1"),
        "b2": Placement(name="b2", tx=-shift[0], ty=-shift[1]),
        "g1": Placement(name="g1", tz=3.0),
    }
    names = [s.name for s in scans]
    planned = placed_pairs(scans, placements, padding_m=3.0)
    assert planned == [(0, 1), (0, 2), (1, 2)], "by position alone the floors look worth matching"
    data = {**TWO_FLOORS, "scans": TWO_FLOORS["scans"][:3]}
    kept, skipped = layers.same_layer_pairs(planned, names, layers.scan_layers(data))
    assert kept == [(0, 1)] and skipped == [(0, 2), (1, 2)]

    # Each pair registers on its own, so the kept pairs' results are the planned run's, filtered.
    results = run_pairwise([preprocess_scan(s, i, cfg) for i, s in enumerate(scans)], planned, cfg, scans=scans)
    mixed = build_and_optimize(3, results, cfg)
    assert mixed.connected, "the cross-floor matches were accepted"
    up = (np.linalg.inv(mixed.poses[0]) @ mixed.poses[2])[2, 3]
    assert abs(up) < 0.2, f"mixed: the upper floor was pulled to {up:.2f} m above the basement, not 3 m"

    apart = build_and_optimize(3, [r for r in results if (r.source, r.target) in kept], cfg)
    assert apart.components == [[0, 1], [2]], "kept apart, the upper floor is never matched to the basement"
    b2_from_b1 = np.linalg.inv(apart.poses[0]) @ apart.poses[1]
    assert np.allclose(b2_from_b1[:3, 3], -shift, atol=0.03), b2_from_b1[:3, 3]
