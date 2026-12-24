"""Browser tests: Measurements and landmarks that tie two scans together."""

from __future__ import annotations

import json
import os
import pytest

from helpers import (
    _save,
    PROJECT_DIR,
    _MADE_UP_SCAN_JS,
    _goto,
    _pick_run,
    _press_run,
    _select_scan_row,
    _show_bottom_tab,
)


@pytest.mark.timeout(320)
def test_a_landmark_named_in_two_scans_links_them_in_a_run(page, project_file):
    """In review, name selected points; the same name (any case) in a second scan shows as "links 2 scans" on the
    Landmarks tab, survives Save and reload, and "Align from my anchors only" runs on it with no drawn link: the
    server's report has one link joining exactly those two scans. Restores the file."""

    def name_selection(name: str) -> None:
        rect = page.locator("#cv").bounding_box()
        cx0, cy0 = rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2
        page.locator('#reviewBar [data-rvtool="box"]').click()
        page.mouse.move(cx0 - 30, cy0 - 30)
        page.mouse.down()
        page.mouse.move(cx0 + 30, cy0 + 30, steps=5)
        page.mouse.up()
        assert page.evaluate("() => review.sel.n") > 0, "the box selected nothing"
        page.locator("#rvLandmark").click()
        assert page.locator("#rvLandmarkForm").is_visible(), "the name form did not open"
        page.locator("#rvLmName").fill(name)
        page.locator("#rvLmKind").select_option("column")
        page.locator("#rvLmName").press("Enter")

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

    _save(page)
    _goto(page)
    assert page.evaluate("() => landmarks.length") == 2, "the landmarks did not survive a reload"

    reports = os.path.join(PROJECT_DIR, "reports")
    before = set(os.listdir(reports)) if os.path.isdir(reports) else set()
    _pick_run(page, "align")
    _press_run(page)
    page.wait_for_function(
        "() => { const t = $('out').value; return t.includes('align done:') || t.includes('ALIGN FAILED'); }",
        timeout=240_000,
    )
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


def test_settle_to_measurements_moves_the_other_scan_until_the_tape_reads_true(page):
    """settlePoses() on made-up scans: a 4 m room, scan a (the reference) sees its west wall, scan b its east wall
    and both see the south wall. b sits 30 mm too far east, so the layout reads 4.03 m where the tape read 4.00 m.
    Settling moves b, not a, until the reading is within 2 mm, and leaves the poses as they were (the workspace applies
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
    print(
        f"    layout read {got['before']:.3f} m, tape 4.000 m; settled to {got['after']:.4f} m by moving the other scan"
    )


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
      try { return await body(); }
      finally { ({S, measurements, drawOrder, appendStatus, draw, renderAll, pushUndo} = keep); _vwCache = null; }"""


def _settle_room(page, bad_m, body):
    return page.evaluate(
        "async () => {"
        + _MADE_UP_SCAN_JS
        + "\n      const BAD_M = "
        + repr(bad_m)
        + ";\n      const body = async () => {"
        + body
        + "};"
        + _SETTLE_ROOM_JS
        + "\n    }"
    )


def test_settle_ignores_a_wall_copy_that_disagrees_and_says_so(page):
    """Robust settle: three scans placed right, but b's copy of the east wall reads 6 cm too far east (clutter, or a
    face that is not the wall). Without a robust loss that copy drags b (and c, which shares the wall) by centimetres.
    Settle re-weighs it away: no scan moves more than 5 mm, the copy is reported as ignored, and the status says so."""
    _goto(page)
    got = _settle_room(
        page,
        0.06,
        """
        measurements = [{id: 'm', a: {scan: 'a', wall: [0, 0, 0, 4], at: [0, 2]}, b: {scan: 'c', wall: [4, 0, 4, 4], at: [4, 2]},
                         site_m: 4.0}];
        const joined = venueWalls().byMember.get('b#2').members.length;
        const r = settlePoses(null);
        const moved = [...r.poses].map(([s, p]) => [s.name, Math.hypot(p.x - s.x, p.y - s.y), Math.abs(p.yaw - s.yaw)]);
        settleToMeasurements();
        return {joined, moved, dropped: r.dropped, said};""",
    )
    assert got["joined"] == 3, (
        f"b's off copy should still be joined to the east wall, or there is nothing to test: {got}"
    )
    for name, d, yaw in got["moved"]:
        assert d < 0.005 and yaw < 0.002, (
            f"scan {name} moved {d * 1000:.1f} mm, {yaw:.4f} rad: the bad copy still pulls: {got}"
        )
    assert [(x["scan"], x["k"]) for x in got["dropped"]] == [("b", 2)] and 0.05 < got["dropped"][0]["off_m"] < 0.07, got
    assert any("ignored 1 wall copy that disagrees" in t and "B scan wall 3" in t for t in got["said"]), got["said"]
    print(f"    b's 6 cm-off copy ignored; scans moved at most {max(d for _, d, _ in got['moved']) * 1000:.1f} mm")


