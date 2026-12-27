"""Browser tests: Links, anchors and the links table."""

from __future__ import annotations

import glob
import json
import math
import os
import time

from helpers import (
    _draw_anchor_boxes,
    WORKSPACE_URL,
    PROJECT_DIR,
    SEEDED_LAST_RUN,
    _drag_finish_anchor_region,
    _goto,
    _menu_item,
    _save,
    _pose,
    _select_scan_row,
    _show_bottom_tab,
    call,
)


def test_seed_summary_shown_up_front_and_persists_on_reload(page, project_file):
    """The last run's seed summary shows up front and survives a reload. A real align takes minutes, so this writes
    a last_run into the placement file (the shape _stamp_last_run writes), reloads, and checks #seedSummary."""
    project_file.edit(last_run=SEEDED_LAST_RUN)
    _goto(page)
    page.wait_for_function("() => getComputedStyle($('seedSummary')).display !== 'none'", timeout=5000)
    text = page.locator("#seedSummary").inner_text()
    assert "seeded from your placement" in text, f"#seedSummary does not name the seed source: {text!r}"
    assert "91" in text, f"#seedSummary does not carry the pair counts: {text!r}"
    assert "0 skipped" in text, f"#seedSummary does not say 0 skipped: {text!r}"
    assert "not a sign your placement did not save" in text, (
        f"#seedSummary does not reassure the misreading it exists to prevent: {text!r}"
    )
    print(f"    #seedSummary after reload: {text!r}")


def test_bent_scan_flags_show_in_the_links_panel_and_log_after_reload(page, project_file):
    """A run's bent-scan flags reach the links panel and the run log, by the scan's shown name. Writes last_run into the
    QA copy and puts the file back."""
    data = project_file.read()
    original_last_run = data.get("last_run")
    scan, other = data["scans"][0], data["scans"][1]
    shown = scan.get("alias") or scan["name"]
    shown_other = "back room (test name)"  # the compared scan must show by its shown name too
    text = (
        f"{scan['name']} reads 15 cm off on its east wall (compared with {other['name']}) while its other walls "
        f"agree within 3 cm. It may have drifted during the scan."
    )
    other["alias"] = shown_other
    data["last_run"] = {
        "kind": "align_auto",
        "at": "2026-10-04T12:00:00Z",
        "n_pairs_attempted": 3,
        "bent_scans": [{"scan": scan["name"], "kind": "bent", "text": text}],
    }
    project_file.write(data)
    _goto(page)
    panel = page.locator("#bentScans")
    panel.wait_for(state="visible", timeout=10000)
    shown_text = panel.inner_text()
    assert f"{shown} reads 15 cm off on its east wall (compared with {shown_other})" in shown_text, shown_text
    assert "nothing was moved" in shown_text, shown_text
    log_text = page.locator("#out").input_value()
    assert "may have drifted during the scan" in log_text, log_text[-800:]
    assert "[object" not in log_text, "the last-run line printed a raw object"
    print(f"    links panel: {shown_text!r}")
    project_file.put_back(page)
    if not (original_last_run or {}).get("bent_scans"):
        _goto(page)
        assert page.locator("#bentScans").count() == 0, "flags from a restored last run are still showing"


def test_links_table_divider_drags_and_keys_and_is_remembered(page):
    """The divider above the links table resizes it by mouse and keyboard, and the height comes back after a reload."""
    _goto(page)
    page.evaluate("() => { try { localStorage.removeItem(panelKey('links_height')); } catch (e) {} }")
    bottom = page.locator("#bottom")
    start = bottom.bounding_box()["height"]
    box = page.locator("#bottomResize").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, y - 60, steps=6)
    page.mouse.move(x, y - 120, steps=6)
    page.mouse.up()
    dragged = bottom.bounding_box()["height"]
    assert abs(dragged - (start + 120)) <= 4, f"drag up 120 px: table {start} -> {dragged}"

    page.locator("#bottomResize").focus()
    page.keyboard.press("ArrowDown")
    keyed = bottom.bounding_box()["height"]
    assert abs(keyed - (dragged - 20)) <= 4, f"arrow down: table {dragged} -> {keyed}"
    assert page.locator("#bottomResize").get_attribute("aria-valuenow") == str(round(keyed)), "aria value not kept"

    _goto(page)
    again = page.locator("#bottom").bounding_box()["height"]
    assert abs(again - keyed) <= 4, f"after reload the table is {again} px, was {keyed}"
    page.evaluate("() => { try { localStorage.removeItem(panelKey('links_height')); } catch (e) {} }")
    print(f"    links table {start:.0f} px, dragged to {dragged:.0f}, arrow down {keyed:.0f}, after reload {again:.0f}")


