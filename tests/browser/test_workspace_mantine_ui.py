"""Browser tests: the right sidebar's two zones, the File/Edit/View/Settings/Help items, the Release notes,
Terms, Licences and Report a bug windows, and the Appearance switches."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from helpers import _goto, _menu_item, _open_settings, _reload

ZONE_KEYS = ("zone_a_height", "zone_a_shut", "zone_b_shut")


def _forget_zones(page):
    page.evaluate(
        "(keys) => { for (const k of keys) { try { localStorage.removeItem(panelKey(k)); } catch (e) {} } }",
        list(ZONE_KEYS),
    )


def test_sidebar_zones_resize_hide_restore_and_are_remembered(page):
    """Zone A (Selected) and zone B (Steps and messages): the grab bar between them drags zone A's height, each title
    bar's button hides its zone down to the title and brings it back, and both survive a reload."""
    _goto(page)
    _forget_zones(page)
    _reload(page)
    try:
        a, b = page.locator("#zoneA"), page.locator("#zoneB")
        assert a.is_visible() and b.is_visible(), "the right sidebar does not show both zones"
        h0 = a.bounding_box()["height"]
        box = page.locator("#zoneSplit").bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x, y - 60, steps=8)
        page.mouse.up()
        h1 = a.bounding_box()["height"]
        assert h1 < h0 - 40, f"dragging the grab bar up 60 px did not shrink zone A: {h0} -> {h1}"

        page.locator("#zoneAToggle").click()
        assert page.locator("#zoneA").get_attribute("data-hidden") is not None, "zone A did not hide"
        assert not page.locator("#zoneA .side-zone-body").is_visible(), "a hidden zone still shows its body"
        assert page.locator("#zoneB .side-zone-body").is_visible(), "hiding zone A hid zone B too"
        page.locator("#zoneBToggle").click()
        assert page.locator("#zoneB").get_attribute("data-hidden") is not None, "zone B did not hide"
        assert page.locator("#zoneAToggle").is_visible() and page.locator("#zoneBToggle").is_visible(), (
            "with both zones hidden, a title bar's button to bring it back is gone"
        )

        _reload(page)
        assert page.locator("#zoneA").get_attribute("data-hidden") is not None, "zone A's hidden state was forgotten"
        assert page.locator("#zoneB").get_attribute("data-hidden") is not None, "zone B's hidden state was forgotten"
        page.locator("#zoneAToggle").click()
        page.locator("#zoneBToggle").click()
        assert page.locator("#zoneA .side-zone-body").is_visible(), "zone A did not come back"
        assert page.locator("#zoneB .side-zone-body").is_visible(), "zone B did not come back"
        h2 = page.locator("#zoneA").bounding_box()["height"]
        assert abs(h2 - h1) <= 3, f"zone A's dragged height was not remembered: {h1} then {h2}"
    finally:
        _forget_zones(page)
        _reload(page)
    print(f"    zone A {h0:.0f} -> {h1:.0f} px by drag; both zones hide, survive a reload, and come back")


def test_new_menu_items_do_what_they_say(page):
    """Settings menu items open Settings at their tab; View > Fit everything in view and View > Appearance work;
    Settings > Units changes the measuring unit."""
    _goto(page)
    for item, tab in (
        ("mPreferences", "resources"),
        ("mImportDefaults", "prepare"),
        ("mExportDefaults", "export"),
        ("mUnits", "units"),
        ("mAppearance", "appearance"),
    ):
        _menu_item(page, item)
        active = page.locator('[data-menu-modal="menuSettings"] button[role="tab"][aria-selected="true"]')
        assert active.get_attribute("id").endswith(f"-tab-{tab}"), f"{item} opened Settings on the wrong tab"
        page.keyboard.press("Escape")

    keep = page.evaluate("() => localStorage.getItem('openpoint_measure_unit')")
    try:
        _menu_item(page, "mUnits")
        page.select_option("#unitSelect", "ft")
        assert page.evaluate("() => localStorage.getItem('openpoint_measure_unit')") == "ft", "the unit was not kept"
        page.keyboard.press("Escape")
    finally:
        page.evaluate(
            "(u) => u === null ? localStorage.removeItem('openpoint_measure_unit') "
            ": localStorage.setItem('openpoint_measure_unit', u)",
            keep,
        )

    page.evaluate("() => { cam.s *= 8; draw(); }")
    zoomed = page.evaluate("() => cam.s")
    _menu_item(page, "mFitAll")
    assert page.evaluate("() => cam.s") < zoomed, "View > Fit everything in view did not zoom back out"
    print("    Settings items open their tabs, Units saves, Fit everything in view zooms out")


