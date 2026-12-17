"""Helpers the workspace browser tests share: opening the page, reading its state, the project's saved files."""
from __future__ import annotations

import json
import math
import os
import time
import urllib.parse

from bench_api import call  # noqa: F401  (tests use it from here)


BENCH_URL = os.environ.get("BENCH_URL", "http://127.0.0.1:8080")


# The QA project's folder: every save lands inside the open project. _goto opens it with ?project=. Checks that need
# the folder skip without it.
BENCH_PROJECT = os.environ.get("BENCH_PROJECT", "qa")


PROJECT_DIR = os.environ.get("PROJECT_DIR")


LOAD_TIMEOUT_MS = 60_000


def _goto(page):
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    # Real 404 responses are tracked (the console text never has the URL). Expected: /favicon.ico and /api/placement
    # on a project with no save yet.
    page.expected_404 = False
    def _on_response(r):
        path = r.url.split("?", 1)[0].rstrip("/")
        if r.status == 404 and (path.endswith("/favicon.ico") or path.endswith("/api/placement")):
            page.expected_404 = True
    page.on("response", _on_response)
    t0 = time.time()
    page.goto(f"{BENCH_URL}/?project={urllib.parse.quote(BENCH_PROJECT)}",
              wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS)
    t1 = time.time()
    page.wait_for_function(
        """() => {
            const rows = document.querySelectorAll('#scanlist .scan');
            if (!rows.length) return false;
            return [...rows].every(r => !r.textContent.includes('building preview'));
        }""",
        timeout=LOAD_TIMEOUT_MS,
    )
    PAGE_LOADS.append((t1 - t0, time.time() - t1))   # (page itself, every scan's preview) for the timing line
    # The one-time "review first?" prompt would hold back every run a test starts; only its own test turns it on.
    page.evaluate("() => { try { localStorage.setItem(nudgeOffKey(), '1'); } catch (e) {} }")
    return errors


PAGE_LOADS: list = []


# Opt-in (JS_COVERAGE_DIR set): Chrome's call count for every function of the page, one file per test. Off in normal
# QA.
JS_COVERAGE_DIR = os.environ.get("JS_COVERAGE_DIR")


def _js_coverage_start(page):
    if not JS_COVERAGE_DIR:
        return
    session = page.context.new_cdp_session(page)
    session.send("Profiler.enable")
    session.send("Profiler.startPreciseCoverage", {"callCount": True, "detailed": False})
    page._js_cov = (session, {})
    for method in ("goto", "reload"):                   # a navigation drops the counts so far: take them first
        def counted(*a, _original=getattr(page, method), **k):
            _js_coverage_take(page)
            return _original(*a, **k)
        setattr(page, method, counted)


def _js_coverage_take(page):
    """Adds the counts since the last take (a take resets them)."""
    cov = getattr(page, "_js_cov", None)
    if not cov:
        return
    try:
        scripts = cov[0].send("Profiler.takePreciseCoverage")["result"]
    except Exception:  # noqa: BLE001 - a closed page has nothing left to count
        return
    for script in scripts:
        if not script["url"].startswith(BENCH_URL):
            continue
        for f in script["functions"]:
            r = f["ranges"][0]
            key = f"{f['functionName']}@{r['startOffset']}-{r['endOffset']}"
            cov[1][key] = cov[1].get(key, 0) + r["count"]


def _js_coverage_save(page, name):
    cov = getattr(page, "_js_cov", None)
    if not cov:
        return
    _js_coverage_take(page)
    os.makedirs(JS_COVERAGE_DIR, exist_ok=True)
    with open(os.path.join(JS_COVERAGE_DIR, f"{name}.json"), "w") as fh:
        json.dump(cov[1], fh)


def _saved_settings(page, timeout_s: float = 20.0, **want) -> dict:
    """The project's settings on the server, once every want value has arrived (compared as text). Saves are
    debounced, so poll rather than wait a fixed time."""
    deadline = time.time() + timeout_s
    while True:
        page.wait_for_timeout(500)
        got = call(f"{BENCH_URL}/api/settings", "GET", timeout=10)
        if all(str(got.get(k)) == str(v) for k, v in want.items()) or time.time() > deadline:
            return got


def _assert_finite(label, **coords):
    """Fail loudly, at the point a coordinate is computed, if it is not finite: a NaN sent to Playwright's mouse API
    crashes the driver with no useful error."""
    bad = {k: v for k, v in coords.items() if v is None or not math.isfinite(v)}
    assert not bad, f"{label}: non-finite coordinate(s) {bad} in {coords}"


def _canvas_rect(page):
    return page.evaluate("() => { const r = cv.getBoundingClientRect(); return {x:r.x, y:r.y}; }")


def _to_viewport(rect, xy):
    return rect["x"] + xy[0], rect["y"] + xy[1]


