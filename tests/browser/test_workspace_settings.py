"""Browser tests: The settings panel: help, explanations and what saves."""

from __future__ import annotations

import html
import re

import check_help
from helpers import _open_settings, _reload, WORKSPACE_URL, _goto, _saved_settings, call


def test_note_toggles_hide_explanations_by_default_and_remember_state(page):
    """The notes under Move step, Floor height, Slice and Exclusions are hidden by default; each section's "?" reveals
    only its own note, and the choice survives a reload."""
    _goto(page)
    hidden_by_default = page.evaluate(
        "() => [...document.querySelectorAll('.note[data-notegroup]')].every(n => n.hidden)"
    )
    assert hidden_by_default, "at least one explanatory note is visible by default"

    page.locator('.noteToggle[data-notegroup="floorHeight"]').click()
    floor_hidden = page.evaluate("() => document.querySelector('.note[data-notegroup=\"floorHeight\"]').hidden")
    assert not floor_hidden, "clicking the Floor height '?' did not reveal its explanation"
    excl_hidden = page.evaluate("() => document.querySelector('.note[data-notegroup=\"moveStep\"]').hidden")
    assert excl_hidden, "revealing one section's note must not reveal another's"

    # Wait for scans to finish loading, as _goto does: the static .note element exists before initNoteToggles runs.
    _reload(page)
    still_open = page.evaluate("() => !document.querySelector('.note[data-notegroup=\"floorHeight\"]').hidden")
    assert still_open, "the open/closed choice did not survive a reload"
    print("    notes hidden by default; Floor height's '?' reveals only its own note; state survives reload")


def test_settings_explanations_moved_to_hover_and_the_help_menu(page):
    """Settings explanations are hover titles on their controls, with one Help entry per setting under "Settings,
    explained"."""
    _goto(page)
    page.locator('.menubtn[data-menu="menuSettings"]').click()
    settings_text = page.locator('[data-menu-modal="menuSettings"]').text_content()
    assert "Off by default in the pipeline's own code" not in settings_text, (
        "the Search voxel explanation is still sitting permanently visible in Settings"
    )
    assert "Only applies to" not in settings_text, (
        "the Detector voting explanation is still sitting permanently visible in Settings"
    )

    voxel_title = page.locator("#searchVoxel").get_attribute("title")
    assert voxel_title and "find starting positions" in voxel_title, (
        f"Search voxel's explanation did not move to a hover title: {voxel_title!r}"
    )
    vote_title = page.locator("#cbDetectorVote").locator("xpath=ancestor::*[@title][1]").get_attribute("title")
    assert vote_title and "Run from my alignment" in vote_title, (
        f"Detector voting's explanation did not move to a hover title: {vote_title!r}"
    )
    # Settings is a modal with a full-page overlay: close it first or the overlay takes the click below.
    page.keyboard.press("Escape")
    assert not page.locator('[data-menu-modal="menuSettings"]').is_visible(), "Escape did not close the Settings modal"
    page.locator('.menubtn[data-menu="menuHelp"]').click()
    help_text = page.locator('[data-menu-modal="menuHelp"]').text_content()
    # text_content() returns the raw heading text, not the CSS-uppercased version.
    assert "Settings, explained" in help_text, "Help does not have a Settings section"
    # Help entries are more detailed than the hover titles, so check what each entry states, not the title's wording.
    assert "Search voxel (automatic align)" in help_text and "candidate GENERATION" in help_text
    assert "Detector voting" in help_text and "Run from my alignment" in help_text
    assert "Interface text size" in help_text
    # One entry per real Settings-modal control, independently anchored.
    for anchor in (
        "resources",
        "levelTilt",
        "rangeLimit",
        "searchVoxel",
        "cbDetectorVote",
        "strayRemoval",
        "themeSelect",
        "textSize",
    ):
        assert page.locator(f"#help-{anchor}").count() == 1, f"Help has no entry for {anchor!r}"
    print(
        "    Settings modal no longer shows permanent explanation paragraphs; the same text is on "
        "each control's hover title and Help's 'Settings, explained' tab has one entry per setting"
    )


