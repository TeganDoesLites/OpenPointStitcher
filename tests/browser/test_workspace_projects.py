"""Browser tests: Start screen, bookmarked project URLs, opening and switching projects, importing scans."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import urllib.parse
from functools import partial

import pytest
from playwright.sync_api import Error as PlaywrightError, TimeoutError as PlaywrightTimeoutError

from helpers import WORKSPACE_PROJECT, WORKSPACE_URL, LOAD_TIMEOUT_MS, PROJECT_DIR, _goto, _wait_previews, call


def test_bookmarked_project_url_opens_that_project(page):
    """A ?project=<name> bookmark opens the workspace with that project, not a raw JSON error: the server routes on the
    path without its query string. Uses whichever project tools/qa.py opened."""
    active = call(f"{WORKSPACE_URL}/api/projects", "GET", timeout=10).get("active")
    assert active, "no project is open server-side - nothing real to bookmark against"

    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(
        f"{WORKSPACE_URL}/?project={urllib.parse.quote(active)}", wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS
    )
    _wait_previews(page)
    gate_visible = page.evaluate("() => getComputedStyle($('projectGate')).display !== 'none'")
    assert not gate_visible, "the picker is still showing - the bookmark URL did not open the workspace"
    assert page.title() == f"{active} · OpenPointStitcher", f"tab title {page.title()!r} does not name {active!r}"
    corner = page.locator("#topbarTitle")
    assert corner.inner_text() == "OpenPointStitcher", (
        f"top-left corner reads {corner.inner_text()!r}, not the app name"
    )
    one_line = page.evaluate(
        "() => { const e = $('topbarTitle'); return e.getClientRects().length === 1 && e.getBoundingClientRect().height < 2 * parseFloat(getComputedStyle(e).fontSize); }"
    )
    assert one_line, "the app name in the top-left corner wraps onto more than one line"
    real_errors = [e for e in errors if not e.startswith("Failed to load resource")]
    assert not real_errors, f"console error(s) loading a bookmarked project URL: {real_errors}"
    print(f"    /?project={active!r} opened the workspace directly, no picker, no console errors")


def test_bookmarked_url_for_missing_project_shows_readable_message(page):
    """A ?project= naming a project that does not exist lands on the start screen with a readable message, and never
    falls back to whatever else is open."""
    missing_name = "Definitely Not A Real Project " + str(int(time.time()))
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(
        f"{WORKSPACE_URL}/?project={urllib.parse.quote(missing_name)}",
        wait_until="domcontentloaded",
        timeout=LOAD_TIMEOUT_MS,
    )
    page.wait_for_function(
        "() => getComputedStyle($('projectGate')).display !== 'none'",
        timeout=LOAD_TIMEOUT_MS,
    )
    body_text = page.evaluate("() => document.body.innerText")
    assert '{"error"' not in body_text, f"the page body looks like raw JSON, not the picker: {body_text[:200]!r}"
    error_text = page.locator("#gateError").inner_text()
    assert missing_name in error_text, (
        f"#gateError reads {error_text!r}, expected it to name the missing project {missing_name!r}"
    )
    gate_visible = page.evaluate("() => getComputedStyle($('projectGate')).display !== 'none'")
    assert gate_visible, "the picker should be showing after a failed bookmark, and is not"
    assert page.title() == "OpenPointStitcher", f"with no project open the tab title is {page.title()!r}"
    real_errors = [e for e in errors if not e.startswith("Failed to load resource")]
    assert not real_errors, f"console error(s) on a missing-project bookmark URL: {real_errors}"
    print("    /?project=<missing> landed on the picker with a readable message, not raw JSON")


def test_start_screen_no_silent_resume_and_actions_present(page):
    """A bare load with no ?project= shows the start screen with real, clickable actions, never silently resuming the
    server's open project."""
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(WORKSPACE_URL, wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS)
    page.wait_for_function(
        "() => getComputedStyle($('projectGate')).display !== 'none'",
        timeout=LOAD_TIMEOUT_MS,
    )
    app_open = page.evaluate("() => $('app').classList.contains('open')")
    assert not app_open, "a bare load opened a project directly - silent resume is back"
    assert "?project=" not in page.url, f"bare load somehow carries a project in the URL: {page.url}"

    # Continue and Open existing always show here: tools/qa.py opened the QA project once before this suite, so it has
    # a last_opened.
    continue_btn = page.locator("#startContinue")
    assert continue_btn.is_visible(), "Continue-with-X did not show even though a project was just opened"
    assert WORKSPACE_PROJECT in continue_btn.inner_text(), (
        f"Continue button reads {continue_btn.inner_text()!r}, expected it to name {WORKSPACE_PROJECT!r}"
    )
    assert page.locator("#startOpenExisting").is_visible()
    assert page.locator("#startNewProject").is_visible()
    loaded = "['startSplash','startTitle'].every(i => document.getElementById(i).naturalWidth > 0)"
    page.wait_for_function(loaded, timeout=10_000)
    page.select_option("#startTitleStyle", "3")
    page.reload()
    page.wait_for_function(loaded, timeout=10_000)
    assert page.locator("#startTitleStyle").input_value() == "3", "the chosen title style did not survive a reload"
    assert page.locator("#startTitle").get_attribute("src") == "/start-title-3.webp"
    page.select_option("#startTitleStyle", "1")

    real_errors = [e for e in errors if not e.startswith("Failed to load resource")]
    assert not real_errors, f"console error(s) on the start screen: {real_errors}"
    print(f"    bare load: start screen shown, no silent resume, Continue names {WORKSPACE_PROJECT!r}")