def test_links_table_shows_a_refined_seed_pair_as_moved_not_kept(page):
    """A pair whose result is the refined seed (method 'refined_seed') reads 'kept, fine-tuned', not 'kept placement',
    with its plain-language explanation naming the scans as shown."""
    _goto(page)
    res = page.evaluate(r"""() => {
        const a = S[0].name, b = S[1].name;
        const poseOf = s => [s.x, s.y, s.yaw * 180 / Math.PI];
        applyPersistedLinksOnLoad([
            {source_name: a, target_name: b, accepted: true, method: 'refined_seed',
             fitness: 0.04, rmse_m: 0.02, tilt_deg: 0.5,
             why: 'Kept near where you put it, fine-tuned by 33 cm. The search found only 2.7% of ' + a + "'s points on a surface of " + b + '.',
             a_pose_at_align: poseOf(S[0]), b_pose_at_align: poseOf(S[1])},
        ]);
        renderLinks();
        const L = LINKS.find(l => (S[l.a].name === a && S[l.b].name === b) || (S[l.a].name === b && S[l.b].name === a));
        return {state: L.state, on: L.on, shownA: displayName(S[0])};
    }""")
    page.wait_for_timeout(300)
    html = page.evaluate("() => document.getElementById('links').innerHTML")
    why = page.locator("#links .linkWhy").first.inner_text()
    assert res["on"] is True and res["state"] == "refined", f"a refined_seed pair should read 'refined': {res}"
    assert "Kept, fine-tuned" in html, "the links table does not show the 'Kept, fine-tuned' label"
    assert "Kept placement" not in html, "a moved pair is still labelled 'Kept placement'"
    assert "fine-tuned by 33 cm" in why and res["shownA"] in why, (
        f"the explanation is missing or uses file names: {why!r}"
    )
    print(f"    a refined_seed pair reads 'kept, fine-tuned' and explains itself: {why[:90]}...")


def test_clear_links_zero_anchors(page):
    _goto(page)
    _draw_anchor_boxes(page)
    page.locator("#bFinishAnchor").click()

    n_anchors = page.evaluate("() => anchors.length")
    assert n_anchors >= 1, "building a 2-member anchor did not add it to anchors[]"

    # Save first: Clear all links can only back up what was already saved. Wait on the real POST, not log text.
    status = _save(page).status
    assert status == 200, f"saving the anchor failed: HTTP {status}"

    # Clear all links backs up before it overwrites; existing backups are noted first so an older one is not taken for
    # the new one.
    backups_before = (
        set(glob.glob(os.path.join(PROJECT_DIR, "backups", "placement.backup-*.json"))) if PROJECT_DIR else None
    )

    page.on("dialog", lambda d: d.accept())
    _show_bottom_tab(page, "anchors")  # Clear all links lives on the Anchors tab
    with page.expect_response(
        lambda r: r.url.endswith("/api/placement") and r.request.method == "POST"
    ) as clear_resp_info:
        page.locator("#bClearLinks").click()
    assert clear_resp_info.value.status == 200, (
        f"saving the cleared placement failed: HTTP {clear_resp_info.value.status}"
    )
    assert page.evaluate("() => anchors.length") == 0, "anchors[] was not cleared client-side"

    def server_anchors():
        return call(f"{WORKSPACE_URL}/api/placement", "GET", timeout=10).get("anchors", [])

    # An earlier save can still be landing under load: wait for the clear, then check nothing brings links back.
    deadline = time.time() + 15
    while server_anchors() and time.time() < deadline:
        page.wait_for_timeout(500)
    page.wait_for_timeout(1500)
    left = server_anchors()
    assert left == [], (
        f"server still holds {len(left)} anchor(s) after Clear all links: "
        f"{[(a.get('id'), [m.get('scan') for m in a.get('members', [])]) for a in left]}"
    )

    if backups_before is not None:
        backups_after = set(glob.glob(os.path.join(PROJECT_DIR, "backups", "placement.backup-*.json")))
        new_backups = backups_after - backups_before
        assert new_backups, (
            f"Clear all links wrote no new backup file in {PROJECT_DIR} - the "
            f"anchors it just cleared would have been unrecoverable"
        )
        # A late, debounced save can add a second new backup (of a state without the anchor); what matters is that
        # one of them holds what was cleared.
        holding = []
        for path in sorted(new_backups):
            with open(path) as fh:
                if json.load(fh).get("anchors"):
                    holding.append(path)
        assert holding, f"none of the new backups {sorted(new_backups)} holds the anchor that was about to be cleared"
        backup_path = holding[-1]
        print(
            f"    built {n_anchors} anchor(s), cleared, server confirms 0, "
            f"backup written to {os.path.basename(backup_path)} with the anchor still in it"
        )
    else:
        print(
            f"    built {n_anchors} anchor(s), cleared, server confirms 0 "
            f"(PROJECT_DIR not set, skipped checking for a backup file)"
        )


