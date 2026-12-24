"""Browser tests: layers (floors) in the scan list: make, rename, colour, assign by drag and by menu, hide, lock,
colour scans by layer, choose a layer to export, delete, and all of it through a save and a reload."""

from __future__ import annotations

from helpers import WORKSPACE_URL, _goto, _reload, _save, call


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

    # One layer choice for every export: the Export menu and the Run window show the same one, and the merged
    # points export sends it. The server's answer is faked; tests/backend/quick/test_export_job.py runs the real job.
    page.locator('.menubtn[data-menu="menuExport"]').click()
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
    page.locator("#bRunMenu").click()
    options = page.locator("#exportLayer option").all_inner_texts()
    assert "Only the layer Basement" in options and "Every layer" in options, options
    assert page.locator("#exportLayer").input_value() == "Basement", "the Run window shows a different export choice"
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
