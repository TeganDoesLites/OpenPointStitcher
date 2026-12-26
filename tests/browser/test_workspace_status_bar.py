"""Browser tests: the status bar along the bottom of the workspace."""

from __future__ import annotations

import re
import pytest

from helpers import (
    _goto,
)


def test_status_bar_follows_a_job_and_says_when_it_is_stuck(page):
    """A dummy job (server answer faked) through pollJob, as a run follows one: the status bar shows its phase, detail
    and elapsed time, GPU busy when the job asked for the card (if there is one), amber "Stuck?" once the watchdog marks
    it stalled, and nothing once it ends. Clicking the job opens the progress window, with the log and a Cancel."""
    _goto(page)
    job = {"id": "fakestatus", "state": "running", "progress": {"phase": "pairs", "detail": "3 of 10"}, "stalled": None}
    page.route("**/api/jobs/fakestatus", lambda route: route.fulfill(json=job))
    bar = page.locator("[data-status-job]")
    try:
        page.evaluate("() => { window._qaJob = pollJob('fakestatus', () => {}, true); }")
        page.wait_for_function(
            "() => /pairs: 3 of 10/.test(document.querySelector('[data-status-job]')?.textContent)", timeout=5000
        )
        text, colour = bar.text_content(), bar.evaluate("el => el.style.color")
        assert re.fullmatch(r"0:0\d pairs: 3 of 10", text) and colour == "var(--accent)", (text, colour)
        gpu = page.locator("[data-status-gpu]").text_content()
        usable = page.evaluate("() => !!(gpuStatus && gpuStatus.gpu_usable)")
        assert gpu.startswith("GPU busy" if usable else "GPU: none"), gpu
        bar.click()
        progress = page.locator("#progressWindow")
        progress.wait_for(state="visible", timeout=3000)
        assert progress.locator("#progressCancel").is_visible(), "the progress window has no Cancel"
        assert progress.locator(".progress-log").count() == 1, "the progress window has no log"
        job["stalled"] = {"since": 0, "phase": "pairs", "beating": True}
        job["progress"] = {"phase": "pairs", "detail": "no progress for 10 minutes in pairs"}
        page.wait_for_function(
            "() => /^\\d+:\\d\\d Stuck\\? /.test(document.querySelector('[data-status-job]')?.textContent)",
            timeout=5000,
        )
        assert bar.evaluate("el => el.style.color") == "var(--warn)"
        page.set_viewport_size({"width": 1280, "height": 800})
        page.evaluate("() => { selection = new Set([0, 1]); notifyUI(); }")
        fits = page.locator("[data-statusbar]").evaluate(
            "el => ({h: el.getBoundingClientRect().height, over: el.scrollWidth - el.clientWidth})"
        )
        assert fits["h"] <= 23 and fits["over"] <= 0, f"the status bar is not one line at 1280 px: {fits}"
        job["state"], job["stalled"] = "done", None
        page.wait_for_function("() => !document.querySelector('[data-status-job]')", timeout=5000)
        assert page.evaluate("async () => (await window._qaJob).state") == "done"
    finally:
        page.unroute("**/api/jobs/fakestatus")
    page.locator("[data-statusbar] .mc-help-link").click()
    page.wait_for_function(
        "() => { const e = document.querySelector('[data-help-current=status-bar]'); return e && e.offsetParent; }"
    )
    page.keyboard.press("Escape")
    print(f"    {text!r}, {gpu!r}; amber 'Stuck?' when stalled, gone when done; its '?' opens Help at The status bar")


