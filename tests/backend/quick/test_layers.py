"""Layers: which scans are meant to line up. A file without layers is one layer; the pair planner, the height settle
and the exports keep to one layer unless a drawn link joins two."""

from __future__ import annotations

import json
import os

import numpy as np
import pytest
from acceptance_scans import FIXTURE_DIR
from rooms import corner_room

from open_point_stitch import layers
from open_point_stitch import measurement_accuracy as ma
from open_point_stitch.align_graph import build_and_optimize
from open_point_stitch.config import PipelineConfig
from open_point_stitch.find_floors_ceilings import pair_gaps
from open_point_stitch.merge import place_merge
from open_point_stitch.pair_filter import placed_pairs
from open_point_stitch.pipeline import run_pairwise
from open_point_stitch.placement import SCHEMA, Anchor, AnchorMember, Placement
from open_point_stitch.prepare import preprocess_scan
from open_point_stitch.pts_file import Scan, read_pts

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
    assert layers.layer_names(data) == ["Main"]
    assert set(layers.scan_layers(data).values()) == {"Main"}
    pairs = [(0, 1), (0, 2), (1, 2)]
    kept, skipped = layers.same_layer_pairs(pairs, list("abc"), layers.scan_layers(data))
    assert kept == pairs and skipped == []


def test_layer_names_and_unknown_layers():
    data = {**TWO_FLOORS, "layers": TWO_FLOORS["layers"] + [{"name": "Ground"}, {"name": " "}, {"name": "Main"}]}
    assert layers.layer_names(data) == ["Main", "Basement", "Ground"]
    stray = {"layers": [], "scans": [{"name": "x", "layer": "Attic"}]}
    assert layers.scan_layers(stray) == {"x": "Main"}, "a layer the list lacks reads as the default"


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
    assert rep["layers"][0] == {"name": "Main", "scans": ["loose"]}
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


def _square_walls(dx: float) -> list[dict]:
    """The four walls of a 4 m room as a scan standing dx east of its middle sees them."""
    c = [(-2 - dx, -2), (2 - dx, -2), (2 - dx, 2), (-2 - dx, 2)]
    return [{"x1": a[0], "y1": a[1], "x2": b[0], "y2": b[1]} for a, b in zip(c, c[1:] + c[:1], strict=True)]


def test_measurement_wall_copies_are_joined_only_within_a_layer():
    """The same room on two floors, stacked: in plan the walls coincide, so without layers each wall's two copies join
    into one; in two layers they stay apart, and a tape taken across them on purpose still reads."""
    placement = {
        "layers": [{"name": "Basement"}, {"name": "Ground"}],
        "scans": [{"name": "b1", "layer": "Basement"}, {"name": "g1", "x_m": 0.5, "layer": "Ground"}],
    }
    payloads = {"b1": {"walls": _square_walls(0.0)}, "g1": {"walls": _square_walls(0.5)}}
    layout = ma.layout_from_project(placement, payloads)
    assert {s.name: s.layer for s in layout.scans.values()} == {"b1": "Basement", "g1": "Ground"}
    walls = ma.venue_walls(layout)[0]
    assert len(walls) == 8 and all(len(w.scans) == 1 for w in walls), "copies from two layers were joined"

    one_layer = ma.layout_from_project(
        {"scans": [{k: v for k, v in s.items() if k != "layer"} for s in placement["scans"]]}, payloads
    )
    assert len(ma.venue_walls(one_layer)[0]) == 4, "without layers the stacked copies join, as before"

    b, g = layout.scans["b1"], layout.scans["g1"]
    tape = {
        "a": {"scan": "b1", "wall": [b.walls[3][k] for k in ("x1", "y1", "x2", "y2")], "at": [-2.0, 0.0]},
        "b": {"scan": "g1", "wall": [g.walls[1][k] for k in ("x1", "y1", "x2", "y2")], "at": [1.5, 0.0]},
        "site_m": 4.0,
    }
    got = ma.reading(ma.Layout(layout.scans, [tape]), tape)
    assert not got["gone"] and not got["same_wall"] and abs(got["diff_m"]) < 1e-9, got


def _two_layer_placement(d: str) -> str:
    path = os.path.join(d, "placement.json")
    with open(path, "w") as fh:
        json.dump(
            {
                "schema": SCHEMA,
                "layers": [{"name": "Basement"}, {"name": "Empty"}],
                "scans": [{"name": "scan_00", "layer": "Basement"}, {"name": "scan_01"}, {"name": "scan_02"}],
            },
            fh,
        )
    return path


def test_merged_export_of_one_layer_is_that_layer_lossless(tmp_path):
    placement_path = _two_layer_placement(str(tmp_path))
    out = str(tmp_path / "basement.pts")
    got = place_merge(FIXTURE_DIR, placement_path, out, PipelineConfig(), layer="Basement")
    assert got.names == ["scan_00"] and got.other_layers == ["scan_01", "scan_02"]
    assert got.skipped_no_placement == [], "scans in another layer are not reported as having no placement"
    src, written = read_pts(os.path.join(FIXTURE_DIR, "scan_00.pts")), read_pts(out)
    assert written.n_points == src.n_points, "a one-layer export dropped or thinned points"
    assert np.allclose(written.points, src.points, atol=1e-6)
    assert written.has_color and np.allclose(written.colors, src.colors, atol=1 / 255), "colour was lost"

    every = place_merge(FIXTURE_DIR, placement_path, None, PipelineConfig())
    assert every.names == ["scan_00", "scan_01", "scan_02"] and every.other_layers == []


def test_merged_export_of_an_empty_layer_says_so(tmp_path):
    placement_path = _two_layer_placement(str(tmp_path))
    with pytest.raises(ValueError, match="no placed scan is in the layer 'Empty'"):
        place_merge(FIXTURE_DIR, placement_path, str(tmp_path / "x.pts"), PipelineConfig(), layer="Empty")
