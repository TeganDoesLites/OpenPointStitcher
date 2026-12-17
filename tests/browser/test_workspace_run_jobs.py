"""Browser tests: Starting, cancelling and reading the result of a run."""
from __future__ import annotations

import json
import os
import re
import time
import pytest

from helpers import (
    BENCH_URL,
    LOAD_TIMEOUT_MS,
    PROJECT_DIR,
    _drag_finish_anchor_region,
    _goto,
    _pick_run,
    _pose,
    _press_run,
    _restore_and_rebuild_plain,
    _select_scan_row,
    call,
)


@pytest.mark.timeout(480)
def test_cancel_running_job_stops_at_once_keeps_poses_and_looks_live(page):
    """While a job runs Cancel looks live; pressed, the banner says Cancelling then Cancelled, the job stops within
    3 s whatever it was doing, nothing is kept, poses are unchanged, and a second job starts and cancels the same way."""
    if not PROJECT_DIR:
        print("SKIP: PROJECT_DIR not set - this check needs direct file access to the project")
        return
    placement_path = os.path.join(PROJECT_DIR, "placement.json")
    with open(placement_path) as fh:
        before_poses = {s["name"]: (s["x_m"], s["y_m"], s["yaw_deg"], s["z_m"])
                        for s in json.load(fh)["scans"]}

    def start_and_cancel():
        # Match on path too, so a cancel POST to .../cancel is not mistaken for the start response.
        with page.expect_response(
            lambda r: r.url.endswith("/api/jobs") and r.request.method == "POST"
        ) as resp_info:
            _pick_run(page, "align_auto")
            _press_run(page)
        assert resp_info.value.status == 202, f"job did not start: {resp_info.value.status}"
        job_id = resp_info.value.json()["id"]
        page.wait_for_function("() => !$('bCancelJob').disabled", timeout=10_000)
        look = page.evaluate("""() => { const b = $('bCancelJob'), cs = getComputedStyle(b);
            return {dataDisabled: b.getAttribute('data-disabled'), cursor: cs.cursor}; }""")
        assert look["dataDisabled"] is None and look["cursor"] != "not-allowed", f"Cancel looks dead while live: {look}"
        page.wait_for_timeout(8000)                  # a real mid-run stop, deep inside some stage
        page.locator("#bCancelJob").click()
        t0 = time.time()
        assert page.locator("#jobNotice").inner_text() == "Cancelling...", "no Cancelling banner at once"
        while time.time() - t0 < 30:                # the job API, not the button, says whether it stopped
            job = call(f"{BENCH_URL}/api/jobs/{job_id}", "GET", timeout=10)
            if job["state"] != "running":
                break
            time.sleep(0.1)
        job["stop_s"] = time.time() - t0
        page.wait_for_function("() => $('jobNotice').textContent.startsWith('Cancelled')", timeout=5_000)
        return job

    _goto(page)
    job = start_and_cancel()
    assert job["state"] == "cancelled", f"job state is {job['state']!r}, expected 'cancelled'"
    assert job["result"]["cancelled"] is True and job["result"]["stopped_during"], job["result"]
    assert job["stop_s"] < 3.0, f"took {job['stop_s']:.1f} s to stop during {job['result']['stopped_during']!r}"

    with open(placement_path) as fh:
        after_poses = {s["name"]: (s["x_m"], s["y_m"], s["yaw_deg"], s["z_m"])
                       for s in json.load(fh)["scans"]}
    assert after_poses == before_poses, (
        "cancel changed a pose - it must leave every scan exactly where it was"
    )

    # The job store must not be left phantom-"running" - a second job must
    # start and be cancellable the same way the first was.
    job2 = start_and_cancel()
    assert job2["state"] == "cancelled", f"second job state is {job2['state']!r}, expected 'cancelled'"
    print(f"    job {job['id']}: stopped {job['stop_s']:.1f} s after Cancel, during {job['result']['stopped_during']!r}; "
          f"poses unchanged; a second job stopped in {job2['stop_s']:.1f} s")


