"""Browser tests: layers (floors) in the scan list: make, rename, colour, assign by drag and by menu, hide, lock,
colour scans by layer, choose a layer to export, delete, and all of it through a save and a reload."""

from __future__ import annotations

import math

import pytest

from helpers import WORKSPACE_URL, _click_empty_props_area, _goto, _reload, _save, call


def _layer_of(page, i):
    return page.evaluate("(i) => S.find(x => x.i === i).layer", i)


def _members(page, name):
    return page.evaluate("(n) => S.filter(s => s.layer === n).map(s => s.i)", name)


def test_layers_made_assigned_hidden_locked_deleted_and_kept_through_reload(page, project_file):
    _goto(page)
    assert page.locator("#scanlist .layerhead").count() == 0, "a project with no layers shows the flat list"
    rows = page.locator("#scanlist .scan")
    assert rows.count() >= 3, "setup: need three scans"
    first, second, third = (int(rows.nth(k).get_attribute("data-i")) for k in range(3))

    page.locator("#bNewLayer").click()
    assert page.locator('[data-layer="Main"]').count() == 1 and page.locator('[data-layer="Layer 1"]').count() == 1
    page.locator('[data-layer-name="Layer 1"]').dblclick()
    page.locator('[data-layer-name-input="Layer 1"]').fill("Basement")
    page.locator('[data-layer-name-input="Layer 1"]').press("Enter")
    assert page.locator('[data-layer="Basement"]').count() == 1, "rename did not take"

    # By drag: a scan row dropped on the layer's heading joins it.
    page.locator(f'#scanlist .scan[data-i="{first}"]').drag_to(page.locator('[data-layer="Basement"]'))
    assert _layer_of(page, first) == "Basement", "drag onto the heading did not move the scan"

    # By menu: right-click a scan, move it to the layer, and another to a new layer.
    for i, label in ((second, "Move to layer: Basement"), (third, "Move to a new layer")):
        page.locator(f'#scanlist .scan[data-i="{i}"]').click(button="right")
        page.locator("#ctxMenu button", has_text=label).click()
    assert sorted(_members(page, "Basement")) == sorted([first, second])
    assert _layer_of(page, third) == "Layer 2"

    page.locator('[data-layer-colour="Basement"]').fill("#ff0000")
    assert page.evaluate("() => scanLayers.find(l => l.name === 'Basement').col") == [255, 0, 0]

    page.locator('[data-layer-vis="Basement"]').click()
    assert page.evaluate("(ids) => ids.every(i => !S[i].vis)", [first, second]), "the eye did not hide the layer"
    page.locator('[data-layer-vis="Basement"]').click()
    page.locator('[data-layer-lock="Basement"]').click()
    assert page.evaluate("(ids) => ids.every(i => S[i].lock)", [first, second]), "the lock did not lock the layer"
    page.locator('[data-layer-lock="Basement"]').click()

    # View > Colour scans by layer: with True colour off, each scan draws in its layer's colour.
    colour_of = "(i) => scanColour(S[i])"
    own = page.evaluate("(i) => S[i].col", first)
    page.locator('.menubtn[data-menu="menuView"]').click()
    page.locator("#cbCol").uncheck()
    page.locator("#cbLayerCol").check()
    assert page.evaluate(colour_of, first) == [255, 0, 0], "the layer's colour was not used"
    layer2 = page.evaluate("() => scanLayers.find(l => l.name === 'Layer 2').col")
    assert page.evaluate(colour_of, third) == layer2
    page.locator("#cbLayerCol").uncheck()
    assert page.evaluate(colour_of, first) == own, "turning it off did not give the scan its own colour back"
    page.locator("#cbCol").check()
    page.keyboard.press("Escape")

    # Site measurements join the copies of a wall only within one layer.
    joined = page.evaluate(
        "() => venueWalls().walls.map(w => new Set(w.members.map(m => S.find(s => s.name === m.scan).layer)).size)"
    )
    assert joined and max(joined) == 1, f"a joined wall takes copies from more than one layer: {joined}"

    # One layer choice for every export: the File menu and the Run window show the same one, and the merged
    # points export sends it. The server's answer is faked; tests/backend/quick/test_export_job.py runs the real job.
    page.locator('.menubtn[data-menu="menuFile"]').click()
    page.locator("#exportLayerMenu").select_option("Basement")
    sent = []
    page.route(
        "**/api/jobs",
        lambda route: (
            (sent.append(route.request.post_data_json), route.fulfill(json={"id": "fakelayer"}))
            if route.request.method == "POST"
            else route.continue_()
        ),
    )
    page.route(
        "**/api/jobs/fakelayer",
        lambda route: route.fulfill(
            json={
                "id": "fakelayer",
                "state": "done",
                "progress": None,
                "result": {
                    "points": 4321,
                    "output_path": "/projects/qa/exports/merged-z.pts",
                    "skipped_no_placement": [],
                    "layer": "Basement",
                    "other_layers": ["x"],
                },
            }
        ),
    )
    page.locator("#mExport").click()
    page.wait_for_function("() => /EXPORTED|EXPORT FAILED/.test($('out').value)", timeout=30_000)
    page.unroute("**/api/jobs")
    page.unroute("**/api/jobs/fakelayer")
    assert sent and sent[0]["kind"] == "export" and sent[0]["layer"] == "Basement", sent
    assert "only the layer Basement; 1 scan(s) in other layers left out" in page.locator("#out").input_value()
    page.locator("#bExportMenu").click()
    options = page.locator("#exportLayer option").all_inner_texts()
    assert "Only the layer Basement" in options and "Every layer" in options, options
    assert page.locator("#exportLayer").input_value() == "Basement", "the Export window shows a different export choice"
    page.locator("#exportLayer").select_option("")
    assert page.evaluate("() => exportLayer()") == ""
    page.keyboard.press("Escape")

    _save(page)
    saved = call(f"{WORKSPACE_URL}/api/placement", "GET", timeout=10)
    assert [ly["name"] for ly in saved["layers"]] == ["Basement", "Layer 2"]
    assert saved["layers"][0]["color"] == [255, 0, 0]
    by_layer = {s["name"]: s.get("layer") for s in saved["scans"]}
    assert sorted(v for v in by_layer.values() if v) == ["Basement", "Basement", "Layer 2"], by_layer

    _reload(page)
    assert sorted(_members(page, "Basement")) == sorted([first, second]), "layers did not survive the reload"
    assert page.locator('[data-layer="Layer 2"]').count() == 1

    page.locator('[data-layer-delete="Layer 2"]').click()
    assert page.locator('[data-layer="Layer 2"]').count() == 0
    assert _layer_of(page, third) == "Basement", "a deleted layer's scans move to the layer above it"
    page.locator('[data-layer-delete="Basement"]').click()
    assert [_layer_of(page, i) for i in (first, second, third)] == ["", "", ""], "the first layer's scans go to Main"
    print(
        "    layers made, renamed, coloured, shown by layer colour, filled by drag and menu, hidden, locked, exported"
        " one layer, saved, reloaded, deleted into the layer above"
    )


