"""Browser tests: Moving and undoing by hand, and the key bindings."""

from __future__ import annotations

import math

from helpers import _click_empty_props_area, _goto, _pose, _select_scan_row


def _world_centre(page, scan_i):
    """The scan's 3D centre in world space, via the page's own worldCentre3()/localCentre3(), the functions setPose()'s
    pivot compensation uses."""
    return page.evaluate(
        "(i) => { const s = S.find(x => x.i === i); "
        "return worldCentre3(localCentre3(s), s.yaw, s.pitch, s.roll, s.x, s.y, s.dz); }",
        scan_i,
    )


def _keyboard_step_m(page):
    return page.evaluate("() => granularityM()")


def _rot_step_deg(page):
    return page.evaluate("() => rotStepDeg()")


def _focus_first_scan(page):
    """Select the top scan, then move focus off the sidebar onto something that is not an <input> (the page ignores
    nudge keys while an <input> has focus). Returns the scan's s.i."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    _click_empty_props_area(page)
    return scan_i


def _press(page, key, times):
    for _ in range(times):
        page.keyboard.press(key)


def _turned_deg(before, after, axis):
    return math.degrees(after[axis] - before[axis])


def _assert_pivot_held(page, scan_i, centre_before, what):
    centre = _world_centre(page, scan_i)
    for a, b in zip(centre_before, centre):
        assert abs(a - b) < 1e-6, f"{what} moved the pivot: {centre_before} -> {centre}"


def _s_then_a(page):
    """Press s then a: the scan list's next and previous. Returns the selection before, after s and after a."""
    start_i = page.evaluate("() => sel")
    page.keyboard.press("s")
    after_s = page.evaluate("() => sel")
    page.keyboard.press("a")
    return start_i, after_s, page.evaluate("() => sel")


def test_undo_after_nudges(page):
    scan_i = _focus_first_scan(page)
    before = _pose(page, scan_i)
    _press(page, "ArrowRight", 20)
    moved = _pose(page, scan_i)
    assert moved["x"] != before["x"], "20 presses of ArrowRight did not move the scan at all"

    # 20 nudges on the same scan with nothing in between coalesce into one undo entry.
    undo_btn = page.locator("#bUndo")
    assert not undo_btn.is_disabled(), "Undo is disabled right after 20 nudges"
    undo_btn.click()
    final = _pose(page, scan_i)
    assert abs(final["x"] - before["x"]) < 1e-9, (
        f"one Undo after 20 nudges left x={final['x']!r}, expected exactly the "
        f"starting {before['x']!r} (coalescing did not fold all 20 into one entry)"
    )
    assert undo_btn.is_disabled(), (
        "Undo is still enabled after the single coalesced entry was undone - "
        "something pushed more than one entry for this nudge session"
    )
    print(f"    20 nudges moved x by {moved['x'] - before['x']:.4f}m; undo returned to exactly {before['x']:.4f}m")


def test_multiselect_move_same_delta(page):
    _goto(page)
    rows = page.locator("#scanlist .scan")
    assert rows.count() >= 2, "need at least 2 scans to test multi-select"
    i0 = int(rows.nth(0).get_attribute("data-i"))
    i1 = int(rows.nth(1).get_attribute("data-i"))
    rows.nth(0).click()
    rows.nth(1).click(modifiers=["Shift"])

    selected = page.evaluate("() => [...selection]")
    assert i0 in selected and i1 in selected, (
        f"shift-click did not select both rows: selection={selected}, expected {i0} and {i1}"
    )

    before0, before1 = _pose(page, i0), _pose(page, i1)
    _click_empty_props_area(page)
    page.keyboard.press("ArrowRight")
    after0, after1 = _pose(page, i0), _pose(page, i1)

    d0 = after0["x"] - before0["x"]
    d1 = after1["x"] - before1["x"]
    assert d0 != 0, "multi-selected scan 0 did not move"
    assert abs(d0 - d1) < 1e-9, f"the two selected scans moved by different amounts: {d0!r} vs {d1!r}"
    print(f"    both selected scans moved by exactly {d0:.4f}m")


