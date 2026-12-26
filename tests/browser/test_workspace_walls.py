"""Browser tests: Walls, floors and ceilings marked in review, and the wall thickness report."""

from __future__ import annotations

import json
import os
import pytest

from helpers import (
    PROJECT_DIR,
    _MADE_UP_SCAN_JS,
    _goto,
    _menu_item,
    _review_step,
    _save,
    _scan_point_screen_pos,
    _select_scan_row,
)


def test_floor_and_ceiling_marks_drag_type_select_and_survive_a_reload(page, project_file):
    """In review the floor and ceiling show as planes; the floor label drags in side view, the ceiling can be typed,
    selected points can be marked floor, "as found" resets, and the Floor height panel's buttons set the same marks.
    Restores the project file."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    page.locator('[data-view="side"]').click()
    _menu_item(page, "mReviewScan")
    page.wait_for_function("() => getComputedStyle($('reviewBar')).display !== 'none'")
    planes = page.evaluate("(i) => markPlanes(S[i]).map(p => [p.key, p.h, p.tag])", scan_i)
    assert [p[0] for p in planes] == ["floor_h_m", "ceiling_h_m"], f"expected a floor and a ceiling plane: {planes}"
    assert float(page.locator("#rvFloor").input_value()) == 0.0

    rect = page.locator("#cv").bounding_box()
    x, y, w, h = planes[0][2]
    per_m = page.evaluate("() => cam.s * Math.max(Math.cos(ele * D2R), 0.05)")
    page.mouse.move(rect["x"] + x + w / 2, rect["y"] + y + h / 2)
    page.mouse.down()
    page.mouse.move(rect["x"] + x + w / 2, rect["y"] + y + h / 2 - 30, steps=5)
    page.mouse.up()
    dragged = page.evaluate("(i) => S[i].floor_h_m", scan_i)
    assert dragged is not None and abs(dragged - 30 / per_m) < 0.02, (
        f"floor dragged to {dragged}, expected {30 / per_m:.3f}"
    )

    _review_step(page, "floor")
    page.locator("#rvCeil").fill("2.4")
    page.locator("#rvCeil").press("Enter")
    assert page.evaluate("(i) => S[i].ceiling_h_m", scan_i) == 2.4, "typing the ceiling did not set it"
    page.locator("#rvUndo").click()
    assert page.evaluate("(i) => S[i].ceiling_h_m", scan_i) is None, "Undo did not take the typed ceiling back"

    tags = page.evaluate("(i) => markPlanes(S[i]).map(p => p.tag)", scan_i)
    for frac in [k / 20 for k in range(1, 20)]:  # a real point the view itself can be clicked on,
        pt = _scan_point_screen_pos(page, scan_i, k_frac=frac)  # not under the review bar, clear of both labels
        on_view = page.evaluate(
            "(p) => [[-25,-25],[25,25],[0,0]].every(([dx,dy]) => document.elementFromPoint(p.x + dx, p.y + dy) === cv)",
            {"x": rect["x"] + pt["x"], "y": rect["y"] + pt["y"]},
        )
        if on_view and all(
            not (t[0] - 40 < pt["x"] < t[0] + t[2] + 40 and t[1] - 40 < pt["y"] < t[1] + t[3] + 40) for t in tags
        ):
            break
    bx, by = rect["x"] + pt["x"], rect["y"] + pt["y"]
    page.locator('#reviewBar [data-rvtool="box"]').click()
    page.mouse.move(bx - 25, by - 25)
    page.mouse.down()
    page.mouse.move(bx + 25, by + 25, steps=4)
    page.mouse.up()
    assert page.evaluate("() => review.sel.n") > 0, "the box over a real point selected nothing"
    med = page.evaluate(
        """(i) => { const s = S[i], hs = [];
        review.sel.mask.forEach((v, k) => { if (v) hs.push(s.h[k]); }); hs.sort((a, b) => a - b); return hs[hs.length >> 1]; }""",
        scan_i,
    )
    page.locator("#rvFloorSel").click()
    assert abs(page.evaluate("(i) => S[i].floor_h_m", scan_i) - med) < 0.001, "selected points did not set the floor"
    page.locator("#rvMarksReset").click()
    assert page.evaluate("(i) => [S[i].floor_h_m, S[i].ceiling_h_m]", scan_i) == [None, None]
    page.locator("#rvDone").click()

    band_h = page.evaluate("(i) => [...S[i].bands].sort((a, b) => b.h - a.h)[0].h", scan_i)
    page.locator('#bands [data-set="ceiling"]').first.click()  # bands are listed highest first
    assert page.evaluate("(i) => S[i].ceiling_h_m", scan_i) == round(band_h, 3), (
        "the panel's ceiling button did nothing"
    )
    _save(page)
    _goto(page)
    assert page.evaluate("(i) => S[i].ceiling_h_m", scan_i) == round(band_h, 3), (
        "the ceiling mark did not survive a reload"
    )
    print(
        f"    floor dragged to {dragged:.3f} m, typed ceiling undone, floor from selection {med:.3f} m, "
        f"panel ceiling {band_h:.2f} m saved and reloaded"
    )


def test_walls_move_delete_and_add_in_review_and_the_server_applies_the_same(page, project_file):
    """In review, Plan view, the Walls tool drags a wall out, Delete removes one, a drag on empty space draws one; Undo
    works; saved and reloaded, the server's rule gives the walls the page shows."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    page.locator('[data-view="plan"]').click()
    _menu_item(page, "mReviewScan")
    page.locator('#reviewBar [data-rvtool="walls"]').click()
    n0 = page.evaluate("(i) => effectiveWalls(S[i]).length", scan_i)
    assert n0 >= 2, f"need two detected walls, the scan has {n0}"
    rect = page.locator("#cv").bounding_box()

    def wall_mid(k):
        return page.evaluate(
            """([i, k]) => { const s = S[i], w = effectiveWalls(s)[k];
            const a = w2s(place(s, [w.x1, w.y1])), b = w2s(place(s, [w.x2, w.y2]));
            const len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
            return {x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, nx: -(b[1] - a[1]) / len, ny: (b[0] - a[0]) / len}; }""",
            [scan_i, k],
        )

    clickable = [
        k
        for k in range(n0)
        if page.evaluate(
            "(p) => document.elementFromPoint(p.x, p.y) === cv",
            {"x": rect["x"] + wall_mid(k)["x"], "y": rect["y"] + wall_mid(k)["y"]},
        )
    ]
    assert len(clickable) >= 2, f"only walls {clickable} of {n0} can be clicked in this view"
    first, second = clickable[0], clickable[1]
    m = wall_mid(first)
    page.mouse.move(rect["x"] + m["x"], rect["y"] + m["y"])
    page.mouse.down()
    page.mouse.move(rect["x"] + m["x"] + 30 * m["nx"], rect["y"] + m["y"] + 30 * m["ny"], steps=5)
    page.mouse.up()
    edits = page.evaluate("(i) => S[i].wall_edits", scan_i)
    cam_s = page.evaluate("() => cam.s")
    assert len(edits) == 1 and edits[0]["op"] == "move" and abs(abs(edits[0]["by"]) - 30 / cam_s) < 0.02, (
        edits,
        30 / cam_s,
    )

    # The picked wall's end dot drags its end in X and Y.
    end = page.evaluate(
        """(i) => { const s = S[i], w = review.wallSel, b = w2s(place(s, [w[2], w[3]]));
        const a = w2s(place(s, [w[0], w[1]])), len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
        return {x: b[0], y: b[1], ux: (b[0] - a[0]) / len, uy: (b[1] - a[1]) / len}; }""",
        scan_i,
    )
    page.mouse.move(rect["x"] + end["x"], rect["y"] + end["y"])
    page.mouse.down()
    page.mouse.move(rect["x"] + end["x"] + 25 * end["ux"] + 10, rect["y"] + end["y"] + 25 * end["uy"], steps=5)
    page.mouse.up()
    edits = page.evaluate("(i) => S[i].wall_edits", scan_i)
    assert len(edits) == 2 and edits[1]["op"] == "ends", f"dragging the end dot did not set the wall's ends: {edits}"
    assert page.locator("#rvWallRemove").is_enabled(), "Remove wall is greyed out with a wall picked"

    m = wall_mid(second if second < first else second)  # the moved wall stays at its index
    page.mouse.click(rect["x"] + m["x"], rect["y"] + m["y"])
    page.locator("#rvWallRemove").click()
    assert page.evaluate("(i) => effectiveWalls(S[i]).length", scan_i) == n0 - 1, (
        "Remove wall did not remove the picked wall"
    )
    assert page.locator("#rvWallRemove").is_disabled(), "Remove wall stays live with nothing picked"
    assert not page.locator("#rvWallTags").is_visible(), "the contains boxes show with no wall picked"

    k = next(
        k
        for k in range(n0 - 1)
        if page.evaluate(  # with a wall picked, tick what it contains
            "(p) => document.elementFromPoint(p.x, p.y) === cv",
            {"x": rect["x"] + wall_mid(k)["x"], "y": rect["y"] + wall_mid(k)["y"]},
        )
    )
    m = wall_mid(k)
    page.mouse.click(rect["x"] + m["x"], rect["y"] + m["y"])
    page.locator('#rvWallTags [data-walltag="door"]').check()
    page.locator('#rvWallTags [data-walltag="window"]').check()
    assert page.evaluate("() => pickedWall().contains") == ["door", "window"], "the ticks did not reach the wall"
    page.locator('#rvWallTags [data-walltag="window"]').uncheck()
    assert page.evaluate("() => pickedWall().contains") == ["door"], "unticking did not take window off"
    page.evaluate("() => { review.wallSel = null; reviewRefreshBar(); draw(); }")  # pick nothing again

    spot = page.evaluate(
        """([i, rx, ry]) => {           // a clickable stretch of the view, off every wall
        for (let y = cv.height * 0.35; y < cv.height * 0.9; y += 20) for (let x = 60; x < cv.width - 200; x += 40) {
            const ok = [0, 130].every(dx => document.elementFromPoint(rx + x + dx, ry + y) === cv)
                && wallHitPlan(S[i], x, y) === null;
            if (ok) return [x, y];
        } return null; }""",
        [scan_i, rect["x"], rect["y"]],
    )
    assert spot, "no empty, clickable stretch of the view to draw a wall on"
    page.mouse.move(rect["x"] + spot[0], rect["y"] + spot[1])
    page.mouse.down()
    page.mouse.move(rect["x"] + spot[0] + 130, rect["y"] + spot[1], steps=5)
    page.mouse.up()
    assert page.evaluate("(i) => effectiveWalls(S[i]).filter(w => w.source === 'hand').length", scan_i) == 1, (
        "a drag on empty space did not draw a wall"
    )
    page.locator("#rvUndo").click()
    assert page.evaluate("(i) => effectiveWalls(S[i]).filter(w => w.source === 'hand').length", scan_i) == 0, (
        "Undo kept the drawn wall"
    )
    page.locator("#rvRedo").click()
    page.locator("#rvDone").click()

    _save(page)
    _goto(page)
    shown = page.evaluate(
        "(i) => effectiveWalls(S[i]).map(w => [w.x1, w.y1, w.x2, w.y2, w.source || '', (w.contains || []).join()])",
        scan_i,
    )
    detected, saved_edits = page.evaluate("(i) => [S[i].walls, S[i].wall_edits]", scan_i)
    assert len(saved_edits) == 7, f"seven edits (three of them ticks) should survive the reload: {saved_edits}"
    from open_point_stitch.wall_checks import apply_wall_edits

    server, missed = apply_wall_edits(detected, saved_edits)
    server = [
        [w["x1"], w["y1"], w["x2"], w["y2"], w.get("source", ""), ",".join(w.get("contains", []))] for w in server
    ]
    assert (
        missed == 0
        and len(server) == len(shown)
        and all(a[4:] == b[4:] and max(abs(x - y) for x, y in zip(a[:4], b[:4])) < 1e-6 for a, b in zip(server, shown))
    ), (server, shown)
    from open_point_stitch.wall_checks import frozen  # 0.29.0: edits frozen when the wall finder changes

    kept = frozen(detected, saved_edits, "test")
    page_kept = page.evaluate(
        "(e) => applyWallEdits([{i: 0, x1: 0, y1: 0, x2: 1, y2: 0}], e)"
        ".map(w => [w.x1, w.y1, w.x2, w.y2, w.source || '', (w.contains || []).join()])",
        kept,
    )
    assert len(page_kept) == len(server) and all(
        a[4:] == b[4:] and max(abs(x - y) for x, y in zip(a[:4], b[:4])) < 1e-3 for a, b in zip(server, page_kept)
    ), (server, page_kept)
    print(
        f"    walls: moved one {abs(edits[0]['by']) * 100:.0f} cm, set its ends, removed one, drew one (undone, redone); "
        f"after reload the server's rule gives the same {len(shown)} walls as the page"
    )