def test_release_notes_and_terms_have_windows_of_their_own(page):
    """Help > Release notes and Help > Terms and conditions each open their own window, not the Help window."""
    _goto(page)
    for item, marker, words in (
        ("mReleaseNotes", "releaseNotes", "All notable changes"),
        ("mTerms", "terms", "no warranty"),
    ):
        _menu_item(page, item)
        window = page.locator(f'[data-menu-modal="{marker}"]')
        window.get_by_text(words).first.wait_for(state="visible", timeout=10_000)
        assert not page.locator('[data-menu-modal="menuHelp"]').is_visible(), f"{item} opened the Help window too"
        page.keyboard.press("Escape")
        assert not window.is_visible(), f"Escape did not close {marker}"
    assert page.locator('[data-help-topic="release-notes"]').count() == 0, "Help still lists the release notes"
    print("    release notes and terms each open in their own window")


def test_licences_window_shows_our_licence_and_what_we_use(page):
    """Help > Licences: the program's AGPL licence, THIRD_PARTY_LICENSES.md and every package built into the page with
    its own licence text."""
    _goto(page)
    _menu_item(page, "mLicences")
    window = page.locator('[data-menu-modal="licences"]')
    assert window.is_visible(), "Help > Licences did not open"
    body = page.locator("[data-licence-current]")
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in body.inner_text(), "the program's licence is not shown"
    page.locator('[data-licence-page="third-party"]').click()
    text = body.inner_text()
    assert "Open3D" in text and "Mantine" in text and "Oami" in text, "THIRD_PARTY_LICENSES.md is not shown"
    page.locator('[data-licence-page="page-packages"]').click()
    n = page.locator("[data-package]").count()
    assert n >= 50, f"only {n} packages listed"
    react = page.locator('[data-package="react"]')
    react.locator("summary").click()
    assert "Permission is hereby granted" in react.inner_text(), "react's MIT licence text is not shown"
    page.keyboard.press("Escape")
    print(f"    AGPL, third-party list and {n} packages with their licence texts")


def test_report_a_bug_builds_a_github_link_and_sends_nothing(page):
    """Help > Report a bug: the link opens a new issue on the project's GitHub page with the title, the text, the
    version and the browser filled in, in a new tab; a very long text is shortened with a note. Never followed."""
    _goto(page)
    sent = []
    page.on("request", lambda r: sent.append(r.url) if "github.com" in r.url else None)
    _menu_item(page, "mBugReport")
    assert page.locator('[data-menu-modal="bugReport"]').is_visible(), "Help > Report a bug did not open"
    page.locator("#bugTitle").fill("Plan view goes blank")
    page.locator("#bugText").fill("Pressed Undo & the view went blank.")
    link = page.locator("#bugOpenGitHub")
    url = urlparse(link.get_attribute("href"))
    q = parse_qs(url.query)
    assert (url.scheme, url.netloc, url.path) == (
        "https",
        "github.com",
        "/TeganDoesLites/OpenPointStitcher/issues/new",
    ), url
    assert q["title"] == ["Plan view goes blank"], q
    body = q["body"][0]
    version = page.evaluate("() => (window.BUILD_INFO || {}).version")
    assert body.startswith("Pressed Undo & the view went blank.") and f"OpenPointStitcher {version}" in body, body
    assert link.get_attribute("target") == "_blank", "the link does not open in the person's own browser tab"
    assert "/projects" not in body and ".pts" not in body, "the report carries a path or a scan name"

    page.locator("#bugText").fill("x" * 20000)
    long_url = page.locator("#bugOpenGitHub").get_attribute("href")
    assert len(long_url) <= 7000, f"a long report makes a {len(long_url)}-character link"
    assert page.locator("#bugTooLong").is_visible(), "no note that the text was too long for the link"
    assert page.locator("#bugCopy").is_visible(), "no Copy report text for people offline"
    assert not sent, f"the window made a request to GitHub: {sent}"
    page.keyboard.press("Escape")
    print("    prefilled GitHub link checked, long text shortened with a note, nothing sent")


