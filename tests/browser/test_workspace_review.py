"""Browser tests: Review view: removing points, labels, stairs, colour and the as-imported view."""

from __future__ import annotations

import base64
import json
import os
import pytest

from helpers import (
    PROJECT_DIR,
    WORKSPACE_URL,
    _canvas_rect,
    _clip_on,
    _goto,
    _menu_item,
    _open_tilt_and_details,
    _pick_run,
    _pose,
    _press_run,
    _reload,
    _restore_and_rebuild_plain,
    _review_finish,
    _review_step,
    _save,
    _scan_point_screen_pos,
    _select_scan_row,
    _show_bottom_tab,
    _to_viewport,
    _type_x,
    call,
)


def test_exclude_region_roundtrip(page):
    """Draw an exclusion region with the Exclude tool, see it listed, Save writes it to the project file, it survives a
    reload, and restoring it removes it. Whether alignment and export skip the full-resolution points is covered by
    tests/backend/quick/test_exclusions.py."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    scan_name = page.evaluate("(i) => S.find(x => x.i === i).name", scan_i)
    pt = _scan_point_screen_pos(page, scan_i)
    rect = _canvas_rect(page)
    vx, vy = _to_viewport(rect, (pt["x"], pt["y"]))

    page.locator('[data-view="plan"]').click()
    page.locator('[data-tool="exclude"]').click()
    page.mouse.move(vx - 25, vy - 25)
    page.mouse.down()
    page.mouse.move(vx + 25, vy + 25, steps=4)
    page.mouse.up()

    n_exclusions = page.evaluate("() => exclusions.length")
    assert n_exclusions == 1, f"expected 1 exclusion after the drag, got {n_exclusions}"
    rows = page.locator("#exclusionsList .projectRow")
    assert rows.count() == 1, "the drawn exclusion did not appear in the sidebar list"

    page.locator("#bSave").click()
    page.wait_for_function("() => $('out').value.includes('saved to')", timeout=10_000)

    saved = call(f"{WORKSPACE_URL}/api/placement", "GET", timeout=10)
    saved_exclusions = saved.get("exclusions", [])
    assert len(saved_exclusions) == 1, (
        f"server saved {len(saved_exclusions)} exclusion(s), expected 1: {saved_exclusions}"
    )
    assert saved_exclusions[0]["scan"] == scan_name, (
        f"saved exclusion names {saved_exclusions[0]['scan']!r}, expected {scan_name!r}"
    )

    _reload(page)
    reloaded_n = page.evaluate("() => exclusions.length")
    assert reloaded_n == 1, f"after reload, {reloaded_n} exclusion(s) survived, expected 1"

    _show_bottom_tab(page, "exclusions")
    page.locator("#exclusionsList [data-restore]").click()
    after_restore = page.evaluate("() => exclusions.length")
    assert after_restore == 0, "restore did not remove the exclusion from the in-page list"

    # Save again so the restore reaches the server, and the exclusion does not leak into later tests.
    page.locator("#bSave").click()
    page.wait_for_function("() => $('out').value.includes('saved to')", timeout=10_000)
    saved_after = call(f"{WORKSPACE_URL}/api/placement", "GET", timeout=10)
    assert saved_after.get("exclusions", []) == [], "restored exclusion is still on the server after saving"
    print(f"    excluded a region of {scan_name!r}, saved, survived reload, restored, re-saved clean")


def test_an_exclude_box_started_on_the_spin_handle_is_a_box_not_a_spin(page):
    """Under the exclude tool, a drag that begins on the selected scan's spin handle draws a box, not a turn."""
    _goto(page)
    _select_scan_row(page, 0)
    page.locator('[data-view="plan"]').click()
    page.locator('[data-tool="exclude"]').click()
    g = page.evaluate(
        "() => { const g = gizmoAt(S[sel]); return {kx: g.kx, ky: g.ky, cx: g.c[0], cy: g.c[1], yaw: S[sel].yaw}; }"
    )
    rect = _canvas_rect(page)
    sx, sy = _to_viewport(rect, (g["kx"], g["ky"]))
    # To beside the centre, not onto it: at yaw 0 the handle is straight above the centre, and a box with no width
    # is a click.
    ex, ey = _to_viewport(rect, (g["cx"] + 30, g["cy"]))
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(ex, ey, steps=6)
    page.mouse.up()
    yaw = page.evaluate("() => S[sel].yaw")
    assert yaw == g["yaw"], f"the scan turned from {g['yaw']} to {yaw}"
    assert page.evaluate("() => exclusions.length") == 1, "the drag did not make an exclusion box"
    print("    exclude box from the spin handle: scan did not turn, one exclusion made (not saved)")