def test_settings_help_link_opens_help_at_that_settings_own_entry(page):
    """A setting's "?" opens Help on the "Settings, explained" tab, scrolled to that setting's entry. Checked on
    Detector voting, which is on a different Settings tab from the default."""
    _goto(page)
    _open_settings(page, "Aligning")
    assert not page.locator('[data-menu-modal="menuHelp"]').is_visible(), (
        "Help is already open before the '?' is clicked"
    )

    page.locator('[data-setting="cbDetectorVote"] .mc-help-link').click()

    settings_panel = page.locator('[data-menu-modal="menuSettings"]')
    help_panel = page.locator('[data-menu-modal="menuHelp"]')
    assert not settings_panel.is_visible(), "clicking a setting's '?' should close Settings, not stack it under Help"
    assert help_panel.is_visible(), "Help did not open when a setting's '?' was clicked"

    entry = page.locator("#help-cbDetectorVote")
    assert entry.is_visible(), "Help opened but not on the Settings-explained tab (or not scrolled to it)"
    assert "Detector voting" in entry.inner_text() and "Run from my alignment" in entry.inner_text()
    box = entry.bounding_box()
    viewport = page.viewport_size
    assert box and 0 <= box["y"] <= viewport["height"], (
        f"Help opened at the right entry but did not actually scroll it into view: y={box}"
    )
    print("    Detector voting's '?' (Aligning tab) opened Help on Settings-explained, scrolled to its own entry")


def test_every_help_entry_is_shown_and_a_menus_help_link_opens_its_entry(page):
    """Help shows every entry helpText.js has (heading and text), and the "?" beside a View menu switch and a Run menu
    command opens Help at that entry's own text."""
    _goto(page)
    entries, settings = check_help.help_entries()
    page.locator('.menubtn[data-menu="menuHelp"]').click()
    shown = " ".join(page.locator('[data-menu-modal="menuHelp"]').text_content().split())
    plain = lambda h: " ".join(html.unescape(re.sub(r"<[^>]+>", "", h)).split())[:60]  # noqa: E731
    wanted = [(name, plain(e["html"])) for name, e in entries.items()]
    wanted += [(s["heading"], plain(s["html"])) for s in settings]
    missing = [name for name, text in wanted if plain(name) not in shown or text not in shown]
    assert not missing, f"Help does not show these entries from helpText.js: {missing}"
    page.keyboard.press("Escape")

    for menu, anchor, words in (("menuView", "cbLiveFit", "Live fit"), ("menuRun", "heldBack", "held-back")):
        page.locator(f'.menubtn[data-menu="{menu}"]').click()
        page.locator(f'[data-setting="{anchor}"] .mc-help-link').click()
        entry = page.locator(f"#help-{anchor}")
        assert page.locator('[data-menu-modal="menuHelp"]').is_visible(), f"the '?' in {menu} did not open Help"
        assert entry.is_visible() and words.lower() in entry.inner_text().lower(), (
            f"the '?' in {menu} opened Help, but not at its {anchor} entry"
        )
        assert not page.locator(f"#{menu}").is_visible(), f"{menu} stayed open over Help"
        page.keyboard.press("Escape")
    print(f"    Help shows all {len(wanted)} entries; the View and Run menus' '?' open their own entries")


def test_exclusions_and_removals_list_apart_and_the_export_setting_saves_with_its_help(page, project_file):
    """An exclude region and a review removal each show in their own list; the export setting has hover text, saves to
    the project, survives a reload, and its "?" opens its Help entry."""
    # The page autosaves settled changes, so the two made-up regions can reach the file: project_file puts it back.
    _goto(page)
    page.evaluate("""() => {
        const s = S[0], box = {scan: s.name, points: [], centroid: [0, 0, 0], extent: [0.5, 0.5, 0.5], n_points: 3};
        exclusions.push(Object.assign({id: 'test-region'}, box), Object.assign({id: 'test-removal', source: 'review'}, box));
        renderAll();
    }""")
    page.wait_for_function("() => document.querySelectorAll('#removalsList .projectRow').length === 1")
    assert page.locator("#exclusionsList .projectRow").count() == 1, (
        "the exclusions list did not hold exactly the region"
    )

    settings_url = f"{WORKSPACE_URL}/api/settings"
    _open_settings(page, "Exporting")
    setting = page.locator('[data-setting="cbExportKeepsExcluded"]')
    assert "still exported" in (setting.get_attribute("title") or ""), "the setting has no hover description"
    box = page.locator("#cbExportKeepsExcluded")
    assert box.is_checked(), "keeping exclude-region points in the export must be the default"
    try:
        with page.expect_response(lambda r: r.url == settings_url and r.request.method == "POST"):
            box.click()
        assert call(settings_url, "GET", timeout=10).get("export_keeps_excluded") is False, (
            "unticking did not reach the project"
        )
        _goto(page)
        _open_settings(page, "Exporting")
        assert not page.locator("#cbExportKeepsExcluded").is_checked(), "the setting did not survive a reload"
        page.locator('[data-setting="cbExportKeepsExcluded"] .mc-help-link').click()
        entry = page.locator("#help-cbExportKeepsExcluded")
        assert entry.is_visible() and "thick band" in entry.inner_text(), (
            "the '?' did not open this setting's Help entry"
        )
    finally:
        project_file.put_back(page)
        _goto(page)
        _open_settings(page, "Exporting")
        if not page.locator("#cbExportKeepsExcluded").is_checked():
            with page.expect_response(lambda r: r.url == settings_url and r.request.method == "POST"):
                page.locator("#cbExportKeepsExcluded").click()
    assert page.evaluate("() => !exclusions.some(e => e.id.startsWith('test-'))"), "the made-up regions stayed"
    print("    region and removal listed apart; export setting: hover text, saved, survived reload, Help entry")


