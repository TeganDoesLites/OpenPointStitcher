"""Browser tests: personal preferences stay after a reload and in another browser, and can be reset."""

from __future__ import annotations

from helpers import WORKSPACE_URL, _goto, _open_settings, _reload, call

SLIDERS = {"pointSize": "31", "opacity": "80", "gridOpacity": "40", "outOfClipOpacity": "20", "granularity": "700",
           "rotGranularity": "4"}  # fmt: skip
SWITCHES = ["cbGrid", "cbLink", "cbBoxes", "cbWallAll", "cbLiveFit", "cbCol"]

READ = """(ids) => Object.fromEntries(ids.map(id => [id, $(id).type === 'checkbox' ? $(id).checked : $(id).value]))"""


def _saved(page, key, want):
    """Wait until the server holds want for key (saves are a moment behind the control)."""
    page.wait_for_function(
        "async ([k, v]) => (await (await fetch('/api/preferences')).json()).view[k] === v", arg=[key, want]
    )


def _change_everything(page):
    page.evaluate(
        """([sliders, switches]) => {
        for (const id in sliders) { $(id).value = sliders[id]; $(id).dispatchEvent(new Event('input', {bubbles: true})); }
        for (const id of switches) $(id).click(); }""",
        [SLIDERS, SWITCHES],
    )
    return page.evaluate(READ, [*SLIDERS, *SWITCHES])


def test_view_choices_stay_after_a_reload_and_in_another_browser(page):
    _goto(page)
    ids = [*SLIDERS, *SWITCHES]
    first = page.evaluate(READ, ids)
    chosen = _change_everything(page)
    assert all(chosen[i] != first[i] for i in ids), (first, chosen)
    _reload(page)  # at once: the last changes are still on their way to the server
    assert page.evaluate(READ, ids) == chosen
    assert page.locator("#ptSizeLab").text_content() == "3.1 px"
    _saved(page, "openpoint_view_pointSize", "31")
    _saved(page, "openpoint_view_cbCol", "1" if chosen["cbCol"] else "0")
    other = page.context.browser.new_context()  # nothing in common with the first but the server
    try:
        second = other.new_page()
        _goto(second)
        assert second.evaluate(READ, ids) == chosen
    finally:
        other.close()


def test_what_the_browser_held_is_carried_over_once(page):
    """Before 0.73.0 the browser kept them. A server with no file takes them; one with a file wins."""
    page.route(
        "**/?project=*",
        lambda r: r.fulfill(response=(got := r.fetch()), body=got.text().replace("savedPreferences={}", "savedPreferences=null")),
    )  # fmt: skip
    page.add_init_script(
        "localStorage.setItem('openpoint_theme', 'solarized'); localStorage.setItem('nomad_text_size', '2');"
    )
    _goto(page)
    assert page.evaluate("() => [document.documentElement.dataset.theme, $('textSize').value]") == ["solarized", "2"]
    _saved(page, "openpoint_theme", "solarized")
    call(WORKSPACE_URL, "POST", "/api/preferences", {"view": {"openpoint_theme": "light"}})
    _reload(page)
    assert page.evaluate("() => document.documentElement.dataset.theme") == "light"


def test_review_and_short_looks_are_not_kept(page):
    """Review's own True colour is put back on Done, and Compare is a look at one moment."""
    _goto(page)
    page.evaluate("() => $('cbCompareOriginal').click()")
    page.evaluate("() => enterReview(S[0].i)")
    page.evaluate("() => $('cbCol').click()")
    page.evaluate("() => exitReview()")
    page.wait_for_timeout(500)
    view = call(WORKSPACE_URL, "GET", "/api/preferences")["view"]
    assert "openpoint_view_cbCol" not in view, view
    _reload(page)
    assert not page.evaluate("() => $('cbCompareOriginal').checked")


def test_the_view_menu_has_the_point_size_slider(page):
    _goto(page)
    page.locator('.menubtn[data-menu="menuView"]').click()
    thumb = page.locator("#mPointSize [role=slider]")
    assert thumb.is_visible()
    thumb.focus()
    for _ in range(6):
        page.keyboard.press("ArrowRight")
    assert page.evaluate("() => $('pointSize').value") == "20"
    assert page.locator("#mPtSizeLab").text_content() == page.locator("#ptSizeLab").text_content() == "2.0 px"
    page.keyboard.press("Escape")
    page.locator("#displayToggle").click()  # the same setting, so the other slider follows
    page.evaluate("() => { $('pointSize').value = 40; $('pointSize').oninput(); }")
    page.wait_for_function("() => document.querySelector('#mPointSize [role=slider]').getAttribute('aria-valuenow') === '40'")  # fmt: skip


def test_reset_to_defaults_and_settings_for_new_projects(page):
    _goto(page)
    ids = [*SLIDERS, *SWITCHES]
    first = page.evaluate(READ, ids)
    _change_everything(page)
    _open_settings(page)
    page.locator("#btnNewProjectSettings").click()
    page.wait_for_function(
        "async () => (await (await fetch('/api/preferences')).json()).new_projects.search_voxel !== undefined"
    )
    page.on("dialog", lambda d: d.accept())
    with page.expect_navigation():
        page.locator("#btnResetPreferences").click()
    page.wait_for_function("() => window.workspaceReady && S.length")
    assert page.evaluate(READ, ids) == first
    got = call(WORKSPACE_URL, "GET", "/api/preferences")
    assert got["new_projects"] == {}
    assert not [k for k in got["view"] if k.startswith("openpoint_view_")], got
