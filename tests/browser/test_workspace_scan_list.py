"""Browser tests: The scan list: selecting, naming, colouring and ordering scans."""

from __future__ import annotations

import json

from helpers import (
    _save,
    _reload,
    WORKSPACE_URL,
    _goto,
    _pick_run,
    _press_run,
    _select_scan_row,
    call,
)


def test_sidebar_row_selects_on_the_name_text(page):
    """Clicking a scan's name in the sidebar selects it: the whole row is the click target."""
    _goto(page)
    other_i = _select_scan_row(page, 0)
    name_el = page.locator("#scanlist .scan").nth(1).locator("[data-rename]")
    target_i = int(page.locator("#scanlist .scan").nth(1).get_attribute("data-i"))
    assert target_i != other_i, "setup: need two distinct scans"
    name_el.click()
    sel_after = page.evaluate("() => sel")
    assert sel_after == target_i, (
        f"clicking the scan's name text did not select it (sel={sel_after}, expected {target_i})"
    )
    print(f"    clicking scan {target_i}'s name text in the sidebar selected it")


def test_scan_alias_persists(page):
    """Double-click a scan's name to rename it: the alias shows in the sidebar and survives Save and reload, and the
    file name (not the alias) is still what is sent to the server."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    real_name = page.evaluate("(i) => S.find(x => x.i === i).name", scan_i)
    alias = "Green Room (my name)"

    name_el = page.locator(f'.scanname[data-rename="{scan_i}"]')
    name_el.dblclick()
    renamed_input = page.locator("#scanlist input.num")
    renamed_input.fill(alias)
    renamed_input.press("Enter")

    shown = page.locator(f'.scanname[data-rename="{scan_i}"]').inner_text()
    assert shown == alias, f"sidebar shows {shown!r}, expected the alias {alias!r}"

    page.locator("#bSave").click()
    page.wait_for_function("() => $('out').value.includes('saved to')", timeout=10_000)

    saved = call(f"{WORKSPACE_URL}/api/placement", "GET", timeout=10)
    saved_scan = next(s for s in saved["scans"] if s["name"] == real_name)
    assert saved_scan.get("alias") == alias, f"server saved alias={saved_scan.get('alias')!r}, expected {alias!r}"
    assert saved_scan["name"] == real_name, (
        "the alias overwrote the real file name in the saved placement - "
        "exports and reports must keep naming the real file"
    )

    _reload(page)
    reloaded_shown = page.locator(f'.scanname[data-rename="{scan_i}"]').inner_text()
    assert reloaded_shown == alias, (
        f"after reload, sidebar shows {reloaded_shown!r}, expected the alias {alias!r} to survive"
    )
    print(f"    real file name {real_name!r} kept; alias {alias!r} shown and survives reload")


def test_renaming_starts_from_the_current_name(page):
    """The rename box opens with the name shown in the list, file name included, and typing adds to it. Left as it was
    the scan gets no name of its own; emptied, it goes back to the file name."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    file_name = page.evaluate("(i) => S[i].name", scan_i)
    name_el = page.locator(f'.scanname[data-rename="{scan_i}"]')
    box = page.locator("#scanlist input.num")

    name_el.dblclick()
    assert box.input_value() == file_name, f"the box opened with {box.input_value()!r}, not the file name"
    box.press("Enter")
    assert page.evaluate("(i) => S[i].alias", scan_i) == "", "an unchanged file name was kept as a name of its own"

    name_el.dblclick()
    page.keyboard.type(" east")
    page.keyboard.press("Enter")
    assert name_el.inner_text() == f"{file_name} east", "typing replaced the name instead of adding to it"
    name_el.dblclick()
    assert box.input_value() == f"{file_name} east", "the box did not open with the scan's own name"
    page.keyboard.type(" wing")
    page.keyboard.press("Escape")
    assert name_el.inner_text() == f"{file_name} east", "Escape kept the edit"

    name_el.dblclick()
    box.fill("")
    box.press("Enter")
    assert name_el.inner_text() == file_name, "an emptied name did not go back to the file name"
    print("    the box starts from the current name; typing adds, Escape cancels, empty goes back to the file name")