def test_settle_leaves_out_a_measurement_to_a_wall_seen_from_behind(page):
    """A measurement whose second end is on a face seen from the room behind it (facesAway: the tape met that wall's
    other face) pulls nothing, and settle says why; one-scan entries stay out of the 'typically off' figure. The
    measurement it does use is reported with its before and after."""
    _goto(page)
    got = _settle_room(
        page,
        0,
        """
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
        return {away, used: r.used, left: r.away, said};""",
    )
    assert got["away"], f"the fixture's second measurement should read a wall from behind: {got}"
    assert got["left"] == [1] and got["used"] == [0], got
    assert any("M2 left out" in t and "seen from behind" in t for t in got["said"]), got["said"]
    assert any(t.startswith("settled to 1 measurement") and "typically 20 mm off before" in t for t in got["said"]), (
        got["said"]
    )
    assert any(t.strip().startswith("M1 (4.020 m on site): -20 mm before") for t in got["said"]), got["said"]
    print("    the seen-from-behind measurement is left out and named; M1 reported before and after")


def test_settle_keeps_the_same_walls_joined_from_its_first_round_to_its_last(page):
    """Settle moves scans, and moving them can carry a copy out of the wall it was joined to (copies join within 7 cm).
    The grouping is taken once at the start poses: every wall lookup during the settle sees the same copies joined, and
    once the poses are applied a fresh grouping would not (so the scene really would have regrouped)."""
    _goto(page)
    got = _settle_room(
        page,
        0.06,
        """
        // a and b's east copies sit 6 cm apart (joined); c's tape says the room is 7 cm short, so c is pulled west and
        // its east copy ends up more than 7 cm from b's.
        measurements = [{id: 'm', a: {scan: 'a', wall: [0, 0, 0, 4], at: [0, 2]}, b: {scan: 'c', wall: [4, 0, 4, 4], at: [4, 2]},
                         site_m: 3.93}];
        const names = () => JSON.stringify(wallGrouping());
        const start = names(), seen = [], real = venueWalls;
        venueWalls = f => { const r = real(f); seen.push(JSON.stringify(r.walls.map(w => w.members.map(m => m.scan + '#' + m.k)))); return r; };
        let r;
        try { r = settlePoses(null); } finally { venueWalls = real; }
        r.poses.forEach((p, s) => { s.x = p.x; s.y = p.y; s.yaw = p.yaw; }); _vwCache = null;
        return {start, calls: seen.length, changed: seen.filter(g => g !== start).length, regrouped: names() !== start,
                moved: [...r.poses].map(([s, p]) => [s.name, p.x - s.x])};""",
    )
    assert got["calls"] > 3 and got["changed"] == 0, f"the grouping changed during the settle: {got}"
    assert got["regrouped"], f"the scene never regroups, so this test proves nothing: {got}"


def test_the_panel_and_the_settle_read_a_measurement_on_the_copies_that_were_clicked(page):
    """A measurement's tape ran between the two walls that were clicked. b's copy of the east wall is 6 cm off the other
    scans' copies, so the joined wall (the middle copy) reads 4.000 m and b's own copy 4.060 m. The panel reads 4.060 m
    (+30 mm against a tape of 4.030 m) and so does the settle; the joined-wall figure and the disagreement are reported
    beside it, not instead of it."""
    _goto(page)
    got = _settle_room(
        page,
        0.06,
        """
        measurements = [{id: 'm', a: {scan: 'a', wall: [0, 0, 0, 4], at: [0, 2]}, b: {scan: 'b', wall: [4.06, 0, 4.06, 4], at: [4.06, 2]},
                         site_m: 4.03}];
        const r = measureReading(measurements[0]);
        settleToMeasurements();
        return {layout: r.layout_m, diff: r.diff_m, joined: r.joined_m, spread: r.spread_m, disagree: r.copiesDisagree, said};""",
    )
    assert abs(got["layout"] - 4.06) < 1e-6 and abs(got["diff"] - 0.03) < 1e-6, got
    assert abs(got["joined"] - 4.0) < 1e-6 and abs(got["spread"] - 0.06) < 1e-6 and got["disagree"], got
    assert any(t.strip().startswith("M1 (4.030 m on site): +30 mm before") for t in got["said"]), got["said"]


