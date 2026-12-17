"""Browser tests: Measurements and landmarks that tie two scans together."""
from __future__ import annotations

import json
import os
import pytest

from helpers import (
    PROJECT_DIR,
    _MADE_UP_SCAN_JS,
    _goto,
    _keep_project_file,
    _pick_run,
    _press_run,
    _put_back,
    _select_scan_row,
    _show_bottom_tab,
)


@pytest.mark.timeout(320)
def test_a_landmark_named_in_two_scans_links_them_in_a_run(page):
    """In review, name selected points; the same name (any case) in a second scan shows as "links 2 scans" on the
    Landmarks tab, survives Save and reload, and "Align from my anchors only" runs on it with no drawn link: the
    server's report has one link joining exactly those two scans. Restores the file."""
    if not PROJECT_DIR:
        print("SKIP: PROJECT_DIR not set")
        return
    placement_path = os.path.join(PROJECT_DIR, "placement.json")
    with open(placement_path, "rb") as fh:
        original = fh.read()

    def name_selection(name: str) -> None:
        rect = page.locator("#cv").bounding_box()
        cx0, cy0 = rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2
        page.locator('#reviewBar [data-rvtool="box"]').click()
        page.mouse.move(cx0 - 30, cy0 - 30); page.mouse.down(); page.mouse.move(cx0 + 30, cy0 + 30, steps=5)
        page.mouse.up()
        assert page.evaluate("() => review.sel.n") > 0, "the box selected nothing"
        page.locator("#rvLandmark").click()
        assert page.locator("#rvLandmarkForm").is_visible(), "the name form did not open"
        page.locator("#rvLmName").fill(name)
        page.locator("#rvLmKind").select_option("column")
        page.locator("#rvLmName").press("Enter")

    try:
        _goto(page)
        assert page.evaluate("() => anchors.length") == 0, "this test needs a project with no drawn anchors"
        page.locator('[data-view="plan"]').click()
        a = _select_scan_row(page, 0)
        b = int(page.locator("#scanlist .scan").nth(1).get_attribute("data-i"))
        page.evaluate("(ab) => { selection = new Set(ab); renderAll(); }", [a, b])
        page.locator("#sbReviewSelected").click()
        name_selection("QA Column")
        assert "same name in another scan" in page.locator("#out").input_value()
        page.locator("#rvNext").click()
        assert page.evaluate("() => review.i") == b
        name_selection("qa  column")
        assert "Also marked in" in page.locator("#out").input_value(), page.locator("#out").input_value()[-300:]
        assert 'value="QA Column"' in page.evaluate("() => $('lmNames').innerHTML"), "the used name is not offered"
        page.locator("#rvDone").click()
        _show_bottom_tab(page, "landmarks")
        row = page.locator("#landmarksList").inner_text()
        assert "QA Column (column)" in row and "links 2 scans" in row, row

        with page.expect_response(lambda r: r.url.endswith("/api/placement") and r.request.method == "POST"):
            page.locator("#bSave").click()
        _goto(page)
        assert page.evaluate("() => landmarks.length") == 2, "the landmarks did not survive a reload"

        reports = os.path.join(PROJECT_DIR, "reports")
        before = set(os.listdir(reports)) if os.path.isdir(reports) else set()
        _pick_run(page, "align")
        _press_run(page)
        page.wait_for_function(
            "() => { const t = $('out').value; return t.includes('align done:') || t.includes('ALIGN FAILED'); }",
            timeout=240_000)
        log = page.locator("#out").input_value()
        assert "ALIGN FAILED" not in log, log[-600:]
        new = sorted(f for f in os.listdir(reports) if f.startswith("align_anchors_pairs") and f not in before)
        assert new, "the run wrote no anchors report"
        with open(os.path.join(reports, new[-1])) as fh:
            report = json.load(fh)
        names = page.evaluate("(ab) => ab.map(i => S[i].name)", [a, b])
        pairs = {frozenset((r["scan"], r["against"])) for r in report["rows"]}
        assert report["n_anchors"] == 1 and pairs == {frozenset(names)}, (report["n_anchors"], pairs)
        print(f"    named in 2 scans, kept through a reload, and the run matched {names[0]} with {names[1]} on it")
    finally:
        with open(placement_path, "wb") as fh:
            fh.write(original)