def _pose_of(page, i):
    return page.evaluate("(i) => { const s = S.find(x => x.i === i); return [s.x, s.y, s.yaw, s.dz]; }", i)


def test_line_up_floors_shows_the_move_previews_applies_and_undoes(page, project_file):
    _goto(page)
    rows = page.locator("#scanlist .scan")
    assert rows.count() >= 2, "setup: need two scans"
    first, second = (int(rows.nth(k).get_attribute("data-i")) for k in range(2))
    assert page.locator("#bLineUpFloors").count() == 0, "no layers: the button is not offered"
    page.locator("#bNewLayer").click()
    page.locator(f'#scanlist .scan[data-i="{second}"]').drag_to(page.locator('[data-layer="Layer 1"]'))

    # The real server's answer on the real scans: a window with a row per layer, and a reason for each.
    page.locator("#bLineUpFloors").click()
    page.wait_for_function("() => $('layerModal').style.display === 'flex'", timeout=120_000)
    real = page.evaluate("() => pendingLayers")
    assert {r["layer"] for r in real["layers"]} == {"Main", "Layer 1"}, real
    assert all(r["reason"] for r in real["layers"]) and real["path"].endswith(".json")
    assert page.locator("[data-layer-row]").count() == 2
    page.locator("#layerCancel").click()
    assert page.locator("#layerModal").is_hidden()

    # Preview, Put back, Apply and Undo, on a known answer: the server's reply is faked so the move is certain.
    name = page.evaluate("(i) => S.find(x => x.i === i).name", second)
    before, main_before = _pose_of(page, second), _pose_of(page, first)
    fake = {
        "ready": True,
        "summary": "1 of 2 layers would move.",
        "path": "/projects/qa/reports/line_up_layers-x.json",
        "layers": [
            {"layer": "Main", "status": "fixed", "reason": "Stays where it is.", "move_m": 0, "turn_deg": 0,
             "lift_m": 0, "wall_m": 0, "ceiling_h": None, "gap_below_m": None, "slab_m": None, "inset_m": None},
            {"layer": "Layer 1", "status": "moved", "reason": "Lines up on 12.0 m of wall agrees.", "move_m": 0.3,
             "turn_deg": 2.0, "lift_m": 0, "wall_m": 12.0, "ceiling_h": 2.4, "gap_below_m": 2.7, "below": "Main",
             "slab_m": 0.3, "inset_m": -0.08},
        ],
        "poses": [
            {"name": name, "x_m": before[0] + 0.3, "y_m": before[1], "z_m": before[3],
             "yaw_deg": before[2] * 180 / 3.141592653589793 + 2.0}
        ],
    }  # fmt: skip
    page.route("**/api/layer-stacking", lambda route: route.fulfill(json=fake))
    page.locator("#bLineUpFloors").click()
    page.wait_for_function("() => $('layerModal').style.display === 'flex'")
    assert "8.0 cm further out" in page.locator("#layerModalBody").inner_text(), "the measured wall offset is shown"
    page.locator("#layerPreviewBtn").click()
    assert page.locator("#layerPreview").is_visible()
    assert abs(_pose_of(page, second)[0] - before[0] - 0.3) < 1e-6, "preview did not show the move"
    page.locator("#layerPreviewBack").click()
    assert page.locator("#layerPreview").is_hidden() and _pose_of(page, second) == before, "put back did not"

    page.locator("#bLineUpFloors").click()
    page.wait_for_function("() => $('layerModal').style.display === 'flex'")
    page.locator("#layerPreviewBtn").click()
    page.locator("#layerPreviewApply").click()
    moved = _pose_of(page, second)
    assert abs(moved[0] - before[0] - 0.3) < 1e-6 and page.locator("#layerPreview").is_hidden()
    assert _pose_of(page, first) == main_before, "a scan in the layer that stays was moved"
    page.locator("#bUndo").click()
    assert _pose_of(page, second) == before, "undo did not take the floor move back"

    page.locator("#bLineUpFloors").click()
    page.wait_for_function("() => $('layerModal').style.display === 'flex'")
    page.locator("#layerApply").click()
    assert abs(_pose_of(page, second)[0] - before[0] - 0.3) < 1e-6, "apply did not move the layer"
    page.locator("#bUndo").click()
    assert _pose_of(page, second) == before
    page.unroute("**/api/layer-stacking")
    print(
        "    line up floors: real answer shown with reasons; preview, put back, apply from the bar and the window, undo"
    )


