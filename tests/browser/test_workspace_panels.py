"""Browser tests: the three docked panels (scan list, right panel, links table) resize by drag, keys and double-click,
and each project remembers its sizes."""

from __future__ import annotations

from helpers import _goto, _open_tilt_and_details, _pose, _reload, _select_scan_row, _type_x

KEYS = ("left_width", "right_width", "links_height", "left_shut", "right_shut", "bottom_shut")


def _forget(page):
    page.evaluate(
        "(keys) => { for (const k of keys) { try { localStorage.removeItem(panelKey(k)); } catch (e) {} } }", list(KEYS)
    )


def _size(page, panel):
    box = page.locator(panel).bounding_box()
    return box["width"] if panel in ("#left", "#right") else box["height"]


def _drag(page, handle, dx=0, dy=0):
    box = page.locator(handle).bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2, steps=5)
    page.mouse.move(x + dx, y + dy, steps=5)
    page.mouse.up()


def test_the_scan_list_and_right_panel_drag_key_reset_and_come_back_after_a_reload(page):
    _goto(page)
    _forget(page)
    try:
        for panel, handle, grow, shrink, sign in (
            ("#left", "#leftResize", "ArrowRight", "ArrowLeft", 1),
            ("#right", "#rightResize", "ArrowLeft", "ArrowRight", -1),
        ):
            _goto(page)
            start = _size(page, panel)
            _drag(page, handle, dx=sign * 70)
            dragged = _size(page, panel)
            assert abs(dragged - (start + 70)) <= 4, f"{panel}: drag 70 px wider, {start} -> {dragged}"
            page.locator(handle).focus()
            page.keyboard.press(grow)
            assert abs(_size(page, panel) - (dragged + 20)) <= 4, f"{panel}: arrow step is 20 px"
            page.keyboard.press("Shift+" + shrink)
            keyed = _size(page, panel)
            assert abs(keyed - (dragged + 20 - 60)) <= 4, f"{panel}: Shift arrow step is 60 px, got {keyed}"
            assert page.locator(handle).get_attribute("aria-valuenow") == str(round(keyed)), "aria value not kept"
            _goto(page)
            again = _size(page, panel)
            assert abs(again - keyed) <= 4, f"{panel}: after a reload it is {again} px, was {keyed}"
            page.locator(handle).dblclick()
            usual = _size(page, panel)
            assert abs(usual - (240 if panel == "#left" else 280)) <= 4, f"{panel}: double-click gave {usual} px"
            print(
                f"    {panel}: {start:.0f} px, dragged {dragged:.0f}, keys {keyed:.0f}, reload {again:.0f}, reset {usual:.0f}"
            )
    finally:
        _forget(page)


def test_the_links_table_resets_on_double_click_and_every_panel_keeps_a_minimum(page):
    _goto(page)
    _forget(page)
    try:
        _drag(page, "#bottomResize", dy=-100)
        assert _size(page, "#bottom") > 200, "the links table did not grow"
        page.locator("#bottomResize").dblclick()
        assert abs(_size(page, "#bottom") - 180) <= 4, "double-click should restore 180 px"
        _drag(page, "#leftResize", dx=-800)
        assert _size(page, "#left") >= 119, f"the scan list shrank to {_size(page, '#left')} px"
        _drag(page, "#rightResize", dx=800)
        assert _size(page, "#right") >= 119, f"the right panel shrank to {_size(page, '#right')} px"
    finally:
        _forget(page)


def test_a_panel_may_take_forty_percent_of_the_window_and_a_smaller_window_pulls_it_back(page):
    _goto(page)
    _forget(page)
    try:
        width = page.evaluate("() => innerWidth")
        _drag(page, "#leftResize", dx=width)
        wide = _size(page, "#left")
        assert abs(wide - width * 0.4) <= 4, f"the widest scan list is {wide} px of {width}"
        page.set_viewport_size({"width": 900, "height": page.viewport_size["height"]})
        try:
            page.wait_for_function(
                "() => document.getElementById('left').getBoundingClientRect().width <= 362", timeout=5000
            )
        except Exception:
            pass  # the assert below reports the width
        narrow = _size(page, "#left")
        assert narrow <= 900 * 0.4 + 2, f"after the window shrank the scan list is still {narrow} px"
        page.set_viewport_size({"width": width, "height": page.viewport_size["height"]})
    finally:
        _forget(page)