def _serve_page(body, route):
    route.fulfill(body=body, content_type="text/html")


def test_start_screen_shows_when_the_copy_was_built(browser):
    """The build date and UTC time sit by the version: the recorded time whatever the computer's time zone, and a plain
    sentence when none was recorded."""
    info = call(f"{WORKSPACE_URL}/api/version", "GET", timeout=10)
    cases = [
        ("2026-03-09T23:05:41Z", "built 2026-03-09 23:05 UTC"),
        ("unknown", "build time not recorded"),
        ("unknown (not a built image)", "build time not recorded"),
    ]
    context = browser.new_context(timezone_id="Pacific/Auckland", viewport={"width": 1000, "height": 700})
    try:
        page = context.new_page()
        html = context.request.get(WORKSPACE_URL).text()
        served = f'"build_time": {json.dumps(info["build_time"])}'
        assert served in html, "the page does not carry the server's build time"
        for stamp, expected in cases:
            body = html.replace(served, f'"build_time": {json.dumps(stamp)}', 1)
            page.route(f"{WORKSPACE_URL}/", partial(_serve_page, body))
            page.goto(f"{WORKSPACE_URL}/", wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS)
            built = page.locator("#startBuilt")
            built.wait_for(state="visible", timeout=LOAD_TIMEOUT_MS)
            assert built.inner_text() == expected
            assert page.locator("#startVersion").inner_text() == f"v{info['version']}"
            page.unroute(f"{WORKSPACE_URL}/")
        lines = built.evaluate(
            "e => Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight))"
        )
        assert lines == 1, f"the build time wraps onto {lines} lines"
    finally:
        context.close()


