"""Two floors that do not line up: walls on different layers are never measured, joined or cut as one unless a drawn
link joins their scans, and a project without layers reads exactly as before."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from types import SimpleNamespace

import numpy as np

from open_point_stitch import layers
from open_point_stitch.export_3d import scan_surfaces, venue_surfaces
from open_point_stitch.export_plan import _cut_words, default_band, layer_bands, plan_cut
from open_point_stitch.jobs import JobStore
from open_point_stitch.placement import SCHEMA, Anchor, AnchorMember, Placement
from open_point_stitch.pts_file import Scan, write_pts
from open_point_stitch.server_export import _run_export_plan
from open_point_stitch.wall_checks import _segments, group_walls, measure_walls, wall_faces

INCH = 0.0254
FLOORS = {
    "layers": [{"name": "Upstairs"}],
    "scans": [{"name": "down"}, {"name": "up", "layer": "Upstairs"}],
}


def _wall_scan(name: str, wall_y: float, seed: int) -> Scan:
    """A wall along x at local y = wall_y, 0 to 3 m high, 0.5 cm noise, and a floor, seen from the origin."""
    rng = np.random.default_rng(seed)
    wall = np.column_stack([rng.uniform(0, 10, 30000), wall_y + rng.normal(0, 0.005, 30000), rng.uniform(0, 3, 30000)])
    floor = np.column_stack([rng.uniform(0, 10, 3000), rng.uniform(-3, 3, 3000), np.zeros(3000)])
    return Scan(name=name, path=f"{name}.pts", points=np.vstack([wall, floor]))


def _payload(wall_y: float) -> dict:
    return {"walls": [{"i": 0, "x1": 0.0, "y1": wall_y, "x2": 10.0, "y2": wall_y, "len": 10.0, "h": 3.0, "pts": 1}]}


def _stacked(gap_m: float = 0.04):
    """Two scans 3 m below each other, each 3 m from a wall on the same plan line; upstairs is gap_m further north."""
    scans = [_wall_scan("down", 3.0, 0), _wall_scan("up", 3.0 + gap_m, 1)]
    placements = {"down": Placement(name="down", ty=-3.0), "up": Placement(name="up", ty=-3.0, tz=3.0)}
    return scans, placements, {"down": _payload(3.0), "up": _payload(3.0 + gap_m)}


def _link():
    return Anchor(id="stairs", members=[AnchorMember(n, [], (0, 0, 0), (0, 0, 0), 1) for n in ("down", "up")])


# --- wall thickness report -----------------------------------------------------------------------------------------


def test_stacked_walls_on_two_floors_are_measured_apart_not_as_one_thick_wall():
    scans, placements, payloads = _stacked()
    rule = layers.joined_rule(FLOORS)
    reports = measure_walls(scans, placements, payloads, may_compare=rule)
    assert sorted(tuple(s.scan for s in r.scans) for r in reports) == [("down",), ("up",)], reports
    assert all(r.thickness_in < 1.0 for r in reports), [r.thickness_in for r in reports]
    print(f"    two floors: {len(reports)} walls, each {max(r.thickness_in for r in reports):.2f} in or less")


def test_a_drawn_link_lets_the_two_floors_walls_be_compared():
    scans, placements, payloads = _stacked()
    rule = layers.joined_rule(FLOORS, [_link()])
    reports = measure_walls(scans, placements, payloads, may_compare=rule)
    assert len(reports) == 1 and {s.scan for s in reports[0].scans} == {"down", "up"}, reports
    assert abs(reports[0].thickness_in - 0.04 / INCH) < 0.8, reports[0].thickness_in


def test_without_layers_the_wall_report_is_exactly_as_before():
    scans, placements, payloads = _stacked()
    before = measure_walls(scans, placements, payloads)
    after = measure_walls(scans, placements, payloads, may_compare=layers.joined_rule({"scans": FLOORS["scans"][:1]}))
    assert before == after and len(before) == 1, (before, after)


def test_faces_on_two_floors_are_not_paired_as_two_sides_of_one_wall():
    # Downstairs sees the south face of a wall; upstairs, not lined up, sees a north face 12 cm behind it.
    down, up = _wall_scan("down", 3.0, 0), _wall_scan("up", -3.0, 1)
    placements = {"down": Placement(name="down", ty=-3.0), "up": Placement(name="up", ty=3.12, tz=3.0)}
    payloads = {"down": _payload(3.0), "up": _payload(-3.0)}
    world = {"down": down.points + [0, -3.0, 0], "up": up.points + [0, 3.12, 3.0]}
    plain = wall_faces(payloads, placements, world)
    split = wall_faces(payloads, placements, world, layers.joined_rule(FLOORS))
    assert all(f["both_sides"] for f in plain), plain
    assert not any(f["both_sides"] for f in split), split
    groups = group_walls(_segments(payloads, placements), placements, world, layers.joined_rule(FLOORS))
    assert len(groups) == 2


# --- 3D export and the wall pictures ---------------------------------------------------------------------------------


def _two_floor_walls():
    w = [{"x1": 0.0, "y1": 5.0, "x2": 4.0, "y2": 5.0, "h": 2.5}]
    return {
        "down": scan_surfaces("down", [], w, Placement(name="down")),
        "up": scan_surfaces("up", [], w, Placement(name="up", tz=3.0)),
    }


def test_3d_walls_on_two_floors_stay_two_faces_each_its_own_height():
    walls = [s for s in venue_surfaces(_two_floor_walls(), layers.joined_rule(FLOORS)) if s.kind == "wall"]
    spans = sorted(
        (round(float(w.outlines[0][:, 2].min()), 2), round(float(w.outlines[0][:, 2].max()), 2)) for w in walls
    )
    assert spans == [(0.0, 2.5), (3.0, 5.5)], spans
    assert sorted(w.scans for w in walls) == [["down"], ["up"]]


def test_3d_walls_join_across_floors_only_through_a_drawn_link_and_without_layers():
    linked = venue_surfaces(_two_floor_walls(), layers.joined_rule(FLOORS, [_link()]))
    plain = venue_surfaces(_two_floor_walls())
    for joined in (linked, plain):
        walls = [s for s in joined if s.kind == "wall"]
        assert len(walls) == 1 and walls[0].scans == ["down", "up"], [w.label for w in walls]
    assert plain[0].label == venue_surfaces(_two_floor_walls(), layers.joined_rule({"scans": []}))[0].label


# --- plan cut --------------------------------------------------------------------------------------------------------


def _room_wall_scan(name: str, x: float, seed: int) -> Scan:
    """A floor and a 2.5 m high wall along y at local x, in colour."""
    rng = np.random.default_rng(seed)
    wall = np.column_stack([x + rng.normal(0, 0.02, 20000), rng.uniform(-2, 2, 20000), rng.uniform(0, 2.5, 20000)])
    floor = np.column_stack([rng.uniform(-3, 3, 4000), rng.uniform(-3, 3, 4000), np.zeros(4000)])
    rgb = rng.uniform(0, 1, (24000, 3))
    return Scan(name=name, path=f"{name}.pts", points=np.vstack([wall, floor]), colors=rgb)


def test_each_floor_has_its_own_cutting_band():
    placements = {"down": Placement(name="down"), "up": Placement(name="up", tz=4.0)}
    bands = layer_bands(placements, layers.scan_layers(FLOORS))
    assert bands == {"Main": (1.0, 1.6), "Upstairs": (5.0, 5.6)}, bands
    assert layer_bands(placements, {}) == {"Main": default_band(placements)}


def test_the_plan_cuts_each_floor_at_its_own_height_and_says_so():
    scans = [_room_wall_scan("down", -1.0, 0), _room_wall_scan("up", 1.0, 1)]
    placements = {"down": Placement(name="down"), "up": Placement(name="up", tz=4.0)}
    layer_of = layers.scan_layers(FLOORS)
    bands = layer_bands(placements, layer_of)
    shared = plan_cut(scans, placements, [], *default_band(placements))
    assert shared.points_in_cut == 0, "the one band between the floors should miss both"
    own = {n: bands[layer_of[n]] for n in placements}
    for split in (False, True):
        cut = plan_cut(scans, placements, [], 1.0, 1.6, split_clutter=split, scan_bands=own, layer_of=layer_of)
        assert cut.scans_used == 2, (split, cut.scans_used)
        xs = sorted(round(float(np.mean(p[:, 0]))) for p in cut.polylines)
        assert xs == [-1, 1], (split, xs)
    cut.layer_bands = bands
    assert "above each floor" in _cut_words(cut) and "Upstairs 5.00 to 5.60 m" in _cut_words(cut)


def test_without_layers_the_plan_cut_is_exactly_as_before():
    scans = [_room_wall_scan("a", -1.0, 0), _room_wall_scan("b", 1.0, 1)]
    placements = {"a": Placement(name="a"), "b": Placement(name="b", tz=0.2)}
    band = default_band(placements)
    for split in (False, True):
        old = plan_cut(scans, placements, [], *band, split_clutter=split)
        new = plan_cut(scans, placements, [], *band, split_clutter=split, scan_bands=None, layer_of={})
        assert old.points_in_cut == new.points_in_cut and len(old.polylines) == len(new.polylines)
        assert all(np.array_equal(a, b) for a, b in zip(old.polylines, new.polylines, strict=True))
    assert _cut_words(old) == f"Plan cut {band[0]:.2f} to {band[1]:.2f} m"


def _plan_job(data: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        scans_dir, out_dir = os.path.join(tmp, "scans"), os.path.join(tmp, "project")
        os.makedirs(scans_dir)
        os.makedirs(out_dir)
        for k, (name, x) in enumerate((("down", -1.0), ("up", 1.0))):
            s = _room_wall_scan(name, x, k)
            write_pts(os.path.join(scans_dir, name + ".pts"), s.points, s.colors)
        with open(os.path.join(out_dir, "placement.json"), "w") as fh:
            json.dump({"schema": SCHEMA, "settings": {"underlays": False}, **data}, fh)
        app = SimpleNamespace(
            out_dir=out_dir,
            scans_dir=scans_dir,
            jobs=JobStore(),
            payloads={},
            _lock=threading.Lock(),
            wait_for_all=lambda: None,
        )
        job_id = app.jobs.create("export_plan")
        _run_export_plan(app, job_id, {"threads": 2})
        return app.jobs.get(job_id)


def test_the_plan_export_job_cuts_every_layer_at_its_own_floor():
    scans = [{"name": "down", "z_m": 0.0}, {"name": "up", "layer": "Upstairs", "z_m": 4.0}]
    job = _plan_job({"layers": FLOORS["layers"], "scans": scans})
    assert job["state"] == "done", job.get("error")
    r = job["result"]
    assert r["layer_bands"] == {"Main": [1.0, 1.6], "Upstairs": [5.0, 5.6]}, r["layer_bands"]
    assert r["scans_used"] == 2, r
    plain = _plan_job({"scans": [{"name": "down", "z_m": 0.0}, {"name": "up", "z_m": 4.0}]})
    assert plain["state"] == "done" and plain["result"]["layer_bands"] == {}, plain
    assert plain["result"]["z_lo"] == 3.0 and plain["result"]["scans_used"] == 0, plain["result"]
    print(f"    layers: cut at {r['layer_bands']}; no layers: one band {plain['result']['z_lo']} m up, as before")