def test_review_panel_sits_above_the_view_and_shows_only_the_picked_tools_controls(page):
    """The review panel is docked above the view, never over it, from 911x480 to 1920x1080; each tool shows its own
    section only (Selection for Box, Lasso and Brush, Wall for Walls, neither for View with nothing selected); the
    finishing buttons stay put whichever tool is picked; nothing in the panel overlaps or is cut off, the When
    finished button included; the Y and Z slice bars keep at least 80 px and touch neither each other, the X bar, the view cube nor
    the zoom slider; Done gives the view its height back."""
    _goto(page)
    before = page.viewport_size
    _select_scan_row(page, 0)
    page.locator('[data-view="plan"]').click()
    view_h = page.evaluate("() => $('stage').getBoundingClientRect().height")
    page.locator("#sbSelectAll").click()  # the fullest top row: Previous and the slider for the other scans too
    _menu_item(page, "mReviewScan")
    page.wait_for_function("() => getComputedStyle($('reviewBar')).display !== 'none'")
    page.locator("#rvOthers").check()
    _clip_on(page)
    shown = {
        "navigate": (False, False),
        "box": (True, False),
        "lasso": (True, False),
        "brush": (True, False),
        "walls": (False, True),
    }
    try:
        for width, height in ((911, 480), (990, 700), (1280, 800), (1920, 1080)):
            page.set_viewport_size({"width": width, "height": height})
            page.wait_for_timeout(300)
            finish = None
            for tool, (sel, wall) in shown.items():
                page.locator(f'#reviewBar [data-rvtool="{tool}"]').click()
                page.wait_for_timeout(100)
                r = page.evaluate("""() => {
                  const b = $('reviewBar').getBoundingClientRect(), v = $('stage').getBoundingClientRect();
                  const on = q => { const e = document.querySelector(q); return !!e && e.getClientRects().length > 0; };
                  const f = $('rvDone').getBoundingClientRect(), m = document.querySelector('[data-rvafter]').getBoundingClientRect();
                  const box = q => { const e = document.querySelector(q); if (!e) return null;
                    const r = e.getBoundingClientRect(); return r.width ? [r.left, r.top, r.right, r.bottom] : null; };
                  const hit = (a, c) => a && c && a[0] < c[2] && c[0] < a[2] && a[1] < c[3] && c[1] < a[3];
                  const parts = {y: box('#rc-clip-y-root > div'), z: box('#rc-clip-z-root > div'), x: box('#rc-clip-x-root > div'),
                    cube: box('#viewcubeScene'), zoom: box('#stageTopRight')};
                  const hits = [['y','z'],['y','x'],['z','x'],['y','cube'],['z','cube'],['y','zoom'],['z','zoom']]
                    .filter(([a, c]) => hit(parts[a], parts[c])).map(p => p.join('/'));
                  const track = ax => document.querySelector(`#rc-clip-${ax}-root [role=slider]`).parentElement.getBoundingClientRect().height;
                  return {barBottom: b.bottom, viewTop: v.top, sel: on('#reviewBar .rv-select'), wall: on('#reviewBar .rv-walls'),
                    done: [Math.round(f.left), Math.round(f.top)], moreOut: m.right > b.right + 1 || m.bottom > b.bottom + 1,
                    othersOut: $('rvOthersWrap').getBoundingClientRect().right > $('rvReviewed').getBoundingClientRect().left,
                    hits, tracks: [track('y'), track('z')]};
                }""")
                at = f"{width}x{height} {tool}"
                assert r["barBottom"] <= r["viewTop"] + 1, f"{at}: the review panel reaches into the view: {r}"
                assert (r["sel"], r["wall"]) == (sel, wall), (
                    f"{at}: sections shown (selection, wall) {r['sel'], r['wall']}"
                )
                assert not r["moreOut"], f"{at}: the When finished button is cut off"
                assert not r["othersOut"], f"{at}: the other scans slider runs under the finishing buttons"
                assert not r["hits"], f"{at}: slice bars collide: {r['hits']}"
                assert min(r["tracks"]) >= 80, f"{at}: Y and Z slice bars are {r['tracks']} px long, under 80"
                finish = finish or r["done"]
                assert r["done"] == finish, f"{at}: Done moved from {finish} to {r['done']}"
                lines = [ln for ln in _overlap_lines(page) if "reviewBar" in ln or "rv" in ln]
                assert not lines, f"{at}: " + "; ".join(lines[:5])
        page.locator("#rvDone").click()
        page.set_viewport_size(before)
        page.wait_for_timeout(300)
        after = page.evaluate("() => $('stage').getBoundingClientRect().height")
        assert abs(after - view_h) <= 2, f"after Done the view is {after:.0f} px tall, was {view_h:.0f}"
    finally:
        page.set_viewport_size(before)
        page.evaluate("() => { if (review) exitReview(); }")
    print(
        f"    docked above the view at 911x480 to 1920x1080; sections per tool as expected; slice bars clear and 80 px or "
        f"longer; view back to {view_h:.0f} px"
    )


def _run_into_nudge(page):
    """Press Run and wait for the review-first notice."""
    _press_run(page)
    page.wait_for_function("() => getComputedStyle($('reviewNudgeModal')).display !== 'none'")