def test_the_measurements_row_says_when_the_copies_of_a_joined_wall_disagree(page):
    """The Measurements tab marks a row whose joined wall's copies sit more than 5 cm apart, and says by how much.
    On the project's own scans: a measurement between two joined walls whose copies agree carries no mark; after one
    scan is slid 6 cm along the wall (so its copy sits 6 cm from the others) the same row does. Everything is put back."""
    _goto(page)
    _show_bottom_tab(page, "measurements")
    got = page.evaluate("""async () => {
      const keepM = measurements, moved = [];
      const len = w => Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]);
      const rows = async () => {
        _vwCache = null; notifyUI();
        await new Promise(res => requestAnimationFrame(() => setTimeout(res, 150)));
        // textContent: the row is in a tab that may not be on show.
        return [...document.querySelectorAll('[data-measure-row]')].map(r => {
          const mark = r.querySelector('[data-copies-disagree]'); return mark && mark.textContent; });
      };
      try {
        const walls = venueWalls().walls.filter(w => w.scans.size >= 2 && w.spread < 0.02).sort((p, q) => len(q) - len(p));
        const W1 = walls[0], a = W1 && W1.members[0];
        const W2 = a && walls.find(w => w !== W1 && w.members.some(m => m.scan !== a.scan));
        if (!W2) return {error: 'the project has no two joined walls seen by two scans', walls: walls.length};
        const b = W2.members.find(m => m.scan !== a.scan);
        const end = m => { const w = effectiveWalls(S.find(s => s.name === m.scan))[m.k];
                           return {scan: m.scan, wall: [w.x1, w.y1, w.x2, w.y2], at: [(w.x1 + w.x2) / 2, (w.y1 + w.y2) / 2]}; };
        measurements = [{id: 'm', a: end(a), b: end(b), site_m: 3.0}];
        const before = await rows(), spreadBefore = measureReading(measurements[0]).spread_m;
        // Slide another scan's copy of the first wall so it lies 6 cm beyond the middle copy.
        const x = W1.members.find(m => m.scan !== a.scan), sx = S.find(s => s.name === x.scan);
        const off = (x.a[0] + x.b[0]) / 2 * W1.n[0] + (x.a[1] + x.b[1]) / 2 * W1.n[1], d = 0.06 - (off - W1.off);
        moved.push([sx, sx.x, sx.y]); sx.x += W1.n[0] * d; sx.y += W1.n[1] * d;
        const after = await rows(), r = measureReading(measurements[0]);
        return {before, after, spreadBefore, spreadAfter: r.spread_m, disagree: r.copiesDisagree};
      } finally {
        measurements = keepM; for (const [s, x, y] of moved) { s.x = x; s.y = y; } _vwCache = null; notifyUI();
      }
    }""")
    assert "error" not in got, got
    assert got["before"] == [None] and got["spreadBefore"] < 0.02, f"copies that agree must carry no mark: {got}"
    assert got["disagree"] and 0.05 < got["spreadAfter"] < 0.07, got
    assert len(got["after"]) == 1 and got["after"][0] and "copies disagree by" in got["after"][0], got


def test_a_measurements_two_ends_are_pinned_to_two_different_scans_and_tab_picks_the_copy(page, project_file):
    """Measure picking on made-up scans in one 4 m room. Scan a sees the west, north and south walls; scan b the east
    and south walls, so only the south wall has copies from both. First end on a's west wall: a's north wall (only a
    saw it) is refused with a plain status line; on the shared south wall the second end pins to b's copy, never a's;
    b's east wall is accepted and the form names both scans. For a first end on the south wall, Tab steps the pinned
    copy from one scan to the other and back. Same-scan entries already saved are flagged in the Measurements list."""
    errors = _goto(page)
    page.locator('[data-view="plan"]').click()
    page.evaluate("() => fitAll()")
    got = page.evaluate(
        """() => {"""
        + _MADE_UP_SCAN_JS
        + """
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
    }"""
    )
    assert got["px"] > 40, f"the 4 m room is only {got['px']:.0f} px across: too small to click its walls apart"
    assert got["first"] == "a", got
    assert got["northVw"] and got["northMember"] is None and got["northRefused"], (
        f"a same-scan second end was not refused: {got}"
    )
    assert got["southPins"] == "b" and got["southChoices"] == ["b"], (
        f"the second end may pin to the first end's scan: {got}"
    )
    assert got["second"] == "b" and got["form"] and "A scan" in got["between"] and "B scan" in got["between"], got
    assert got["n"] == 2 and got["tab1"] != got["tab0"] and got["tab2"] == got["tab0"], (
        f"Tab did not step the copy: {got}"
    )
    assert got["tabPinned"] == got["tab0"], got
    assert not [e for e in errors if "favicon" not in e], errors
    # A saved same-scan measurement (from before the rule) stays, flagged, in the Measurements list.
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
    print(
        f"    same-scan second end refused; the shared wall pins to b; Tab stepped {got['tab0']} -> {got['tab1']} -> {got['tab2']}"
    )