def test_start_new_project_overlay_opens_and_cancels(page):
    """Start a new project opens the overlay; an empty name is refused inside it; Cancel and Escape close it without
    creating anything."""
    page.goto(WORKSPACE_URL, wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS)
    page.wait_for_function("() => getComputedStyle($('projectGate')).display !== 'none'", timeout=LOAD_TIMEOUT_MS)
    before = len(call(f"{WORKSPACE_URL}/api/projects", "GET", timeout=10)["projects"])
    page.locator("#startNewProject").click()
    overlay = page.locator("#newProjectOverlay")
    page.wait_for_function("() => $('newProjectOverlay').checkVisibility()")
    assert overlay.locator("#gateNewName").count() == 1
    assert overlay.locator("#gateNewCreate").count() == 1
    page.locator("#gateNewCreate").click()
    assert overlay.get_by_text("give the project a name first").is_visible(), (
        "an empty name was not refused in the dialog"
    )
    page.locator("#newProjectCancel").click()
    page.wait_for_function("() => !$('newProjectOverlay').checkVisibility()")
    page.locator("#startNewProject").click()
    page.wait_for_function("() => $('newProjectOverlay').checkVisibility()")
    page.keyboard.press("Escape")
    page.wait_for_function("() => !$('newProjectOverlay').checkVisibility()")
    assert len(call(f"{WORKSPACE_URL}/api/projects", "GET", timeout=10)["projects"]) == before, "a project was created"
    print("    Start a new project: overlay opened, an empty name was refused, Cancel and Escape closed it")