def test_settle_to_measurements_moves_the_other_scan_until_the_tape_reads_true(page):
    """settlePoses() on made-up scans: a 4 m room, scan a (the reference) sees its west wall, scan b its east wall
    and both see the south wall. b sits 30 mm too far east, so the layout reads 4.03 m where the tape read 4.00 m.
    Settling moves b, not a, until the reading is within 2 mm, and leaves the poses as they were (the bench applies
    them with one undo step)."""
    _goto(page)
    got = page.evaluate("""() => {
      const keepS = S, keepM = measurements, keepO = drawOrder;
      // Floor points (h = 0) across the room, so each wall's face is read from the floor, not guessed: a guessed face
      // can point out of the room, and settle leaves out a measurement to a wall seen from behind.
      const pts = []; for (let i = 0; i < 1600; i++) pts.push([0.1 + 3.8 * (i % 40) / 40, 0.1 + 3.8 * (i / 40 | 0) / 40]);
      const seg = (x1, y1, x2, y2) => ({x1, y1, x2, y2, kind: 'full'});
      const scan = (name, x, walls) => ({name, ready: true, deleted: false, lock: false, x, y: 0, yaw: 0, humanX: x,
        humanY: 0, humanYaw: 0, walls, wall_edits: [], xy: new Float32Array(pts.flat()), h: new Float32Array(pts.length)});
      S = [scan('a', 0, [seg(0, 0, 0, 4), seg(0, 0, 4, 0)]), scan('b', 0.03, [seg(4, 0, 4, 4), seg(0, 0, 4, 0)])];
      drawOrder = [0, 1];
      measurements = [{id: 'm', a: {scan: 'a', wall: [0, 0, 0, 4], at: [0, 2]}, b: {scan: 'b', wall: [4, 0, 4, 4], at: [4, 2]},
                       site_m: 4.0}];
      _vwCache = null;
      try {
        const before = measureReading(measurements[0]).layout_m;
        const got = settlePoses(null);
        const pb = got.poses.get(S[1]);
        const bx = S[1].x;
        S[1].x = pb.x; S[1].y = pb.y; S[1].yaw = pb.yaw; _vwCache = null;
        const after = measureReading(measurements[0]).layout_m;
        return {before, after, pulled: got.pulled, aMoved: got.poses.has(S[0]), bLeftAlone: bx === 0.03, dy: pb.y, yaw: pb.yaw};
      } finally { S = keepS; measurements = keepM; drawOrder = keepO; _vwCache = null; }
    }""")
    assert abs(got["before"] - 4.03) < 1e-6 and got["pulled"] == 1, got
    assert not got["aMoved"] and got["bLeftAlone"], f"the reference moved, or settlePoses left a pose changed: {got}"
    # One measurement and one shared wall leave a little turn free: some of the fix may come as a small turn of b
    # with the matching sideways shift that keeps the shared south wall in place.
    assert abs(got["after"] - 4.0) < 0.002 and abs(got["dy"]) < 0.005 and abs(got["yaw"]) < 0.0035, got
    print(f"    layout read {got['before']:.3f} m, tape 4.000 m; settled to {got['after']:.4f} m by moving the other scan")