def test_a_site_measurement_is_clicked_on_two_walls_listed_and_saved(page, project_file):
    """Measure tool, Plan view: click a wall, click the wall across, type a distance. The Measurements tab lists it
    against the layout's reading; undo, Save and reload behave. Restores the file."""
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
    site, layout, diff = page.evaluate(
        "() => { const m = measurements[0], r = measureReading(m); return [m.site_m, r.layout_m, r.diff_m]; }"
    )
    assert abs(site - 9.17575) < 1e-4, f"30' 1 1/4\" read as {site} m"
    assert layout > 0.5 and abs(layout - site - diff) < 1e-9, (layout, site, diff)
    assert page.locator("#bottomTabs-tab-measurements").get_attribute("aria-selected") == "true"
    row = page.locator("[data-measure-row='0']").inner_text()
    assert "9.176 m" in row and f"{layout:.3f} m" in row, row
    assert page.evaluate("""() => ["361.25\\"", "30ft 1.25in", "9.17575 m", "9175.75 mm"]
                             .every(t => Math.abs(parseSiteDistance(t, 'm') - 9.17575) < 1e-6)"""), (
        "a distance format misread"
    )
    assert page.evaluate("() => parseSiteDistance('abc', 'm')") is None
    page.keyboard.press("Escape")  # leave the tool, so Ctrl+Z reaches undo
    page.keyboard.press("Control+z")
    assert page.evaluate("() => measurements.length") == 0, "undo did not take the measurement back"
    page.keyboard.press("Control+Shift+z")
    assert page.evaluate("() => measurements.length") == 1, "redo did not bring it back"
    _save(page)
    _goto(page)
    again = page.evaluate("() => measurements.length && measureReading(measurements[0]).layout_m")
    assert again and abs(again - layout) < 1e-6, f"after a reload the layout reads {again}, before {layout}"
    assert abs(project_file.read()["measurements"][0]["site_m"] - 9.17575) < 1e-4, (
        "the measurement is not in the project file"
    )
    print(f"    on site 9.176 m, layout {layout:.3f} m ({diff * 1000:+.0f} mm), kept through undo, Save and a reload")


def test_accuracy_report_reads_each_measurement_with_it_left_out_and_moves_nothing(page):
    """accuracyReport(): b's east wall copy is 2 cm too far east. Three tape measurements across the room (4.000 m);
    the two that end on b read 20 mm long as placed. Each also gets a leave-one-out reading (settled to the other two),
    the summary counts the ones within a quarter inch, and every pose is exactly where it was."""
    _goto(page)
    got = _settle_room(
        page,
        0.02,
        """
        const end = (scan, x, y) => ({scan, wall: [x, 0, x, 4], at: [x, y]});
        measurements = [{id: 'm1', a: end('a', 0, 1), b: end('c', 4, 1), site_m: 4.0},
                        {id: 'm2', a: end('a', 0, 2), b: end('b', 4, 2), site_m: 4.0},
                        {id: 'm3', a: end('c', 0, 3), b: end('b', 4, 3), site_m: 4.0}];
        const poses = () => JSON.stringify(S.map(s => [s.x, s.y, s.yaw]));
        const before = poses();
        const r = accuracyReport();
        return {r, same: poses() === before};""",
    )
    assert got["same"], "accuracyReport moved a scan"
    rows = got["r"]["rows"]
    assert [x["k"] for x in rows] == [0, 1, 2], rows
    assert abs(rows[0]["diff_m"]) < 0.001 and all(abs(x["diff_m"] - 0.02) < 0.001 for x in rows[1:]), rows
    assert all(x["loo_m"] is not None for x in rows), rows
    assert got["r"]["diff"]["n"] == 3 and got["r"]["diff"]["within"] == 1, got["r"]["diff"]
    assert got["r"]["loo"]["n"] == 3, got["r"]["loo"]
    # Leaving a measurement out must read better than as placed for the two that are off, and stay under 8.7 mm.
    assert all(abs(x["loo_m"]) < abs(x["diff_m"]) for x in rows[1:]) and all(abs(x["loo_m"]) < 0.0087 for x in rows), (
        rows
    )
    print(
        "    "
        + ", ".join(
            f"M{x['k'] + 1} {x['diff_m'] * 1000:+.1f} mm placed, {x['loo_m'] * 1000:+.1f} mm left out" for x in rows
        )
    )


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
        return {n: found.length, mm, inch, after: s ? after : null, tab, open: !bottomCollapsed};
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