@pytest.mark.timeout(320)
def test_wall_thickness_report_from_the_measure_menu(page):
    """Measure > Check wall thickness (inches): a plain summary and a line per wall naming the scans and how far each is
    off, in inches."""
    _goto(page)
    _menu_item(page, "mWallReport")
    page.wait_for_function(
        "() => /WALL THICKNESS|no wall was found|WALL CHECK FAILED/.test($('out').value)", timeout=280_000
    )
    text = page.locator("#out").input_value()
    assert "WALL CHECK FAILED" not in text, text
    assert "WALL THICKNESS:" in text and " in thick" in text and "scans:" in text, text
    if PROJECT_DIR:
        with open(os.path.join(PROJECT_DIR, "reports", "wall_thickness.json")) as fh:  # reports/
            saved = json.load(fh)
        assert (
            saved["summary"]["walls"] >= 3 and saved["walls"][0]["thickness_in"] >= saved["walls"][-1]["thickness_in"]
        ), saved["summary"]
        # The bent-scan check ran on the same placed scans without error (the QA layout may share no wall).
        bent = saved.get("bent_scans")
        assert bent is not None and "error" not in bent and isinstance(bent.get("flags"), list), bent
        print(f"    bent-scan check: {bent['checked']} scans checked, {len(bent['flags'])} flagged")
        # The project's wall thickness: in the report, in the project file for the next run, and in the page's settle.
        model = saved["wall_model"]
        with open(os.path.join(PROJECT_DIR, "placement.json")) as fh:
            assert json.load(fh).get("wall_model") == model, model
        assert 0.05 <= model["thickness_m"] <= 0.30 and page.evaluate("() => wallThicknessM") == model["thickness_m"]
        assert "settle keeps the two sides of a wall" in text, text[-400:]
        print(f"    wall thickness for settle: {model['thickness_m'] * 100:.1f} cm from {model['walls_used']} wall(s)")
    print("    " + [l for l in text.splitlines() if "WALL THICKNESS:" in l][0].strip()[:200])