# Three made-up scans in one 4 m room (floor points, so each wall's face is sure). Each sees the west, south and east
# walls; b's copy of the east wall is BAD_M too far east. `body` runs with S, measurements and drawOrder swapped in
# and appendStatus collecting into `said`; everything is put back after.
_SETTLE_ROOM_JS = """
      const keep = {S, measurements, drawOrder, appendStatus, draw, renderAll, pushUndo};
      const floor = []; for (let i = 0; i < 30; i++) for (let j = 0; j < 30; j++) floor.push([0.1 + 3.8 * (i + 0.5) / 30, 0.1 + 3.8 * (j + 0.5) / 30]);
      const seg = (x1, y1, x2, y2) => ({x1, y1, x2, y2, kind: 'full'});
      const scan = (name, eastX) => madeUpScan(name, floor, new Array(floor.length).fill(0),
        [seg(0, 0, 0, 4), seg(0, 0, 4, 0), seg(eastX, 0, eastX, 4)]);
      S = [scan('a', 4), scan('b', 4 + BAD_M), scan('c', 4)];
      drawOrder = [0, 1, 2];
      const said = []; appendStatus = t => said.push(t); draw = () => {}; renderAll = () => {}; pushUndo = () => {};
      _vwCache = null;
      try { return body(); }
      finally { ({S, measurements, drawOrder, appendStatus, draw, renderAll, pushUndo} = keep); _vwCache = null; }"""


def _settle_room(page, bad_m, body):
    return page.evaluate("() => {" + _MADE_UP_SCAN_JS + "\n      const BAD_M = " + repr(bad_m) +
                         ";\n      const body = () => {" + body + "};" + _SETTLE_ROOM_JS + "\n    }")


def test_settle_ignores_a_wall_copy_that_disagrees_and_says_so(page):
    """Robust settle: three scans placed right, but b's copy of the east wall reads 6 cm too far east (clutter, or a
    face that is not the wall). Without a robust loss that copy drags b (and c, which shares the wall) by centimetres.
    Settle re-weighs it away: no scan moves more than 5 mm, the copy is reported as ignored, and the status says so."""
    _goto(page)
    got = _settle_room(page, 0.06, """
        measurements = [{id: 'm', a: {scan: 'a', wall: [0, 0, 0, 4], at: [0, 2]}, b: {scan: 'c', wall: [4, 0, 4, 4], at: [4, 2]},
                         site_m: 4.0}];
        const joined = venueWalls().byMember.get('b#2').members.length;
        const r = settlePoses(null);
        const moved = [...r.poses].map(([s, p]) => [s.name, Math.hypot(p.x - s.x, p.y - s.y), Math.abs(p.yaw - s.yaw)]);
        settleToMeasurements();
        return {joined, moved, dropped: r.dropped, said};""")
    assert got["joined"] == 3, f"b's off copy should still be joined to the east wall, or there is nothing to test: {got}"
    for name, d, yaw in got["moved"]:
        assert d < 0.005 and yaw < 0.002, f"scan {name} moved {d * 1000:.1f} mm, {yaw:.4f} rad: the bad copy still pulls: {got}"
    assert [(x["scan"], x["k"]) for x in got["dropped"]] == [("b", 2)] and 0.05 < got["dropped"][0]["off_m"] < 0.07, got
    assert any("ignored 1 wall copy that disagrees" in t and "B scan wall 3" in t for t in got["said"]), got["said"]
    print(f"    b's 6 cm-off copy ignored; scans moved at most {max(d for _, d, _ in got['moved']) * 1000:.1f} mm")


