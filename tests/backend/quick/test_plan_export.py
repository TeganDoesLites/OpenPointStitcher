"""Tests for export_plan.py: a room with a known shape and placement comes out as outlines of that shape, in the
right place, in a DXF that reads back."""

from __future__ import annotations

import os
import tempfile
from concurrent.futures import CancelledError

import numpy as np

from open_point_stitch.export_plan import (
    LAYERS,
    default_band,
    dxf_text,
    merge_openings,
    plan_cut,
    trace_outlines,
    write_plan,
)  # noqa: E402
from open_point_stitch.wall_checks import wall_faces  # noqa: E402
from open_point_stitch.placement import Placement  # noqa: E402
from open_point_stitch.lib.poses import yaw_matrix2  # noqa: E402
from open_point_stitch.pts_file import Scan  # noqa: E402


ROOM = (6.0, 4.0)  # metres, x by y, in the scan's own frame
FLOOR_Z = -1.4  # where this scan's floor sits in its own levelled frame
CEILING_GAP = 2.5  # floor to ceiling
LAYER_NAMES = [name for name, _ in LAYERS]


def _room_scan(seed: int = 0, name: str = "room") -> Scan:
    """Four walls, a floor and a ceiling, walls about 2 cm thick, phone origin 1.4 m above the floor."""
    rng = np.random.default_rng(seed)
    w, d = ROOM
    pts = []
    for x0, y0, x1, y1 in (
        (-w / 2, -d / 2, w / 2, -d / 2),
        (w / 2, -d / 2, w / 2, d / 2),
        (w / 2, d / 2, -w / 2, d / 2),
        (-w / 2, d / 2, -w / 2, -d / 2),
    ):
        n = int(np.hypot(x1 - x0, y1 - y0) * 4000)
        t = rng.uniform(0, 1, n)
        z = rng.uniform(FLOOR_Z, FLOOR_Z + CEILING_GAP, n)
        pts.append(
            np.column_stack([x0 + t * (x1 - x0), y0 + t * (y1 - y0), z]) + rng.normal(0, 0.008, (n, 3)) * [1, 1, 0]
        )
    n = 60000
    pts.append(np.column_stack([rng.uniform(-w / 2, w / 2, n), rng.uniform(-d / 2, d / 2, n), np.full(n, FLOOR_Z)]))
    pts.append(
        np.column_stack(
            [rng.uniform(-w / 2, w / 2, n), rng.uniform(-d / 2, d / 2, n), np.full(n, FLOOR_Z + CEILING_GAP)]
        )
    )
    return Scan(name=name, path=f"{name}.pts", points=np.vstack(pts))


def _placement(name: str = "room") -> Placement:
    return Placement(name=name, floor_z=FLOOR_Z, yaw_deg=30.0, tx=12.0, ty=-5.0, tz=1.0)


def _read_dxf(text: str):
    """Group-code pairs to a list of (entity type, layer, [vertex or text data])."""
    lines = [l.strip() for l in text.splitlines()]
    pairs = list(zip(lines[0::2], lines[1::2]))
    ents, cur = [], None
    in_entities = False
    for code, val in pairs:
        if code == "2" and val == "ENTITIES":
            in_entities = True
            continue
        if not in_entities:
            continue
        if code == "0":
            if val == "ENDSEC":
                break
            cur = {"type": val, "layer": None, "xy": []}
            if val != "SEQEND":
                ents.append(cur)
            continue
        if cur is None:
            continue
        if code == "8":
            cur["layer"] = val
        elif code == "10":
            cur.setdefault("_x", float(val))
        elif code == "20" and "_x" in cur:
            cur["xy"].append((cur.pop("_x"), float(val)))
    return ents


def _expected_outer_corners():
    w, d = ROOM
    corners = np.array([[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]])
    return corners @ yaw_matrix2(30.0).T + [12.0, -5.0]