# Four points of every scan in the layer, in world metres: their distances to each other say whether it stayed solid.
_LAYER_POINTS = """(ids) => ids.flatMap(i => { const s = S[i], f = poseFn(s.yaw, s.pitch, s.roll, s.x, s.y, s.dz);
    return [f(0, 0, 0), f(3, 0, 0), f(0, 3, 0), f(0, 0, 3)]; })"""
_POSES = "() => JSON.stringify(S.map(s => [s.x, s.y, s.yaw, s.dz, s.pitch, s.roll]))"


def _solid(page, ids, before, what, level=False):
    """The layer's points kept every distance between them, and did move. level: no point changed height."""
    after = page.evaluate(_LAYER_POINTS, ids)
    worst = max(
        abs(math.dist(before[a], before[b]) - math.dist(after[a], after[b]))
        for a in range(len(before))
        for b in range(a)
    )
    assert worst < 1e-6, f"{what}: the scans moved against each other by up to {worst * 1000:.3f} mm"
    assert max(math.dist(a, b) for a, b in zip(before, after)) > 0.01, f"{what}: nothing turned"
    if level:
        assert max(abs(a[2] - b[2]) for a, b in zip(before, after)) < 1e-6, f"{what}: heights changed"


def _two_scan_layer(page):
    """Layer 1 with the first two scans in it, one of them tilted, all of it on screen. Returns their indexes and the
    index of a scan outside it."""
    _goto(page)
    rows = page.locator("#scanlist .scan")
    first, second, other = (int(rows.nth(k).get_attribute("data-i")) for k in range(3))
    page.locator("#bNewLayer").click()
    page.evaluate(
        "([a, b]) => { moveToLayer([S[a], S[b]], 'Layer 1'); setPose(S[b], {pitch: S[b].pitch + 0.05, roll: 0.03}); }",
        [first, second],
    )
    page.locator('[data-layer="Layer 1"]').click()
    assert page.evaluate("() => [...selection].sort()") == sorted([first, second])
    return [first, second], other