@pytest.mark.timeout(240)
def test_job_running_confirm_modal_stops_and_opens(page):
    """Opening a project while a job runs shows a confirm modal naming the job; "Stop it and open" stops the job and
    opens the project."""
    _goto(page)
    _pick_run(page, "align_auto")
    with page.expect_response(
        lambda r: "/api/jobs" in r.url and r.request.method == "POST"
    ) as resp_info:
        _press_run(page)
    assert resp_info.value.status == 202
    page.wait_for_function("() => !$('bCancelJob').disabled", timeout=10_000)

    page.goto(BENCH_URL, wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS)
    page.wait_for_function(
        "() => getComputedStyle($('projectGate')).display !== 'none'", timeout=LOAD_TIMEOUT_MS)
    page.locator("#startContinue").click()
    page.wait_for_function(
        "() => getComputedStyle($('jobRunningModal')).display !== 'none'", timeout=10_000)
    body_text = page.locator("#jobRunningModalBody").inner_text()
    assert "Automatic align" in body_text, f"modal does not name the running job kind: {body_text!r}"
    assert "elapsed" in body_text, f"modal does not mention elapsed time: {body_text!r}"

    page.locator("#jobRunningStop").click()
    page.wait_for_function(
        "() => $('app').classList.contains('open')", timeout=120_000)
    print("    job-running confirm modal named the job; Stop-it-and-open stopped it and opened the project")


def test_run_status_lines_say_what_actually_ran(page):
    """The post-run vote and coarse-search lines follow what the server reports, not the checkboxes."""
    _goto(page)
    got = page.evaluate(r"""() => ({
        off: voteStatusLine({detector_vote_enabled: false, adjacency_method: 'feature'}),
        unseeded: voteStatusLine({detector_vote_enabled: true, adjacency_method: 'bbox'}),
        on: voteStatusLine({detector_vote_enabled: true, adjacency_method: 'feature'}),
        allRan: coarseSearchStatusLine({n_placement_seeds: 0, n_pairs_after_filter: 8}),
        some: coarseSearchStatusLine({n_placement_seeds: 9, n_pairs_after_filter: 11}),
        none: coarseSearchStatusLine({n_placement_seeds: 8, n_pairs_after_filter: 8}),
    })""")
    assert got["off"].endswith("off"), got["off"]
    assert "did NOT run" in got["unseeded"] and not got["unseeded"].endswith("ON"), got["unseeded"]
    assert got["on"].endswith("ON"), got["on"]
    assert "ran for all 8" in got["allRan"], got["allRan"]
    assert "skipped for 9 of 11" in got["some"] and "ran normally for the other 2" in got["some"], got["some"]
    assert "skipped for 8 of 8" in got["none"] and "other" not in got["none"], got["none"]
    print("    vote line: off / did NOT run when unseeded / ON; coarse line: ran for all / skipped for 9 of 11 / skipped for 8 of 8")


def test_run_summary_counts_kept_placements_apart_from_real_matches(page):
    """The run summary counts each outcome separately, so kept placements are not reported as accepted moves."""
    _goto(page)
    line = page.evaluate("""() => describeLinkOutcomes([
        {accepted: true, method: 'fpfh_ransac'}, {accepted: true, method: 'kept_placement'},
        {accepted: true, method: 'kept_placement'}, {accepted: true, method: 'refined_seed'},
        {accepted: false, method: 'fpfh_ransac'}])""")
    assert line.startswith("pairs tried: 5:"), line
    assert "1 found a real match" in line and "2 kept your placement (not tested" in line, line
    assert "1 kept near your placement and fine-tuned" in line and "1 rejected" in line and "accepted" not in line, line
    src = page.evaluate("() => runAlignAuto.toString()")
    assert "describeLinkOutcomes(" in src and "accepted: ${" not in src, "the end of a run no longer prints this summary"
    print(f"    {line}")


def test_a_scan_that_did_not_connect_is_pointed_at_review(page):
    """After a run, a scan that did not connect gets a notice whose button opens review on it."""
    _goto(page)
    name, shown, i = page.evaluate("() => [S[2].name, displayName(S[2]), S[2].i]")
    page.evaluate("(n) => showConnectNudge([n])", name)
    note = page.locator("#connectNudge")
    assert note.is_visible() and f"{shown} did not connect" in note.inner_text(), note.inner_text()
    note.locator("button", has_text="Review it").click()
    assert page.evaluate("() => review && review.i") == i, "the button did not open review on that scan"
    assert not note.is_visible(), "the notice stayed up"
    page.locator("#rvDone").click()
    src = page.evaluate("() => runAlignAuto.toString()")
    assert "showConnectNudge(job.result.unregistered)" in src, "the end of a run no longer points at review"
    print(f"    {shown}: notice shown, Review it opened review on it")


