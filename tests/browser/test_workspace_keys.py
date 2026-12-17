"""Browser tests: Moving and undoing by hand, and the key bindings."""
from __future__ import annotations


from helpers import (_click_empty_props_area, _goto, _pose, _select_scan_row)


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


def test_undo_after_nudges(page):
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    # Move focus off the sidebar row onto something that is not an <input>,
    # matching the page's own guard (nudge keys are ignored while an <input>
    # has focus).
    _click_empty_props_area(page)
    before = _pose(page, scan_i)

    for _ in range(20):
        page.keyboard.press("ArrowRight")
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
    print(f"    20 nudges moved x by {moved['x']-before['x']:.4f}m; undo returned to exactly {before['x']:.4f}m")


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
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    _click_empty_props_area(page)
    step = _keyboard_step_m(page)
    before = _pose(page, scan_i)

    for _ in range(5):
        page.keyboard.press("ArrowRight")
    after_right = _pose(page, scan_i)
    assert abs((after_right["x"] - before["x"]) - 5 * step) < 1e-6, (
        f"5x ArrowRight moved x by {after_right['x']-before['x']!r}, expected exactly 5*{step!r}"
    )
    assert after_right["y"] == before["y"], "ArrowRight changed y too"

    for _ in range(3):
        page.keyboard.press("ArrowUp")
    after_up = _pose(page, scan_i)
    assert abs((after_up["y"] - after_right["y"]) - 3 * step) < 1e-6, (
        f"3x ArrowUp moved y by {after_up['y']-after_right['y']!r}, expected exactly 3*{step!r}"
    )
    print(f"    step={step:.4f}m: 5xRight -> dx={after_right['x']-before['x']:.4f}m, "
          f"3xUp -> dy={after_up['y']-after_right['y']:.4f}m")


def test_ctrl_arrows_yaw_and_height(page):
    """Yaw pivots on the cloud's 3D centre, so x/y change while the pivot's world position does not."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    _click_empty_props_area(page)
    step = _keyboard_step_m(page)
    rot_deg = _rot_step_deg(page)
    before = _pose(page, scan_i)
    centre_before = _world_centre(page, scan_i)

    for _ in range(3):
        page.keyboard.press("Control+ArrowRight")
    after_yaw = _pose(page, scan_i)
    got_deg = (after_yaw["yaw"] - before["yaw"]) * 180 / 3.141592653589793
    assert abs(got_deg - 3 * rot_deg) < 1e-6, (
        f"3x Ctrl+ArrowRight turned yaw by {got_deg!r} deg, expected exactly 3*{rot_deg!r}"
    )
    centre_after_yaw = _world_centre(page, scan_i)
    for a, b in zip(centre_before, centre_after_yaw):
        assert abs(a - b) < 1e-6, (
            f"Ctrl+ArrowRight (yaw) moved the pivot: {centre_before} -> {centre_after_yaw}"
        )

    for _ in range(2):
        page.keyboard.press("Control+ArrowUp")
    after_z = _pose(page, scan_i)
    assert abs((after_z["dz"] - after_yaw["dz"]) - 2 * step) < 1e-6, (
        f"2x Ctrl+ArrowUp moved height by {after_z['dz']-after_yaw['dz']!r}, expected exactly 2*{step!r}"
    )

    for _ in range(4):
        page.keyboard.press("Control+ArrowLeft")
    after_yaw2 = _pose(page, scan_i)
    got_deg2 = (after_yaw2["yaw"] - after_z["yaw"]) * 180 / 3.141592653589793
    assert abs(got_deg2 - (-4 * rot_deg)) < 1e-6, (
        f"4x Ctrl+ArrowLeft turned yaw by {got_deg2!r} deg, expected exactly -4*{rot_deg!r}"
    )
    print(f"    turn step={rot_deg}deg, keyboard step={step:.4f}m: "
          f"3xCtrl+Right -> {got_deg:.3f}deg, 2xCtrl+Up -> dz={after_z['dz']-after_yaw['dz']:.4f}m, "
          f"4xCtrl+Left -> {got_deg2:.3f}deg")


def test_alt_arrows_tilt_pitch_and_roll(page):
    """Pitch and roll by key press. They pivot on the cloud's 3D centre, so x/y/dz change while the pivot's world
    position does not."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    _click_empty_props_area(page)
    rot_deg = _rot_step_deg(page)
    before = _pose(page, scan_i)
    centre_before = _world_centre(page, scan_i)

    for _ in range(4):
        page.keyboard.press("Alt+ArrowUp")
    after_pitch = _pose(page, scan_i)
    got_pitch_deg = (after_pitch["pitch"] - before["pitch"]) * 180 / 3.141592653589793
    assert abs(got_pitch_deg - 4 * rot_deg) < 1e-6, (
        f"4x Alt+ArrowUp changed pitch by {got_pitch_deg!r} deg, expected exactly 4*{rot_deg!r}"
    )
    assert after_pitch["roll"] == before["roll"], "Alt+ArrowUp (pitch) changed roll too"
    assert after_pitch["yaw"] == before["yaw"], "Alt+ArrowUp (pitch) changed yaw too"
    centre_after_pitch = _world_centre(page, scan_i)
    for a, b in zip(centre_before, centre_after_pitch):
        assert abs(a - b) < 1e-6, (
            f"Alt+ArrowUp (pitch) moved the pivot: {centre_before} -> {centre_after_pitch}"
        )

    for _ in range(2):
        page.keyboard.press("Alt+ArrowRight")
    after_roll = _pose(page, scan_i)
    got_roll_deg = (after_roll["roll"] - after_pitch["roll"]) * 180 / 3.141592653589793
    assert abs(got_roll_deg - 2 * rot_deg) < 1e-6, (
        f"2x Alt+ArrowRight changed roll by {got_roll_deg!r} deg, expected exactly 2*{rot_deg!r}"
    )
    assert after_roll["pitch"] == after_pitch["pitch"], "Alt+ArrowRight (roll) changed pitch too"
    centre_after_roll = _world_centre(page, scan_i)
    for a, b in zip(centre_before, centre_after_roll):
        assert abs(a - b) < 1e-6, (
            f"Alt+ArrowRight (roll) moved the pivot: {centre_before} -> {centre_after_roll}"
        )
    print(f"    turn step={rot_deg}deg: 4xAlt+Up -> pitch={got_pitch_deg:.3f}deg, "
          f"2xAlt+Right -> roll={got_roll_deg:.3f}deg, pivot held at {centre_before}")