def test_links_table_shows_real_pair_results(page):
    """The links table has one row per pair (rebuildLinks() runs after scans load), and
    applyAlignAutoResultToLinks() fills in fit, RMSE, tilt and state from a job result. Uses a synthetic pairs array
    in the server's real shape: this tests the page's wiring, not registration."""
    _goto(page)
    n_scans, n_rows = page.evaluate("() => [S.length, LINKS.length]")
    expected = n_scans * (n_scans - 1) // 2
    assert n_rows == expected, f"LINKS has {n_rows} row(s) for {n_scans} scans, expected {expected} (n choose 2)"

    result = page.evaluate("""() => {
        const a = S[0].name, b = S[1].name, c = S[2].name;
        applyAlignAutoResultToLinks([
            {source_name: a, target_name: b, accepted: true,  fitness: 0.0843, rmse_m: 0.0151, tilt_deg: 1.74},
            {source_name: a, target_name: c, accepted: false, fitness: 0.0091, rmse_m: 0.0210, tilt_deg: 0.30},
        ]);
        renderLinks();
        const find=(x,y)=>LINKS.find(l=>(S[l.a].name===x&&S[l.b].name===y)||(S[l.a].name===y&&S[l.b].name===x));
        const ok=find(a,b), weak=find(a,c);
        return {
            okOn: ok.on, okState: ok.state, okFit: ok.fit,
            weakOn: weak.on, weakState: weak.state,
        };
    }""")
    page.wait_for_timeout(300)
    result["rowHtml"] = page.evaluate("() => document.getElementById('links').innerHTML")
    assert result["okOn"] is True, "an attempted pair must be marked on, not left dimmed as 'not linked'"
    assert result["okState"] == "ok", f"an accepted pair should read 'ok', got {result['okState']!r}"
    assert result["okFit"] == "0.0843", f"fitness was not carried through: {result['okFit']!r}"
    assert result["weakOn"] is True, "a REJECTED pair must still be visible - it is the one worth triaging"
    assert result["weakState"] == "weak", f"a rejected pair should read 'weak', got {result['weakState']!r}"
    assert "0.0843" in result["rowHtml"], "the rendered table does not show the real fitness number"
    print(
        f"    LINKS has {n_rows} real row(s) for {n_scans} scans; "
        f"an accepted pair shows on/ok with real numbers, a rejected one stays visible as 'weak'"
    )


def test_persisted_links_survive_reload_and_show_declined_and_stale(page):
    """Links table rows persist across reloads (data.last_align_pairs): a 'kept_placement' pair renders as 'declined',
    and a pair recorded against a pose that no longer matches reads 'stale' with no numbers. Synthetic data in the
    real shape."""
    _goto(page)
    result = page.evaluate("""() => {
        const a = S[0].name, b = S[1].name, c = S[2].name;
        const poseOf = s => [s.x, s.y, s.yaw * 180 / Math.PI];
        applyPersistedLinksOnLoad([
            {source_name: a, target_name: b, accepted: true, method: 'kept_placement',
             fitness: 0.05, rmse_m: 0.02, tilt_deg: 0.5,
             a_pose_at_align: poseOf(S[0]), b_pose_at_align: poseOf(S[1])},
            {source_name: a, target_name: c, accepted: true, method: 'point_to_plane',
             fitness: 0.09, rmse_m: 0.01, tilt_deg: 0.3,
             a_pose_at_align: poseOf(S[0]),
             b_pose_at_align: [S[2].x + 1.0, S[2].y, S[2].yaw * 180 / Math.PI]},
        ]);
        renderLinks();
        const find=(x,y)=>LINKS.find(l=>(S[l.a].name===x&&S[l.b].name===y)||(S[l.a].name===y&&S[l.b].name===x));
        const declined=find(a,b), stale=find(a,c);
        return {
            declinedState: declined.state, declinedOn: declined.on, declinedFit: declined.fit,
            staleState: stale.state, staleFit: stale.fit,
        };
    }""")
    page.wait_for_timeout(300)
    result["rowHtml"] = page.evaluate("() => document.getElementById('links').innerHTML")
    assert result["declinedOn"] is True
    assert result["declinedState"] == "declined", (
        f"a kept_placement pair should read 'declined', got {result['declinedState']!r}"
    )
    assert result["declinedFit"] == "0.0500", (
        f"a fresh declined row should still carry its numbers: {result['declinedFit']!r}"
    )
    assert result["staleState"] == "stale", (
        f"a pair recorded against an old pose should read 'stale', got {result['staleState']!r}"
    )
    assert result["staleFit"] is None, "a stale row must not show a number that no longer describes the current scans"
    assert "Kept placement" in result["rowHtml"], (
        "the table must say 'Kept placement' in plain language, not a raw state code"
    )
    assert "Out of date" in result["rowHtml"]
    print(
        f"    declined pair reads {result['declinedState']!r} with real numbers; "
        f"moved-scan pair reads {result['staleState']!r} with no numbers"
    )