def test_joined_walls_keep_a_walls_two_faces_apart_and_sit_at_the_middle_copy(page):
    """venueWalls() on made-up scans: a 12 cm wall seen from each side stays two faces (one-way-round copies used to
    be joined); three copies of one face, 0, 1 and 6 cm, are joined at the middle copy (the average would be 2.3 cm);
    and a measurement across the room flags a wall clicked from behind."""
    _goto(page)
    got = page.evaluate("""() => {
      const keep = S;
      // A scan at local (0,0) sees points on one side of its walls; xy of points in its own frame.
      const scan = (name, x, walls, pts) => ({name, ready: true, deleted: false, x, y: 0, yaw: 0, humanX: x, humanY: 0,
        humanYaw: 0, walls, wall_edits: [], xy: new Float32Array(pts.flat()), h: new Float32Array(pts.length)});
      // Floor points (h = 0), dense enough that the floor shows which face each scan saw.
      const cloud = (x0, x1) => { const p = []; for (let i = 0; i < 800; i++) p.push([x0 + (x1 - x0) * (i % 40) / 40, (i / 40 | 0) * 0.2]); return p; };
      // Wall between rooms along y, faces at x = 0 (seen from x < 0) and x = 0.12 (seen from x > 0).
      const w = (x, kind) => ({x1: x, y1: 0, x2: x, y2: 4, kind: 'full'});
      S = [scan('west', 0, [w(0), w(-3)], cloud(-2.9, -0.1)),
           scan('east', 0, [w(0.12)], cloud(0.2, 2.9)),
           scan('west2', 0, [w(0.01)], cloud(-2.9, -0.1)),
           scan('west3', 0, [w(0.06)], cloud(-2.9, -0.1))];
      _vwCache = null;
      try {
      const vw = venueWalls(), of = k => vw.byMember.get(k);
      const west = of('west#0'), east = of('east#0');
      var r = {apart: west !== east, westMembers: west.members.length, westOff: Math.abs(west.off),
                 eastFacesEast: east.n[0] > 0, westFacesWest: west.n[0] < 0};
      // Across the west room: wall at x=-3 to the west face (fine), and to the east scan's copy (seen from behind).
      const m = (scanB) => measureReading({a: {scan: 'west', wall: [-3, 0, -3, 4], at: [-3, 2]},
                                            b: {scan: scanB, wall: scanB === 'east' ? [0.12, 0, 0.12, 4] : [0, 0, 0, 4], at: [0, 2]}, site_m: 3});
      r.front = m('west'); r.back = m('east');
      } finally { S = keep; _vwCache = null; }
      return {apart: r.apart, westMembers: r.westMembers, westOff: r.westOff, eastFacesEast: r.eastFacesEast,
              westFacesWest: r.westFacesWest, frontAway: r.front.facesAway, frontM: r.front.layout_m,
              frontJoinedM: r.front.joined_m, backAway: r.back.facesAway, backM: r.back.layout_m};
    }""")
    assert got["apart"] and got["eastFacesEast"] and got["westFacesWest"], got
    assert got["westMembers"] == 3 and abs(got["westOff"] - 0.01) < 1e-6, (
        f"west face not joined at its middle copy: {got}"
    )
    # The reading is on the copy that was clicked (at 0 cm); the joined wall, at its middle copy, would read 3.01 m.
    assert not got["frontAway"] and abs(got["frontM"] - 3.0) < 1e-6 and abs(got["frontJoinedM"] - 3.01) < 1e-6, got
    assert got["backAway"] and abs(got["backM"] - 3.12) < 1e-6, got
    print(
        "    a wall's two faces stay apart; one face joined at its middle copy; a wall clicked from behind is flagged"
    )