def test_check_accuracy_button_writes_the_summary_and_moves_nothing(page):
    """The Measurements tab's "check accuracy" button runs accuracyReport() and prints one line. On the project's own
    scans, with one measurement between two joined walls: a line appears, saying either the as-placed median or that
    no measurement between two scans could be read. No scan moves. Everything is put back."""
    _goto(page)
    _show_bottom_tab(page, "measurements")
    got = page.evaluate("""async () => {
      const keepM = measurements;
      const len = w => Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]);
      const tick = () => new Promise(res => requestAnimationFrame(() => setTimeout(res, 250)));
      try {
        const walls = venueWalls().walls.filter(w => w.scans.size >= 2 && w.spread < 0.02).sort((p, q) => len(q) - len(p));
        const end = m => { const w = effectiveWalls(S.find(s => s.name === m.scan))[m.k];
                           return {scan: m.scan, wall: [w.x1, w.y1, w.x2, w.y2], at: [(w.x1 + w.x2) / 2, (w.y1 + w.y2) / 2]}; };
        // A pair of walls the accuracy check can read if there is one; otherwise the last pair tried.
        let found = false;
        for (const W1 of walls) for (const W2 of walls) {
          if (found || W1 === W2) continue;
          for (const a of W1.members) for (const b of W2.members) {
            if (found || a.scan === b.scan) continue;
            measurements = [{id: 'm', a: end(a), b: end(b), site_m: 3.0, entered: '3 m'}];
            found = accuracyReport().rows.length === 1;
          }
        }
        if (!measurements.length || !measurements[0].a) return {error: 'the project has no two joined walls seen by two scans', walls: walls.length};
        const poses = () => JSON.stringify(S.map(s => [s.x, s.y, s.yaw]));
        const before = poses();
        _vwCache = null; notifyUI(); await tick();
        const btn = document.querySelector('[data-check-accuracy]');
        if (!btn) return {noButton: true};
        btn.click(); await tick();
        const line = document.querySelector('[data-accuracy-summary]');
        const text = line ? line.textContent : null;
        btn.parentElement.querySelector('.mc-help-link')?.click(); await tick();
        const entry = document.getElementById('help-checkAccuracy');
        return {text, same: poses() === before, help: !!(entry && entry.offsetParent) && entry.textContent};
      } finally { measurements = keepM; _vwCache = null; notifyUI(); }
    }""")
    assert "error" not in got, got
    assert not got.get("noButton"), "the Measurements tab has no check accuracy button"
    assert got["same"], "the button moved a scan"
    # The page's own wording, either way: the numbers are checked on made-up scans above.
    assert got["text"] and got["text"].startswith(("as placed: median", "no measurement between two scans")), got
    assert got["help"] and "check accuracy" in got["help"], f"the button's '?' did not open Help at its entry: {got}"
    page.keyboard.press("Escape")
    print("    " + got["text"] + "; its '?' opens Help at Check accuracy")