def test_progress_log_keeps_each_message_on_one_line(page):
    """A dummy job (server answer faked) with a line naming a scan as a scanner app does, and one far too long. At its
    first size the progress window shows the first whole; the second scrolls sideways instead of wrapping, inside the
    log only, and the newest line stays in view."""
    _goto(page)
    named = "  finding features: finding walls: 12/17: Point Cloud 2026-12-17 13-18-54 upstairs bath"
    job = {"id": "fakelog", "state": "running", "progress": {"phase": "walls", "detail": "12/17"}, "stalled": None}
    page.route("**/api/jobs/fakelog", lambda route: route.fulfill(json=job))
    size = "el => ({w: el.scrollWidth - el.clientWidth, below: el.scrollHeight - el.clientHeight - el.scrollTop})"
    fill = """line => { const out = document.getElementById('out');
        out.value = Array(60).fill(line).join('\\n'); }"""
    shown = "line => document.getElementById('progressLog')?.textContent.endsWith(line)"
    before = page.evaluate(
        "() => { localStorage.removeItem('floatingPanel:progress'); return document.getElementById('out').value; }"
    )
    try:
        page.evaluate("() => { window._qaJob = pollJob('fakelog', () => {}, true); }")
        page.locator("#progressWindow").wait_for(state="visible", timeout=5000)
        log = page.locator("#progressLog")
        page.evaluate(fill, named)
        page.wait_for_function(shown, arg=named, timeout=5000)
        fits = log.evaluate(size)
        assert fits["w"] <= 0, f"a line with an ordinary scan name does not fit the window: {fits}"
        page.evaluate(fill, named * 3)
        page.wait_for_function(shown, arg=named * 3, timeout=5000)
        long = log.evaluate(size)
        assert long["w"] > 100 and long["below"] <= 2, f"a long line does not scroll sideways: {long}"
        lines = log.evaluate("el => (el.scrollHeight - 20) / parseFloat(getComputedStyle(el).lineHeight)")
        assert 59 <= lines <= 61, f"60 messages take {lines:.1f} lines"
        outside = page.locator("#progressWindow").evaluate("el => el.scrollWidth - el.clientWidth")
        assert outside <= 0, f"the whole window scrolls sideways, not just the log: {outside}"
        job["state"] = "done"
        assert page.evaluate("async () => (await window._qaJob).state") == "done"
    finally:
        page.unroute("**/api/jobs/fakelog")
        page.evaluate("v => { document.getElementById('out').value = v; }", before)
    print(f"    {len(named)} characters fit; {len(named) * 3} scroll sideways by {long['w']} px")