def test_pose_row_status_line_does_not_call_a_capped_row_moved(page):
    """A capped row (applied=true but the candidate rejected for moving too far, so the pose is the hand placement)
    never claims the scan moved or shows a tilt for it."""
    _goto(page)
    lines = page.evaluate("""() => [
        poseRowStatusLine({scan: 'A', applied: true, residual_tilt_deg: 1.74}),
        poseRowStatusLine({scan: 'B', applied: true, residual_tilt_deg: null, kept_placement_bound_exceeded: true}),
        poseRowStatusLine({scan: 'C', applied: false, reason: 'locked; automatic align does not move a locked scan'}),
    ]""")
    assert "moved" in lines[0] and "1.74" in lines[0], f"a real move should report its tilt: {lines[0]!r}"
    assert "moved" not in lines[1], f"a capped row must not be reported as moved: {lines[1]!r}"
    assert "null" not in lines[1] and "None" not in lines[1], (
        f"a capped row must not leak the raw null value: {lines[1]!r}"
    )
    assert "kept your placement" in lines[1], f"a capped row should say its placement was kept: {lines[1]!r}"
    assert lines[2] == "  C: kept - locked; automatic align does not move a locked scan"
    print(
        "    a real move reports its tilt, a capped row says 'kept your placement' with no tilt number, "
        "a locked scan reports its own reason - all three distinct"
    )


def test_one_end_of_an_anchor_can_be_redrawn_without_dropping_it(page, project_file):
    """A saved link's end is redrawn with a new box; the other end and the link stay, Undo brings the old end back, and
    a box on the wrong scan is refused. Puts the project file back."""
    _goto(page)
    rows, i0, i1 = _draw_anchor_boxes(page)
    page.locator("#bFinishAnchor").click()
    n = page.evaluate("() => anchors.length")
    before = page.evaluate("() => JSON.stringify(anchors[anchors.length - 1].members.map(m => [m.scan, m.centroid]))")
    last = n - 1

    page.locator(f'[data-redraw="{last}:1"]').click()
    assert page.evaluate("() => redrawTarget !== null"), "clicking redraw did not arm a redraw"
    rows.nth(0).click()  # the wrong scan: refused, still waiting
    _drag_finish_anchor_region(page, i0)
    assert page.evaluate("() => redrawTarget !== null"), "a box on the wrong scan ended the redraw"
    rows.nth(1).click()
    _drag_finish_anchor_region(page, i1, 0.2, 12)
    after = page.evaluate("() => JSON.stringify(anchors[anchors.length - 1].members.map(m => [m.scan, m.centroid]))")
    assert page.evaluate("() => anchors.length") == n and page.evaluate("() => redrawTarget === null"), (
        "the redraw did not finish in place"
    )
    old, new = json.loads(before), json.loads(after)
    assert old[0] == new[0], "redrawing one end changed the other"
    assert old[1][0] == new[1][0] and old[1][1] != new[1][1], "the redrawn end kept its old region"

    page.locator("#bUndo").click()
    assert (
        page.evaluate("() => JSON.stringify(anchors[anchors.length - 1].members.map(m => [m.scan, m.centroid]))")
        == before
    ), "Undo did not bring the old end back"
    print("    redrew one end in place, the other end stayed, a wrong-scan box was refused, Undo restored the old end")