def _scan_point_screen_pos(page, scan_i, k_frac=0.5):
    """Screen (canvas-local) position of an actual rendered point of scan scan_i, using the page's own place()/proj()
    maths (a bbox centroid can land in empty space). Also returns the point's height h. Reads points with the page's
    xyAt(s, k)/nPoints(s), since s.xy is a flat array."""
    pos = page.evaluate(
        """(args) => {
            const s = S.find(x => x.i === args.i);
            const n = nPoints(s);
            const k = Math.max(0, Math.min(n - 1, Math.floor(n * args.frac)));
            const g = place(s, xyAt(s, k));
            const p = proj(g[0], g[1], s.h[k] + s.dz);
            return {x: p[0], y: p[1], h: s.h[k]};
        }""",
        {"i": scan_i, "frac": k_frac},
    )
    _assert_finite(f"_scan_point_screen_pos(scan_i={scan_i})", x=pos["x"], y=pos["y"], h=pos["h"])
    return pos


def _click_empty_props_area(page):
    """Click inside the right sidebar on something that is neither an input nor the resize handle (which spans the
    panel's left edge): the "Selected" heading."""
    page.locator('h2:has-text("Selected")').click()


def _pose(page, scan_i):
    return page.evaluate(
        "(i) => { const s = S.find(x => x.i === i); "
        "return {x: s.x, y: s.y, yaw: s.yaw, dz: s.dz, pitch: s.pitch, roll: s.roll}; }",
        scan_i,
    )


def _select_scan_row(page, pos=0):
    """Click the sidebar row at display position `pos` (0 = top of the list).
    Returns the scan's fixed `s.i`, since that (not `pos`) is what identifies
    it everywhere else in the page's own state."""
    row = page.locator("#scanlist .scan").nth(pos)
    row.click()
    return int(row.get_attribute("data-i"))


def _pick_run(page, kind):
    """Choose the kind of run the next _press_run starts (the Run window's list)."""
    page.evaluate("(k) => { $('runKind').value = k; }", kind)


def _press_run(page):
    """Open the top bar's Run window and click the chosen kind, the way a person starts a run."""
    kind = page.evaluate("() => $('runKind').value")
    page.locator("#bRunMenu").click()
    page.locator(f'[data-run-kind="{kind}"]').click()


def _show_bottom_tab(page, tab):
    """Bring one of the bottom panel's tabs (links, anchors, exclusions, removals) to the front."""
    page.locator(f"#bottomTabs-tab-{tab}").click()


def _drag_finish_anchor_region(page, scan_i):
    """Real mouse drag over one of `scan_i`'s own rendered points, in plan
    view (no clip filtering), used to build up a 2-member anchor below."""
    pt = _scan_point_screen_pos(page, scan_i)
    rect = _canvas_rect(page)
    vx, vy = _to_viewport(rect, (pt["x"], pt["y"]))
    page.mouse.move(vx - 10, vy - 10)
    page.mouse.down()
    page.mouse.move(vx + 10, vy + 10, steps=4)
    page.mouse.up()


def _type_x(page, text):
    """Type into the X box and press Enter, the way a person does."""
    box = page.locator("#in_x")
    box.click()
    box.fill(text)
    box.press("Enter")


def _restore_and_rebuild_plain(placement_path: str, original: bytes, name: str) -> None:
    """Put the project file back and have the server rebuild the scan as it was: re-processing changed the preview it
    holds in memory, which later tests on this bench would otherwise inherit."""
    with open(placement_path, "wb") as fh:
        fh.write(original)
    try:
        call(f"{BENCH_URL}/api/scans/{urllib.parse.quote(name)}/reprocess", "POST", timeout=300)
    finally:
        with open(placement_path, "wb") as fh:          # the rebuild records reprocessed_with: [] in the file
            fh.write(original)


# A made-up scan for page.evaluate tests that swap S out: plan points [x, y], their heights, and its walls, at the
# origin and visible. Prepend to the evaluated function's body.
_MADE_UP_SCAN_JS = """
      const madeUpScan = (name, pts, h, walls) => ({name, alias: name.toUpperCase() + ' scan', ready: true, deleted: false,
        vis: true, x: 0, y: 0, yaw: 0, dz: 0, pitch: 0, roll: 0, humanX: 0, humanY: 0, humanYaw: 0, walls, wall_edits: [],
        xy: new Float32Array(pts.flat()), h: new Float32Array(h)});"""


def _keep_project_file():
    """(path, bytes) of the QA project's file, to put back after a test that changes state the page autosaves."""
    path = os.path.join(PROJECT_DIR, "placement.json")
    with open(path, "rb") as fh:
        return path, fh.read()


def _put_back(page, kept):
    page.goto("about:blank")                       # off the page first, so it cannot autosave over the restore
    with open(kept[0], "wb") as fh:
        fh.write(kept[1])
