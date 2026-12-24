"""Browser tests: Held-back moves: the A-B slider and the best blend."""

from __future__ import annotations


import json
import os

from helpers import PROJECT_DIR, _MADE_UP_SCAN_JS, _goto, _open_settings


def test_a_held_back_move_slides_between_a_and_b_and_accepting_a_blend_is_one_undo(page):
    """The held-back panel on a real scan with a made-up row: A at yaw 179 deg, B 10 cm away at yaw -179 deg. The
    slider moves the scan, 50/50 lands halfway and turns the short way (through 180, not through 0), the saved view
    keeps the pose from before the panel, and Accept this is one undo step back to it."""
    errors = _goto(page)
    got = page.evaluate("""() => {
      const s = S.find(x => x.ready && !x.deleted && !x.lock); if (!s) return null;
      const other = S.find(x => x !== s && x.ready && !x.deleted);
      const orig = {x: s.x, y: s.y, yaw: s.yaw, dz: s.dz || 0};
      const kept = {x_m: orig.x, y_m: orig.y, z_m: orig.dz, yaw_deg: 179};
      const suggested = {x_m: orig.x + 0.10, y_m: orig.y, z_m: orig.dz + 0.02, yaw_deg: -179};
      heldBack = [{scan: s.name, kept, suggested, moved_m: 0.1, turned_deg: 2, helped: other ? [[other.name, 0.3, 0.6]] : [],
                   hurt: []}];
      heldBackShow(0);
      const r = {panel: !!$('hbPanel'), fits: document.querySelectorAll('[data-hb-fit]').length + ($('hbFits').textContent ? 0 : -1)};
      const sl = $('hbT'); sl.value = 250; sl.dispatchEvent(new Event('input'));
      r.quarter = {x: s.x - orig.x, yaw: s.yaw * 180 / Math.PI};
      $('hbHalf').click();
      r.half = {x: s.x - orig.x, dz: (s.dz || 0) - orig.dz, yaw: ((s.yaw * 180 / Math.PI) % 360 + 360) % 360};
      const saved = heldBackSaveView(s);
      r.savedSame = Math.abs(saved.x - orig.x) < 1e-9 && Math.abs(saved.yaw - orig.yaw) < 1e-9;
      const n0 = undoStack.length;
      $('hbAccept').click();
      r.undoSteps = undoStack.length - n0;
      r.accepted = {x: s.x - orig.x, panel: !!$('hbPanel'), left: heldBack.length};
      undo();
      r.back = {x: s.x - orig.x, yaw: s.yaw - orig.yaw, dz: (s.dz || 0) - orig.dz};
      return r;
    }""")
    if got is None:
        print("    no unlocked scan in the QA project: skipped")
        return
    assert got["panel"], got
    assert abs(got["quarter"]["x"] - 0.025) < 1e-6, f"the slider did not move the scan a quarter of the way: {got}"
    assert abs(got["half"]["x"] - 0.05) < 1e-6 and abs(got["half"]["dz"] - 0.01) < 1e-6, f"50/50 is not halfway: {got}"
    assert abs(got["half"]["yaw"] - 180) < 1e-6, f"50/50 turned the long way round (through 0): {got}"
    assert got["savedSame"], "the autosave would save the preview pose, not the real one"
    assert got["undoSteps"] == 1, f"Accept this took {got['undoSteps']} undo steps"
    assert abs(got["accepted"]["x"] - 0.05) < 1e-6 and not got["accepted"]["panel"] and got["accepted"]["left"] == 0, (
        got
    )
    assert max(abs(v) for v in got["back"].values()) < 1e-9, f"one undo did not put the scan back: {got}"
    assert not [e for e in errors if "favicon" not in e], errors
    print(
        f"    1/4 -> {got['quarter']['x'] * 100:.1f} cm; 50/50 -> {got['half']['x'] * 100:.1f} cm, yaw "
        f"{got['half']['yaw']:.1f} deg (short way); Accept this = {got['undoSteps']} undo step, undo put it back"
    )