def test_software_update_shows_the_version_and_checks_nothing_by_itself(page):
    """Help > Software update: this copy's version, a link to the versions on GitHub that opens in a new tab, and the
    launcher's update command for this computer. Opening the window makes no request outside the workspace."""
    _goto(page)
    sent = []
    page.on("request", lambda r: sent.append(r.url) if "github" in r.url else None)
    _menu_item(page, "mSoftwareUpdate")
    assert page.locator('[data-menu-modal="softwareUpdate"]').is_visible(), "Help > Software update did not open"
    version = page.evaluate("() => (window.BUILD_INFO || {}).version")
    assert version in page.locator("#updateVersion").inner_text(), "the window does not show this copy's version"
    link = page.locator("#updateOpenGitHub")
    assert link.get_attribute("href") == "https://github.com/TeganDoesLites/OpenPointStitcher/blob/main/CHANGELOG.md"
    assert link.get_attribute("target") == "_blank", "the link does not open in the person's own browser tab"
    windows = page.evaluate("() => navigator.userAgent.includes('Windows')")
    want = ".\\stitch.ps1 update" if windows else "./stitch.sh update"
    assert page.locator("#updateCommand").inner_text() == want
    assert not sent, f"the window made a request to GitHub: {sent}"
    page.keyboard.press("Escape")


def test_contrast_and_colour_blind_switches_change_the_look_not_the_data(page):
    """Settings > Appearance > Higher contrast strengthens borders; Colour-blind mode swaps the good/warn/bad colours
    for the Okabe-Ito ones, in the panels and on the view, and gives weak and bad match lines a dash. Both are
    remembered; neither touches the scans."""
    _goto(page)
    var = "(n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim().toLowerCase()"
    before = page.evaluate("() => JSON.stringify(S.map(s => [s.x, s.y, s.yaw, s.col]))")
    try:
        _open_settings(page, "Appearance")
        line0, good0 = page.evaluate(var, "--line"), page.evaluate(var, "--good")
        page.locator("#cbContrast").check()
        assert page.evaluate("() => document.documentElement.dataset.contrast") is not None, "contrast was not applied"
        assert page.evaluate(var, "--line") != line0, "Higher contrast did not change the border colour"
        page.locator("#cbColourBlind").check()
        assert page.evaluate(var, "--good") == "#56b4e9" != good0.lower(), "colour-blind mode kept the good colour"
        assert page.evaluate(var, "--bad") == "#d55e00", "colour-blind mode kept the problem colour"
        assert page.evaluate("() => deviationColor(0)") == [86, 180, 233], "the view's heatmap colours did not change"
        dashes = page.evaluate("""() => { const seen = []; const real = cx.setLineDash.bind(cx);
            cx.setLineDash = (d) => { seen.push(d.join(',')); real(d); };
            const keep = LINKS.slice(); LINKS.length = 0;
            LINKS.push({a: 0, b: 1, on: true, state: 'weak'}, {a: 0, b: 1, on: true, state: 'bad'});
            try { links(); } finally { LINKS.length = 0; LINKS.push(...keep); cx.setLineDash = real; }
            return seen; }""")
        assert "9,4" in dashes and "3,3" in dashes, (
            f"weak and bad match lines have no line style of their own: {dashes}"
        )
        page.keyboard.press("Escape")
        _reload(page)
        assert page.evaluate("() => document.documentElement.dataset.cvd") is not None, (
            "colour-blind mode was forgotten"
        )
        assert page.evaluate("() => document.documentElement.dataset.contrast") is not None, "contrast was forgotten"
        assert page.evaluate("() => JSON.stringify(S.map(s => [s.x, s.y, s.yaw, s.col]))") == before, (
            "a display switch changed the scans"
        )
    finally:
        page.evaluate(
            "() => { localStorage.removeItem('openpoint_contrast'); localStorage.removeItem('openpoint_colour_blind'); }"
        )
        _reload(page)
    assert page.evaluate("() => document.documentElement.dataset.cvd") is None
    print(
        "    contrast and colour-blind mode applied (panels, heatmap, dashed weak/bad lines), remembered, scans untouched"
    )