def test_a_measurement_is_fixed_by_dragging_an_end_retyping_the_distance_and_undo(page, project_file):
    """Fix a measurement on the project's own scans, through the page's own controls: "edit" on its row opens the form
    (keep, drop, the two pinned-scan lists) with a handle at each end. Dragging the first end's handle along its wall
    moves that end live and keeps it on the same wall; retyping the distance and pressing Enter keeps both as one undo
    step. Ctrl+Z puts the measurement back, Ctrl+Shift+Z brings the fix back, Esc during an edit puts the edit back,
    and drop takes the measurement off (undo returns it). Restores the file."""
    _goto(page)
    page.locator('[data-view="plan"]').click()
    page.evaluate("() => fitAll()")
    got = page.evaluate("""() => {
      const on = p => p[0] > 20 && p[1] > 20 && p[0] < cv.width - 20 && p[1] < cv.height - 20;
      const len = w => Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]);
      const ws = venueWalls().walls.filter(w => w.scans.size >= 2 && on(w2s(w.a)) && on(w2s(w.b))).sort((p, q) => len(q) - len(p));
      const end = m => { const w = effectiveWalls(S.find(s => s.name === m.scan))[m.k];
                         return {scan: m.scan, wall: wallAt(w), at: [(w.x1 + w.x2) / 2, (w.y1 + w.y2) / 2]}; };
      for (const W1 of ws) for (const a of [...W1.members].sort((p, q) => len(q) - len(p))) for (const W2 of ws) {
        if (W2 === W1 || len(a) < 1) continue;
        const b = W2.members.find(m => m.scan !== a.scan); if (!b) continue;
        measurements = [{id: 'qa-edit', a: end(a), b: end(b), site_m: 3, entered: '3 m', unit: 'm', note: ''}];
        _vwCache = null;
        const r = measureReading(measurements[0]); if (r.gone || r.sameWall) continue;
        // Zoom so the first end's wall copy is at least 240 px long, centred on it.
        const pa = w2s(a.a), pb = w2s(a.b), px = Math.hypot(pb[0] - pa[0], pb[1] - pa[1]);
        if (px < 240) zoomTo(cam.s * 240 / px, (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2);
        renderAll(); return {ok: true, before: JSON.stringify(measurements[0]), wall: W1.members.map(m => m.scan + '#' + m.k).sort()};
      }
      return {ok: false, walls: ws.length};
    }""")
    assert got["ok"], f"the project has no two joined walls on screen, seen by two different scans: {got}"
    before = got["before"]
    state = "() => JSON.stringify(measurements[0] || null)"
    rect = page.locator("#cv").bounding_box()
    # Where the first end's handle is, and a spot a fifth of the way along that end's wall copy (viewport pixels).
    spots = """() => { const m = measurements[0], E = measureEnd(m.a), s = S.find(x => x.name === m.a.scan);
      const w = effectiveWalls(s)[findWall(effectiveWalls(s), m.a.wall)], p = place(s, [w.x1, w.y1]), q = place(s, [w.x2, w.y2]);
      return [w2s(E.p), w2s([p[0] + (q[0] - p[0]) * 0.2, p[1] + (q[1] - p[1]) * 0.2])]; }"""

    _show_bottom_tab(page, "measurements")
    page.locator("[data-editmeasure='qa-edit']").click()
    assert page.locator("#measureForm").is_visible() and page.locator("#msAdd").inner_text() == "keep"
    assert page.locator("#msDrop").is_visible() and page.locator("#msEndA").is_visible()
    assert page.evaluate("() => [tool, view, measureEdit && measureEdit.id]") == ["measure", "plan", "qa-edit"]
    page.wait_for_selector("[data-measure-editing='1']", timeout=5000)
    (hx, hy), (tx, ty) = page.evaluate(spots)
    page.mouse.move(rect["x"] + hx, rect["y"] + hy)
    assert page.evaluate("() => cv.style.cursor") == "grab", "the handle does not show it can be dragged"
    page.mouse.down()
    page.mouse.move(rect["x"] + (hx + tx) / 2, rect["y"] + (hy + ty) / 2, steps=4)
    mid = page.evaluate("() => measurements[0].a.at")
    page.mouse.move(rect["x"] + tx, rect["y"] + ty, steps=4)
    page.mouse.up()
    moved = page.evaluate("""() => { const m = measurements[0], E = measureEnd(m.a);
      return {at: m.a.at, scan: m.a.scan, other: m.b.scan, wall: E && E.vw.members.map(x => x.scan + '#' + x.k).sort()}; }""")
    orig_at = json.loads(before)["a"]["at"]
    assert mid != orig_at, "the end did not follow the handle while dragging"
    assert moved["at"] != orig_at and moved["wall"] == got["wall"] and moved["scan"] != moved["other"], moved
    page.fill("#msValue", "3.5 m")
    page.press("#msValue", "Enter")
    kept = page.evaluate(
        "() => [measurements[0].site_m, measureEdit, $('measureForm').style.display, undoStack.length]"
    )
    assert kept[0] == 3.5 and kept[1] is None and kept[2] == "none", kept
    assert "M1 changed: site 3.500 m" in page.locator("#out").input_value()
    fixed = page.evaluate(state)

    page.keyboard.press("Escape")  # leave the tool, so Ctrl+Z reaches undo
    page.keyboard.press("Control+z")
    assert page.evaluate(state) == before, "undo did not put the measurement back"
    page.keyboard.press("Control+Shift+z")
    assert page.evaluate(state) == fixed, "redo did not bring the fix back"

    # Esc during an edit puts it back, however far the end was dragged.
    page.locator("[data-editmeasure='qa-edit']").click()
    (hx, hy), (tx, ty) = page.evaluate(spots)
    page.mouse.move(rect["x"] + hx, rect["y"] + hy)
    page.mouse.down()
    page.mouse.move(rect["x"] + hx + (hx - tx) * 0.5, rect["y"] + hy + (hy - ty) * 0.5, steps=6)
    page.mouse.up()
    page.keyboard.press("Escape")
    assert page.evaluate(state) == fixed and page.evaluate("() => measureEdit") is None, "Esc did not put the edit back"

    page.locator("[data-editmeasure='qa-edit']").click()
    page.locator("#msDrop").click()
    assert page.evaluate("() => measurements.length") == 0, "drop left the measurement"
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    assert page.evaluate(state) == fixed, "undo did not bring the dropped measurement back"
    print(
        f"    end dragged from {orig_at} to {moved['at']} on the same wall, 3.000 -> 3.500 m, undo, redo, Esc and drop"
    )