def test_the_floor_not_clutter_through_a_doorway_says_which_face_of_a_wall_a_scan_saw(page):
    """wallFacing() reads only floor points, as wall_checks.face_from_points does. Two scans either side of a 12 cm
    wall along y, faces at x = 0 (west) and 0.12 (east). The east scan also sees, through a doorway, a tall cabinet
    and a little floor in the west room: counted at every height the cabinet would win. Signs stay right, the two faces
    stay two joined walls, a scan whose floor cannot tell and whose centre is near the wall is unsure (sign 0) and
    stands alone next to a sure face, and Measure mode draws without errors."""
    errors = _goto(page)
    got = page.evaluate("""() => {
      const keep = S;
      const scan = (name, x, walls, pts) => ({name, ready: true, deleted: false, x, y: 0, yaw: 0, humanX: x, humanY: 0,
        humanYaw: 0, walls, wall_edits: [], xy: new Float32Array(pts.flatMap(p => [p[0], p[1]])),
        h: new Float32Array(pts.map(p => p[2]))});
      const grid = (x0, x1, y0, y1, h, nx, ny) => { const p = []; for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++)
        p.push([x0 + (x1 - x0) * (i + 0.5) / nx, y0 + (y1 - y0) * (j + 0.5) / ny, h]); return p; };
      const w = x => ({x1: x, y1: 0, x2: x, y2: 4, kind: 'full'});
      // West scan: its own floor. East scan: its own floor, plus through the doorway (y 1.6-2.4) a cabinet 0.15-2.2 m
      // high at x = -0.4 and a strip of west floor.
      const westPts = grid(-3, -0.05, 0, 4, 0, 30, 40);
      const eastPts = [...grid(0.17, 3, 0, 4, 0, 30, 40), ...grid(-0.6, -0.2, 1.6, 2.4, 0, 4, 8)];
      for (let z = 0.15; z < 2.2; z += 0.05) for (let y = 1.6; y < 2.4; y += 0.05) eastPts.push([-0.4, y, z]);
      // Unsure: a scan that saw a sliver of floor on both sides, started 0.2 m east of the east face.
      const unsurePts = [...grid(-0.9, -0.15, 0, 4, 0, 5, 20), ...grid(0.27, 0.95, 0, 4, 0, 5, 20)];
      S = [scan('west', -2, [w(2)], westPts.map(p => [p[0] + 2, p[1], p[2]])),
           scan('east', 2, [w(-1.88)], eastPts.map(p => [p[0] - 2, p[1], p[2]])),
           scan('unsure', 0.32, [w(-0.2)], unsurePts.map(p => [p[0] - 0.32, p[1], p[2]]))];
      _vwCache = null;
      try {
        // Every height, as the workspace once counted: the east scan's far side wins.
        const e = S[1], allH = [0, 0];
        for (let k = 0; k < nPoints(e); k++) { const d = -(e.xy[2 * k] + 1.88); if (Math.abs(d) > 0.05 && Math.abs(d) < 0.8) allH[d > 0 ? 0 : 1]++; }
        const vw = venueWalls(), of = k => vw.byMember.get(k);
        const r = {west: wallFacing(S[0])[0], east: wallFacing(S[1])[0], unsure: wallFacing(S[2])[0],
          unsureFace: wallFace(S[2])[0], apart: of('west#0') !== of('east#0'),
          westFacesWest: of('west#0').n[0] < 0, eastFacesEast: of('east#0').n[0] > 0,
          unsureAlone: of('unsure#0').members.length === 1 && !of('unsure#0').members[0].faceSure,
          eastAllHeights: allH};
        tool = 'measure'; view = 'plan'; drawMeasurements();
        return r;
      } finally { S = keep; _vwCache = null; tool = 'navigate'; }
    }""")
    # The wall runs y 0 -> 4, so +1 = points on its west (left) side.
    assert got["west"] == 1 and got["east"] == -1, f"floor did not say which face each scan saw: {got}"
    assert got["eastAllHeights"][0] > got["eastAllHeights"][1], (
        f"the fixture's cabinet should win at every height: {got}"
    )
    assert got["apart"] and got["westFacesWest"] and got["eastFacesEast"], got
    assert got["unsure"] == 0 and not got["unsureFace"]["sure"] and got["unsureAlone"], got
    assert not [e for e in errors if "favicon" not in e], errors
    print("    floor points, not a cabinet seen through the doorway, set each face; an unsure copy stands alone")