def test_settle_leaves_out_a_measurement_to_a_wall_seen_from_behind(page):
    """A measurement whose second end is on a face seen from the room behind it (facesAway: the tape met that wall's
    other face) pulls nothing, and settle says why; one-scan entries stay out of the 'typically off' figure. The
    measurement it does use is reported with its before and after."""
    _goto(page)
    got = _settle_room(page, 0, """
        // a and b also see a wall 1 m beyond the east one. M2 runs from it back to b's east wall, whose face looks
        // into the room, away from M2's other end: the tape met the east wall's far face. M3 has both ends on a.
        S[0].walls.push(seg(5, 0, 5, 4)); S[1].walls.push(seg(5, 0, 5, 4)); _vwCache = null;
        const end = (scan, x, y) => ({scan, wall: [x, 0, x, 4], at: [x, y]});
        measurements = [{id: 'ok', a: end('a', 0, 2), b: end('c', 4, 2), site_m: 4.02},
                        {id: 'away', a: end('a', 5, 1), b: end('b', 4, 1), site_m: 1.0},
                        {id: 'one', a: end('a', 0, 3), b: end('a', 4, 3), site_m: 3.0}];
        const away = measureReading(measurements[1]).facesAway;
        const r = settlePoses(null);
        settleToMeasurements();
        return {away, used: r.used, left: r.away, said};""")
    assert got["away"], f"the fixture's second measurement should read a wall from behind: {got}"
    assert got["left"] == [1] and got["used"] == [0], got
    assert any("M2 left out" in t and "seen from behind" in t for t in got["said"]), got["said"]
    assert any(t.startswith("settled to 1 measurement") and "typically 20 mm off before" in t for t in got["said"]), got["said"]
    assert any(t.strip().startswith("M1 (4.020 m on site): -20 mm before") for t in got["said"]), got["said"]
    print("    the seen-from-behind measurement is left out and named; M1 reported before and after")