def test_an_edit_that_breaks_a_rule_is_refused_and_a_kept_edit_marks_the_settle_out_of_date(page):
    """Made-up scans in one 4 m room: a, b and c see the west, south and east walls, and only c sees a short wall in the
    middle. M1 runs from a's west wall to c's east wall, taped 4.02 m, and is settled to. Editing M1's first end: the
    middle wall (only c, the other end's scan, saw it) and the east wall (the other end's own wall) are refused with the
    reason, and the end stays put. The list re-pins the first end to b's copy. Retyping the distance as 4.00 m and
    keeping it marks the settle out of date in the status and the tab, and a settle now moves c differently."""
    _goto(page)
    page.locator('[data-view="plan"]').click()
    page.evaluate("() => fitAll()")
    got = _settle_room(
        page,
        0,
        """
        const keep2 = {notifyUI, tool, view, settledFor};
        notifyUI = () => {}; tool = 'measure'; view = 'plan';
        try {
          S[2].walls.push(seg(2, 1.5, 2, 2.5)); _vwCache = null;
          const end = (scan, x, y) => ({scan, wall: [x, 0, x, 4], at: [x, y]});
          measurements = [{id: 'm', a: end('a', 0, 2), b: end('c', 4, 2), site_m: 4.02, entered: '4.02 m', unit: 'm', note: ''}];
          const cx0 = () => settlePoses(null).poses.get(S[2]).x;
          const settledC = cx0();
          settleToMeasurements();
          const staleAfterSettle = settleStale();
          startMeasureEdit('m');
          measureEdit.end = 'a';
          const at = (x, y) => w2s([x, y]);
          said.length = 0;
          measureEditDown(...at(2, 2.2));
          const middle = said.join(' | '), afterMiddle = JSON.stringify(measurements[0].a);
          said.length = 0;
          measureEditDown(...at(4, 1));
          const east = said.join(' | '), afterEast = JSON.stringify(measurements[0].a);
          const sel = document.getElementById('msEndA');
          const offered = [...sel.options].map(o => o.value);
          sel.value = [...sel.options].find(o => o.value.startsWith('b#')).value;
          sel.dispatchEvent(new Event('change'));
          const repinned = measurements[0].a.scan;
          document.getElementById('msValue').value = '4.00 m';
          said.length = 0;
          keepMeasureEdit();
          return {settledC, staleAfterSettle, middle, east, afterMiddle, afterEast, offered, repinned,
                  site: measurements[0].site_m, stale: settleStale(), kept: said.join(' | '), editedC: cx0()};
        } finally {
          if (measureEdit) closeMeasureForm();
          ({notifyUI, tool, view, settledFor} = keep2);
          document.getElementById('measureForm').style.display = 'none';
        }""",
    )
    a0 = json.dumps({"scan": "a", "wall": [0, 0, 0, 4], "at": [0, 2]}, separators=(",", ":"))
    assert not got["staleAfterSettle"], got
    assert "only seen by C scan" in got["middle"] and "two different scans" in got["middle"], got
    assert "the wall the other end is on" in got["east"], got
    assert got["afterMiddle"] == a0 and got["afterEast"] == a0, f"a refused edit moved the end: {got}"
    assert sorted(o.split("#")[0] for o in got["offered"]) == ["a", "b"] and got["repinned"] == "b", got
    assert got["site"] == 4.0 and got["stale"], got
    assert "M1 changed: site 4.000 m" in got["kept"] and "last settle to measurements is out of date" in got["kept"], (
        got
    )
    # Taped 4.02 m, c is pulled east (less than 20 mm: b's copies of the shared walls hold it back); taped 4.00 m, it
    # stays put.
    assert got["settledC"] > 0.008 and abs(got["editedC"]) < 0.002, got
    print(
        f"    refused: middle wall and the other end's wall; c settles {got['settledC'] * 1000:.1f} mm, after the edit {got['editedC'] * 1000:.1f} mm"
    )


