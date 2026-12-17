"""Browser tests: Run settings: their defaults, and that they reach the run the server starts."""
from __future__ import annotations

import pytest

from helpers import (_drag_finish_anchor_region, _goto, _pick_run, _press_run, _saved_settings)


def test_detector_voting_is_ticked_by_default_and_can_be_unticked(page):
    """A fresh page has Detector voting ticked, and unticking it reaches the next job."""
    _goto(page)
    assert page.evaluate("() => $('cbDetectorVote').checked") is True, "Detector voting is not ticked on a fresh page"
    label = page.evaluate("() => document.querySelector('label[for=\"cbDetectorVote\"]').textContent")
    assert "experimental" not in label.lower(), f"the box still calls the vote experimental: {label!r}"
    page.evaluate("() => { $('cbDetectorVote').click(); }")
    assert page.evaluate("() => $('cbDetectorVote').checked") is False, "the box could not be unticked"
    print("    Detector voting is ticked on a fresh page, no longer labelled experimental, and can be unticked")


@pytest.mark.timeout(180)
@pytest.mark.run_late(2)
def test_run_from_alignment_using_links_too_starts_with_the_right_params(page):
    """The fourth Run option seeds from the placement and applies drawn links as a second pass. On a large project this
    is a long job, so the test checks the option exists, the request carries seed_from_placement and use_anchors, and
    a job really started (resource controls lock), then cancels it."""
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

    assert page.locator('[data-run-kind="align_auto_seeded_anchors"]').count() == 1, \
        "Run from my alignment, using my anchors too, is missing from the Run window"
    _pick_run(page, "align_auto_seeded_anchors")
    with page.expect_request(lambda r: "/api/jobs" in r.url and r.method == "POST") as req_info:
        _press_run(page)
    body = req_info.value.post_data_json
    assert body.get("seed_from_placement") is True, f"seed_from_placement missing/false in the request: {body}"
    assert body.get("use_anchors") is True, f"use_anchors missing/false in the request: {body}"
    assert page.locator("#bRunMenu").is_disabled(), "resource controls did not lock while the job runs"

    page.wait_for_timeout(1000)  # let it get past "starting" before asking it to stop
    page.locator("#bCancelJob").click()
    page.wait_for_function(
        "() => { const t = document.getElementById('out').value; "
        "return t.includes('cancelled') || t.includes('AUTOMATIC ALIGN FAILED'); }",
        timeout=120_000)
    log = page.locator("#out").input_value()
    assert "AUTOMATIC ALIGN FAILED" not in log, log[-600:]
    print(f"    request carried seed_from_placement={body.get('seed_from_placement')}, "
          f"use_anchors={body.get('use_anchors')}; job started, locked controls, cancelled cleanly")


@pytest.mark.timeout(180)
@pytest.mark.run_late(2)
def test_height_settle_setting_is_on_by_default_and_reaches_the_run(page):
    """Settings > Aligning > Settle heights: on by default, saved, and sent with a run. Cancelled at once, like the test
    above."""
    def saved_settings(**want) -> dict:
        return _saved_settings(page, **want)

    _goto(page)
    page.locator('.menubtn[data-menu="menuSettings"]').click()
    page.locator('button[role="tab"]:has-text("Aligning")').click()
    assert page.locator("#cbHeightSettle").is_checked(), "height settle should be on by default"
    assert page.locator("#cbThicknessTrust").is_checked(), "thickness trust should be on by default"
    page.locator("#cbHeightSettle").uncheck()
    try:
        assert saved_settings(height_settle=False).get("height_settle") is False, "unticking did not reach the server"
        page.keyboard.press("Escape")
        _pick_run(page, "align_auto_seeded")
        with page.expect_request(lambda r: "/api/jobs" in r.url and r.method == "POST") as req_info:
            _press_run(page)
        body = req_info.value.post_data_json
        assert body.get("height_settle") is False, f"the run was not told the setting: {body}"
        assert body.get("thickness_trust") is True, f"the run was not told thickness trust is on: {body}"
        page.wait_for_timeout(1000)
        page.locator("#bCancelJob").click()
        page.wait_for_function("() => { const t = document.getElementById('out').value; "
                               "return t.includes('cancelled') || t.includes('AUTOMATIC ALIGN FAILED'); }", timeout=120_000)
    finally:
        page.locator('.menubtn[data-menu="menuSettings"]').click()
        page.locator('button[role="tab"]:has-text("Aligning")').click()
        page.locator("#cbHeightSettle").check()
        assert saved_settings(height_settle=True).get("height_settle") is True, "the setting was not put back"
        page.keyboard.press("Escape")
    print("    on by default, unticking reached the server and the run's request, put back on")