def test_plain_arrows_move_xy(page):
    scan_i = _focus_first_scan(page)
    step = _keyboard_step_m(page)
    before = _pose(page, scan_i)

    _press(page, "ArrowRight", 5)
    after_right = _pose(page, scan_i)
    assert abs((after_right["x"] - before["x"]) - 5 * step) < 1e-6, (
        f"5x ArrowRight moved x by {after_right['x'] - before['x']!r}, expected exactly 5*{step!r}"
    )
    assert after_right["y"] == before["y"], "ArrowRight changed y too"

    _press(page, "ArrowUp", 3)
    after_up = _pose(page, scan_i)
    assert abs((after_up["y"] - after_right["y"]) - 3 * step) < 1e-6, (
        f"3x ArrowUp moved y by {after_up['y'] - after_right['y']!r}, expected exactly 3*{step!r}"
    )
    print(
        f"    step={step:.4f}m: 5xRight -> dx={after_right['x'] - before['x']:.4f}m, "
        f"3xUp -> dy={after_up['y'] - after_right['y']:.4f}m"
    )


def test_ctrl_arrows_yaw_and_height(page):
    """Yaw pivots on the cloud's 3D centre, so x/y change while the pivot's world position does not."""
    scan_i = _focus_first_scan(page)
    step, rot_deg = _keyboard_step_m(page), _rot_step_deg(page)
    before = _pose(page, scan_i)
    centre_before = _world_centre(page, scan_i)

    _press(page, "Control+ArrowRight", 3)
    after_yaw = _pose(page, scan_i)
    got_deg = _turned_deg(before, after_yaw, "yaw")
    assert abs(got_deg - 3 * rot_deg) < 1e-6, (
        f"3x Ctrl+ArrowRight turned yaw by {got_deg!r} deg, expected 3*{rot_deg!r}"
    )
    _assert_pivot_held(page, scan_i, centre_before, "Ctrl+ArrowRight (yaw)")

    _press(page, "Control+ArrowUp", 2)
    after_z = _pose(page, scan_i)
    assert abs((after_z["dz"] - after_yaw["dz"]) - 2 * step) < 1e-6, (
        f"2x Ctrl+ArrowUp moved height by {after_z['dz'] - after_yaw['dz']!r}, expected exactly 2*{step!r}"
    )

    _press(page, "Control+ArrowLeft", 4)
    got_deg2 = _turned_deg(after_z, _pose(page, scan_i), "yaw")
    assert abs(got_deg2 - (-4 * rot_deg)) < 1e-6, (
        f"4x Ctrl+ArrowLeft turned yaw by {got_deg2!r} deg, expected -4*{rot_deg!r}"
    )
    print(
        f"    turn step={rot_deg}deg, keyboard step={step:.4f}m: "
        f"3xCtrl+Right -> {got_deg:.3f}deg, 2xCtrl+Up -> dz={after_z['dz'] - after_yaw['dz']:.4f}m, "
        f"4xCtrl+Left -> {got_deg2:.3f}deg"
    )


def test_alt_arrows_tilt_pitch_and_roll(page):
    """Pitch and roll by key press. They pivot on the cloud's 3D centre, so x/y/dz change while the pivot's world
    position does not."""
    scan_i = _focus_first_scan(page)
    rot_deg = _rot_step_deg(page)
    before = _pose(page, scan_i)
    centre_before = _world_centre(page, scan_i)

    _press(page, "Alt+ArrowUp", 4)
    after_pitch = _pose(page, scan_i)
    got_pitch_deg = _turned_deg(before, after_pitch, "pitch")
    assert abs(got_pitch_deg - 4 * rot_deg) < 1e-6, (
        f"4x Alt+ArrowUp changed pitch by {got_pitch_deg!r} deg, expected exactly 4*{rot_deg!r}"
    )
    assert after_pitch["roll"] == before["roll"], "Alt+ArrowUp (pitch) changed roll too"
    assert after_pitch["yaw"] == before["yaw"], "Alt+ArrowUp (pitch) changed yaw too"
    _assert_pivot_held(page, scan_i, centre_before, "Alt+ArrowUp (pitch)")

    _press(page, "Alt+ArrowRight", 2)
    after_roll = _pose(page, scan_i)
    got_roll_deg = _turned_deg(after_pitch, after_roll, "roll")
    assert abs(got_roll_deg - 2 * rot_deg) < 1e-6, (
        f"2x Alt+ArrowRight changed roll by {got_roll_deg!r} deg, expected exactly 2*{rot_deg!r}"
    )
    assert after_roll["pitch"] == after_pitch["pitch"], "Alt+ArrowRight (roll) changed pitch too"
    _assert_pivot_held(page, scan_i, centre_before, "Alt+ArrowRight (roll)")
    print(
        f"    turn step={rot_deg}deg: 4xAlt+Up -> pitch={got_pitch_deg:.3f}deg, "
        f"2xAlt+Right -> roll={got_roll_deg:.3f}deg, pivot held at {centre_before}"
    )