def test_a_and_s_cycle_scan_list_not_wasd_move(page):
    """A/S cycle the scan list, and W and D are unbound: checks both, so an old binding still live underneath would be
    caught."""
    _goto(page)
    _select_scan_row(page, 0)
    _click_empty_props_area(page)
    n = len(page.locator("#scanlist .scan").all())
    assert n >= 2, "need at least 2 scans to test list cycling"

    start_i = page.evaluate("() => sel")
    page.keyboard.press("s")
    after_s = page.evaluate("() => sel")
    assert after_s != start_i, "'s' did not change the selection at all"

    page.keyboard.press("a")
    after_a = page.evaluate("() => sel")
    assert after_a == start_i, (
        f"'a' should undo the 's' move (previous in the list); started at {start_i}, "
        f"after s+a landed at {after_a}"
    )

    # The old scheme: W/D moved x/y. They must do NOTHING now.
    scan_i = page.evaluate("() => sel")
    before = _pose(page, scan_i)
    page.keyboard.press("w")
    page.keyboard.press("d")
    after = _pose(page, scan_i)
    assert after == before, (
        f"W/D moved the scan ({before} -> {after}) - they must be fully unbound"
    )
    print(f"    s: {start_i}->{after_s}, a: {after_s}->{after_a} (back to start), w/d confirmed no-ops")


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
    start_i = page.evaluate("() => sel")
    page.keyboard.press("s")
    after_s = page.evaluate("() => sel")
    assert after_s != start_i, "'s' must still cycle the scan list, unaffected by the Z reassignment"
    page.keyboard.press("a")
    assert page.evaluate("() => sel") == start_i, "'a' must still cycle back, unaffected by the L reassignment"

    help_text = page.locator("#hotkeyHelp").inner_text()
    for letter in "NMRLEXYZVHGCTKW":
        assert letter in help_text, f"generated Help panel does not mention {letter}: {help_text!r}"
    print("    n/m/r/l/e/x/y/z/v/w confirmed live; a/s list-cycling unaffected; Help panel lists all 15 keys")