def test_should_cancel_stops_between_scans_and_raises_cancelled_error():
    # Checked once per scan in the full-resolution cut loop, where a many-scan plan export spends its time.
    band = (2.0, 2.6)
    scans = [_room_scan(name="room_a"), _room_scan(name="room_b")]
    placements = {"room_a": _placement("room_a"), "room_b": _placement("room_b")}
    seen = []
    try:
        plan_cut(
            scans,
            placements,
            [],
            *band,
            should_cancel=lambda: len(seen) >= 1,
            progress_cb=lambda phase, detail: seen.append(detail),
        )
        raise AssertionError("expected CancelledError, plan_cut returned normally")
    except CancelledError as exc:
        assert "1/2" in str(exc), f"should say how far it got: {exc}"
    assert len(seen) == 1, f"cut a second scan after should_cancel already said yes: {seen}"


def test_a_room_comes_out_as_the_outline_of_its_walls_in_the_right_place():
    band = (2.0, 2.6)  # 1.0 to 1.6 m above this scan's floor, which sits at world height 1.0
    cut = plan_cut([_room_scan()], {"room": _placement()}, [], *band)
    assert cut.points_in_cut > 10000 and cut.scans_used == 1
    assert len(cut.polylines) == 2, f"a walled room cuts to an outer and an inner outline, got {len(cut.polylines)}"
    outer = max(cut.polylines, key=lambda p: np.ptp(p[:, 0]) + np.ptp(p[:, 1]))
    want = _expected_outer_corners()
    assert abs(outer[:, 0].min() - want[:, 0].min()) < 0.06 and abs(outer[:, 0].max() - want[:, 0].max()) < 0.06
    assert abs(outer[:, 1].min() - want[:, 1].min()) < 0.06 and abs(outer[:, 1].max() - want[:, 1].max()) < 0.06
    inner = min(cut.polylines, key=lambda p: np.ptp(p[:, 0]) + np.ptp(p[:, 1]))
    assert np.ptp(inner[:, 0]) < np.ptp(outer[:, 0]) and np.ptp(inner[:, 1]) < np.ptp(outer[:, 1])


def test_the_floor_level_decides_which_slice_of_the_room_is_cut():
    """The scan's floor sits at world height 1.0, so a thin slice at 1.0 cuts the floor (one filled shape) and 1.0
    to 1.6 above it cuts the walls (a ring). If the floor level were ignored the floor would land 1.4 m lower."""
    ring = plan_cut([_room_scan()], {"room": _placement()}, [], 2.0, 2.6)
    floor = plan_cut([_room_scan()], {"room": _placement()}, [], 0.95, 1.05)
    assert len(ring.polylines) == 2, len(ring.polylines)
    assert len(floor.polylines) == 1 and floor.points_in_cut > 50000, (len(floor.polylines), floor.points_in_cut)


def test_the_dxf_reads_back_with_the_layers_and_shapes_it_was_given():
    cut = plan_cut([_room_scan()], {"room": _placement()}, [], 2.0, 2.6)
    cut.footprints = [_expected_outer_corners()]
    text = dxf_text(cut, note="test")
    assert text.rstrip().endswith("EOF") and "AC1009" in text
    ents = _read_dxf(text)
    plan = [e for e in ents if e["type"] == "POLYLINE" and e["layer"] == "PLAN_CUT"]
    assert len(plan) == 2
    verts = [e for e in ents if e["type"] == "VERTEX" and e["layer"] == "PLAN_CUT"]
    assert verts and all(np.isfinite(v["xy"]).all() for v in verts if v["xy"])
    assert any(e["type"] == "POLYLINE" and e["layer"] == "SCAN_FOOTPRINTS" for e in ents)
    assert any(e["type"] == "TEXT" and e["layer"] == "SCAN_NAMES" for e in ents)
    assert "Plan cut 2.00 to 2.60 m, units metres" in text