def test_enter_commits_an_anchor_drawn_with_the_tool_and_its_drop_button_removes_it(page, project_file):
    """Anchor tool: a box on each of two scans, then Enter (not the Finish button) commits the anchor; the Anchors
    tab's drop removes it and undo brings it back. Puts the project file back."""
    _goto(page)
    before = page.evaluate("() => anchors.length")
    rows, i0, i1 = _draw_anchor_boxes(page)
    page.locator("#cv").focus()
    page.keyboard.press("Enter")
    assert page.evaluate("() => anchors.length") == before + 1, "Enter did not commit the anchor"
    assert page.evaluate("() => anchors[anchors.length - 1].members.length") == 2
    _show_bottom_tab(page, "anchors")
    page.locator(f'[data-delanchor="{before}"]').click()
    assert page.evaluate("() => anchors.length") == before, "drop did not remove the anchor"
    page.keyboard.press("Control+z")
    assert page.evaluate("() => anchors.length") == before + 1, "undo did not bring the dropped anchor back"
    print("    two boxes, Enter: one anchor of two scans; dropped, and undo brought it back")


def _show_all_links(page, on):
    """Set the Links tab's "Show all pairs" switch (remembered in the browser, so tests put it back)."""
    _show_bottom_tab(page, "links")
    page.locator("#cbLinksShowAll").set_checked(on)


def test_unlink_and_link_buttons_in_the_links_table(page):
    """A link from a run can be turned off and on again from its row."""
    _goto(page)
    n = page.evaluate("() => LINKS.length")
    assert n, "the QA project has no links from a run to show"
    k = 0
    _show_all_links(page, True)  # row 0 may be one that is hidden by default
    try:
        button = page.locator(f'[data-link="{k}"]')
        was = page.evaluate("(k) => LINKS[k].on", k)
        word = {True: "Unlink", False: "Link"}
        assert button.inner_text().strip() == word[was]
        for on in (not was, was):
            button.click()
            assert page.evaluate("(k) => LINKS[k].on", k) is on and button.inner_text().strip() == word[on], on
    finally:
        _show_all_links(page, False)
    print(f"    link {k} of {n}: switched {'off' if was else 'on'} and back from its row")


# Three matched pairs in a chain a-b, b-c, c-d, filled the way a run's result fills the table. Returns the scans' s.i.
_FAKE_RUN_LINKS = r"""() => {
    const sc = S.filter(s => !s.deleted).slice(0, 4);
    const pairs = [];
    for (let k = 0; k + 1 < sc.length; k++)
        pairs.push({source_name: sc[k].name, target_name: sc[k + 1].name, accepted: true, method: 'ok',
                    fitness: 0.5, rmse_m: 0.02, tilt_deg: 0.1, why: 'matched on walls'});
    applyAlignAutoResultToLinks(pairs); renderLinks();
    return sc.map(s => s.i);
}"""
_ON_PAIRS = "() => LINKS.filter(L => L.on).map(L => [L.a, L.b, L.fit])"
_ALL_POSES = "() => S.map(s => [s.x, s.y, s.yaw, s.dz, s.pitch, s.roll])"


def _button_count(page, sel):
    """The count a button shows in brackets, or 0 when it is greyed out with none."""
    b = page.locator(sel)
    if b.is_disabled():
        return 0
    return int(b.inner_text().split("(")[1].rstrip(")"))