def test_a_and_s_cycle_scan_list_not_wasd_move(page):
    """A/S cycle the scan list, and W and D are unbound: checks both, so an old binding still live underneath would be
    caught."""
    _focus_first_scan(page)
    n = len(page.locator("#scanlist .scan").all())
    assert n >= 2, "need at least 2 scans to test list cycling"

    start_i, after_s, after_a = _s_then_a(page)
    assert after_s != start_i, "'s' did not change the selection at all"
    assert after_a == start_i, (
        f"'a' should undo the 's' move (previous in the list); started at {start_i}, after s+a landed at {after_a}"
    )

    # The old scheme: W/D moved x/y. They must do NOTHING now.
    scan_i = page.evaluate("() => sel")
    before = _pose(page, scan_i)
    page.keyboard.press("w")
    page.keyboard.press("d")
    after = _pose(page, scan_i)
    assert after == before, f"W/D moved the scan ({before} -> {after}) - they must be fully unbound"
    print(f"    s: {start_i}->{after_s}, a: {after_s}->{after_a} (back to start), w/d confirmed no-ops")


def test_a_and_s_skip_hidden_scans_and_hidden_layers(page, project_file):  # its layer can be autosaved
    """A/S step only through scans that are showing: a hidden scan and a hidden layer's scans are passed over, both ways
    and round the ends, also when the selected scan is itself hidden. With nothing showing the selection stays put."""
    _focus_first_scan(page)
    page.wait_for_function("() => S.filter(s => !s.deleted).length >= 3 && S.every(s => s.deleted || s.ready)")

    def walk(key, start, steps):
        page.evaluate("(i) => { sel = i; selection = new Set([i]); renderAll(); }", start)
        seen = []
        for _ in range(steps):
            page.keyboard.press(key)
            seen.append(page.evaluate("() => sel"))
        return seen

    first, hidden, *rest = page.evaluate("() => scanListOrder()")
    page.evaluate("(i) => { S[i].vis = false; renderAll(); }", hidden)
    showing = [first, *rest]
    assert walk("s", first, len(showing)) == [*rest, first], "S did not walk exactly the showing scans and wrap"
    assert walk("a", first, len(showing)) == [*reversed(rest), first], "A did not walk them backwards and wrap"
    assert walk("s", hidden, 1) == [rest[0]], "S from a hidden scan should go to the next one showing"
    assert walk("a", hidden, 1) == [first], "A from a hidden scan should go to the one showing before it"

    # The layer's own eye button hides its scans.
    page.evaluate("(i) => { S.forEach(s => { s.vis = true; }); newLayer([S[i]]); }", rest[0])
    page.evaluate("() => { toggleLayer(scanLayers[0].name, 'vis'); }")
    others = [i for i in (first, hidden, *rest) if i != rest[0]]
    assert walk("s", first, len(others)) == [*others[1:], first], "S stopped on a scan in a hidden layer"

    page.evaluate("() => { S.forEach(s => { s.vis = false; }); renderAll(); }")
    assert walk("s", first, 1) == [first] and walk("a", first, 1) == [first], "A/S moved with nothing showing"
    print(f"    {len(showing)} showing scans walked both ways, hidden scan {hidden} and a hidden layer skipped")


def test_a_and_s_switch_scans_in_review(page):
    """In review, A and S open the previous and next scan for review: the ones that were showing before it opened, or
    the picked set. The tool in use is kept, no scan is marked reviewed, and Done brings back what was showing."""
    _goto(page)
    page.wait_for_function("() => S.filter(s => !s.deleted).length >= 3 && S.every(s => s.deleted || s.ready)")
    first, hidden, third = page.evaluate("() => scanListOrder().slice(0, 3)")
    page.evaluate("([h, f]) => { S[h].vis = false; renderAll(); enterReview(f); }", [hidden, first])
    page.locator("#reviewBar [data-rvtool='lasso']").click()
    page.locator("#reviewBar [data-rvtool='lasso']").evaluate("el => el.blur()")

    def press(key):
        page.keyboard.press(key)
        return page.evaluate("() => [review.i, sel, review.tool, S.filter(s => s.vis).map(s => s.i)]")

    assert press("s") == [third, third, "lasso", [third]], "S did not open the next showing scan for review"
    assert press("a") == [first, first, "lasso", [first]], "A did not go back to the first scan"
    assert page.evaluate("() => S.filter(s => s.reviewed).length") == 0, "switching marked a scan as reviewed"
    page.locator("#rvDone").click()
    assert page.evaluate("() => S.filter(s => !s.deleted && !s.vis).map(s => s.i)") == [hidden], (
        "Done did not bring back exactly the scans that were showing"
    )

    # A picked set is walked as picked, a hidden scan in it included.
    page.evaluate("(q) => enterReview(q[0], q)", [first, hidden])
    assert press("s")[0] == hidden and press("s")[0] == first, "S left the picked set"
    page.locator("#rvDone").click()
    print(f"    review switched {first} -> {third} -> {first} past hidden {hidden}, then round a picked pair")


