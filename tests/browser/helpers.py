"""Helpers the workspace browser tests share: opening the page, reading its state, the project's saved files."""

from __future__ import annotations

import contextlib
import json
import math
import os
import time
import urllib.parse

from workspace_api import call, env  # noqa: F401  (tests use call from here)


WORKSPACE_URL = env("WORKSPACE_URL", "http://127.0.0.1:8080")


# The QA project's folder: every save lands inside the open project. _goto opens it with ?project=. Checks that need
# the folder skip without it.
WORKSPACE_PROJECT = env("WORKSPACE_PROJECT", "qa")


PROJECT_DIR = os.environ.get("PROJECT_DIR")


LOAD_TIMEOUT_MS = 60_000


# A seeded automatic run's last_run, in the shape _stamp_last_run writes: what #seedSummary is built from.
SEEDED_LAST_RUN = {
    "kind": "align_auto",
    "at": "2026-09-05T12:00:00Z",
    "n_pairs_attempted": 91,
    "n_accepted": 24,
    "connected": True,
    "n_unregistered": 0,
    "elapsed_s": 1380.0,
    "n_pairs_before_filter": 91,
    "n_placement_seeds": 91,
    "adjacency_padding_m": 3.0,
}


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
    page.goto(
        f"{WORKSPACE_URL}/?project={urllib.parse.quote(WORKSPACE_PROJECT)}",
        wait_until="domcontentloaded",
        timeout=LOAD_TIMEOUT_MS,
    )
    t1 = time.time()
    _wait_previews(page)
    PAGE_LOADS.append((t1 - t0, time.time() - t1))  # (page itself, every scan's preview) for the timing line
    # The one-time "review first?" prompt would hold back every run a test starts; only its own test turns it on.
    page.evaluate("() => { opsPrefs.set(nudgeOffKey(), '1'); }")
    return errors


PAGE_LOADS: list = []


def _wait_previews(page):
    """Until every scan in the list has its preview (none still says "Building preview")."""
    page.wait_for_function(
        """() => { const rows = document.querySelectorAll('#scanlist .scan');
        return rows.length > 0 && [...rows].every(r => !r.textContent.includes('Building preview')); }""",
        timeout=LOAD_TIMEOUT_MS,
    )


def _reload(page):
    """Reload the page, the way a person presses F5, and wait for every scan's preview."""
    page.reload(wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS)
    _wait_previews(page)


def _resize_window(page, width, height):
    """Give the window a new size and wait until the page has fitted itself to it: its own resize handlers have run and
    nothing in the workspace has moved for five frames. A busy machine can take longer than any fixed wait."""
    page.evaluate(
        """([w, h]) => {
        const there = () => innerWidth === w && innerHeight === h;
        window._qaResized = there() ? Promise.resolve() : new Promise(done => {
          const seen = () => { if (there()) { removeEventListener('resize', seen); done(); } };
          addEventListener('resize', seen); }); }""",
        [width, height],
    )
    page.set_viewport_size({"width": width, "height": height})
    settled = page.evaluate(
        """async () => {
        const late = new Promise(r => setTimeout(r, 20000, 'its resize handlers never ran'));
        const still = async () => {
          await window._qaResized;
          const places = () => [...document.querySelectorAll('#app [id]')].map(e => { const r = e.getBoundingClientRect();
            return [e.id, r.left, r.top, r.width, r.height].join(); }).join(';');
          for (let last = places(), same = 0; same < 5;) {
            await new Promise(r => requestAnimationFrame(() => setTimeout(r, 0)));
            const now = places(); same = now === last ? same + 1 : 0; last = now; }
          return ''; };
        return await Promise.race([still(), late]); }"""
    )
    assert not settled, f"the page did not settle at {width}x{height}: {settled}"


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
    for method in ("goto", "reload"):  # a navigation drops the counts so far: take them first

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
        if not script["url"].startswith(WORKSPACE_URL):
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
        got = call(f"{WORKSPACE_URL}/api/settings", "GET", timeout=10)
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