def test_a_measurements_two_ends_are_pinned_to_two_different_scans_and_tab_picks_the_copy(page):
    """Measure picking on made-up scans in one 4 m room. Scan a sees the west, north and south walls; scan b the east
    and south walls, so only the south wall has copies from both. First end on a's west wall: a's north wall (only a
    saw it) is refused with a plain status line; on the shared south wall the second end pins to b's copy, never a's;
    b's east wall is accepted and the form names both scans. For a first end on the south wall, Tab steps the pinned
    copy from one scan to the other and back. Same-scan entries already saved are flagged in the Measurements list."""
    errors = _goto(page)
    page.locator('[data-view="plan"]').click()
    page.evaluate("() => fitAll()")
    got = page.evaluate("""() => {""" + _MADE_UP_SCAN_JS + """
      const keep = {S, measurements, tool, view, draw, appendStatus};
      const grid = (x0, x1, y0, y1, nx, ny) => { const p = []; for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++)
        p.push([x0 + (x1 - x0) * (i + 0.5) / nx, y0 + (y1 - y0) * (j + 0.5) / ny]); return p; };
      const floor = grid(0.1, 3.9, 0.1, 3.9, 30, 30);
      const scan = (name, walls) => madeUpScan(name, floor, new Array(floor.length).fill(0), walls);
      const seg = (x1, y1, x2, y2) => ({x1, y1, x2, y2, kind: 'full'});
      S = [scan('a', [seg(0, 0, 0, 4), seg(0, 4, 4, 4), seg(0, 0, 4, 0)]),
           scan('b', [seg(4, 0, 4, 4), seg(0, 0.005, 4, 0.005)])];
      _vwCache = null; measurements = []; measurePending = null; measurePin = null;
      tool = 'measure'; view = 'plan';
      const said = []; draw = () => {}; appendStatus = t => said.push(t);
      const at = (x, y) => w2s([x, y]);
      const hover = p => { measureMouse = p; measureHover = measureHit(p[0], p[1]); return measureHover; };
      const tab = () => window.dispatchEvent(new KeyboardEvent('keydown', {key: 'Tab', bubbles: true, cancelable: true}));
      try {
        const r = {px: Math.hypot(at(4, 0)[0] - at(0, 0)[0], at(4, 0)[1] - at(0, 0)[1])};
        const west = at(0, 2), north = at(2, 4), south = at(2, 0.002), east = at(4, 2);
        measureClick(...west);
        r.first = measurePending && measurePending.a.scan;
        const hn = hover(north); r.northMember = hn && hn.member; r.northVw = !!hn;
        said.length = 0; measureClick(...north);
        r.northRefused = !measurePending.b && said.some(t => t.includes('only seen by A scan') && t.includes('another scan saw'));
        const hs = hover(south); r.southPins = hs && hs.member && hs.member.scan; r.southChoices = hs && hs.choices.map(m => m.scan);
        hover(east); measureClick(...east);
        r.second = measurePending && measurePending.b && measurePending.b.scan;
        r.form = document.getElementById('measureForm').style.display !== 'none';
        r.between = document.getElementById('msBetween').textContent;
        closeMeasureForm();
        // Tab, for a first end on the shared south wall.
        const h0 = hover(south); r.tab0 = h0.member.scan; r.n = h0.choices.length;
        tab(); r.tab1 = measureHover.member.scan;
        tab(); r.tab2 = measureHover.member.scan;
        measureClick(...south); r.tabPinned = measurePending && measurePending.a.scan;
        measurePending = null; measurePin = null; measureHover = null;
        return r;
      } finally {
        ({S, measurements, tool, view, draw, appendStatus} = keep);
        measurePending = null; measurePin = null; measureHover = null; _vwCache = null;
        document.getElementById('measureTip').style.display = 'none';
        document.getElementById('measureForm').style.display = 'none';
      }
    }""")
    assert got["px"] > 40, f"the 4 m room is only {got['px']:.0f} px across: too small to click its walls apart"
    assert got["first"] == "a", got
    assert got["northVw"] and got["northMember"] is None and got["northRefused"], f"a same-scan second end was not refused: {got}"
    assert got["southPins"] == "b" and got["southChoices"] == ["b"], f"the second end may pin to the first end's scan: {got}"
    assert got["second"] == "b" and got["form"] and "A scan" in got["between"] and "B scan" in got["between"], got
    assert got["n"] == 2 and got["tab1"] != got["tab0"] and got["tab2"] == got["tab0"], f"Tab did not step the copy: {got}"
    assert got["tabPinned"] == got["tab0"], got
    assert not [e for e in errors if "favicon" not in e], errors
    # A saved same-scan measurement (from before the rule) stays, flagged, in the Measurements list.
    if PROJECT_DIR:
        kept = _keep_project_file()
        try:
            flagged = page.evaluate("""() => {
              const s = S.find(x => x.ready && !x.deleted && effectiveWalls(x).length >= 2); if (!s) return false;
              const ws = effectiveWalls(s), e = k => ({scan: s.name, wall: wallAt(ws[k]), at: [ws[k].x1, ws[k].y1]});
              measurements.push({id: 'ms-one', a: e(0), b: e(1), site_m: 3, entered: '3 m', unit: 'm', note: ''});
              renderAll(); return true;
            }""")
            if flagged:
                _show_bottom_tab(page, "measurements")
                page.wait_for_selector("[data-measure-one-scan]", timeout=5000)
                assert "doesn't check placement" in page.locator("[data-measure-one-scan]").first.inner_text()
        finally:
            _put_back(page, kept)
    print(f"    same-scan second end refused; the shared wall pins to b; Tab stepped {got['tab0']} -> {got['tab1']} -> {got['tab2']}")


