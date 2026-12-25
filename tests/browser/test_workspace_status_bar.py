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