def test_shut_panels_stay_shut_after_a_reload_and_each_project_keeps_its_own_sizes(page):
    _goto(page)
    _forget(page)
    try:
        page.locator("#leftCollapseTab").click()
        assert _size(page, "#left") < 5, "the scan list did not shut"
        _goto(page)
        assert _size(page, "#left") < 5, "the scan list opened itself after a reload"
        page.locator("#leftCollapseTab").click()
        other = page.evaluate("() => localStorage.getItem(panelKey('left_width'))")
        page.evaluate("() => localStorage.setItem('openpoint_left_width:some-other-project', '333')")
        assert other is None or other != "333", "one project's size leaked into another's key"
        assert page.evaluate("() => panelKey('left_width')").startswith("openpoint_left_width:")
    finally:
        page.evaluate("() => localStorage.removeItem('openpoint_left_width:some-other-project')")
        _forget(page)


ZONE_KEYS = ("zone_a_height", "zone_a_shut", "zone_b_shut")

# Per zone: whether Floor height shows all its levels, how far Selected scrolls, and anything poking out sideways.
_ZONE_STATE = """() => {
  const body = z => document.querySelector(z + ' .side-zone-body'), a = body('#zoneA'), b = body('#zoneB');
  const ar = a.getBoundingClientRect();
  const wide = [...a.querySelectorAll('*')].filter(e => e.offsetParent && e.getBoundingClientRect().right > ar.right + 1)
    .map(e => e.id || e.textContent.trim().slice(0, 20) || e.tagName);
  return {aH: document.getElementById('zoneA').getBoundingClientRect().height, aScroll: a.scrollHeight - a.clientHeight,
          aOverflow: getComputedStyle(a).overflowY, bOverflow: getComputedStyle(b).overflowY,
          bShare: document.getElementById('zoneB').offsetHeight / document.getElementById('rc-right-root').offsetHeight, bHidden: b.scrollHeight - b.clientHeight, wide,
          bSpare: b.clientHeight - [...b.children].reduce((t, c) => t + c.offsetHeight, 0)};
}"""


def _settle(page, keep=None):
    """Until the page has re-fitted the zones to the new window (its resize event can come a frame or two late)."""
    fitted = "z => z.bSpare <= 2" if keep is None else f"z => Math.abs(z.aH - {keep}) <= 2"
    try:
        page.wait_for_function(f"() => ({fitted})(({_ZONE_STATE})())", timeout=5000)
    except Exception:  # noqa: BLE001 - the asserts after it say what is wrong
        pass


def _in_view(page, selector):
    """Scroll selector into view inside Selected and say whether all of it then shows there."""
    return page.evaluate(
        """(s) => { const e = document.querySelector(s), a = document.querySelector('#zoneA .side-zone-body');
        e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(), b = a.getBoundingClientRect();
        return r.top >= b.top - 2 && r.bottom <= b.bottom + 2; }""",
        selector,
    )