def test_a_site_measurement_is_clicked_on_two_walls_listed_and_saved(page):
    """Measure tool, Plan view: click a wall, click the wall across, type a distance. The Measurements tab lists it
    against the layout's reading; undo, Save and reload behave. Restores the file."""
    if not PROJECT_DIR:
        print("SKIP: PROJECT_DIR not set")
        return
    placement_path = os.path.join(PROJECT_DIR, "placement.json")
    with open(placement_path, "rb") as fh:
        original = fh.read()
    try:
        _goto(page)
        page.locator('[data-view="plan"]').click()
        page.evaluate("() => fitAll()")
        page.locator('[data-tool="measure"]').click()
        # The longest joined wall on screen, then the farthest joined wall parallel to it that another scan saw (the
        # two ends must be on two scans), each clicked a third of the way along its longest copy (screen coordinates).
        pick = """(first) => {
          const r = cv.getBoundingClientRect(), on = p => p[0] > 5 && p[1] > 5 && p[0] < cv.width - 5 && p[1] < cv.height - 5;
          const ws = venueWalls().walls.filter(w => on(w2s(w.a)) && on(w2s(w.b)));
          const len = w => Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]);
          const mlen = m => Math.hypot(m.b[0] - m.a[0], m.b[1] - m.a[1]);
          const A = ws.reduce((x, w) => len(w) > len(x) ? w : x);
          const pt = (w, ok) => { const m = w.members.filter(ok).reduce((x, y) => mlen(y) > mlen(x) ? y : x);
                                  const a = w2s(m.a), b = w2s(m.b); return [r.left + a[0] + (b[0] - a[0]) / 3, r.top + a[1] + (b[1] - a[1]) / 3]; };
          if (!first) return pt(A, () => true);
          const other = m => m.scan !== first.scan;
          const par = ws.filter(w => w !== A && Math.abs(w.n[0] * A.n[0] + w.n[1] * A.n[1]) > 0.999 && len(w) > 0.8 && w.members.some(other));
          // A parallel wall's normal may point the other way, which flips the sign of its offset: compare along A's.
          const gap = w => Math.abs(Math.sign(w.n[0] * A.n[0] + w.n[1] * A.n[1]) * w.off - A.off);
          return pt(par.reduce((x, w) => gap(w) > gap(x) ? w : x), other);
        }"""
        x, y = page.evaluate(pick, None)
        page.mouse.move(x, y)
        page.mouse.click(x, y)
        x, y = page.evaluate(pick, page.evaluate("() => measurePending && measurePending.a"))
        page.mouse.move(x, y)
        page.mouse.click(x, y)
        page.wait_for_selector("#measureForm", state="visible")
        page.fill("#msValue", "30' 1 1/4\"")
        page.press("#msValue", "Enter")
        assert page.evaluate("() => measurements.length") == 1, "Enter in the distance box added no measurement"
        site, layout, diff = page.evaluate("() => { const m = measurements[0], r = measureReading(m); return [m.site_m, r.layout_m, r.diff_m]; }")
        assert abs(site - 9.17575) < 1e-4, f"30' 1 1/4\" read as {site} m"
        assert layout > 0.5 and abs(layout - site - diff) < 1e-9, (layout, site, diff)
        assert page.locator("#bottomTabs-tab-measurements").get_attribute("aria-selected") == "true"
        row = page.locator("[data-measure-row='0']").inner_text()
        assert "9.176 m" in row and f"{layout:.3f} m" in row, row
        assert page.evaluate("""() => ["361.25\\"", "30ft 1.25in", "9.17575 m", "9175.75 mm"]
                                 .every(t => Math.abs(parseSiteDistance(t, 'm') - 9.17575) < 1e-6)"""), "a distance format misread"
        assert page.evaluate("() => parseSiteDistance('abc', 'm')") is None
        page.keyboard.press("Escape")                                     # leave the tool, so Ctrl+Z reaches undo
        page.keyboard.press("Control+z")
        assert page.evaluate("() => measurements.length") == 0, "undo did not take the measurement back"
        page.keyboard.press("Control+Shift+z")
        assert page.evaluate("() => measurements.length") == 1, "redo did not bring it back"
        with page.expect_response(lambda r: r.url.endswith("/api/placement") and r.request.method == "POST"):
            page.locator("#bSave").click()
        _goto(page)
        again = page.evaluate("() => measurements.length && measureReading(measurements[0]).layout_m")
        assert again and abs(again - layout) < 1e-6, f"after a reload the layout reads {again}, before {layout}"
        with open(placement_path) as fh:
            assert abs(json.load(fh)["measurements"][0]["site_m"] - 9.17575) < 1e-4, "the measurement is not in the project file"
        print(f"    on site 9.176 m, layout {layout:.3f} m ({diff * 1000:+.0f} mm), kept through undo, Save and a reload")
    finally:
        _put_back(page, (placement_path, original))
