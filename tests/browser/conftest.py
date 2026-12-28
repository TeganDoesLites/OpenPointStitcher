"""Every test in this folder drives the workspace page in a real browser against a running server (tools/qa.py starts
one: `stitch.ps1 qa frontend`). Each test gets a fresh page; the browser is started once."""

import os

import pytest
from folders import mark_folder
from helpers import (
    PAGE_LOADS,
    PROJECT_DIR,
    WORKSPACE_URL,
    ProjectFile,
    call,
    env,
    _js_coverage_save,
    _js_coverage_start,
)


def pytest_collection_modifyitems(items):
    mark_folder(__file__, items, pytest.mark.medium, pytest.mark.browser, pytest.mark.timeout(60))


# One fresh page per test. WORKSPACE_BROWSER=firefox runs the suite in Firefox (its Playwright build must be installed).
WORKSPACE_BROWSER = env("WORKSPACE_BROWSER", "chromium")
_CHROMIUM_LAUNCH_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    "--disable-dev-shm-usage",
]


@pytest.fixture(scope="session")
def browser():
    if not env("WORKSPACE_URL"):
        pytest.skip("needs a running workspace server: use stitch.ps1 qa frontend")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        args = _CHROMIUM_LAUNCH_ARGS if WORKSPACE_BROWSER == "chromium" else []
        launched = getattr(pw, WORKSPACE_BROWSER).launch(headless=True, args=args)
        yield launched
        launched.close()
    if PAGE_LOADS:
        page_s, scans_s = sum(p for p, _ in PAGE_LOADS), sum(s for _, s in PAGE_LOADS)
        print(
            f"TIMING page loads: {len(PAGE_LOADS)}, {page_s:.1f}s for the page, {scans_s:.1f}s for the scan "
            f"previews, median {sorted(p + s for p, s in PAGE_LOADS)[len(PAGE_LOADS) // 2]:.1f}s each",
            flush=True,
        )


@pytest.fixture
def page(request):
    # An isolated test's page lives in its own process (tests/conftest.py).
    if request.node.get_closest_marker("isolated") and not os.environ.get("QA_ISOLATED_CHILD"):
        yield None
        return
    # A test leaves nothing for the next: whatever it moved, layered or drew may have been autosaved into the project's
    # file, and the server keeps the personal preferences. Both are put back; each test starts with no preferences.
    placement = ProjectFile() if PROJECT_DIR else None
    kept = call(WORKSPACE_URL, "GET", "/api/preferences")
    call(WORKSPACE_URL, "POST", "/api/preferences", {"reset": True})
    opened = request.getfixturevalue("browser").new_page(viewport={"width": 1400, "height": 900})
    _js_coverage_start(opened)
    yield opened
    _js_coverage_save(opened, request.node.name)
    if placement and not opened.is_closed():
        placement.put_back(opened)
    try:
        opened.close()
    except Exception:  # noqa: BLE001 - closing a page must not itself fail the test
        pass
    call(WORKSPACE_URL, "POST", "/api/preferences", {"reset": True, **kept})


@pytest.fixture
def project_file(page):
    """The QA project's placement.json (a helpers.ProjectFile), put back byte for byte after the test, off the page
    first so it cannot autosave over the restore. Skips without PROJECT_DIR (direct access to the project)."""
    if not PROJECT_DIR:
        pytest.skip("needs PROJECT_DIR: direct access to the project's files")
    kept = ProjectFile()
    yield kept
    kept.put_back(page)