def test_write_plan_makes_the_dxf_and_a_preview():
    cut = plan_cut([_room_scan()], {"room": _placement()}, [], 2.0, 2.6)
    with tempfile.TemporaryDirectory() as folder:
        info = write_plan(cut, folder)
        assert os.path.getsize(info["dxf_path"]) > 500 and os.path.getsize(info["png_path"]) > 500
        assert info["outlines"] == 2 and info["scans_used"] == 1


def test_default_band_sits_above_the_typical_floor():
    lo, hi = default_band(
        {"a": Placement(name="a", tz=1.0), "b": Placement(name="b", tz=1.2), "c": Placement(name="c", tz=1.1)}
    )
    assert abs(lo - 2.1) < 1e-9 and abs(hi - 2.7) < 1e-9


def test_nothing_in_the_band_gives_an_empty_drawing_not_a_crash():
    cut = plan_cut([_room_scan()], {"room": _placement()}, [], 50.0, 51.0)
    assert cut.polylines == [] and cut.points_in_cut == 0
    ents = _read_dxf(dxf_text(cut))
    assert any(e["type"] == "TEXT" for e in ents)


def test_specks_are_dropped_and_a_huge_area_coarsens_the_cell_instead_of_running_out_of_memory():
    rng = np.random.default_rng(1)
    xy = np.vstack([rng.normal(0, 0.02, (50, 2)), [[900.0, 900.0]] * 30 + rng.normal(0, 0.02, (30, 2))]).astype(
        np.float32
    )
    outlines, _, _, cell = trace_outlines(xy)
    assert cell > 0.02 and len(outlines) == 0


def _room_with_a_table(seed: int = 3) -> Scan:
    """The room plus a 1 m square table top 0.75 m up on four thin legs, in the middle."""
    room = _room_scan(seed)
    rng = np.random.default_rng(seed)
    n = 20000
    top = np.column_stack([rng.uniform(-0.5, 0.5, n), rng.uniform(-0.5, 0.5, n), np.full(n, FLOOR_Z + 0.75)])
    legs = [
        np.column_stack([np.full(2000, x), np.full(2000, y), rng.uniform(FLOOR_Z, FLOOR_Z + 0.75, 2000)])
        for x in (-0.45, 0.45)
        for y in (-0.45, 0.45)
    ]
    return Scan(name="room", path="room.pts", points=np.vstack([room.points, top, *legs]))


def test_the_split_puts_the_walls_on_one_layer_and_the_table_on_a_clutter_layer():
    cut = plan_cut([_room_with_a_table()], {"room": _placement()}, [], 1.3, 1.9, split_clutter=True)
    assert cut.split
    assert any(len(o) for o in cut.clutter.values()), "the table should be found as clutter"
    low = cut.clutter["CLUTTER_LOW"]
    assert low and not cut.clutter["CLUTTER_HIGH"], {k: len(v) for k, v in cut.clutter.items()}
    centre = np.array([12.0, -5.0])
    nearest = min(np.abs(o.mean(axis=0) - centre).max() for o in low)
    assert nearest < 0.3, "the clutter outline is where the table is"
    corners = _expected_outer_corners()
    outer = max(cut.polylines, key=lambda p: np.ptp(p[:, 0]) * np.ptp(p[:, 1]))
    assert all(np.abs(outer - c).sum(axis=1).min() < 0.1 for c in corners), "the room's walls are still traced"
    inner = [o for o in cut.polylines if max(np.ptp(o[:, 0]), np.ptp(o[:, 1])) < 2.0]  # not the room or its inside edge
    assert not any(np.abs(o.mean(axis=0) - centre).max() < 0.3 for o in inner), "no table in the walls"