def test_a_re_check_where_no_link_held_says_so_and_moves_nothing(page):
    """Re-check its links with no link holding reports that plainly and moves nothing. Server answer faked."""
    placement_path = os.path.join(PROJECT_DIR, "placement.json") if PROJECT_DIR else None
    original = open(placement_path, "rb").read() if placement_path else None
    try:
        _goto(page)
        scan_i = _select_scan_row(page, 0)
        name, shown = page.evaluate("(i) => [S[i].name, displayName(S[i])]", scan_i)
        before = _pose(page, scan_i)
        result = {"no_link_held": name, "pairs": [{"source_name": name, "target_name": "other scan", "accepted": False,
                                                   "fitness": 0.01, "rmse_m": 0.05, "reason": "fitness below the gate"}]}
        page.route("**/api/jobs", lambda route: route.fulfill(json={"id": "fakejob"}) if route.request.method == "POST"
                   else route.continue_())
        page.route("**/api/jobs/fakejob", lambda route: route.fulfill(json={"id": "fakejob", "state": "done",
                                                                           "progress": None, "result": result}))
        page.locator('.menubtn[data-menu="menuEdit"]').click()
        page.locator("#mReviewScan").click()
        page.locator("#rvRecheck").click()
        page.wait_for_function("() => /held up, so nothing moved/.test($('out').value)", timeout=30_000)
        out = page.locator("#out").input_value()
        assert f"none of the 1 link(s) of {shown} held up" in out and "FAILED" not in out, out[-600:]
        assert _pose(page, scan_i) == before, "the scan moved"
        page.unroute("**/api/jobs"); page.unroute("**/api/jobs/fakejob")
        page.locator("#rvDone").click()
        print(f"    {shown}: 'none of the 1 link(s) ... held up, so nothing moved', the scan stayed put")
    finally:
        if placement_path:
            with open(placement_path, "wb") as fh:
                fh.write(original)


def test_run_result_says_each_height_change_in_plain_words(page):
    """What a run changed, per scan, height first."""
    _goto(page)
    res = page.evaluate(r"""() => {
        const [a, b] = S.filter(q => !q.deleted && q.ready).slice(0, 2);
        const keep = S.map(s => [s, s.dz, s.yaw]);
        const none = describePoseChanges(snapshotPoses());
        const before = snapshotPoses();
        a.dz += 0.35; b.dz -= 0.08;
        const moved = describePoseChanges(before);
        keep.forEach(([s, dz, yaw]) => { s.dz = dz; s.yaw = yaw; }); draw();
        return {none, moved, a: a.name, b: b.name};
    }""")
    assert res["none"] == ["what this run changed: nothing, every scan is where it was."], res["none"]
    assert res["moved"][1] == f"  {res['a']}: moved up 35 cm", res["moved"]
    assert res["moved"][2] == f"  {res['b']}: moved down 8 cm", res["moved"]
    assert len(res["moved"]) == 3, res["moved"]
    print(f"    {res['moved']}")


@pytest.mark.timeout(900)
def test_reprocess_a_scan_says_what_changed_and_rechecks_only_its_links(page):
    """After removing points, Re-process rebuilds the scan without them and says what changed; a reload keeps the
    re-processed scan; Re-check its links runs only pairs with this scan. Restores the file."""
    if not PROJECT_DIR:
        print("SKIP: PROJECT_DIR not set")
        return
    placement_path = os.path.join(PROJECT_DIR, "placement.json")
    with open(placement_path, "rb") as fh:
        original = fh.read()
    name = None
    try:
        _goto(page)
        scan_i = _select_scan_row(page, 0)
        name = page.evaluate("(i) => S[i].name", scan_i)
        page.locator('[data-view="plan"]').click()
        page.locator('.menubtn[data-menu="menuEdit"]').click()
        page.locator("#mReviewScan").click()
        full_before = page.evaluate("(i) => S[i].points", scan_i)
        rect = page.locator("#cv").bounding_box()
        cx0, cy0 = rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2
        page.locator('#reviewBar [data-rvtool="box"]').click()
        page.mouse.move(cx0 - 40, cy0 - 40); page.mouse.down(); page.mouse.move(cx0 + 40, cy0 + 40, steps=4); page.mouse.up()
        page.keyboard.press("Delete")

        page.locator("#rvReprocess").click()
        page.wait_for_function("() => /^re-processed:|^could not/.test($('rvInfo').textContent)", timeout=240_000)
        info = page.locator("#rvInfo").inner_text()
        assert info.startswith("re-processed:") and "points kept" in info and "walls:" in info, info
        full_after, with_ids = page.evaluate("(i) => [S[i].points, S[i].reprocessed_with]", scan_i)
        assert full_after < full_before and len(with_ids) == 1, (full_before, full_after, with_ids)
        assert "re-processed" in page.locator("#out").input_value()

        _goto(page)
        assert page.evaluate("(i) => S[i].points", scan_i) == full_after, "a reload went back to the plain scan"

        page.locator('.menubtn[data-menu="menuEdit"]').click()
        page.locator("#mReviewScan").click()
        with page.expect_response(lambda r: r.url.endswith("/api/jobs") and r.request.method == "POST") as started:
            page.locator("#rvRecheck").click()
        job_id = started.value.json()["id"]
        # Read the pairs it works on from its progress, then cancel: running them all proves nothing more.
        n_scans, seen, total = page.evaluate("() => S.length"), set(), None
        deadline = time.time() + 300
        while time.time() < deadline and len(seen) < 2:
            job = call(f"{BENCH_URL}/api/jobs/{job_id}", "GET", timeout=10)
            assert job["state"] == "running", f"the re-check ended {job['state']}: {job.get('error')}"
            m = re.match(r"(\d+)/(\d+): (.+ <-> .+?)(?:: |$)", (job.get("progress") or {}).get("detail") or "")
            if m:
                total = int(m.group(2))
                seen.add(m.group(3))
            time.sleep(0.5)
        assert seen, "the re-check never reached its pairs"
        assert all(name in d.split(" <-> ") for d in seen), seen
        assert 1 <= total <= n_scans - 1, f"{total} pairs for one scan's links among {n_scans} scans"
        assert "re-checking the links of" in page.locator("#out").input_value()
        page.locator("#bCancelJob").click()
        page.wait_for_function("() => /cancelled/.test($('out').value)", timeout=120_000)
        print(f"    re-processed: {full_before:,} -> {full_after:,} points; '{info[:90]}...'; "
              f"re-check queued {total} pair(s), the ones running all with this scan; cancelled")
    finally:
        if name:
            _restore_and_rebuild_plain(placement_path, original, name)
        else:
            with open(placement_path, "wb") as fh:
                fh.write(original)