def test_unlink_selected_and_unlink_all_forget_matches_move_nothing_and_undo(page):
    """Unlink selected forgets only the pairs touching the selected scan, Unlink all forgets the rest, both from the
    Links tab and the Edit menu; both grey out with nothing to unlink, Undo brings the matches back, and no scan moves.
    The row button's unlink is undoable too."""
    _goto(page)
    ids = page.evaluate(_FAKE_RUN_LINKS)
    assert len(ids) >= 3, "the QA project needs at least 3 scans"
    n = len(ids) - 1
    poses = page.evaluate(_ALL_POSES)
    _show_bottom_tab(page, "links")
    first = page.evaluate(
        "(i) => [...document.querySelectorAll('#scanlist .scan')].findIndex(r => +r.dataset.i === i)", ids[0]
    )
    _select_scan_row(page, first)  # the end of the chain: one pair touches it
    assert "selected scan" in page.locator("#bUnlinkSelected").get_attribute("title")
    assert _button_count(page, "#bUnlinkSelected") == 1 and _button_count(page, "#bUnlinkAll") == n
    page.locator("#bUnlinkSelected").click()
    on = page.evaluate(_ON_PAIRS)
    assert len(on) == n - 1 and all(ids[0] not in p[:2] for p in on), on
    assert _button_count(page, "#bUnlinkSelected") == 0, "Unlink selected should grey out once its pairs are gone"
    page.keyboard.press("Control+z")
    assert len(page.evaluate(_ON_PAIRS)) == n and all(p[2] for p in page.evaluate(_ON_PAIRS)), "undo lost a match"

    page.locator("#bUnlinkAll").click()
    assert page.evaluate(_ON_PAIRS) == []
    assert page.locator("#bUnlinkAll").is_disabled() and page.locator("#bUnlinkSelected").is_disabled()
    page.locator('.menubtn[data-menu="menuRun"]').click()
    assert page.locator("#mUnlinkAll").is_disabled() and page.locator("#mUnlinkSelected").is_disabled()
    page.evaluate("() => window.dispatchEvent(new Event('workspace:closemenus'))")
    page.keyboard.press("Control+z")
    assert len(page.evaluate(_ON_PAIRS)) == n, "undo did not bring every match back"

    _menu_item(page, "mUnlinkSelected")
    assert len(page.evaluate(_ON_PAIRS)) == n - 1, "Edit > Unlink selected"
    _menu_item(page, "mUnlinkAll")
    assert page.evaluate(_ON_PAIRS) == [], "Edit > Unlink all"
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+z")
    assert len(page.evaluate(_ON_PAIRS)) == n

    k = page.evaluate("() => LINKS.findIndex(L => L.on)")
    page.locator(f'[data-link="{k}"]').click()
    assert not page.evaluate("(k) => LINKS[k].on", k)
    page.keyboard.press("Control+z")
    assert page.evaluate("(k) => LINKS[k].on && LINKS[k].fit !== null", k), "undo of the row's unlink"
    assert page.evaluate(_ALL_POSES) == poses, "unlinking moved a scan"
    print(
        f"    {n} pairs: selected forgot 1, all forgot {n}, menus and row button too; undo restored each; no scan moved"
    )


def test_after_unlink_the_next_run_gets_exactly_what_it_got_before(page, project_file):
    """Unlinking leaves nothing for the next run to read: the run request is the same before and after Unlink all,
    and the save differs only by the page's own unlinked_pairs list (which keeps rows unlinked after a reload and no
    run reads), so the run tries those pairs afresh, neither blocked nor reusing the old match. Runs are intercepted
    (answered as cancelled), never started. Puts the project file back."""
    _goto(page)
    page.evaluate(_FAKE_RUN_LINKS)
    poses = page.evaluate(_ALL_POSES)
    page.route(
        "**/api/jobs",
        lambda route: route.fulfill(json={"id": "fakeunlink"}) if route.request.method == "POST" else route.continue_(),
    )
    page.route("**/api/jobs/fakeunlink", lambda route: route.fulfill(json={"id": "fakeunlink", "state": "cancelled"}))

    def run_once():
        with page.expect_request(lambda r: r.url.endswith("/api/placement") and r.method == "POST") as saved:
            with page.expect_request(lambda r: r.url.endswith("/api/jobs") and r.method == "POST") as job:
                page.evaluate("async () => { await runAlignAuto(true, false); }")
        return saved.value.post_data_json, job.value.post_data_json

    try:
        before = run_once()
        page.evaluate("() => unlinkAll()")
        assert page.evaluate(_ON_PAIRS) == []
        after = run_once()
    finally:
        page.unroute("**/api/jobs")
        page.unroute("**/api/jobs/fakeunlink")
    unlinked = after[0].pop("unlinked_pairs", None)
    assert unlinked and len(unlinked) == len(page.evaluate("() => LINKS.filter(L => L.run)")), unlinked
    assert after[0] == before[0], "unlinking changed what is saved for the run"
    assert after[1] == before[1], "unlinking changed what the run is asked to do"
    was = json.loads(project_file.original).get("excluded_pairs")
    assert project_file.read().get("excluded_pairs") == was, "unlinking excluded a pair from runs"
    assert page.evaluate(_ALL_POSES) == poses, "unlinking moved a scan"
    print(f"    saved placement and run request identical before and after Unlink all ({len(before[1])} run settings)")