EXPORT_KINDS = ("export", "plan_dxf", "surfaces_3d", "surfaces_obj")


def _press_run(page):
    """Open the top bar's Run window (Export window for an export) and click the chosen kind, the way a person does."""
    kind = page.evaluate("() => $('runKind').value")
    page.locator("#bExportMenu" if kind in EXPORT_KINDS else "#bRunMenu").click()
    page.locator(f'[data-run-kind="{kind}"]').click()


def _clip_on(page):
    """Turn Clip on, which shows the three slice bars, without cutting anything yet."""
    page.evaluate("() => { clipMasterOn = true; draw(); }")
    page.wait_for_function(
        "() => ['x','y','z'].every(a => document.querySelectorAll(`#rc-clip-${a}-root [role=slider]`).length === 2)",
        timeout=LOAD_TIMEOUT_MS,
    )


def _open_tilt_and_details(page):
    """Unfold "Tilt and details" in the Selected panel (pitch, roll and the scan's facts), if it is folded."""
    fold = page.locator("#selectedMore")
    if fold.get_attribute("aria-expanded") != "true":
        fold.click()


def _review_step(page, step):
    """Open one of the review panel's three steps: "clean", "floor" or "labels"."""
    page.locator(f'#reviewBar [data-rvstep="{step}"]').click()


def _review_finish(page, item_id):
    """Click an item of the review panel's When finished menu."""
    page.locator("[data-rvafter]").click()
    page.locator(f"#{item_id}").click()


def _open_settings(page, tab=None):
    """Open the Settings window (Settings > Preferences), on `tab` when one is named."""
    _menu_item(page, "mPreferences")
    if tab:
        page.locator(f'button[role="tab"]:has-text("{tab}")').click()


def _menu_item(page, item_id):
    """Open whichever top-bar menu holds #item_id and click the item, the way a person does."""
    menu = page.locator(f"#{item_id}").evaluate("el => el.closest('[data-menu-panel]').id")
    page.locator(f'.menubtn[data-menu="{menu}"]').click()
    page.locator(f"#{item_id}").click()


def _run_then_cancel(page, kind="align_auto_seeded") -> dict:
    """Start a run of `kind`, check the resource controls lock, then cancel it once it has started. Returns the
    request the page sent."""
    _pick_run(page, kind)
    with page.expect_request(lambda r: "/api/jobs" in r.url and r.method == "POST") as sent:
        _press_run(page)
    assert page.locator("#bRunMenu").is_disabled(), "resource controls did not lock while the job runs"
    page.wait_for_timeout(1000)  # let it get past "starting" before asking it to stop
    page.locator("#bCancelJob").click()
    page.wait_for_function(
        "() => { const t = $('out').value; return t.includes('cancelled') || t.includes('AUTOMATIC ALIGN FAILED'); }",
        timeout=120_000,
    )
    return sent.value.post_data_json


def _setting_reaches_run(page, tab, box, key, default) -> dict:
    """Settings > `tab`: tick box `box` is `default` on a fresh project; flipped, it is saved as `key` and sent with a
    run (cancelled at once), then put back. Returns the run's request."""
    _open_settings(page, tab)
    assert page.locator(f"#{box}").is_checked() is default, f"{box} should be {'on' if default else 'off'} by default"
    page.locator(f"#{box}").set_checked(not default)
    try:
        assert _saved_settings(page, **{key: not default}).get(key) is (not default), (
            "the change did not reach the server"
        )
        page.keyboard.press("Escape")
        body = _run_then_cancel(page)
        assert body.get(key) is (not default), f"the run was not told the setting: {body}"
    finally:
        _open_settings(page, tab)
        page.locator(f"#{box}").set_checked(default)
        assert _saved_settings(page, **{key: default}).get(key) is default, "the setting was not put back"
        page.keyboard.press("Escape")
    return body


def _save(page):
    """Press Save and wait for the project to reach the server; returns the response."""
    with page.expect_response(lambda r: r.url.endswith("/api/placement") and r.request.method == "POST") as saved:
        page.locator("#bSave").click()
    return saved.value