def test_the_split_dxf_has_the_wall_and_clutter_layers_and_leaves_out_empty_ones():
    cut = plan_cut([_room_with_a_table()], {"room": _placement()}, [], 1.3, 1.9, split_clutter=True)
    layers = {e["layer"] for e in _read_dxf(dxf_text(cut))}
    assert {"WALLS", "CLUTTER_LOW"} <= layers and "PLAN_CUT" not in layers and "CLUTTER_HIGH" not in layers, layers
    plain = {e["layer"] for e in _read_dxf(dxf_text(plan_cut([_room_scan()], {"room": _placement()}, [], 1.3, 1.9)))}
    assert "PLAN_CUT" in plain and "WALLS" not in plain and not any(x.startswith("CLUTTER") for x in plain), plain
    print(f"    split layers: {sorted(layers)}")


def test_the_plan_has_a_scale_bar_scan_notes_and_the_tape_lines():
    cut = plan_cut([_room_scan()], {"room": _placement()}, [], 1.3, 1.9)
    cut.tapes = [(0.0, 0.0, 4.0, 0.0, "tape 4000 mm, layout 4001 mm")]
    ents = _read_dxf(dxf_text(cut))
    layers = {e["layer"] for e in ents}
    assert {"NOTES", "MEASUREMENTS"} <= layers, layers
    bar = [e for e in ents if e["layer"] == "NOTES" and e["type"] == "VERTEX" and len(e["xy"]) == 1]
    xs = sorted({round(e["xy"][0][0], 3) for e in bar})
    assert round(xs[-1] - xs[0], 3) == 1.0, f"the scale bar is 1 m long: {xs}"
    assert "MEASUREMENTS" not in {
        e["layer"] for e in _read_dxf(dxf_text(plan_cut([_room_scan()], {"room": _placement()}, [], 1.3, 1.9)))
    }


def test_floor_and_ceiling_pieces_go_on_their_own_layers_with_their_heights():
    cut = plan_cut([_room_scan()], {"room": _placement()}, [], 1.3, 1.9)
    square = np.array([[0.0, 0.0], [3.0, 0.0], [3.0, 2.0], [0.0, 2.0]])
    cut.flats = [("FLOORS", square, "floor 1.00 m"), ("CEILINGS", square + 5, "ceiling 3.50 m")]
    layers = {e["layer"] for e in _read_dxf(dxf_text(cut))}
    assert {"FLOORS", "CEILINGS"} <= layers, layers
    assert write_plan(cut, tempfile.mkdtemp())["floors"] == 1
    plain = {e["layer"] for e in _read_dxf(dxf_text(plan_cut([_room_scan()], {"room": _placement()}, [], 1.3, 1.9)))}
    assert not plain & {"FLOORS", "CEILINGS"}, "no pieces found means no empty layers"


def _two_rooms():
    """Rooms A (x -4 to 0) and B (x 0.12 to 4), y 0 to 4, sharing the wall between them; each scan sees its own four
    walls. Payload rows in each scan's frame, its origin at the room's middle."""
    rows, placements, floors = {}, {}, {}
    for name, (x0, x1) in {"A": (-4.0, 0.0), "B": (0.12, 4.0)}.items():
        cx = (x0 + x1) / 2
        corners = [(x0, 0.0), (x1, 0.0), (x1, 4.0), (x0, 4.0)]
        rows[name] = {
            "walls": [
                {"x1": p[0] - cx, "y1": p[1] - 2.0, "x2": q[0] - cx, "y2": q[1] - 2.0}
                for p, q in zip(corners, corners[1:] + corners[:1], strict=True)
            ]
        }
        placements[name] = Placement(name=name, tx=cx, ty=2.0)
        fx, fy = np.meshgrid(np.arange(x0 + 0.02, x1, 0.03), np.arange(0.02, 4.0, 0.03))
        floors[name] = np.column_stack([fx.ravel(), fy.ravel(), np.zeros(fx.size)])
    return rows, placements, floors


def _layer_colours(text: str) -> dict[str, int]:
    lines = [line.strip() for line in text.splitlines()]
    pairs = list(zip(lines[0::2], lines[1::2], strict=False))
    out = {}
    for k, (code, val) in enumerate(pairs):
        if code == "0" and val == "LAYER":
            entry = dict(pairs[k + 1 : k + 5])
            out[entry["2"]] = int(entry["62"])
    return out