def test_run_links_survive_save_and_reload_and_so_do_unlink_undo_and_link_again(page, project_file):
    """A run's stored pair results are still in the Links table after Save and reload; a row unlinked and saved stays
    unlinked after reload; Undo of an unlink, and link again, both bring the result back and that survives reload too.
    Writes last_align_pairs into the QA copy (as a run does) and puts the file back."""
    data = project_file.read()
    a, b = data["scans"][0], data["scans"][1]
    pose = lambda s: [s.get("x_m", 0.0), s.get("y_m", 0.0), s.get("yaw_deg", 0.0)]  # noqa: E731
    row = {
        "source_name": a["name"],
        "target_name": b["name"],
        "accepted": True,
        "method": "ok",
        "fitness": 0.5,
        "rmse_m": 0.02,
        "tilt_deg": 0.1,
        "why": "matched on walls",
        "a_pose_at_align": pose(a),
        "b_pose_at_align": pose(b),
    }
    data["last_align_pairs"] = [row]
    data.pop("unlinked_pairs", None)
    project_file.write(data)
    find = f"() => LINKS.findIndex(L => L.run && L.run.source_name === {json.dumps(a['name'])})"

    def reload_row():
        _goto(page)
        k = page.evaluate(find)
        assert k >= 0, "the stored run pair is gone from the Links table"
        return k, page.evaluate("(k) => [LINKS[k].on, LINKS[k].state, LINKS[k].fit]", k)

    def save_and_reload():
        _save(page)
        return reload_row()

    k, now = reload_row()
    assert now == [True, "ok", "0.5000"], now

    _show_bottom_tab(page, "links")
    k, now = save_and_reload()
    assert now == [True, "ok", "0.5000"], f"a Save wiped the run's links: {now}"
    assert project_file.read()["last_align_pairs"][0]["source_name"] == a["name"]

    _show_bottom_tab(page, "links")
    page.locator(f'[data-link="{k}"]').click()
    k, now = save_and_reload()
    assert now[0] is False, f"an unlinked row came back after reload: {now}"
    assert project_file.read().get("unlinked_pairs") == [[a["name"], b["name"]]]

    assert page.locator(f'[data-link="{k}"]').count() == 0, "an unlinked row should be hidden by default"
    _show_all_links(page, True)
    page.locator(f'[data-link="{k}"]').click()  # link again: the run's result is shown again
    _show_all_links(page, False)
    assert page.evaluate("(k) => [LINKS[k].on, LINKS[k].fit]", k) == [True, "0.5000"]
    k, now = save_and_reload()
    assert now == [True, "ok", "0.5000"], f"link again did not survive reload: {now}"
    assert "unlinked_pairs" not in project_file.read()

    _show_bottom_tab(page, "links")
    page.locator(f'[data-link="{k}"]').click()
    page.keyboard.press("Control+z")
    k, now = save_and_reload()
    assert now == [True, "ok", "0.5000"], f"undo of an unlink did not survive reload: {now}"
    print("    run links kept through save and reload; unlink, link again and undo each survived a reload")


def test_links_tab_shows_only_links_in_use_until_show_all_is_switched_on(page):
    """By default the Links tab lists matched, kept placement, fine-tuned and stale rows and hides rejected and
    never-run ones, with the hidden count on the switch; the switch shows them all and is remembered over a reload.
    A row unlinked in this session stays listed, so Undo and "link" are in reach."""
    _goto(page)
    keep = page.evaluate(r"""() => {
        const sc = S.filter(s => !s.deleted).slice(0, 4), ix = s => S.indexOf(s);
        const row = (p, q) => LINKS.findIndex(L => [L.a, L.b].sort().join() === [ix(p), ix(q)].sort().join());
        const mk = (p, q, accepted, method) => ({source_name: p.name, target_name: q.name, accepted, method,
                                                fitness: 0.3, rmse_m: 0.02, tilt_deg: 0.1, why: 'test'});
        applyAlignAutoResultToLinks([mk(sc[0], sc[1], true, 'ok'), mk(sc[1], sc[2], true, 'kept_placement'),
                                     mk(sc[2], sc[3], false, 'ok')]);
        renderLinks();
        return {ok: row(sc[0], sc[1]), kept: row(sc[1], sc[2]), rejected: row(sc[2], sc[3])};
    }""")
    _show_all_links(page, False)
    shown = lambda k: page.locator(f'[data-link="{k}"]').count() == 1  # noqa: E731
    assert shown(keep["ok"]) and shown(keep["kept"]) and not shown(keep["rejected"]), keep
    hidden = page.evaluate(
        "() => LINKS.filter(L => !(L.on && ['ok','declined','refined','stale'].includes(L.state))).length"
    )
    label = page.evaluate(
        "() => [...document.querySelectorAll(\"label[for='cbLinksShowAll']\")].map(l => l.textContent).join(' ')"
    )
    assert f"({hidden} hidden)" in label, label
    assert page.locator("#links tr:not(.linkWhy)").count() == page.evaluate("() => LINKS.length") - hidden

    page.locator(f'[data-link="{keep["ok"]}"]').click()  # unlinked now: stays listed for Undo and link
    assert shown(keep["ok"]), "a row unlinked just now disappeared"
    page.keyboard.press("Control+z")
    assert page.evaluate("(k) => LINKS[k].on", keep["ok"])

    _show_all_links(page, True)
    try:
        assert shown(keep["rejected"]) and page.locator("#links tr:not(.linkWhy)").count() == page.evaluate(
            "() => LINKS.length"
        )
        _goto(page)
        _show_bottom_tab(page, "links")
        assert page.locator("#cbLinksShowAll").is_checked(), "the switch was not remembered"
    finally:
        _show_all_links(page, False)
    print(f"    {hidden} rejected or unused pairs hidden by default; switch shows all and is remembered")