def _small_room_pts(path: str, seed: int, n: int = 20000) -> None:
    """A 4 x 3 x 2.5 m box room as a .pts file, for import tests."""
    import random

    rnd = random.Random(seed)
    lines = [str(n)]
    for _ in range(n):
        face = rnd.randrange(6)
        x, y, z = rnd.uniform(0, 4), rnd.uniform(0, 3), rnd.uniform(0, 2.5)
        x, y, z = [(x, y, 0.0), (x, y, 2.5), (0.0, y, z), (4.0, y, z), (x, 0.0, z), (x, 3.0, z)][face]
        lines.append(f"{x:.4f} {y:.4f} {z:.4f} -1 {120 + face * 20} 110 100")
    with open(path, "w", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


@pytest.mark.timeout(240)
def test_scans_from_anywhere_import_into_a_new_project_and_an_open_one(page):
    """Scans from outside any scans folder go in by the file picker and by drag and drop; a duplicate is refused and can
    be kept under a new name; a broken file is named; File > Import scans adds more to an open project and puts back a
    removed scan. Makes its own project next to the QA one and removes it."""
    if not PROJECT_DIR:
        print("SKIP: PROJECT_DIR not set - this check needs the projects folder to clean up after itself")
        return
    name = "qa import test"
    pdir = os.path.join(os.path.dirname(PROJECT_DIR), name)
    shutil.rmtree(pdir, ignore_errors=True)  # a leftover from an earlier run would take the name
    src = tempfile.mkdtemp(prefix="elsewhere-")
    try:
        for i, f in enumerate(("Lobby.pts", "Stage.pts", "Bar.pts")):
            _small_room_pts(os.path.join(src, f), seed=i)
        with open(os.path.join(src, "Broken.pts"), "w") as fh:
            fh.write("not a scan\n")
        before = {f: os.path.getmtime(os.path.join(src, f)) for f in os.listdir(src)}

        page.goto(WORKSPACE_URL, wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS)
        page.wait_for_function("() => getComputedStyle($('projectGate')).display !== 'none'", timeout=LOAD_TIMEOUT_MS)
        page.locator("#startNewProject").click()
        page.locator("#gateNewName").fill(name)
        page.locator("#gateNewCreate").click()
        page.wait_for_function("() => $('gateImportPane').checkVisibility()")
        page.locator("#gateImportList input:checked").evaluate_all("els => els.forEach(e => e.checked = false)")

        with page.expect_file_chooser() as fc:
            page.locator("#importPick").click()
        fc.value.set_files([os.path.join(src, "Lobby.pts"), os.path.join(src, "Broken.pts")])
        with open(os.path.join(src, "Stage.pts")) as fh:
            dropped = fh.read()
        page.evaluate(
            """(txt) => { const dt = new DataTransfer(); dt.items.add(new File([txt], 'Stage.pts'));
            $('importDrop').dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true})); }""",
            dropped,
        )
        with page.expect_file_chooser() as fc:
            page.locator("#importPick").click()
        fc.value.set_files([os.path.join(src, "Lobby.pts")])  # a second Lobby.pts: a duplicate

        row = lambda f: page.locator(f'#importUploads .importRow[data-file="{f}"]')
        page.wait_for_function(
            "() => [...document.querySelectorAll('#importUploads .importRow .st')]"
            ".every(s => !/waiting|sending|reading/.test(s.textContent))",
            timeout=60000,
        )
        assert "20,000 points" in row("Lobby.pts").first.inner_text(), row("Lobby.pts").first.inner_text()
        assert "20,000 points" in row("Stage.pts").inner_text(), "the dropped file did not import"
        assert "could not be read" in row("Broken.pts").inner_text(), row("Broken.pts").inner_text()
        dup = row("Lobby.pts").nth(1)
        assert "already in this project" in dup.inner_text(), dup.inner_text()
        dup.locator("button", has_text="Keep both").click()
        page.wait_for_function(
            """() => /saved as Lobby \\(2\\)\\.pts/.test(
            document.querySelectorAll('#importUploads .importRow[data-file="Lobby.pts"]')[1].textContent)""",
            timeout=30000,
        )
        raw = sorted(os.listdir(os.path.join(pdir, "scans-raw")))
        assert raw == ["Lobby (2).pts", "Lobby.pts", "Stage.pts"], raw

        page.locator("#gateImportGo").click()
        page.wait_for_url(lambda u: "project=" in u, timeout=LOAD_TIMEOUT_MS)
        page.wait_for_function(
            "() => document.querySelectorAll('#scanlist .scan').length === 3", timeout=LOAD_TIMEOUT_MS
        )

        page.locator('.menubtn[data-menu="menuFile"]').click()
        page.locator("#mImportScans").click()
        page.wait_for_function("() => $('gateImportPane').checkVisibility()")
        with page.expect_file_chooser() as fc:
            page.locator("#importPick").click()
        fc.value.set_files([os.path.join(src, "Bar.pts")])
        page.wait_for_function(
            "() => /points/.test(document.querySelector('#importUploads .importRow .st').textContent)", timeout=60000
        )
        with page.expect_navigation(timeout=LOAD_TIMEOUT_MS):
            page.locator("#gateImportGo").click()
        page.wait_for_function(
            "() => document.querySelectorAll('#scanlist .scan').length === 4", timeout=LOAD_TIMEOUT_MS
        )

        # Take Bar out again, then put it back from the same dialog: Cancel reloads the project with it in.
        bar = page.evaluate("() => S.map(s => s.name).find(n => n.startsWith('Bar'))")
        call(WORKSPACE_URL, "POST", f"/api/scans/{urllib.parse.quote(bar)}/remove", {}, timeout=60)
        page.reload()
        page.wait_for_function(
            "() => document.querySelectorAll('#scanlist .scan').length === 3", timeout=LOAD_TIMEOUT_MS
        )
        page.locator('.menubtn[data-menu="menuFile"]').click()
        page.locator("#mImportScans").click()
        back = page.locator("#importRemovedList .importRow", has_text="Bar")
        back.locator("button", has_text="Put back").click()
        status = back.locator(".st")
        page.wait_for_function(  # done, or refused with a reason
            "() => document.querySelector('#importRemovedList .importRow .st').textContent.trim() !== ''", timeout=60000
        )
        assert "back in the project" in status.inner_text(), f"Put back reads {status.inner_text()!r}"
        with page.expect_navigation(timeout=LOAD_TIMEOUT_MS):
            page.locator("#gateImportCancel").click()
        page.wait_for_function(
            "() => document.querySelectorAll('#scanlist .scan').length === 4", timeout=LOAD_TIMEOUT_MS
        )

        after = {f: os.path.getmtime(os.path.join(src, f)) for f in os.listdir(src)}
        assert after == before, "an original file was changed, moved or added to"
        print(
            f"    new project from files elsewhere: {raw}, broken file named, File > Import added Bar, Put back restored it"
        )
    finally:
        shutil.rmtree(src, ignore_errors=True)
        # Back to the QA project first, so the server lets go of this one's files before they are removed.
        try:
            call(WORKSPACE_URL, "POST", f"/api/projects/{urllib.parse.quote(WORKSPACE_PROJECT)}/open", {}, timeout=120)
        except Exception as exc:  # cleanup only; the assertions above have already decided the test
            print(f"    could not reopen {WORKSPACE_PROJECT!r} before cleanup: {exc}")
        shutil.rmtree(pdir, ignore_errors=True)


def test_open_existing_modal_opens_a_project(page):
    """Open a project from the Open existing modal, with a real click on a real row."""
    page.goto(WORKSPACE_URL, wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS)
    page.wait_for_function("() => getComputedStyle($('projectGate')).display !== 'none'", timeout=LOAD_TIMEOUT_MS)
    page.locator("#startOpenExisting").click()
    page.wait_for_function("() => $('openExistingModal').checkVisibility()")
    rows = page.locator("#openExistingList .modalRow")
    # The modal opens on "loading..." when the start screen's own project list has not arrived yet.
    try:
        rows.first.wait_for(timeout=LOAD_TIMEOUT_MS)
    except PlaywrightTimeoutError:
        raise AssertionError("the Open-existing modal has no project rows") from None
    target = rows.filter(has_text=WORKSPACE_PROJECT)
    assert target.count() == 1, f"no row for {WORKSPACE_PROJECT!r} in the Open-existing modal"
    opens = []
    page.on("request", lambda r: opens.append(r.url) if r.method == "POST" and r.url.endswith("/open") else None)
    target.first.click()
    # Impatient repeat clicks are ignored, and the row says it is opening.
    try:
        shown = page.evaluate(
            """(name) => {
            const row = [...document.querySelectorAll('#openExistingList [data-open]')].find(el => el.dataset.open === name);
            if (!row || !row.isConnected) return 'navigated';
            row.click(); row.click();
            return row.querySelector('.pmeta').textContent;
        }""",
            WORKSPACE_PROJECT,
        )
    except PlaywrightError as exc:  # the page left while the clicks were being sent: the same as 'navigated'
        if "Execution context was destroyed" not in str(exc):
            raise
        shown = "navigated"
    assert shown in ("Opening...", "navigated"), f"the clicked row reads {shown!r}, not Opening..."
    page.wait_for_function(  # the click navigates: the new page's script may not have defined $ yet
        "() => typeof $ === 'function' && $('app') && $('app').classList.contains('open')", timeout=LOAD_TIMEOUT_MS
    )
    assert len(opens) == 2, f"expected one open from the picker plus the page's own, got {len(opens)}: {opens}"
    assert f"project={urllib.parse.quote(WORKSPACE_PROJECT)}" in page.url or WORKSPACE_PROJECT in page.url, (
        f"opening {WORKSPACE_PROJECT!r} from the modal did not put it in the URL: {page.url}"
    )
    assert WORKSPACE_PROJECT in page.title(), f"tab title reads {page.title()!r} after opening from the modal"
    print(f"    Open-existing modal: listed {rows.count()} project(s), opened {WORKSPACE_PROJECT!r} from a row click")


def test_switch_project_returns_to_start_screen(page):
    """Switch project reaches the start screen and does not resume the project it just left."""
    _goto(page)
    assert page.evaluate("() => $('app').classList.contains('open')"), "setup: not inside a project"
    page.locator('.menubtn[data-menu="menuFile"]').click()
    page.locator("#mSwitchProject").click()
    page.wait_for_function("() => getComputedStyle($('projectGate')).display !== 'none'", timeout=LOAD_TIMEOUT_MS)
    app_open = page.evaluate("() => $('app').classList.contains('open')")
    assert not app_open, "Switch project did not actually leave the project - #app is still open"
    assert "?project=" not in page.url, f"Switch project left a project in the URL: {page.url}"
    print("    Switch project: left the project and landed back on the start screen")