def _found(scan, y, through, blocked=0.0, kind="door", across=0.0, cohesion=0.9):
    """One scan's opening in the shared wall (x = 0), as row_openings gives it once placed."""
    return {
        "scan": scan,
        "kind": kind,
        "mid": np.array([across, y]),
        "u": np.array([0.0, 1.0]),
        "width": 0.9,
        "sill": 0.0,
        "height": 2.1,
        "cohesion": cohesion,
        "through": through,
        "blocked": blocked,
    }


def test_two_rooms_flag_only_the_walls_seen_from_one_side_and_mark_a_doorway_by_how_sure_it_is():
    rows, placements, floors = _two_rooms()
    faces = wall_faces(rows, placements, floors)
    both = sorted(round(float(f["a"][0]), 2) for f in faces if f["both_sides"])
    assert len(faces) == 8 and both == [0.0, 0.12], [(f["a"], f["b"], f["both_sides"]) for f in faces]
    assert all(f["face_by"] == "points" for f in faces)
    west = next(f for f in faces if abs(f["a"][0] + 4.0) < 0.01 and abs(f["b"][0] + 4.0) < 0.01)
    assert np.allclose(west["toward"], [1.0, 0.0]), "the west wall was seen from inside room A"
    openings = merge_openings(
        [
            _found("A", 2.0, through=0.9),
            _found("B", 2.05, through=0.0, across=0.12),  # the same door from room B
            _found("A", 3.4, through=0.0, blocked=0.9, kind="window"),  # a gap behind a wardrobe
            _found("B", 1.0, through=0.9, cohesion=0.3),  # too ragged to draw at all
        ]
    )
    assert [(o["kind"], o["sure"], o["scans"]) for o in openings] == [
        ("door", True, ["A", "B"]),
        ("window", False, ["A"]),
    ], openings
    assert openings[0]["label"] == "door 0.90 m wide (2 scans)" and openings[1]["label"].startswith("possible window")
    cut = plan_cut([_room_scan()], {"room": _placement()}, [], 1.3, 1.9, split_clutter=True)
    cut.faces, cut.openings = faces, openings
    text = dxf_text(cut)
    ents = _read_dxf(text)
    count = {layer: sum(1 for e in ents if e["layer"] == layer and e["type"] == "POLYLINE") for layer in LAYER_NAMES}
    ticks = sum(len(np.arange(0.25, float(np.linalg.norm(f["b"] - f["a"])), 0.5)) for f in faces if not f["both_sides"])
    assert count["ONE_SIDED"] == 6 + ticks, count
    assert count["OPENINGS"] == 2 and count["OPENINGS_UNSURE"] == 4, "a door is two jambs, a window adds its glass"
    colours = _layer_colours(text)
    assert colours["OPENINGS_UNSURE"] < 0 < colours["OPENINGS"] and colours["ONE_SIDED"] > 0, "unsure starts off"
    door = [e["xy"][0] for e in ents if e["layer"] == "OPENINGS" and e["type"] == "VERTEX"]
    assert sorted({round(y, 3) for _, y in door}) == [1.575, 2.475], "jambs 0.9 m apart round the merged middle"
    info = write_plan(cut, tempfile.mkdtemp())
    assert (info["one_sided_faces"], info["openings"], info["openings_unsure"]) == (6, 1, 1), info
    plain = _layer_colours(dxf_text(plan_cut([_room_scan()], {"room": _placement()}, [], 1.3, 1.9)))
    assert not set(plain) & {"ONE_SIDED", "OPENINGS", "OPENINGS_UNSURE"}, "nothing found, no empty layers"
    print(f"    {len(faces)} faces, {info['one_sided_faces']} one-sided; layers {sorted(colours)}")