def test_settle_keeps_a_walls_two_faces_the_walls_thickness_apart(page):
    """Two made-up rooms either side of a 12 cm wall: a (the reference) saw room A (x 0 to 4), b saw room B (x 4.12
    to 7), so the wall's two faces are copies of different joined walls. b sits 3 cm too far east, then 3 cm too far
    west (the faces 9 cm apart). Settle moves b until they read 12 cm apart within 2 mm, never onto each other. With
    the project's thickness changed to 10 cm, the same wall settles 10 cm apart."""
    _goto(page)
    got = page.evaluate(
        """() => {"""
        + _MADE_UP_SCAN_JS
        + """
      const keep = {S, drawOrder, wallThicknessM};
      const grid = (x0, x1, y0, y1, nx, ny) => { const p = []; for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++)
        p.push([x0 + (x1 - x0) * (i + 0.5) / nx, y0 + (y1 - y0) * (j + 0.5) / ny]); return p; };
      const roomA = grid(0.05, 3.95, 0.05, 2.95, 40, 30), roomB = grid(4.17, 6.95, 0.05, 2.95, 30, 30);
      const seg = (x1, y1, x2, y2) => ({x1, y1, x2, y2, kind: 'full'});
      S = [madeUpScan('a', roomA, new Array(roomA.length).fill(0), [seg(0, 0, 0, 3), seg(4, 0, 4, 3)]),
           madeUpScan('b', roomB, new Array(roomB.length).fill(0), [seg(4.12, 0, 4.12, 3), seg(7, 0, 7, 3)])];
      drawOrder = [0, 1];
      const run = (dx, t) => {
        wallThicknessM = t; S[1].x = S[1].humanX = dx; _vwCache = null;
        const across = settleFacePairs(null).filter(p => p.across).length, p = settlePoses(null).poses.get(S[1]);
        const left = S[1].x === dx, keepB = [S[1].x, S[1].y, S[1].yaw];
        [S[1].x, S[1].y, S[1].yaw] = [p.x, p.y, p.yaw];
        const gap = place(S[1], [4.12, 1.5])[0] - 4;   // b's face against a's, at b's copy's middle
        [S[1].x, S[1].y, S[1].yaw] = keepB;
        return {across, gap, dy: p.y, yaw: p.yaw, left};
      };
      try {
        return {faces: S.map(s => wallFace(s).map(f => f.by)), east: run(0.03, 0.12), west: run(-0.03, 0.12),
                thinner: run(0, 0.10)};
      } finally { ({S, drawOrder, wallThicknessM} = keep); _vwCache = null; }
    }"""
    )
    assert all(by == "floor" for f in got["faces"] for by in f), (
        f"the fixture's faces should come from the floor: {got}"
    )
    for key, want in (("east", 0.12), ("west", 0.12), ("thinner", 0.10)):
        r = got[key]
        assert r["across"] == 1 and r["left"], f"{key}: one pair across the wall, and the pose put back: {got}"
        assert abs(r["gap"] - want) < 0.002 and abs(r["dy"]) < 0.005 and abs(r["yaw"]) < 0.002, f"{key}: {r}"
    print(
        f"    faces settled {got['east']['gap'] * 100:.1f} cm and {got['west']['gap'] * 100:.1f} cm apart "
        f"(wall 12 cm); {got['thinner']['gap'] * 100:.1f} cm with the project's thickness at 10 cm"
    )