def test_scan_display_colour_persists_and_stays_out_of_export(page):
    """A scan's false-colour swatch survives Save and reload, saved as display_color, separate from s.rgb (the real
    colour), so merge and export can never pick it up."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    real_name = page.evaluate("(i) => S.find(x => x.i === i).name", scan_i)
    chosen_hex = "#3399ff"

    color_input = page.locator("#in_col")
    color_input.fill(chosen_hex)
    color_input.dispatch_event("input")

    got_col = page.evaluate("(i) => S.find(x => x.i === i).col", scan_i)
    assert got_col == [0x33, 0x99, 0xFF], f"s.col={got_col!r} after picking {chosen_hex!r}"

    page.locator("#bSave").click()
    page.wait_for_function("() => $('out').value.includes('saved to')", timeout=10_000)

    saved = call(f"{WORKSPACE_URL}/api/placement", "GET", timeout=10)
    saved_scan = next(s for s in saved["scans"] if s["name"] == real_name)
    assert saved_scan.get("display_color") == [0x33, 0x99, 0xFF], (
        f"server saved display_color={saved_scan.get('display_color')!r}, expected [51, 153, 255]"
    )
    assert "rgb" not in saved_scan, (
        "the real captured colour (rgb) has no business in placement.json at all - "
        "if this ever appears, display_color and export colour have been conflated"
    )

    _reload(page)
    reloaded_col = page.evaluate("(i) => S.find(x => x.i === i).col", scan_i)
    assert reloaded_col == [0x33, 0x99, 0xFF], (
        f"after reload, s.col={reloaded_col!r}, expected the picked colour to survive"
    )
    print(
        f"    picked {chosen_hex!r} -> s.col={got_col!r}, survives Save+reload, "
        f"absent as a real-colour field in the saved file"
    )


def test_a_scan_dragged_to_the_top_is_the_reference_after_a_reload(page, project_file):
    """Dragging a scan to the top of the list makes it the reference: the star moves, a save records it, a run is told
    it, and a reload puts it back on top. The run's answer is faked. Restores the file."""
    _goto(page)
    rows = page.locator("#scanlist .scan")
    second = page.evaluate("() => S[drawOrder[1]].name")
    rows.nth(1).drag_to(rows.nth(0))
    assert page.evaluate("() => S[drawOrder[0]].name") == second, "the drag did not move the scan to the top"
    assert "★" in rows.nth(0).inner_text(), "the reference star is not on the new top scan"
    _save(page)
    assert project_file.read().get("reference_scan") == second, "the save did not record the reference scan"
    sent = []
    page.route(
        "**/api/jobs",
        lambda route: (
            (
                sent.append(route.request.post_data_json),
                route.fulfill(status=500, json={"error": "not run in this test"}),
            )
            if route.request.method == "POST"
            else route.continue_()
        ),
    )
    _pick_run(page, "align_auto_seeded")
    _press_run(page)
    page.wait_for_function("() => /not run in this test/.test($('out').value)", timeout=30_000)
    page.unroute("**/api/jobs")
    assert sent and sent[-1].get("reference_scan") == second, f"the run was not told the reference scan: {sent}"
    _goto(page)
    page.wait_for_function(f"() => S.length && S[drawOrder[0]].name === {json.dumps(second)}", timeout=30_000)
    print(
        f"    dragged {second!r} to the top, star moved, saved and sent as reference_scan, back on top after a reload"
    )


def test_sidebar_selection_controls_icons_and_majority_rule(page):
    """Select all / Deselect all are visible sidebar controls, lock/hide apply to a selection by majority, and the
    per-scan chips are icons."""
    _goto(page)
    page.wait_for_function("() => S && S.filter(s => !s.deleted).length >= 3", timeout=60_000)

    # 1. The controls are in the sidebar itself, not only in a menu.
    assert page.locator("#selbar #sbSelectAll").is_visible(), "Select all is not a visible sidebar control"
    assert page.locator("#selbar #sbSelectNone").is_visible(), "Deselect all is not a visible sidebar control"

    page.locator("#sbSelectAll").click()
    n_all = page.evaluate("() => selection.size")
    n_scans = page.evaluate("() => S.filter(s => !s.deleted).length")
    assert n_all == n_scans, f"Select all selected {n_all} of {n_scans}"

    page.locator("#sbSelectNone").click()
    assert page.evaluate("() => selection.size") == 0, "Deselect all left a selection behind"

    # Clicking empty space in the list clears the selection too.
    page.locator("#sbSelectAll").click()
    assert page.evaluate("() => selection.size") > 0
    page.evaluate("() => $('scanlist').dispatchEvent(new MouseEvent('click', {bubbles: true}))")
    assert page.evaluate("() => selection.size") == 0, (
        "clicking empty space in the scan list did not clear the selection"
    )

    # 2. Icons, not text, and each one still carries a readable name.
    lock_chip = page.locator("#scanlist [data-lock]").first  # a Mantine ActionIcon, no .chip class
    assert lock_chip.locator("svg").count() == 1, "the lock chip is not an inline SVG icon"
    assert lock_chip.inner_text().strip() == "", f"the lock chip still renders text: {lock_chip.inner_text()!r}"
    assert lock_chip.get_attribute("aria-label"), "an icon with no accessible name is a guessing game"
    assert lock_chip.get_attribute("title"), "the icon has no tooltip"

    # The icon must not swallow the click - the row handler reads ev.target.
    first_i = page.evaluate("() => +$('scanlist').querySelector('.scan').dataset.i")
    before = page.evaluate("(i) => S.find(s => s.i === i).lock", first_i)
    lock_chip.click()
    after = page.evaluate("(i) => S.find(s => s.i === i).lock", first_i)
    assert after != before, "clicking the lock ICON did not toggle lock (the svg ate the click)"
    lock_chip.click()

    # 3. Majority rule: 3 scans, 2 already locked -> the action unlocks all
    # three. The old "any unlocked -> lock all" rule would have locked them.
    ids = page.evaluate("() => S.filter(s => !s.deleted).slice(0, 3).map(s => s.i)")
    page.evaluate(
        """(ids) => {
             selection = new Set(ids);
             ids.forEach((i, n) => { S.find(s => s.i === i).lock = n < 2; });
             renderAll();
           }""",
        ids,
    )
    page.locator('.menubtn[data-menu="menuEdit"]').click()
    page.locator("#mBatchLock").click()
    locks = page.evaluate("(ids) => ids.map(i => S.find(s => s.i === i).lock)", ids)
    assert locks == [False, False, False], (
        f"majority of the selection was locked, so the action should unlock all three, got {locks}"
    )
    print(
        "    select all/none visible in the sidebar, empty-space deselect, SVG icons "
        "with names, and lock by majority rule"
    )