@pytest.mark.timeout(180)
@pytest.mark.run_late(2)
def test_relative_movement_limits_are_off_by_default_and_reach_the_run(page):
    """Settings > Aligning > Movement limits ignore the whole layout moving together: off by default, saved, and sent
    with a run; with no scan dragged to the top, no reference scan is sent. Cancelled at once."""
    _goto(page)
    page.locator('.menubtn[data-menu="menuSettings"]').click()
    page.locator('button[role="tab"]:has-text("Aligning")').click()
    assert not page.locator("#cbLimitsRelative").is_checked(), "relative movement limits should be off by default"
    page.locator("#cbLimitsRelative").check()
    try:
        assert _saved_settings(page, limits_relative=True).get("limits_relative") is True, "ticking did not reach the server"
        page.keyboard.press("Escape")
        _pick_run(page, "align_auto_seeded")
        with page.expect_request(lambda r: "/api/jobs" in r.url and r.method == "POST") as req_info:
            _press_run(page)
        body = req_info.value.post_data_json
        assert body.get("limits_relative") is True, f"the run was not told the setting: {body}"
        assert "reference_scan" not in body, f"no scan was dragged to the top, so no reference is chosen: {body}"
        page.wait_for_timeout(1000)
        page.locator("#bCancelJob").click()
        page.wait_for_function("() => { const t = document.getElementById('out').value; "
                               "return t.includes('cancelled') || t.includes('AUTOMATIC ALIGN FAILED'); }", timeout=120_000)
    finally:
        page.locator('.menubtn[data-menu="menuSettings"]').click()
        page.locator('button[role="tab"]:has-text("Aligning")').click()
        page.locator("#cbLimitsRelative").uncheck()
        assert _saved_settings(page, limits_relative=False).get("limits_relative") is False, "the setting was not put back"
        page.keyboard.press("Escape")
    print("    off by default, ticking reached the server and the run (no reference chosen, none sent), put back off")


@pytest.mark.timeout(180)
@pytest.mark.run_late(2)
def test_the_processor_double_check_is_off_by_default_has_help_and_reaches_the_run(page):
    """Settings > Resources > double-check on the processor: off by default, hover text, its "?" opens its Help entry,
    saved, and sent with a run. Cancelled at once."""
    def open_resources():
        page.locator('.menubtn[data-menu="menuSettings"]').click()
        page.locator('button[role="tab"]:has-text("Resources")').click()

    _goto(page)
    open_resources()
    box = page.locator("#cbGpuCpuCheck")
    assert not box.is_checked(), "the processor double-check should be off by default"
    assert "Off by default" in (page.locator('[data-setting="cbGpuCpuCheck"]').get_attribute("title") or ""), \
        "the setting has no hover description"
    box.check()
    try:
        assert _saved_settings(page, gpu_cpu_check=True).get("gpu_cpu_check") is True, "ticking did not reach the server"
        page.keyboard.press("Escape")
        _pick_run(page, "align_auto_seeded")
        with page.expect_request(lambda r: "/api/jobs" in r.url and r.method == "POST") as req_info:
            _press_run(page)
        body = req_info.value.post_data_json
        assert body.get("gpu_cpu_check") is True, f"the run was not told the setting: {body}"
        page.wait_for_timeout(1000)
        page.locator("#bCancelJob").click()
        page.wait_for_function("() => { const t = document.getElementById('out').value; "
                               "return t.includes('cancelled') || t.includes('AUTOMATIC ALIGN FAILED'); }", timeout=120_000)
    finally:
        open_resources()
        page.locator("#cbGpuCpuCheck").uncheck()
        assert _saved_settings(page, gpu_cpu_check=False).get("gpu_cpu_check") is False, "the setting was not put back"
    page.locator('[data-setting="cbGpuCpuCheck"] .mc-help-link').click()
    entry = page.locator("#help-cbGpuCpuCheck")
    assert entry.is_visible() and "two best answers" in entry.inner_text(), "the '?' did not open this setting's Help entry"
    page.keyboard.press("Escape")
    print("    off by default, hover text, ticking reached the server and the run, put back off, '?' opened its Help")