def test_turn_buttons_and_revert_to_my_placement_in_the_selected_panel(page, project_file):
    """ "Revert this scan to my placement" (shown for a scan a run moved) puts it back on the hand placement; the yaw
    buttons -15 and +1 then turn it by exactly that. In that order: a hand turn makes the scan's place the hand
    placement, so the revert button goes. Puts the project file back."""
    _goto(page)
    pos = page.evaluate(
        "() => [...document.querySelectorAll('#scanlist .scan')].findIndex("
        "r => !S.find(x => x.i === +r.dataset.i).lock)"
    )  # a locked scan's buttons are off
    assert pos >= 0, "every scan in the QA project is locked"
    scan_i = _select_scan_row(page, pos)
    page.evaluate(
        """(i) => { const s = S.find(x => x.i === i);       // as a run leaves it: moved, and saying so
      s.x += 0.3; s.y -= 0.2; s.alignMovedM = 0.36; s.alignMovedDeg = 0; renderAll(); }""",
        scan_i,
    )
    page.locator("#bRevertOne").click()
    hand = page.evaluate(
        "(i) => { const s = S.find(x => x.i === i); return [s.humanX, s.humanY, s.humanYaw]; }", scan_i
    )
    now = _pose(page, scan_i)
    assert max(abs(now["x"] - hand[0]), abs(now["y"] - hand[1]), abs(now["yaw"] - hand[2])) < 1e-9, (now, hand)
    yaw0 = now["yaw"]
    page.locator('[data-nudge-axis="yaw"][data-nudge="-15"]').click()
    page.locator('[data-nudge-axis="yaw"][data-nudge="1"]').click()
    turned = math.degrees(_pose(page, scan_i)["yaw"] - yaw0)
    assert abs(turned + 14) < 1e-6, f"-15 then +1 turned it {turned} degrees"
    print(f"    revert put it back on the hand placement; -15 then +1 turned it {turned:.1f} deg")


def test_drop_buttons_on_the_landmarks_labels_and_measurements_tabs(page, project_file):
    """Each list's own drop button takes its entry off, and undo puts it back. Entries are put in by the page's
    own lists, not drawn; drawing them is tested above. Puts the project file back."""
    _goto(page)
    page.evaluate("""() => {
      const s = S[0].name, end = {scan: s, wall: [0, 0, 1, 0], at: [0.5, 0]};
      landmarks.push({id: 'lm-t', scan: s, name: 'test column', kind: 'column', shapes: [], points: [],
                      centroid: [0, 0, 0], extent: [0, 0, 0], n_points: 0});
      labels.push({id: 'lb-t', scan: s, cls: 'wall', source: 'label', shapes: [], n_points: 0});
      measurements.push({id: 'ms-t', a: end, b: end, site_m: 3, entered: '3 m', unit: 'm', note: ''});
      renderAll();
    }""")
    for tab, button, arr in (
        ("landmarks", '[data-droplandmark="lm-t"]', "landmarks"),
        ("labels", '[data-droplabel="lb-t"]', "labels"),
        ("measurements", '[data-dropmeasure="ms-t"]', "measurements"),
    ):
        _show_bottom_tab(page, tab)
        page.locator(button).click()
        assert page.evaluate(f"() => {arr}.length") == 0, f"{tab}: drop left the entry"
        page.keyboard.press("Control+z")
        assert page.evaluate(f"() => {arr}.length") == 1, f"{tab}: undo did not bring it back"
    print("    landmarks, labels, measurements: each drop button removed its entry, undo brought it back")