def test_best_blend_leans_to_the_crisp_neighbour_and_two_crisp_ones_that_disagree_get_a_warning(page):
    """Made-up scans: m is a 2 x 2 m wall at x = 0. Neighbour q has the same wall at x = 0 (it wants A), p at
    x = 0.10 m (it wants B, where m sits at x = 0.10). With q crisp (5 mm) and p fuzzy (3 cm), Best blend lands near
    A; with both equally fuzzy, near halfway. With both crisp (5 mm) the 10 cm disagreement is far over 3 sigma, so
    the panel shows the bent-scan warning and Best blend leaves the scan where it is."""
    errors = _goto(page)
    got = page.evaluate(
        """() => {"""
        + _MADE_UP_SCAN_JS
        + """
      const keep = {S, draw, renderProps, appendStatus, sel, selection, heldBack, heldBackAt, cam: {...cam}};
      const ys = [], hs = []; for (let i = 0; i < 40; i++) for (let j = 0; j < 40; j++) { ys.push(i * 0.05); hs.push(j * 0.05); }
      const scan = (name, i, x0) => ({...madeUpScan(name, ys.map(y => [x0, y]), hs, []), i});
      S = [scan('m', 0, 0), scan('p', 1, 0.10), scan('q', 2, 0)];
      draw = () => {}; renderProps = () => {}; appendStatus = () => {};
      const kept = {x_m: 0, y_m: 0, z_m: 0, yaw_deg: 0}, suggested = {x_m: 0.10, y_m: 0, z_m: 0, yaw_deg: 0};
      const run = (sp, sq) => {
        heldBack = [{scan: 'm', kept, suggested, moved_m: 0.1, turned_deg: 0, helped: [['p', 0.2, 0.9]], hurt: [['q', 0.9, 0.2]],
                     sigma: {p: {sigma_m: sp}, q: {sigma_m: sq}}}];
        S[0].x = 0;
        heldBackShow(0);
        const r = {adviceAtOpen: $('hbAdvice').style.display !== 'none' ? $('hbAdvice').textContent : ''};
        $('hbBest').click();
        r.t = hbT; r.x = S[0].x; r.advice = $('hbAdvice').style.display !== 'none' ? $('hbAdvice').textContent : '';
        r.review = !!$('hbReview');
        _hbShowFits();                   // the rows redraw on the next frame; draw them now to read them
        r.fits = [...document.querySelectorAll('[data-hb-fit]')].map(e => e.textContent);
        heldBackClose();
        return r;
      };
      try {
        return {crispFuzzy: run(0.03, 0.005), even: run(0.02, 0.02), crispCrisp: run(0.005, 0.005)};
      } finally {
        heldBackClose();
        ({S, draw, renderProps, appendStatus, sel, selection, heldBack, heldBackAt} = keep); Object.assign(cam, keep.cam);
        requestDraw();
      }
    }"""
    )
    cf, ev, cc = got["crispFuzzy"], got["even"], got["crispCrisp"]
    assert cf["t"] < 0.15 and not cf["advice"], f"Best blend did not lean to the crisp neighbour (q, at A): {cf}"
    assert abs(ev["t"] - 0.5) < 0.1 and not ev["advice"], f"equally fuzzy neighbours should meet near halfway: {ev}"
    assert "both crisp and still disagree" in cc["adviceAtOpen"], f"no bent-scan warning on open: {cc}"
    assert "both crisp and still disagree by 10.0 cm" in cc["advice"] and cc["review"], cc
    assert cc["t"] == 0 and cc["x"] == 0, f"Best blend moved the scan despite the warning: {cc}"
    assert len(cf["fits"]) == 2, cf
    assert not [e for e in errors if "favicon" not in e], errors
    print(f"    crisp q / fuzzy p: t = {cf['t']:.3f}; even: t = {ev['t']:.3f}; crisp / crisp: warning, scan left at A")


def test_no_difference_is_learned_and_settings_can_forget_it_and_switch_learning_off(page):
    """No difference leaves the scan at A and sends a tie, which the server keeps with the run's clues for that scan.
    Settings shows the count, Forget what I taught it clears it, and with the switch off an answer is not sent."""
    errors = _goto(page)
    name = page.evaluate("() => { const s = S.find(x => x.ready && !x.deleted && !x.lock); return s ? s.name : null; }")
    if name is None:
        print("    no unlocked scan in the QA project: skipped")
        return
    clue_path = os.path.join(PROJECT_DIR, "choice-clues.json")
    show = """() => {
      const s = S.find(x => x.ready && !x.deleted && !x.lock);
      const kept = {x_m: s.x, y_m: s.y, z_m: s.dz || 0, yaw_deg: s.yaw * 180 / Math.PI};
      heldBack = [{scan: s.name, kept, suggested: {...kept, x_m: kept.x_m + 0.1}, moved_m: 0.1, turned_deg: 0, helped: [], hurt: []}];
      heldBackShow(0); $('hbB').click();
      return heldBack[0];
    }"""
    try:
        row = page.evaluate(show)
        x0 = row["kept"]["x_m"]
        entry = {"kind": "held_back", "t": [0, 0.25, 0.5, 0.75, 1], "start": row["kept"], "end": row["suggested"]}
        with open(clue_path, "w") as fh:
            json.dump({"at": "2026-12-23T10:00:00Z", "scans": {name: {**entry, "nbrs": {"x": [[0.1] * 24] * 5}}}}, fh)
        with page.expect_response(lambda r: r.url.endswith("/api/choice")) as resp:
            page.locator("#hbSame").click()
        st = resp.value.json()
        x_after = page.evaluate(f"() => S.find(x => x.name === {json.dumps(name)}).x")
        assert st["recorded"] and st["with_clues"] and st["n"] == 1, st
        assert abs(x_after - x0) < 1e-9, "No difference moved the scan off A"
        line = json.loads(open(os.path.join(PROJECT_DIR, "choices.jsonl")).read().splitlines()[-1])
        assert line["answer"] == "tie" and line["scan"] == name and line["clues"]["x"]["A"] == [0.1] * 24, line

        _open_settings(page, "Saved versions")
        status = page.locator("#learnStatus")
        status.filter(has_text="Learned from 1 choice so far").wait_for(timeout=5000)
        page.once("dialog", lambda d: d.accept())
        page.locator("#btnForgetChoices").click()
        status.filter(has_text="Learned from 0 choices").wait_for(timeout=5000)
        assert not os.path.exists(os.path.join(PROJECT_DIR, "choices.jsonl"))

        with page.expect_response(lambda r: r.url.endswith("/api/choices")):
            page.locator("#cbLearnChoices").set_checked(False)
        status.filter(has_text="Off.").wait_for(timeout=5000)
        page.keyboard.press("Escape")
        page.evaluate(show)
        sent = []
        page.on("request", lambda r: sent.append(r.url) if r.url.endswith("/api/choice") else None)
        page.locator("#hbSame").click()
        page.wait_for_timeout(500)
        assert not sent and not os.path.exists(os.path.join(PROJECT_DIR, "choices.jsonl")), sent
    finally:
        page.evaluate("() => api('/api/choices', {learn: true, forget: true})")
        if os.path.exists(clue_path):
            os.remove(clue_path)
    assert not [e for e in errors if "favicon" not in e], errors
    print(f"    No difference recorded as a tie with clues for {name}; Forget cleared it; switched off, nothing sent")