@pytest.mark.run_late(2)
def test_a_run_that_moved_off_a_full_graphics_card_says_so_in_the_log(page):
    """A run that used the processor because the graphics card was full says why in the run log. Server answer faked."""
    _goto(page)
    note = ("The graphics card is nearly full (9.9 of 10.7 GB in use, most likely by another program), so this run "
            "used the processor instead, which is slower.")
    result = {"pairs": [], "poses": [], "n_loop_edges": 0, "unregistered": [], "moves": [], "gpu_note": note}
    page.route("**/api/jobs", lambda route: route.fulfill(json={"id": "fakejob"}) if route.request.method == "POST"
               else route.continue_())
    page.route("**/api/jobs/fakejob", lambda route: route.fulfill(json={"id": "fakejob", "state": "done",
                                                                       "progress": None, "result": result}))
    try:
        page.evaluate("() => { document.getElementById('out').value = ''; }")
        _pick_run(page, "align_auto_seeded")
        _press_run(page)
        page.wait_for_function("() => document.getElementById('out').value.includes('automatic align done')",
                               timeout=60_000)
        out = page.locator("#out").input_value()
        assert note in out and "FAILED" not in out, out[-800:]
    finally:
        page.unroute("**/api/jobs"); page.unroute("**/api/jobs/fakejob")
    print("    the full-card note is in the run log")


@pytest.mark.run_late(2)
def test_movement_limits_guard_and_link_distance_have_their_defaults_save_and_reach_both_runs(page):
    """Settings > Aligning: Movement limits (1.5 m / 15 deg / 1 m), the guard (on) and the largest link move (1.5 m)
    are the defaults; changed, they are saved and sent with Run from my alignment and with the Links button. The
    server's answer to both runs is faked."""
    _goto(page)
    sent = []
    page.route("**/api/jobs", lambda route: (sent.append(route.request.post_data_json),
                                             route.fulfill(status=500, json={"error": "faked for the test"}))
               if route.request.method == "POST" else route.continue_())
    page.locator('.menubtn[data-menu="menuSettings"]').click()
    page.locator('button[role="tab"]:has-text("Aligning")').click()
    assert page.locator("#moveLimits").input_value() == "1.5|15|1", page.locator("#moveLimits").input_value()
    assert page.locator("#cbCollateralGuard").is_checked(), "the guard should be on by default"
    assert page.locator("#linksMaxShift").input_value() == "1.5", page.locator("#linksMaxShift").input_value()
    page.locator("#moveLimits").select_option("0.5|5|0.2")
    page.locator("#cbCollateralGuard").uncheck()
    page.locator("#linksMaxShift").select_option("1")
    try:
        got = _saved_settings(page, move_limits="0.5|5|0.2", collateral_guard=False, links_max_shift_m=1)
        assert got.get("move_limits") == "0.5|5|0.2" and got.get("collateral_guard") is False, got
        page.keyboard.press("Escape")
        _pick_run(page, "align_auto_seeded")
        _press_run(page)
        page.wait_for_function("() => document.getElementById('out').value.includes('AUTOMATIC ALIGN FAILED')",
                               timeout=60_000)
        run = sent[-1]
        assert (run.get("scan_bound_m"), run.get("scan_bound_deg"), run.get("layout_bound_mean_m"),
                run.get("collateral_guard"), run.get("max_shift_m")) == (0.5, 5, 0.2, False, 1), \
            f"the run was not told the settings: {run}"
        page.evaluate("() => { document.getElementById('out').value = ''; }")
        _pick_run(page, "align")
        _press_run(page)
        page.wait_for_function("() => document.getElementById('out').value.includes('ALIGN FAILED')", timeout=60_000)
        assert sent[-1].get("kind") == "align" and sent[-1].get("max_shift_m") == 1, sent[-1]
    finally:
        page.unroute("**/api/jobs")
        page.locator('.menubtn[data-menu="menuSettings"]').click()
        page.locator('button[role="tab"]:has-text("Aligning")').click()
        page.locator("#moveLimits").select_option("1.5|15|1")
        page.locator("#cbCollateralGuard").check()
        page.locator("#linksMaxShift").select_option("1.5")
        _saved_settings(page, move_limits="1.5|15|1", collateral_guard=True, links_max_shift_m=1.5)
        page.keyboard.press("Escape")
    print("    defaults 1.5 m / 15 deg / 1 m, guard on, links 1.5 m; changed values saved and sent with both runs, put back")