def test_settings_by_stage_save_reload_and_reach_the_server(page):
    """Settings are grouped by pipeline stage, and the levelling limit, range limit and stray-point removal persist per
    project and reach the server. Defaults are put back afterwards.

    The stages are separate tab panels; text_content() confirms all three exist at once, since inactive panels are
    display:none. Controls on a tab are only used after that tab is clicked active."""
    _goto(page)
    page.locator('.menubtn[data-menu="menuSettings"]').click()
    text = page.locator('[data-menu-modal="menuSettings"]').text_content().lower()
    for heading in ("preparing scans", "aligning", "exporting"):
        assert heading in text, f"the Settings modal has no {heading!r} tab"

    def saved_settings(**want) -> dict:
        return _saved_settings(page, **want)

    page.locator('button[role="tab"]:has-text("Preparing scans")').click()
    # Never leave the levelling limit changed across a project reopen: that rebuilds every preview.
    try:
        page.select_option("#levelTilt", "3")
        assert saved_settings(level_tilt_deg=3).get("level_tilt_deg") == 3, (
            "the levelling limit did not reach the server"
        )
        assert page.evaluate("async () => { await loadSettingsAndWireSave(); return $('levelTilt').value; }") == "3", (
            "the saved levelling limit was not read back into the menu"
        )
    finally:
        page.select_option("#levelTilt", "15")
        assert saved_settings(level_tilt_deg=15).get("level_tilt_deg") == 15, "the levelling limit was not put back"
    # Wall search: the same rule.
    try:
        page.select_option("#wallSearch", "thorough")
        assert saved_settings(wall_search="thorough").get("wall_search") == "thorough", (
            "Wall search did not reach the server"
        )
        assert (
            page.evaluate("async () => { await loadSettingsAndWireSave(); return $('wallSearch').value; }")
            == "thorough"
        ), "the saved Wall search was not read back into the menu"
    finally:
        page.select_option("#wallSearch", "standard")
        assert saved_settings(wall_search="standard").get("wall_search") == "standard", "Wall search was not put back"

    # Furniture out of the walls: on by default; the choice is saved, read back, and put back.
    assert page.locator("#cbDropFurniture").is_checked(), "leaving furniture out of the walls should be on by default"
    try:
        page.locator("#cbDropFurniture").uncheck()
        assert saved_settings(drop_furniture_walls=False).get("drop_furniture_walls") is False, (
            "the furniture choice did not reach the server"
        )
        assert not page.evaluate(
            "async () => { await loadSettingsAndWireSave(); return $('cbDropFurniture').checked; }"
        ), "the saved furniture choice was not read back into the checkbox"
    finally:
        page.locator("#cbDropFurniture").check()
        assert saved_settings(drop_furniture_walls=True).get("drop_furniture_walls") is True, (
            "furniture choice not put back"
        )

    page.select_option("#rangeLimit", "6")
    page.locator('button[role="tab"]:has-text("Exporting")').click()
    page.select_option("#strayRemoval", "2.0")
    saved = saved_settings(range_limit_m="6", stray_std_ratio="2.0")
    assert str(saved.get("range_limit_m")) == "6" and str(saved.get("stray_std_ratio")) == "2.0", saved
    try:
        _goto(page)
        _open_settings(page, "Preparing scans")
        assert page.locator("#rangeLimit").input_value() == "6" and page.locator("#levelTilt").input_value() == "15", (
            "the settings did not come back after a reload"
        )
        page.locator('button[role="tab"]:has-text("Exporting")').click()
        assert page.locator("#strayRemoval").input_value() == "2.0", "the settings did not come back after a reload"
    finally:
        page.select_option("#strayRemoval", "")  # already on the Exporting tab
        page.locator('button[role="tab"]:has-text("Preparing scans")').click()
        page.select_option("#rangeLimit", "")
        saved_settings(range_limit_m="", stray_std_ratio="")
    print(
        "    three settings saved and reached the server, two survived a reload, the levelling limit was read back, defaults restored"
    )