@pytest.mark.timeout(320)
def test_align_from_links_says_what_each_scan_was_matched_on(page):
    """Align from links matches the points inside the boxes, and the status log says so per scan (or why it fell back
    to the whole scan). Builds a real two-scan link by mouse, presses Run, and reads the log. Align writes poses."""
    _goto(page)
    rows = page.locator("#scanlist .scan")
    assert rows.count() >= 2, "need at least 2 scans to build an anchor"
    i0, i1 = (int(rows.nth(k).get_attribute("data-i")) for k in (0, 1))
    page.locator('[data-view="plan"]').click()
    page.locator('[data-tool="anchor"]').click()
    rows.nth(0).click()
    _drag_finish_anchor_region(page, i0)
    rows.nth(1).click()
    _drag_finish_anchor_region(page, i1)
    page.locator("#bFinishAnchor").click()
    assert page.evaluate("() => anchors.length") >= 1, "building a 2-member anchor did not add it to anchors[]"

    _pick_run(page, "align")
    _press_run(page)
    page.wait_for_function(     # #out is a textarea: its text is `.value`, not innerText
        "() => { const t = document.getElementById('out').value; return t.includes('align done:') || t.includes('ALIGN FAILED'); }",
        timeout=240_000)
    log = page.locator("#out").input_value()
    assert "ALIGN FAILED" not in log, log[-600:]
    after = log[log.rindex("align done:"):]
    found = re.search(r"matched on: (the boxes at full resolution|the whole scan at preview resolution, because)[^\n]*", after)
    assert found, f"the align log does not say what was matched on: {after[:800]!r}"
    print(f"    {found.group(0)[:160]}")


@pytest.mark.run_late(3)
def test_automatic_align_starts(page):
    """Automatic align can be started from the page: choosing it and pressing Run starts a real server job and locks the
    resource controls. Kept last: the job keeps running after this test returns, so nothing after it may rely on
    placement.json being unchanged."""
    _goto(page)
    _pick_run(page, "align_auto")
    with page.expect_response(
        lambda r: "/api/jobs" in r.url and r.request.method == "POST"
    ) as resp_info:
        _press_run(page)
    resp = resp_info.value
    assert resp.status == 202, f"starting automatic align returned HTTP {resp.status}"
    job_id = resp.json().get("id")
    assert job_id, f"no job id in the start response: {resp.json()}"
    assert page.locator("#bRunMenu").is_disabled(), "resource controls did not lock while the job runs"

    job = call(f"{BENCH_URL}/api/jobs/{job_id}", "GET", timeout=10)
    assert job["state"] == "running", f"job {job_id} was already {job['state']!r}, expected still running"
    print(f"    job {job_id} started and is running (left running in the background, not awaited)")