def test_status_bar_shows_the_accuracy_live_and_opens_the_measurements_tab(page):
    """The status bar's Measurements part on the project's own scans: up to three measurements between joined walls of
    two scans, each typed as the layout reads it, so the as-placed median is 0.0 mm. It matches accuracyReport()
    in mm, then in inches (the Measure unit). Moving one of their free scans 3 cm, as a drag does, changes the figure
    with no other action, still matching accuracyReport() and coloured by the left-out median. Clicking it opens the
    Measurements tab. Measurements, the pose and the unit are put back."""

    def colour(m):
        return "var(--good)" if m <= 0.00635 else "var(--warn)" if m <= 0.015 else "var(--bad)"

    def want(r, inch):
        f = (lambda m: f'{m / 0.0254:.2f}"') if inch else (lambda m: f"{m * 1000:.1f} mm")
        s, loo = r["loo"] or r["diff"], f" · LOO {f(r['loo']['median_m'])}" if r["loo"] else ""
        return f"Measurements: median {f(r['diff']['median_m'])}{loo} · {s['within']}/{s['n']} within " + (
            '¼"' if inch else "6.35 mm"
        )

    _goto(page)
    page.evaluate("() => { bottomCollapsed || $('bottomCollapseTab').click(); }")
    got = page.evaluate("""async () => {
      const keep = {m: measurements, unit: localStorage.getItem('openpoint_measure_unit')};
      const wait = () => new Promise(res => setTimeout(res, 700));
      const read = () => { const el = document.querySelector('[data-status-accuracy]');
                           return el && {text: el.textContent, color: el.style.color, r: accuracyReport()}; };
      const end = m => { const w = effectiveWalls(S.find(s => s.name === m.scan))[m.k];
                         return {scan: m.scan, wall: [w.x1, w.y1, w.x2, w.y2], at: [(w.x1 + w.x2) / 2, (w.y1 + w.y2) / 2]}; };
      let moved = null;
      try {
        const walls = venueWalls().walls.filter(w => w.scans.size >= 2);
        const found = [];
        for (const W1 of walls) for (const W2 of walls) for (const a of W1.members) for (const b of W2.members) {
          if (found.length >= 3 || W1 === W2 || a.scan === b.scan) continue;
          const m = {id: 'qa-bar' + found.length, a: end(a), b: end(b), site_m: 1, entered: '1 m'};
          const r = measureReading(m);
          if (r.gone || r.sameWall || r.facesAway || !r.parallel) continue;
          m.site_m = r.layout_m; found.push(m);
        }
        if (!found.length) return {none: walls.length};
        measurements = found;
        localStorage.setItem('openpoint_measure_unit', 'mm'); notifyUI(); await wait();
        const mm = read();
        localStorage.setItem('openpoint_measure_unit', 'ft'); notifyUI(); await wait();
        const inch = read();
        const ref = S[drawOrder[0]].name;
        const s = S.find(q => !q.lock && q.name !== ref && found.some(m => m.a.scan === q.name || m.b.scan === q.name));
        if (s) { moved = [s, s.x]; s.x += 0.03; _vwCache = null; notifyUI(true); await wait(); }
        const after = read();
        document.querySelector('[data-status-accuracy]').click(); await wait();
        const tab = document.querySelector('#bottomTabs-tab-measurements').getAttribute('aria-selected');
        return {n: found.length, mm, inch, after: s ? after : null, tab, open: !panelShut('bottom')};
      } finally {
        if (moved) moved[0].x = moved[1];
        measurements = keep.m; _vwCache = null; notifyUI();
        keep.unit === null ? localStorage.removeItem('openpoint_measure_unit') : localStorage.setItem('openpoint_measure_unit', keep.unit);
      }
    }""")
    if "none" in got:
        pytest.skip(f"the project has no two joined walls of two scans to measure between ({got['none']} joined walls)")
    assert got["mm"], f"the status bar shows no accuracy with {got['n']} measurement(s): {got}"
    r = got["mm"]["r"]
    assert r["diff"]["median_m"] < 1e-6 and got["mm"]["color"] == colour((r["loo"] or r["diff"])["median_m"]), got["mm"]
    assert got["mm"]["text"] == want(got["mm"]["r"], False), got["mm"]
    assert got["inch"]["text"] == want(got["inch"]["r"], True), got["inch"]
    if got["after"]:
        a = got["after"]
        assert a["text"] != got["inch"]["text"], f"moving a scan did not update the bar: {got}"
        assert a["text"] == want(a["r"], True), a
        assert a["color"] == colour((a["r"]["loo"] or a["r"]["diff"])["median_m"]), a
    assert got["tab"] == "true" and got["open"], f"clicking it did not open the Measurements tab: {got}"
    print(
        f"    {got['n']} measurement(s): {got['mm']['text']}; after a 3 cm move: "
        f"{got['after']['text'] + ' (' + got['after']['color'] + ')' if got['after'] else 'no free scan to move'}"
    )


