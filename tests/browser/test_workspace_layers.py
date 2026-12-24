"""Browser tests: layers (floors) in the scan list: make, rename, colour, assign by drag and by menu, hide, lock,
delete, and all of it through a save and a reload."""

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
    assert page.locator('[data-layer="All"]').count() == 1 and page.locator('[data-layer="Layer 1"]').count() == 1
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

    page.locator("#bRunMenu").click()
    options = page.locator("#exportLayer option").all_inner_texts()
    assert "Only the layer Basement" in options and "Every layer" in options, options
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
    assert _layer_of(page, third) == "", "a deleted layer's scans go back to the default layer"
    print("    layers made, renamed, coloured, filled by drag and menu, hidden, locked, saved, reloaded, deleted")