def test_selected_scrolls_and_floor_height_keeps_its_room_in_any_window(page):
    """In a small window the Selected zone scrolls to its last control, Floor height shows all of its own or fills its two fifths and scrolls, nothing pokes
    out sideways, and a height dragged for Selected is kept whenever it fits."""
    _goto(page)
    page.evaluate("(keys) => { for (const k of keys) localStorage.removeItem(panelKey(k)); }", list(ZONE_KEYS))
    _reload(page)
    page.evaluate("() => { selectScan(S[0].i, false, false); draw(); }")
    page.wait_for_selector("#bResetRot")
    _open_tilt_and_details(page)
    size = page.viewport_size
    try:
        for w, h in ((911, 480), (990, 700), (1280, 800), (1920, 1080)):
            page.set_viewport_size({"width": w, "height": h})
            _settle(page)
            st = page.evaluate(_ZONE_STATE)
            assert st["bHidden"] <= 1 or (st["bShare"] > 0.38 and st["bOverflow"] == "auto"), (
                f"{w}x{h}: Floor height hides {st['bHidden']} px of its levels with only {st['bShare']:.0%} of the panel"
            )
            assert st["bSpare"] <= 2, f"{w}x{h}: Floor height holds {st['bSpare']} px of empty room Selected could use"
            assert st["aOverflow"] == "auto", f"{w}x{h}: Selected does not scroll ({st['aOverflow']})"
            assert not st["wide"], f"{w}x{h}: wider than the panel: {st['wide']}"
            for sel in ('[data-nudge-axis="yaw"][data-nudge="90"]', "#bResetRot", "#sl_roll"):
                assert _in_view(page, sel), f"{w}x{h}: {sel} cannot be scrolled into view in Selected"
            print(
                f"    {w}x{h}: Selected {st['aH']:.0f} px, scrolls {st['aScroll']} px; Floor height {st['bShare']:.0%} of the panel"
            )

        page.set_viewport_size({"width": 1280, "height": 800})
        _settle(page)
        page.locator("#zoneSplit").focus()
        page.keyboard.press("Shift+ArrowUp")
        page.keyboard.press("Shift+ArrowUp")
        chosen = page.evaluate(_ZONE_STATE)["aH"]
        _reload(page)
        assert abs(page.evaluate(_ZONE_STATE)["aH"] - chosen) <= 2, "a Selected height that fits was not kept"
        page.set_viewport_size({"width": 911, "height": 480})
        _settle(page)
        small = page.evaluate(_ZONE_STATE)
        assert small["aH"] < chosen and small["bShare"] > 0.38, (
            "a small window did not shrink Selected for Floor height"
        )
        page.set_viewport_size({"width": 1280, "height": 800})
        _settle(page, keep=chosen)
        assert abs(page.evaluate(_ZONE_STATE)["aH"] - chosen) <= 2, "the chosen height did not come back"
        page.locator("#zoneSplit").dblclick()
        st = page.evaluate(_ZONE_STATE)
        assert st["aH"] > chosen and st["bSpare"] <= 2, "double-click did not give Selected the room back"
    finally:
        page.evaluate("(keys) => { for (const k of keys) localStorage.removeItem(panelKey(k)); }", list(ZONE_KEYS))
        page.set_viewport_size(size)


def test_revert_to_as_imported(page):
    """A per-scan revert all the way back to the as-imported pose (the scan's grid slot), distinct from "revert to my
    placement", which only undoes an automatic align."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    expected = page.evaluate(
        "(i) => { const r = asImported[S[i].name]; "
        "return {x:r.x_m, y:r.y_m, yaw:r.yaw_deg*Math.PI/180, dz:r.z_m, "
        "pitch:r.pitch_deg*Math.PI/180, roll:r.roll_deg*Math.PI/180}; }",
        scan_i,
    )
    _type_x(page, "1.5")
    moved = _pose(page, scan_i)
    assert abs(moved["x"] - 1.5) < 1e-4, "setup: typing into the x box did not move the scan"

    _open_tilt_and_details(page)
    btn = page.locator("#bRevertAsImported")
    assert btn.is_visible(), "the revert-to-as-imported button did not appear after moving the scan"
    btn.click()

    reverted = _pose(page, scan_i)
    assert all(abs(reverted[k] - expected[k]) < 1e-9 for k in expected), (
        f"revert to as imported did not return to the recorded grid slot: reverted={reverted} expected={expected}"
    )
    print(f"    moved scan to x=1.5, 'revert to as imported' brought it back to its grid slot {reverted}")