def test_progress_window_opens_centred_moves_resizes_and_is_remembered_and_messages_have_a_tab(page):
    """The progress window opens in the middle; dragging its title moves it and dragging its corner resizes it; both
    survive closing and reopening; a smaller browser keeps it fully on screen; reset puts it back in the middle. Between
    jobs the newest message is on the status bar and opens the Messages tab, which a new message never opens itself."""
    _goto(page)
    page.evaluate("() => localStorage.removeItem('floatingPanel:progress')")
    job = {"id": "fakewin", "state": "running", "progress": {"phase": "pairs", "detail": "1 of 4"}, "stalled": None}
    page.route("**/api/jobs/fakewin", lambda route: route.fulfill(json=job))
    win = page.locator("#progressWindow")
    rect = "() => { const r = $('progressWindow').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; }"
    try:
        page.evaluate("() => { window._qaJob = pollJob('fakewin', () => {}, true); }")
        win.wait_for(state="visible", timeout=5000)
        x, y, w, h = page.evaluate(rect)
        vw, vh = page.viewport_size["width"], page.viewport_size["height"]
        assert abs(x + w / 2 - vw / 2) <= 2 and abs(y + h / 2 - vh / 2) <= 2, f"not centred: {x, y, w, h} in {vw}x{vh}"
        head = win.locator(".floatingPanelHead").bounding_box()
        page.mouse.move(head["x"] + 60, head["y"] + head["height"] / 2)
        page.mouse.down()
        page.mouse.move(head["x"] - 140, head["y"] + head["height"] / 2 - 100, steps=6)
        page.mouse.up()
        x1, y1, _, _ = page.evaluate(rect)
        assert abs(x1 - (x - 200)) <= 2 and abs(y1 - (y - 100)) <= 2, (
            f"dragging the title did not move it: {x, y} -> {x1, y1}"
        )
        page.mouse.move(x1 + w - 3, y1 + h - 3)
        page.mouse.down()
        page.mouse.move(x1 + w + 77, y1 + h + 57, steps=6)
        page.mouse.up()
        _, _, w1, h1 = page.evaluate(rect)
        assert w1 > w + 60 and h1 > h + 40, f"dragging the corner did not resize it: {w, h} -> {w1, h1}"
        win.locator("button", has_text="Hide").click()
        page.locator("[data-status-job]").click()
        win.wait_for(state="visible", timeout=3000)
        x2, y2, w2, h2 = page.evaluate(rect)
        assert max(abs(x2 - x1), abs(y2 - y1), abs(w2 - w1), abs(h2 - h1)) <= 2, "place and size were not remembered"
        page.set_viewport_size({"width": 800, "height": 500})
        page.wait_for_timeout(200)
        x3, y3, w3, h3 = page.evaluate(rect)
        assert x3 >= 0 and y3 >= 0 and x3 + w3 <= 800 and y3 + h3 <= 500, f"off screen at 800x500: {x3, y3, w3, h3}"
        page.set_viewport_size({"width": vw, "height": vh})
        page.wait_for_timeout(200)
        assert abs(page.evaluate(rect)[2] - w1) <= 2, "the remembered size did not come back on a big window"
        win.get_by_label("Put this window back where it starts").click()
        x4, y4, w4, h4 = page.evaluate(rect)
        assert abs(x4 + w4 / 2 - vw / 2) <= 2 and abs(w4 - w) <= 2, f"reset did not put it back: {x4, y4, w4, h4}"
        job["state"] = "done"
        page.wait_for_function("() => !document.querySelector('[data-status-job]')", timeout=5000)
    finally:
        page.unroute("**/api/jobs/fakewin")
        page.set_viewport_size({"width": 1400, "height": 900})
        page.evaluate("() => localStorage.removeItem('floatingPanel:progress')")

    tab = "() => document.querySelector('#bottomTabs [role=tab][aria-selected=true]')?.textContent"
    page.locator("#bottomTabs [role=tab]", has_text="Links from runs").click()
    page.wait_for_timeout(1500)  # let the page's own load-time messages land first
    page.evaluate("() => appendStatus('qa newest message line')")
    msg = page.locator("[data-status-message]")
    page.wait_for_function(
        "() => document.querySelector('[data-status-message]')?.textContent === 'qa newest message line'", timeout=3000
    )
    assert page.evaluate(tab).startswith("Links from runs"), "a new message switched the bottom tab by itself"
    msg.click()
    assert page.evaluate(tab) == "Messages", page.evaluate(tab)
    assert page.locator("#out").is_visible() and "qa newest message line" in page.locator("#out").input_value()
    print("    centred, moved, resized, remembered, on screen at 800x500, reset; newest message opens the Messages tab")