def test_numpad_5_jumps_to_plan_view(page):
    """Numpad 5 lands on plan, and a cardinal key still lands on side."""
    _goto(page)
    page.locator('[data-view="iso"]').click()
    assert page.evaluate("() => view") == "iso", "setup: could not start from a non-plan view"

    page.keyboard.press("Numpad5")
    page.wait_for_function("() => view === 'plan'", timeout=5000)
    assert page.evaluate("() => view") == "plan", "Numpad5 did not switch to the plan view"
    on_plan = page.locator('[data-view="plan"]').evaluate("el => el.classList.contains('on')")
    assert on_plan, "Plan button is not highlighted after Numpad5"

    page.locator('[data-view="iso"]').click()
    page.keyboard.press("Numpad8")
    page.wait_for_function("() => view === 'side'", timeout=5000)
    assert page.evaluate("() => view") == "side", "Numpad8 (a cardinal key) must still land on side"
    print("    Numpad5 -> plan, Numpad8 -> side, both confirmed via the live view state and button highlight")


def test_letter_hotkeys_match_their_buttons(page):
    """Tool and toggle hotkeys: N/M/R/L/E switch tools, W/H/G/C/T/K toggle their checkbox, X/Y/Z toggle that axis's
    clip and V all enabled axes. Each entry clicks the real control. A/S scan-list cycling still works."""
    _goto(page)
    # Hovering a control names its shortcut.
    missing = page.evaluate("""() => Object.entries(HOTKEYS).filter(([k, v]) => v.el).filter(([k, v]) => {
        const el = document.querySelector(v.el), host = el && (el.closest('[data-setting]') || el);
        return !host || !(host.title || '').includes(`(shortcut: ${k.toUpperCase()})`); }).map(([k]) => k)""")
    assert not missing, f"no shortcut in the hover text of the control for: {missing}"
    for key, expect_tool in (("m", "move"), ("r", "spin"), ("l", "anchor"), ("e", "exclude"), ("n", "navigate")):
        page.keyboard.press(key)
        got = page.evaluate("() => tool")
        assert got == expect_tool, f"{key!r} should select tool {expect_tool!r}, got {got!r}"

    view_before = page.evaluate("() => view")
    for key in ("x", "y", "z"):
        before = page.evaluate(f"() => clip.{key}.on")
        page.keyboard.press(key)
        after = page.evaluate(f"() => clip.{key}.on")
        assert after != before, f"{key!r} did not toggle clip.{key}.on"
        page.keyboard.press(key)
        assert page.evaluate(f"() => clip.{key}.on") == before, f"{key!r} did not toggle clip.{key}.on back"
    assert page.evaluate("() => view") == view_before, "a clip-axis hotkey must never change the camera view"

    page.evaluate("() => { clip.z.on = true; }")
    master_before = page.evaluate("() => clipMasterOn")
    page.keyboard.press("v")
    assert page.evaluate("() => clipMasterOn") != master_before, "'v' did not toggle clipMasterOn"
    page.keyboard.press("v")
    assert page.evaluate("() => clipMasterOn") == master_before, "'v' did not toggle clipMasterOn back"
    page.evaluate("() => { clip.z.on = false; }")

    before = page.evaluate("() => $('cbWall').checked")
    page.keyboard.press("w")
    after = page.evaluate("() => $('cbWall').checked")
    assert after != before, "'w' did not toggle the walls checkbox"
    page.keyboard.press("w")
    assert page.evaluate("() => $('cbWall').checked") == before, "'w' did not toggle back"

    # The reassignment must not have broken A/S list-cycling - the exact
    # feature that forced Z/L to be picked instead of S/A in the first place.
    _select_scan_row(page, 0)
    _click_empty_props_area(page)
    start_i, after_s, after_a = _s_then_a(page)
    assert after_s != start_i, "'s' must still cycle the scan list, unaffected by the Z reassignment"
    assert after_a == start_i, "'a' must still cycle back, unaffected by the L reassignment"

    help_text = page.locator("#hotkeyHelp").inner_text()
    for letter in "NMRLEXYZVHGCTKW":
        assert letter in help_text, f"generated Help panel does not mention {letter}: {help_text!r}"
    print("    n/m/r/l/e/x/y/z/v/w confirmed live; a/s list-cycling unaffected; Help panel lists all 15 keys")