def _grab_point(page, i):
    """Where on the screen a press lands on scan i and not on the ring."""
    pt = page.evaluate(
        """(i) => { const s = S[i], f = localToWorldFn(s), r = cv.getBoundingClientRect();
        for (let k = 0; k < nPoints(s); k += 50) {
            const p = proj(...f(s.xy[2 * k], s.xy[2 * k + 1], s.h[k])).map(Math.round);
            if (p[0] > 90 && p[1] > 90 && p[0] < cv.width - 90 && p[1] < cv.height - 90 && hit(p[0], p[1]) === i
                && !gizmoHit(p[0], p[1]) && document.elementFromPoint(r.left + p[0], r.top + p[1]) === cv)
                return [r.left + p[0], r.top + p[1]];
        } return null; }""",
        i,
    )
    assert pt, "setup: no place to press on the scan"
    return pt


def _drag(page, start, by):
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(start[0] + by[0], start[1] + by[1], steps=6)
    page.mouse.up()


@pytest.mark.timeout(180)
def test_a_layer_turns_as_one_solid_piece_every_way_there_is(page, project_file):
    """The ring, a drag with the Rotate tool, the turn and tilt keys, the turn buttons and a typed angle each turn the
    layer as one piece about its middle, and one undo puts it back. Scans outside the layer stay put."""
    ids, other = _two_scan_layer(page)
    outside = _pose_of(page, other)
    middle = "() => turnCentre(turningScans())"

    def turn(what, act, level=True):
        page.evaluate("() => commitPendingUndo()")
        poses, before, centre = page.evaluate(_POSES), page.evaluate(_LAYER_POINTS, ids), page.evaluate(middle)
        act()
        _solid(page, ids, before, what, level=level)
        assert math.dist(centre, page.evaluate(middle)) < 1e-6, f"{what}: the middle of the layer moved"
        assert _pose_of(page, other) == outside, f"{what}: a scan outside the layer moved"
        page.locator("#bUndo").click()
        assert page.evaluate(_POSES) == poses, f"{what}: one undo did not put the layer back"

    page.keyboard.press("r")

    def ring():
        x, y = page.evaluate(
            "() => { const g = gizmoAt(S[sel]), r = cv.getBoundingClientRect(); return [r.left + g.kx, r.top + g.ky]; }"
        )
        _drag(page, (x, y), (60, 70))

    turn("the ring", ring)
    turn("a drag on a scan", lambda: _drag(page, _grab_point(page, ids[1]), (50, 60)))
    assert page.evaluate("() => selection.size") == 2, "dragging one of the layer's scans dropped the others"

    page.evaluate("() => { const b = $('cbWallSnap'); b.checked = true; }")
    turn("the ring with wall snapping", ring)
    page.evaluate("() => { $('cbWallSnap').checked = false; }")

    _click_empty_props_area(page)
    turn("Ctrl+Right", lambda: page.keyboard.press("Control+ArrowRight"))
    turn("Alt+Up", lambda: page.keyboard.press("Alt+ArrowUp"), level=False)
    turn("Alt+Left", lambda: page.keyboard.press("Alt+ArrowLeft"), level=False)
    turn("the +90 button", lambda: page.locator('[data-nudge-axis="yaw"][data-nudge="90"]').click())

    def typed():
        page.evaluate("() => applyAxisDelta(AXES.find(a => a.key === 'yaw'), 37)")
        shown = page.evaluate("() => S[sel].yaw * 180 / Math.PI")
        assert abs(shown - 37) < 1e-6, f"typed 37 degrees, the scan reads {shown}"

    page.evaluate("(i) => { sel = i; renderAll(); }", ids[1])  # the tilted one
    turn("a typed angle", typed)
    print("    ring, drag, snapping, keys, buttons and typing turn the layer solid; one undo each")