def test_an_end_on_the_next_rooms_side_of_a_shared_wall_moves_to_this_rooms_side(page):
    """Two made-up rooms: a 4 m living room (x 0 to 4) and a bedroom (x 4.12 to 7) behind a 12 cm wall with a doorway
    near its north end, a sofa and a cabinet in the living room. The names mislead: 'bedroom' and 'kitchen' stand in the
    living room, 'living' and 'den' in the bedroom. A tape from the living room's west wall clicked on the shared
    wall's bedroom side moves to its living-room side (kitchen's copy) and reads 4.00 m; from the bedroom's east wall
    clicked on the living-room side it moves to den's copy and reads 2.88 m, so the two differ from the 7 m by the
    wall's thickness. With no other scan on that side the end stays where it was clicked. Editing an end moves it too."""
    _goto(page)
    page.locator('[data-view="plan"]').click()
    page.evaluate("() => fitAll()")
    got = page.evaluate(
        """() => {"""
        + _MADE_UP_SCAN_JS
        + """
      const keep = {S, measurements, tool, view, draw, appendStatus, notifyUI, renderAll};
      const grid = (x0, x1, y0, y1, nx, ny) => { const p = []; for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++)
        p.push([x0 + (x1 - x0) * (i + 0.5) / nx, y0 + (y1 - y0) * (j + 0.5) / ny]); return p; };
      const sofa = p => p[0] > 1 && p[0] < 2.5 && p[1] > 0.2 && p[1] < 1;
      // Living-room floor (none under the sofa), the sofa's seat at 45 cm, and bedroom floor seen through the doorway.
      const living = grid(0.05, 3.95, 0.05, 2.95, 60, 45).filter(p => !sofa(p));
      const seat = grid(1, 2.5, 0.2, 1, 15, 8), door = grid(4.2, 5, 2.05, 2.9, 8, 8);
      const bed = grid(4.17, 6.95, 0.05, 2.95, 45, 45);
      const pts = (...sets) => sets.flat(), hs = (...sets) => sets.flatMap(([s, z]) => new Array(s.length).fill(z));
      const seg = (x1, y1, x2, y2) => ({x1, y1, x2, y2, kind: 'full'});
      const inLiving = (name, walls) => madeUpScan(name, pts(living, seat, door), hs([living, 0], [seat, 0.45], [door, 0]), walls);
      const inBed = (name, walls) => madeUpScan(name, bed, new Array(bed.length).fill(0), walls);
      S = [inLiving('bedroom', [seg(0, 0, 0, 3), seg(4, 0, 4, 2), seg(0, 0, 4, 0)]),
           inLiving('kitchen', [seg(4, 0, 4, 2), seg(0, 3, 4, 3), seg(3.75, 0.2, 3.75, 1.2)]),
           inBed('living', [seg(7, 0, 7, 3), seg(4.12, 0, 4.12, 2), seg(4.12, 0, 7, 0)]),
           inBed('den', [seg(4.12, 0, 4.12, 2), seg(4.12, 3, 7, 3)])];
      _vwCache = null; measurements = []; measurePending = null; measurePin = null; measureHover = null;
      tool = 'measure'; view = 'plan';
      const said = []; draw = () => {}; appendStatus = t => said.push(t); notifyUI = () => {}; renderAll = () => {};
      const at = (x, y) => w2s([x, y]);
      const tape = (x0, y0, x1, y1) => {
        measurePending = null; said.length = 0;
        measureClick(...at(x0, y0)); measureClick(...at(x1, y1));
        const p = measurePending, m = p && p.b ? {id: 't', a: p.a, b: p.b, site_m: 1} : null;
        closeMeasureForm();
        if (!m) return {picked: false, said: said.join(' | ')};
        const r = measureReading(m);
        return {a: m.a.scan, b: m.b.scan, bx: m.b.wall[0], read: r.layout_m, away: r.facesAway, said: said.join(' | ')};
      };
      try {
        const faces = S.map(s => wallFace(s).map(f => f.by));
        const r = {faces};
        r.fromLiving = tape(0, 1, 4.16, 1);           // second click lands on the bedroom side of the shared wall
        r.fromBedroom = tape(7, 1, 3.96, 1.5);        // second click lands on the living-room side
        S[3].walls = [seg(4.12, 3, 7, 3)]; _vwCache = null;   // now only 'living' saw the bedroom side
        r.unseen = tape(7, 1, 3.96, 1.5);
        S[3].walls = [seg(4.12, 0, 4.12, 2), seg(4.12, 3, 7, 3)]; _vwCache = null;
        // Edit: a saved measurement whose second end is moved by a click on the shared wall's bedroom side.
        measurements = [{id: 'e', a: {scan: 'bedroom', wall: [0, 0, 0, 3], at: [0, 1]}, b: {scan: 'kitchen', wall: [0, 3, 4, 3], at: [2, 3]},
                         site_m: 4, entered: '4 m', unit: 'm', note: ''}];
        startMeasureEdit('e'); measureEdit.end = 'b'; said.length = 0;
        measureEditDown(...at(4.16, 0.5));
        const eb = measurements[0].b;
        r.edit = {b: eb.scan, bx: eb.wall[0], read: measureReading(measurements[0]).layout_m, said: said.join(' | ')};
        keepMeasureEdit();
        return r;
      } finally {
        if (measureEdit) closeMeasureForm();
        ({S, measurements, tool, view, draw, appendStatus, notifyUI, renderAll} = keep);
        measurePending = null; measurePin = null; measureHover = null; _vwCache = null;
        document.getElementById('measureTip').style.display = 'none';
        document.getElementById('measureForm').style.display = 'none';
      }
    }"""
    )
    assert all(by == "floor" for f in got["faces"] for by in f[:2]), (
        f"the fixture's faces should come from the floor: {got}"
    )
    fl, fb, un, ed = got["fromLiving"], got["fromBedroom"], got["unseen"], got["edit"]
    assert fl["a"] == "bedroom" and fl["b"] == "kitchen" and fl["bx"] == 4 and abs(fl["read"] - 4.0) < 1e-6, fl
    assert not fl["away"] and "far side of its wall" in fl["said"] and "KITCHEN scan" in fl["said"], fl
    assert fb["a"] == "living" and fb["b"] == "den" and fb["bx"] == 4.12 and abs(fb["read"] - 2.88) < 1e-6, fb
    assert abs(7 - fl["read"] - fb["read"] - 0.12) < 1e-6, f"the two sides should differ by the wall's 12 cm: {got}"
    assert un["b"] == "bedroom" and un["bx"] == 4 and un["away"] and "far side" not in un["said"], (
        f"with no other scan on that side the end should stay where it was clicked: {un}"
    )
    assert ed["b"] == "kitchen" and ed["bx"] == 4 and abs(ed["read"] - 4.0) < 1e-6 and "far side" in ed["said"], ed
    print(
        f"    shared wall from the living room {fl['read']:.3f} m, from the bedroom {fb['read']:.3f} m; "
        "far-side clicks moved to this room's side, by what the scans saw, not their names"
    )