def _overlap_lines(page):
    """Problems the shared overlap detector finds on the page as it is now."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui_overlap_check.js"), encoding="utf-8") as fh:
        res = page.evaluate(fh.read())
    lines = [f"overlap: {o['a']} <-> {o['b']}" for o in res["overlaps"]]
    lines += [f"covered: {c['control']} under {c['coveredBy']}" for c in res["covered"]]
    lines += [f"clipped: {c['el']} ({c['why']})" for c in res["clipped"]]
    return lines + [f"cut off: {c['el']} by {c['by']}" for c in res["cutOff"]]


@pytest.mark.timeout(180)
def test_review_view_removes_points_by_box_lasso_and_brush_and_the_server_cuts_the_same(page, project_file):
    """Scan > Review shows one scan alone; box, lasso and brush select; Delete removes; Undo and Redo; Save and reload
    keep it; the server's full-resolution cut matches what the page hid. Restores the file."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    page.locator('[data-view="plan"]').click()
    _menu_item(page, "mReviewScan")
    page.wait_for_function("() => getComputedStyle($('reviewBar')).display !== 'none'")
    shown = page.evaluate("() => S.filter(s => s.vis).map(s => s.i)")
    assert shown == [scan_i], f"review should show the one scan alone, shows {shown}"
    full_buf = page.evaluate("() => glr ? glr.nPoints : -1")

    rect = page.locator("#cv").bounding_box()
    cx0, cy0 = rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2
    page.locator('#reviewBar [data-rvtool="box"]').click()
    page.mouse.move(cx0 - 40, cy0 - 40)
    page.mouse.down()
    page.mouse.move(cx0 + 40, cy0 + 40, steps=5)
    page.mouse.up()
    n_box = page.evaluate("() => review.sel.n")
    assert n_box > 0, "the box selected nothing in the middle of the scan"
    page.locator('#reviewBar [data-rvtool="lasso"]').click()
    page.keyboard.down("Shift")
    page.mouse.move(cx0 + 60, cy0 - 30)
    page.mouse.down()
    for dx, dy in ((120, -30), (120, 30), (60, 30), (60, -30)):
        page.mouse.move(cx0 + dx, cy0 + dy, steps=4)
    page.mouse.up()
    page.locator('#reviewBar [data-rvtool="brush"]').click()
    page.mouse.move(cx0 - 120, cy0)
    page.mouse.down()
    page.mouse.move(cx0 - 80, cy0 + 40, steps=8)
    page.mouse.up()
    page.keyboard.up("Shift")
    n_sel, n_shapes = page.evaluate("() => [review.sel.n, review.sel.shapes.length]")
    assert n_shapes == 3 and n_sel >= n_box, f"shift should add: {n_shapes} shapes, {n_sel} points (box {n_box})"
    assert "preview points selected" in page.locator("#rvInfo").inner_text()

    page.keyboard.press("Delete")
    gone = page.evaluate("() => glr.nPoints")
    assert gone == full_buf - n_sel, f"Delete should hide {n_sel} points: {full_buf} -> {gone}"
    assert page.evaluate("() => exclusions.filter(e => e.source === 'review').length") == 1
    page.locator("#rvUndo").click()
    assert page.evaluate("() => glr.nPoints") == full_buf, "Undo did not put the points back"
    page.locator("#rvRedo").click()
    assert page.evaluate("() => glr.nPoints") == gone, "Redo did not remove them again"
    page.locator("#rvReviewed").check()
    page.locator("#rvDone").click()
    assert page.evaluate("() => S.filter(s => s.vis).length") > 1, "Done did not bring the other scans back"

    _save(page)
    _goto(page)
    page.wait_for_function("(i) => S[i]._removed && S[i]._removed.some(v => v)", arg=scan_i, timeout=20000)
    hidden = page.evaluate("(i) => S[i]._removed.reduce((a, v) => a + v, 0)", scan_i)
    n_preview = page.evaluate("(i) => S[i].xy.length / 2", scan_i)
    assert hidden == n_sel, f"after reload {hidden} preview points hidden, {n_sel} were removed"
    assert page.evaluate("(i) => S[i].reviewed", scan_i) is True, "the reviewed tick did not survive a reload"

    # The server's test on the very preview points the page tested must agree point for point (float32 on the
    # page, so a point sitting on an outline may differ), and it must cut full-resolution points too.
    import numpy as np
    from open_point_stitch.exclusions import excluded_mask
    from open_point_stitch.placement import load_placements
    from open_point_stitch.pts_file import read_pts

    name = page.evaluate("(i) => S[i].name", scan_i)
    regions = [e for e in load_placements(project_file.path).exclusions if e.scan == name and e.shapes]
    raw = np.array(page.evaluate("(i) => Array.from(reviewRawPoints(S[i]))", scan_i), dtype=float).reshape(-1, 3)
    page_mask = np.array(page.evaluate("(i) => Array.from(S[i]._removed)", scan_i), dtype=bool)
    server_mask = excluded_mask(raw, regions)
    differ = int((server_mask != page_mask).sum())
    assert differ <= max(2, n_preview // 1000), f"server and page disagree on {differ} of {n_preview} preview points"
    pts = read_pts(os.path.join(PROJECT_DIR, "scans-raw", name + ".pts")).points
    cut = int(excluded_mask(pts, regions).sum())
    assert cut > hidden, f"the server cuts only {cut} full-resolution points for {hidden} preview points"
    print(
        f"    review: box, lasso and brush selected {n_sel} preview points; removed, undone, redone, saved; "
        f"server agrees on {n_preview - differ} of {n_preview} preview points and cuts {cut:,} of "
        f"{len(pts):,} full-resolution points"
    )


@pytest.mark.timeout(300)
def test_stairs_marked_in_review_survive_a_reload_and_re_processing_flags_the_same_points(page, project_file):
    """Points marked as stairs show purple, stay in the scan and survive Save and reload; re-processed, the server flags
    the same preview points the page shows purple. Restores the file."""
    name = None
    try:
        _goto(page)
        scan_i = _select_scan_row(page, 0)
        name = page.evaluate("(i) => S[i].name", scan_i)
        page.locator('[data-view="plan"]').click()
        _menu_item(page, "mReviewScan")
        drawn = page.evaluate("() => glr.nPoints")
        rect = page.locator("#cv").bounding_box()
        cx0, cy0 = rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2
        page.locator('#reviewBar [data-rvtool="box"]').click()
        page.mouse.move(cx0 - 30, cy0 - 30)
        page.mouse.down()
        page.mouse.move(cx0 + 30, cy0 + 30, steps=4)
        page.mouse.up()
        n_sel = page.evaluate("() => review.sel.n")
        _review_step(page, "floor")
        page.locator("#rvStairs").click()
        marked = page.evaluate("(i) => S[i]._stairs.reduce((a, v) => a + v, 0)", scan_i)
        assert marked == n_sel > 0 and page.evaluate("() => glr.nPoints") == drawn, (
            marked,
            n_sel,
            "stairs must stay drawn",
        )
        assert page.evaluate("() => stairs.length") == 1 and page.evaluate("() => exclusions.length") == 0

        _save(page)
        _goto(page)
        assert page.evaluate("() => stairs.length") == 1, "the stairs mark did not survive a reload"
        _menu_item(page, "mReviewScan")
        _review_finish(page, "rvReprocess")
        page.wait_for_function("() => /^re-processed:|^could not/.test($('rvInfo').textContent)", timeout=240_000)
        assert page.locator("#rvInfo").inner_text().startswith("re-processed:")
        server_idx = page.evaluate("(i) => S[i].stairs || []", scan_i)
        page_idx = page.evaluate("(i) => S[i]._stairs.reduce((a, v, k) => (v && a.push(k), a), [])", scan_i)
        differ = len(set(server_idx) ^ set(page_idx))
        assert server_idx and differ <= max(2, len(page_idx) // 500), (len(server_idx), len(page_idx), differ)
        print(
            f"    stairs: {n_sel} preview points marked, kept and drawn; after re-processing the server flags "
            f"{len(server_idx)}, the page {len(page_idx)} ({differ} differ)"
        )
    finally:
        if name:  # the fixture puts the file back; this rebuilds the scan
            _restore_and_rebuild_plain(project_file.path, project_file.original, name)


def test_review_count_next_scan_and_the_prompt_before_a_first_run(page, project_file):
    """The count of scans reviewed and "Review the next one"; Next scan in review; before a project's first run one
    prompt, whose "Review scans first" starts no run and whose "Don't ask again" lets the run go and is not asked again.
    Runs are intercepted, never started. Restores the file."""
    data = json.loads(project_file.original)
    for k in ("last_run", "align_stamp", "last_align_pairs"):
        data.pop(k, None)
    for s in data["scans"]:
        s.pop("reviewed", None)
    project_file.write(data)
    _goto(page)
    page.evaluate("() => { try { localStorage.removeItem(nudgeOffKey()); } catch (e) {} }")
    n = page.evaluate("() => S.filter(s => !s.deleted).length")
    assert page.locator("#reviewNudgeText").inner_text() == f"Reviewed 0 of {n} scans."

    page.locator("#reviewNudgeGo").click()
    first = page.evaluate("() => review && review.i")
    assert first is not None, "Review the next one did not open a scan"
    page.locator("#rvReviewed").check()
    page.locator("#rvNext").click()
    second = page.evaluate("() => review.i")
    assert second != first, "Next scan stayed on the same scan"
    page.locator("#rvDone").click()
    assert page.locator("#reviewNudgeText").inner_text() == f"Reviewed 1 of {n} scans."

    starts = []
    page.route(
        "**/api/jobs",
        lambda route: (starts.append(1), route.abort()) if route.request.method == "POST" else route.continue_(),
    )
    _pick_run(page, "align_auto_seeded")
    _run_into_nudge(page)
    page.locator("#reviewNudgeReview").click()
    page.wait_for_timeout(500)
    assert not starts and page.evaluate("() => !!review"), "Review scans first should open review and start nothing"
    page.locator("#rvDone").click()

    _run_into_nudge(page)
    page.locator("#reviewNudgeNever").click()
    page.wait_for_timeout(1500)
    assert len(starts) == 1, f"Don't ask again should let the run start, {len(starts)} start(s) seen"
    _press_run(page)
    page.wait_for_timeout(1500)
    assert page.evaluate("() => getComputedStyle($('reviewNudgeModal')).display") == "none", "asked again"
    assert len(starts) == 2, "the second run was not let through"
    page.unroute("**/api/jobs")
    print(f"    review count 0 then 1 of {n}; Next scan moved on; the prompt held one run back and let two through")


def test_review_selected_walks_through_exactly_the_picked_scans(page):
    """Select all then Review selected reviews every scan in list order; a hand-picked pair (click, Ctrl+click) reviews
    just those two and stops after the second."""
    _goto(page)
    page.wait_for_function(
        "() => S && S.filter(s => !s.deleted).length >= 3 && S.every(s => s.deleted || s.ready)", timeout=120_000
    )
    order = page.evaluate(
        "() => [...document.querySelectorAll('#scanlist .scan')].map(r => +r.dataset.i).filter(i => !S[i].deleted)"
    )
    assert page.locator("#selbar #sbReviewSelected").is_visible(), "Review selected is not on the scan list bar"

    page.locator("#sbSelectAll").click()
    page.locator("#sbReviewSelected").click()
    assert page.evaluate("() => review && review.i") == order[0], "review did not start on the first listed scan"
    assert f"(1 of {len(order)})" in page.locator("#rvName").inner_text()
    seen = [order[0]]
    for _ in order[1:]:
        page.locator("#rvNext").click()
        seen.append(page.evaluate("() => review.i"))
    assert seen == order, f"Next scan walked {seen}, the list order is {order}"
    page.locator("#rvNext").click()
    assert page.evaluate("() => review.i") == order[-1], "Next scan went past the last picked scan"
    assert "last of the" in page.locator("#out").input_value()
    page.locator("#rvDone").click()

    rows = page.locator("#scanlist .scan")
    page.locator("#sbSelectNone").click()
    pick = [order[2], order[0]]
    page.locator(f"#scanlist .scan[data-i='{pick[0]}']").click()
    page.locator(f"#scanlist .scan[data-i='{pick[1]}']").click(modifiers=["Control"])
    assert page.evaluate("() => selection.size") == 2, "Ctrl+click did not make a two-scan selection"
    page.locator("#sbReviewSelected").click()
    assert page.evaluate("() => review.i") == order[0], "a picked pair should start at the one higher in the list"
    page.locator("#rvNext").click()
    assert page.evaluate("() => review.i") == order[2]
    assert "(2 of 2)" in page.locator("#rvName").inner_text()
    page.locator("#rvNext").click()
    assert page.evaluate("() => review.i") == order[2], "a picked pair went on to a third scan"
    page.locator("#rvDone").click()
    assert rows.count() >= 3
    print(f"    all {len(order)} scans in list order, then a picked pair of 2 and a stop after it")


def _all_ready(page):
    _goto(page)
    page.wait_for_function(
        "() => S && S.filter(s => !s.deleted).length >= 3 && S.every(s => s.deleted || s.ready)", timeout=120_000
    )
    return page.evaluate("() => scanListOrder()")


def test_any_scans_can_be_chosen_to_clean_again_reviewed_or_not(page):
    """Reviewed scans are marked in the list; several highlighted scans open from the right-click menu in list order,
    with Previous and Next; Done leaves them selected; selected scans in a closed layer are not skipped."""
    order = _all_ready(page)
    page.evaluate("(o) => { S[o[0]].reviewed = S[o[2]].reviewed = true; renderAll(); }", order)
    assert page.locator("#scanlist .reviewed").count() == 2, "the list does not mark the two reviewed scans"

    # Highlighted bottom one first, then right-clicked: the menu keeps the highlight and names how many.
    page.locator(f"#scanlist .scan[data-i='{order[2]}']").click()
    page.locator(f"#scanlist .scan[data-i='{order[0]}']").click(modifiers=["Control"])
    page.locator(f"#scanlist .scan[data-i='{order[2]}']").click(button="right")
    page.locator("#ctxMenu button", has_text="Review and clean up 2 scans").click()
    assert page.evaluate("() => review.i") == order[0], "a scan already reviewed did not open"
    assert page.locator("#rvReviewed").is_checked() and page.locator("#rvPrev").is_disabled()
    page.locator("#rvNext").click()
    assert page.evaluate("() => review.i") == order[2]
    page.locator("#rvPrev").click()
    assert page.evaluate("() => review.i") == order[0], "Previous did not go back"
    page.locator("#rvDone").click()
    assert page.evaluate("() => [...selection].sort()") == sorted([order[0], order[2]]), "Done dropped the picked set"

    page.evaluate("(i) => { newLayer([S[i]]); scanLayers[0].open = false; renderAll(); }", order[0])
    page.evaluate("(o) => { selection = new Set([o[0], o[2]]); renderAll(); }", order)
    page.locator("#sbReviewSelected").click()
    assert page.evaluate("() => review.queue") == [order[2], order[0]], "a scan in a closed layer was skipped"
    print("    two reviewed scans picked and opened again, Previous and Next, and a closed layer's scan kept")


def test_remove_buttons_look_grey_with_nothing_picked_and_lit_with_something(page):
    """Remove selected and Remove wall look like the greyed-out Previous button until points or a wall are picked, then
    like the lit Done button, and go grey again after."""
    order = _all_ready(page)
    page.evaluate("(o) => enterReview(o[0], [o[0], o[1]])", order)

    def look(button):
        page.mouse.move(5, 5)
        page.wait_for_timeout(250)
        return page.evaluate(
            "(b) => { const c = getComputedStyle($(b)); return [c.backgroundColor, c.color, $(b).disabled]; }", button
        )

    grey, lit = look("rvPrev"), look("rvDone")
    assert grey != lit
    assert look("rvRemove") == grey, "Remove selected looks usable with nothing selected"
    page.evaluate(
        "() => { const m = new Uint8Array(nPoints(S[review.i])); m[0] = 1; "
        "review.sel = {shapes: [], mask: m, n: 1}; reviewRefreshBar(); }"
    )
    assert look("rvRemove") == lit, "Remove selected looks greyed out with points selected"
    page.locator("#rvClearSel").click()
    assert look("rvRemove") == grey, "Remove selected stayed lit after Clear selection"

    page.locator('[data-rvtool="walls"]').click()
    assert look("rvWallRemove") == grey, "Remove wall looks usable with no wall picked"
    page.evaluate("() => { review.wallSel = wallAt(effectiveWalls(S[review.i])[0]); reviewRefreshBar(); }")
    assert look("rvWallRemove") == lit, "Remove wall looks greyed out with a wall picked"
    print(f"    grey {grey[:2]} with nothing picked, lit {lit[:2]} with something")


def _pixels(page):
    """How many pixels of the points canvas are not background, and the brightest channel among them."""
    return page.evaluate("""() => { draw(); const gl = glr.gl, w = cvgl.width, h = cvgl.height, a = new Uint8Array(w*h*4);
        gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, a); const bg = themeCanvas.rgb.map(v => v*255); let n = 0, top = 0;
        for (let k = 0; k < a.length; k += 4) if ([0,1,2].some(d => Math.abs(a[k+d]-bg[d]) > 4)) { n++;
          top = Math.max(top, a[k], a[k+1], a[k+2]); }
        return {n, top}; }""")


def test_other_scans_show_faintly_in_review_and_are_never_cut(page):
    """ "show other scans" draws the placed neighbours behind the reviewed one, faint even with glow on, and stays on for the
    next scan; a box over everything still selects only the reviewed scan's points; a hidden scan stays hidden; the
    tick box is off limits while the scans are as imported."""
    order = _all_ready(page)
    page.locator('[data-view="plan"]').click()
    page.evaluate("(o) => { S[o[2]].vis = false; $('cbAdd').checked = true; glRebuildPoints(); renderAll(); }", order)
    page.evaluate("(o) => enterReview(o[0], [o[0], o[1]])", order)
    alone, points_alone = _pixels(page), page.evaluate("() => glr.nPoints")
    page.locator("#rvOthers").check()
    both = _pixels(page)
    assert both["n"] > alone["n"], f"no neighbour drawn: {alone} then {both}"
    faint = page.evaluate("() => S.filter(isFaint).map(s => s.i)")
    assert order[1] in faint and order[0] not in faint and order[2] not in faint, f"faint scans: {faint}"
    assert page.evaluate("() => glr.nPoints - glr.nFaint") == points_alone, "the reviewed scan's own points changed"

    page.evaluate("() => { glr.nPoints = glr.nFaint; }")  # the neighbours on their own
    only = _pixels(page)
    limit = page.evaluate("() => Math.max(...faintColour(), ...themeCanvas.rgb.map(v => v*255))")
    assert 0 < only["n"] and only["top"] <= limit + 2, f"neighbours drawn at {only['top']}, meant to stay under {limit}"
    page.evaluate("() => { glRebuildPoints(); draw(); }")

    before = page.evaluate("() => exclusions.length")
    page.locator('[data-rvtool="box"]').click()
    x0, y0 = _to_viewport(_canvas_rect(page), (60, 60))
    x1, y1 = page.evaluate("() => { const r = cv.getBoundingClientRect(); return [r.right - 80, r.bottom - 80]; }")
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=5)
    page.mouse.up()
    picked = page.evaluate("() => [review.sel.n, review.sel.mask.length, nPoints(S[review.i])]")
    assert 0 < picked[0] <= picked[1] == picked[2], f"selection is not the reviewed scan's alone: {picked}"
    page.locator("#rvRemove").click()
    cut = page.evaluate("(n) => exclusions.slice(n).map(e => e.scan)", before)
    assert cut == [page.evaluate("() => S[review.i].name")], f"the cut touched {cut}"

    page.locator("#rvUndo").click()
    assert order[1] in page.evaluate("() => S.filter(isFaint).map(s => s.i)"), "Undo dropped the faint scans"
    page.locator("#rvNext").click()
    assert order[0] in page.evaluate("() => S.filter(isFaint).map(s => s.i)"), "the next scan lost the faint scans"
    page.locator("#rvDone").click()
    assert page.evaluate("() => glr.nFaint") == 0 and not page.evaluate("(i) => S[i].vis", order[2])

    page.evaluate("""() => { for (const s of S) { asImported[s.name] = {x_m: s.x, y_m: s.y, z_m: s.dz};
        Object.assign(asImported[s.name], {yaw_deg: 0, pitch_deg: 0, roll_deg: 0});
        s.yaw = s.pitch = s.roll = 0; } enterReview(0); }""")
    assert page.locator("#rvOthers").is_disabled(), "offered before any scan is placed"
    assert page.evaluate("() => glr.nFaint") == 0
    print(f"    neighbours {only['n']} px, brightest {only['top']} (limit {limit:.0f}); a box cut one scan only")


def test_as_imported_view_round_trip(page):
    """A read-only view draws every scan at its as-imported pose, then restores every scan exactly, bit for bit. Moves a
    scan by hand first so the round trip is tested against a real non-zero pose, and compares against the recorded
    asImported table."""
    _goto(page)
    _select_scan_row(page, 0)
    as_imported = page.evaluate(
        "() => S.map(s => { const r = asImported[s.name]; "
        "return r ? {x:r.x_m, y:r.y_m, yaw:r.yaw_deg*Math.PI/180, dz:r.z_m, "
        "pitch:r.pitch_deg*Math.PI/180, roll:r.roll_deg*Math.PI/180} : null; })"
    )
    assert all(r is not None for r in as_imported), (
        f"every scan should have a recorded as-imported pose by now: {as_imported}"
    )
    _type_x(page, "2.71828")
    before = page.evaluate("() => S.map(s => ({x:s.x,y:s.y,yaw:s.yaw,dz:s.dz,pitch:s.pitch,roll:s.roll}))")
    assert abs(before[0]["x"] - 2.71828) < 1e-4, "setup: typing into the x box did not move the scan"

    page.locator('.menubtn[data-menu="menuView"]').click()
    page.locator("#cbAsImported").click()
    page.wait_for_function("() => viewAsImported === true")

    during = page.evaluate("() => S.map(s => ({x:s.x,y:s.y,yaw:s.yaw,dz:s.dz,pitch:s.pitch,roll:s.roll}))")
    for p, rec in zip(during, as_imported):
        assert (
            abs(p["x"] - rec["x"]) < 1e-9
            and abs(p["y"] - rec["y"]) < 1e-9
            and abs(p["yaw"] - rec["yaw"]) < 1e-9
            and abs(p["dz"] - rec["dz"]) < 1e-9
            and abs(p["pitch"] - rec["pitch"]) < 1e-9
            and abs(p["roll"] - rec["roll"]) < 1e-9
        ), f"the as-imported view did not draw this scan at its recorded grid slot: drawn={p} recorded={rec}"

    state_text = page.locator("#stateLine").inner_text()
    assert "As imported" in state_text, f"the state label did not say 'As imported' during the view: {state_text!r}"
    assert page.locator("#bSave").is_disabled(), "Save must be disabled while the read-only view is up"

    page.locator("#cbAsImported").click()
    page.wait_for_function("() => viewAsImported === false")

    after = page.evaluate("() => S.map(s => ({x:s.x,y:s.y,yaw:s.yaw,dz:s.dz,pitch:s.pitch,roll:s.roll}))")
    assert after == before, f"round trip was not bit-identical:\nbefore={before}\nafter={after}"
    assert not page.locator("#bSave").is_disabled(), "Save must be re-enabled once the view turns back off"
    print(
        f"    {len(before)} scan(s): as-imported view drew every one at its recorded grid slot, then restored exactly"
    )


def test_revert_to_as_imported(page):
    """A per-scan revert all the way back to the as-imported pose (the scan's grid slot), distinct from "revert to my
    placement", which only undoes an automatic align."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    expected = page.evaluate(
        "(i) => { const r = asImported[S[i].name]; "
        "return {x:r.x_m, y:r.y_m, yaw:r.yaw_deg*Math.PI/180, dz:r.z_m, "
        "pitch:r.pitch_deg*Math.PI/180, roll:r.roll_deg*Math.PI/180}; }",
        scan_i,
    )
    _type_x(page, "1.5")
    moved = _pose(page, scan_i)
    assert abs(moved["x"] - 1.5) < 1e-4, "setup: typing into the x box did not move the scan"

    _open_tilt_and_details(page)
    btn = page.locator("#bRevertAsImported")
    assert btn.is_visible(), "the revert-to-as-imported button did not appear after moving the scan"
    btn.click()

    reverted = _pose(page, scan_i)
    assert all(abs(reverted[k] - expected[k]) < 1e-9 for k in expected), (
        f"revert to as imported did not return to the recorded grid slot: reverted={reverted} expected={expected}"
    )
    print(f"    moved scan to x=1.5, 'revert to as imported' brought it back to its grid slot {reverted}")


def _point_colour_sameness(page) -> tuple[float, int]:
    """(share of point pixels in the most common colour, how many point pixels) in the middle of the view below the
    review bar, with the grid off: points are every pixel that is not the background. Coarse colour bins of 32."""
    png = page.locator("#cv").screenshot()
    box = page.evaluate("""() => { const r = cv.getBoundingClientRect(), bar = $('reviewBar').getBoundingClientRect();
        return [0.15, Math.max(bar.bottom - r.top + 4, 0) / r.height, 0.85, 0.85]; }""")
    bg = page.evaluate("() => themeCanvas.rgb.map(v => Math.round(v * 255))")
    return tuple(
        page.evaluate(
            """async ([b64, box, bg]) => {
        const img = await createImageBitmap(await (await fetch('data:image/png;base64,' + b64)).blob());
        const c = new OffscreenCanvas(img.width, img.height), g = c.getContext('2d'); g.drawImage(img, 0, 0);
        const x0 = Math.round(box[0] * img.width), y0 = Math.round(box[1] * img.height);
        const d = g.getImageData(x0, y0, Math.round(box[2] * img.width) - x0, Math.round(box[3] * img.height) - y0).data;
        const bins = new Map(); let n = 0;
        for (let k = 0; k < d.length; k += 4) {
          if (Math.abs(d[k] - bg[0]) + Math.abs(d[k + 1] - bg[1]) + Math.abs(d[k + 2] - bg[2]) < 30) continue;
          const key = (d[k] >> 5) * 64 + (d[k + 1] >> 5) * 8 + (d[k + 2] >> 5);
          bins.set(key, (bins.get(key) || 0) + 1); n++;
        }
        return [n ? Math.max(...bins.values()) / n : 0, n]; }""",
            [base64.b64encode(png).decode(), box, bg],
        )
    )


def test_review_opens_in_true_colour_and_turning_it_off_there_makes_the_scan_one_colour(page):
    """Review opens in True colour whatever the main view had, and restores the main view's choice on leaving. Next scan
    keeps the tool, the colour choice and open labelling tools."""
    _goto(page)
    page.evaluate("() => { $('cbCol').checked = false; draw(); }")  # the main view in false colour
    rows = page.locator("#scanlist .scan")
    rows.nth(0).click()
    rows.nth(1).click(modifiers=["Control"])
    page.locator('[data-view="plan"]').click()
    page.locator("#sbReviewSelected").click()
    # The ceiling sliced off (the review bar's own button) with the slice's bottom moved back down to the floor, as
    # its message says: a white ceiling seen from above is one colour in true colour too.
    # Solid points: see-through ones blend with the background into many shades of one colour.
    page.evaluate("""() => { $('cbGrid').checked = false; $('opacity').value = 100; sliceOffCeiling(); clip.z.lo = clip.z.rangeMin;
                             renderAll(); draw(); }""")
    assert page.evaluate("() => $('cbCol').checked"), "review did not open in True colour"
    first = page.evaluate("() => review.i")
    mixed, n_true = _point_colour_sameness(page)
    page.locator('.menubtn[data-menu="menuView"]').click()
    page.locator("#cbCol").uncheck()
    page.keyboard.press("Escape")
    same, n_flat = _point_colour_sameness(page)
    assert n_true > 2000 and n_flat > 2000, f"too few point pixels to judge: {n_true}, {n_flat}"
    # Overlapping see-through points spread the one colour over a few brightness steps, so it holds less than all.
    assert same >= 0.4 and same > mixed + 0.3, (
        f"one colour should hold most point pixels: {mixed:.2f} true, {same:.2f} off"
    )
    page.locator('#reviewBar [data-rvtool="walls"]').click()
    page.locator("#rvNext").click()
    assert page.evaluate("() => review.i") != first, "Next scan did not move on"
    assert page.evaluate("() => review.tool") == "walls", "Next scan dropped the Walls tool"
    assert not page.evaluate("() => $('cbCol').checked"), "Next scan forgot the colour choice"
    assert not page.locator("#rvWallAdd").count(), "the Add wall button is back"
    _review_step(page, "labels")
    page.locator("#rvNext").click()
    assert page.locator("#rvLabelTools").is_visible(), "Next scan left the Labels step"
    assert page.evaluate("() => review.tool") == "box", "the Labels step kept the Walls tool, which only Clean has"
    page.evaluate("() => $('cbCol').checked = true")
    page.locator("#rvDone").click()
    assert not page.evaluate("() => $('cbCol').checked"), "leaving review did not put the main view's False colour back"
    print(
        f"    point pixels in their commonest colour: {mixed:.0%} in true colour, {same:.0%} with it off; "
        f"next scan kept walls, colour and labelling"
    )


def test_labels_given_in_review_colour_the_points_list_on_their_tab_and_survive_a_reload(page, project_file):
    """In review, "slice off the ceiling" cuts just under the ceiling and above the floor; labelling selected points as
    wall colours them, the Labels tab lists it, and Save and reload keep it. Restores the file."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    page.locator('[data-view="plan"]').click()
    _menu_item(page, "mReviewScan")
    page.wait_for_function("() => getComputedStyle($('reviewBar')).display !== 'none'")
    _review_step(page, "labels")
    page.locator("#rvHideCeiling").click()
    assert page.evaluate("() => clip.z.on && clip.z.lo < clip.z.hi"), "slicing off the ceiling set no Z slice"
    kinds = page.locator("#rvLabelPick option").evaluate_all("os => os.map(o => o.value)")
    assert sorted(kinds) == sorted(page.evaluate("() => LABEL_CLASSES.map(c => c[0])")), kinds
    assert {"wall", "cabinet", "person", "fridge", "counter top", "bed", "chair"} <= set(kinds), kinds
    rect = page.locator("#cv").bounding_box()
    cx0, cy0 = rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2
    page.evaluate("() => { clip.z.on = false; draw(); }")  # the middle of the view may be empty once sliced
    page.locator('#reviewBar [data-rvtool="box"]').click()
    page.mouse.move(cx0 - 40, cy0 - 40)
    page.mouse.down()
    page.mouse.move(cx0 + 40, cy0 + 40, steps=5)
    page.mouse.up()
    n_sel = page.evaluate("() => review.sel.n")
    assert n_sel > 0, "the box selected nothing"
    page.locator("#rvLabelPick").select_option("wall")
    page.locator("#rvLabelApply").click()
    coloured = page.evaluate("(i) => S[i]._labelIdx ? S[i]._labelIdx.filter(v => v === 0).length : 0", scan_i)
    assert coloured == n_sel, f"{coloured} points carry the wall label, {n_sel} were selected"
    assert "labelled" in page.locator("#out").input_value()
    page.locator("#rvDone").click()
    _show_bottom_tab(page, "labels")
    assert "wall" in page.locator("#labelsList").inner_text()
    _save(page)
    _goto(page)
    assert page.evaluate("() => labels.length") == 1 and page.evaluate("() => labels[0].cls") == "wall"
    assert project_file.read()["labels"][0]["cls"] == "wall", "the label is not in the project file"
    print(f"    {n_sel} points labelled wall, listed, kept through a reload and in the project file")


def test_a_suggested_label_is_drawn_paler_kept_or_dropped_and_saved_as_it_is(page, project_file):
    """tools/suggest_panels.py writes labels with source "suggestion". The Labels tab lists them as suggested with
    keep and drop; their points are their class colour washed out; Save keeps a suggestion a suggestion; keep makes
    it an ordinary label. Restores the file."""
    _goto(page)
    scan = page.evaluate("() => S[0].name")
    box = {
        "poly": [[-1e6, -1e6], [1e6, -1e6], [1e6, 1e6], [-1e6, 1e6]],
        "a": [[1, 0, 0, 0], [0, 1, 0, 0]],
        "b": [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]],
    }
    data = json.loads(project_file.original)
    data["labels"] = [
        {
            "id": "suggest-t-0",
            "scan": scan,
            "cls": "door",
            "source": "suggestion",
            "confidence": 0.8,
            "shapes": [box],
            "n_points": 10,
        },
        {
            "id": "suggest-t-1",
            "scan": scan,
            "cls": "cabinet",
            "source": "suggestion",
            "confidence": 0.7,
            "shapes": [box],
            "n_points": 10,
        },
    ]
    project_file.write(data)
    _goto(page)
    _show_bottom_tab(page, "labels")
    rows = page.locator('#labelsList [data-suggested="1"]')
    assert rows.count() == 2 and "80% sure" in rows.nth(0).inner_text(), rows.all_inner_texts()
    door, cab = page.evaluate(
        "() => [LABEL_CLASSES.find(c => c[0]==='door')[2], _paler(LABEL_CLASSES.find(c => c[0]==='cabinet')[2])]"
    )
    assert cab != page.evaluate("() => LABEL_CLASSES.find(c => c[0]==='cabinet')[2]"), "a suggestion is not paler"
    assert page.evaluate("() => labelIndexOf(S[0])[0]") >= page.evaluate("() => SUGGESTED"), (
        "the last suggestion over a point does not mark it as suggested"
    )
    page.locator('[data-keeplabel="suggest-t-0"]').click()
    page.locator('[data-droplabel="suggest-t-1"]').click()
    assert page.evaluate("() => labels.length") == 1
    assert page.evaluate("() => labelIndexOf(S[0])[0]") == page.evaluate(
        "() => LABEL_CLASSES.findIndex(c => c[0]==='door')"
    ), "a kept suggestion is not drawn as an ordinary label"
    _save(page)
    saved = project_file.read()["labels"]
    assert [(e["id"], e["source"]) for e in saved] == [("suggest-t-0", "label")], saved
    assert "confidence" not in saved[0]
    # A suggestion left alone stays a suggestion through Save.
    data["labels"] = data["labels"][1:]
    project_file.write(data)
    _goto(page)
    _save(page)
    saved = project_file.read()["labels"]
    assert saved[0]["source"] == "suggestion" and saved[0]["confidence"] == 0.7, saved
    print(
        "    two suggestions listed paler with keep and drop; kept one saved as a label, untouched one stays a suggestion"
    )