def _draw_anchor_boxes(page):
    """With the Anchor tool in Plan view, a box round a point of each of the top two scans in the list (not yet
    committed). Returns (rows, the two scans' s.i)."""
    rows = page.locator("#scanlist .scan")
    assert rows.count() >= 2, "need at least 2 scans to build an anchor"
    i0, i1 = int(rows.nth(0).get_attribute("data-i")), int(rows.nth(1).get_attribute("data-i"))
    page.locator('[data-view="plan"]').click()
    page.locator('[data-tool="anchor"]').click()
    for k, i in enumerate((i0, i1)):
        rows.nth(k).click()
        _drag_finish_anchor_region(page, i)
    return rows, i0, i1


def _show_bottom_tab(page, tab):
    """Bring one of the bottom panel's tabs (links, anchors, exclusions, removals) to the front."""
    page.locator(f"#bottomTabs-tab-{tab}").click()


def _drag_finish_anchor_region(page, scan_i, k_frac=0.5, half_px=10):
    """Real mouse drag over one of `scan_i`'s own rendered points, in plan view (no clip filtering), used to build up
    a 2-member anchor."""
    pt = _scan_point_screen_pos(page, scan_i, k_frac)
    vx, vy = _to_viewport(_canvas_rect(page), (pt["x"], pt["y"]))
    page.mouse.move(vx - half_px, vy - half_px)
    page.mouse.down()
    page.mouse.move(vx + half_px, vy + half_px, steps=4)
    page.mouse.up()


def _type_x(page, text):
    """Type into the X box and press Enter, the way a person does."""
    box = page.locator("#in_x")
    box.click()
    box.fill(text)
    box.press("Enter")


def _restore_and_rebuild_plain(placement_path: str, original: bytes, name: str) -> None:
    """Put the project file back and have the server rebuild the scan as it was: re-processing changed the preview it
    holds in memory, which later tests on this workspace would otherwise inherit."""
    with open(placement_path, "wb") as fh:
        fh.write(original)
    try:
        call(f"{WORKSPACE_URL}/api/scans/{urllib.parse.quote(name)}/reprocess", "POST", timeout=300)
    finally:
        with open(placement_path, "wb") as fh:  # the rebuild records reprocessed_with: [] in the file
            fh.write(original)


# A made-up scan for page.evaluate tests that swap S out: plan points [x, y], their heights, and its walls, at the
# origin and visible. Prepend to the evaluated function's body.
_MADE_UP_SCAN_JS = """
      const madeUpScan = (name, pts, h, walls) => ({name, alias: name.toUpperCase() + ' scan', ready: true, deleted: false,
        vis: true, x: 0, y: 0, yaw: 0, dz: 0, pitch: 0, roll: 0, humanX: 0, humanY: 0, humanYaw: 0, walls, wall_edits: [],
        xy: new Float32Array(pts.flat()), h: new Float32Array(h)});"""


class ProjectFile:
    """The QA project's placement.json as it was when made, to read, change and put back."""

    def __init__(self):
        self.path = os.path.join(PROJECT_DIR, "placement.json")
        with open(self.path, "rb") as fh:
            self.original = fh.read()

    def read(self) -> dict:
        with open(self.path) as fh:
            return json.load(fh)

    def write(self, data: dict) -> None:
        with open(self.path, "w") as fh:
            json.dump(data, fh, indent=2)

    def edit(self, **changes) -> dict:
        """Sets top-level keys of the saved file; returns the whole file as it was before."""
        data = self.read()
        self.write({**data, **changes})
        return data

    def put_back(self, page) -> None:
        with contextlib.suppress(Exception):  # a save on its way lands first; other pages have none
            page.wait_for_function("() => typeof autosaveInFlight === 'undefined' || !autosaveInFlight", timeout=5000)
        page.goto("about:blank")  # off the page first, so it cannot autosave over the restore
        with open(self.path, "wb") as fh:
            fh.write(self.original)