def test_dragging_moves_the_whole_layer_and_a_click_picks_one_scan(page, project_file):
    ids, other = _two_scan_layer(page)
    page.keyboard.press("m")
    before, outside = [_pose_of(page, i) for i in ids], _pose_of(page, other)
    start = _grab_point(page, ids[1])
    _drag(page, start, (40, 25))
    steps = [[b - a for a, b in zip(p, _pose_of(page, i))] for p, i in zip(before, ids)]
    assert math.hypot(*steps[0][:2]) > 0.01, "the drag moved nothing"
    assert max(abs(a - b) for a, b in zip(*steps)) < 1e-9, f"the scans moved differently: {steps}"
    assert _pose_of(page, other) == outside
    page.locator("#bUndo").click()
    assert [_pose_of(page, i) for i in ids] == before, "undo did not put the layer back"

    # Shift+drag, the height drag, takes the whole layer too.
    page.keyboard.down("Shift")
    _drag(page, _grab_point(page, ids[1]), (0, -30))
    page.keyboard.up("Shift")
    lifts = [_pose_of(page, i)[3] - p[3] for p, i in zip(before, ids)]
    assert lifts[0] > 0.01 and abs(lifts[0] - lifts[1]) < 1e-9, f"the layer was not lifted together: {lifts}"
    page.locator("#bUndo").click()

    page.mouse.click(*_grab_point(page, ids[1]))
    assert page.evaluate("() => [...selection]") == [ids[1]], "a click on one of several did not pick just that scan"
    assert [_pose_of(page, i) for i in ids] == before, "a click moved a scan"

    # A locked scan stays put while the rest of the selection turns.
    page.evaluate("(i) => { S[i].lock = true; }", ids[0])
    page.locator('[data-layer="Layer 1"]').click()
    page.evaluate("() => nudgeSelected('yaw', 15)")
    assert _pose_of(page, ids[0]) == before[0] and _pose_of(page, ids[1]) != before[1]
    print("    a drag and a height drag take the whole layer; a click picks one scan; a locked scan stays put")
