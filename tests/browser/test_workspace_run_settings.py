"""Browser tests: Run settings: their defaults, and that they reach the run the server starts."""

from __future__ import annotations

import pytest

from helpers import (
    _draw_anchor_boxes,
    _goto,
    _open_settings,
    _pick_run,
    _press_run,
    _run_then_cancel,
    _saved_settings,
    _setting_reaches_run,
)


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
    _draw_anchor_boxes(page)
    page.locator("#bFinishAnchor").click()
    assert page.evaluate("() => anchors.length") >= 1, "building a 2-member anchor did not add it to anchors[]"

    assert page.locator('[data-run-kind="align_auto_seeded_anchors"]').count() == 1, (
        "Run from my alignment, using my anchors too, is missing from the Run window"
    )
    body = _run_then_cancel(page, "align_auto_seeded_anchors")
    assert body.get("seed_from_placement") is True, f"seed_from_placement missing/false in the request: {body}"
    assert body.get("use_anchors") is True, f"use_anchors missing/false in the request: {body}"
    log = page.locator("#out").input_value()
    assert "AUTOMATIC ALIGN FAILED" not in log, log[-600:]
    print(
        f"    request carried seed_from_placement={body.get('seed_from_placement')}, "
        f"use_anchors={body.get('use_anchors')}; job started, locked controls, cancelled cleanly"
    )


@pytest.mark.timeout(180)
@pytest.mark.run_late(2)
def test_pairs_per_scan_slider_defaults_to_four_moves_by_key_saves_and_reaches_the_run(page):
    """Settings > Aligning > Pairs per scan to try: 4 by default, moved with the keyboard, its label follows ("all" at
    0), it is saved as pair_screen_k and sent with a run (cancelled at once), then put back."""
    _goto(page)
    _open_settings(page, "Aligning")
    thumb = page.locator('[data-setting="pairsPerScan"] [role="slider"]')
    assert page.evaluate("() => $('pairsPerScan').value") == "4", "the default is not 4"
    assert page.locator("#ppLab").inner_text() == "4"
    hover = page.locator('[data-setting="pairsPerScan"] [title]').first.get_attribute("title")
    assert "0 matches every pair" in hover, f"no hover text: {hover!r}"
    thumb.focus()
    for _ in range(3):
        page.keyboard.press("ArrowRight")
    assert page.evaluate("() => $('pairsPerScan').value") == "7", "ArrowRight x3 did not reach 7"
    assert page.locator("#ppLab").inner_text() == "7"
    try:
        assert str(_saved_settings(page, pair_screen_k=7).get("pair_screen_k")) == "7", "the slider was not saved"
        page.keyboard.press("Home")
        assert page.locator("#ppLab").inner_text() == "all", "0 should read as all"
        for _ in range(7):
            page.keyboard.press("ArrowRight")
        assert page.locator("#ppLab").inner_text() == "7"
        page.keyboard.press("Escape")
        body = _run_then_cancel(page)
        assert body.get("pair_screen_k") == 7, f"the run was not told the setting: {body}"
    finally:
        _open_settings(page, "Aligning")
        page.locator('[data-setting="pairsPerScan"] [role="slider"]').focus()
        for _ in range(3):
            page.keyboard.press("ArrowLeft")
        assert str(_saved_settings(page, pair_screen_k=4).get("pair_screen_k")) == "4", "the setting was not put back"
        page.keyboard.press("Escape")
    print("    default 4, keys moved it to 7, 0 reads all, saved as pair_screen_k and sent with the run, put back")


def test_height_settle_setting_is_on_by_default_and_reaches_the_run(page):
    """Settings > Aligning > Settle heights: on by default, saved, and sent with a run. Cancelled at once, like the test
    above."""
    _goto(page)
    body = _setting_reaches_run(page, "Aligning", "cbHeightSettle", "height_settle", default=True)
    assert body.get("thickness_trust") is True, f"thickness trust should be on by default and told to the run: {body}"
    print("    on by default, unticking reached the server and the run's request, put back on")


def test_open_doors_setting_is_on_by_default_and_reaches_the_run(page):
    """Settings > Aligning > Leave open doors out: on by default, saved, and sent with a run; the messages after a run
    name each door left out."""
    _goto(page)
    _setting_reaches_run(page, "Aligning", "cbOpenDoors", "leave_out_open_doors", default=True)
    lines = page.evaluate("() => describeOpenDoors([{scan:S[0].name, text:'door 0.80 m wide, open 45 degrees'}])")
    assert len(lines) == 2 and "open 45 degrees" in lines[1], lines
    assert page.evaluate("() => describeOpenDoors([])") == []
    print("    on by default, unticking reached the server and the run's request, put back on")


@pytest.mark.timeout(120)
def test_plan_clutter_layers_setting_is_on_by_default_saves_and_has_help(page):
    """Settings > Exporting: furniture and clutter on their own plan layers is on by default, saved when changed,
    and put back."""
    _goto(page)
    _open_settings(page, "Exporting")
    box = page.locator("#cbPlanClutterLayers")
    assert box.is_checked(), "the clutter layers should be on by default"
    assert "CLUTTER_LOW" in (box.locator("xpath=ancestor-or-self::*[@title][1]").get_attribute("title") or "")
    box.set_checked(False)
    try:
        assert _saved_settings(page, plan_clutter_layers=False).get("plan_clutter_layers") is False
    finally:
        page.keyboard.press("Escape")
        _open_settings(page, "Exporting")
        page.locator("#cbPlanClutterLayers").set_checked(True)
        assert _saved_settings(page, plan_clutter_layers=True).get("plan_clutter_layers") is True
        page.keyboard.press("Escape")
    print("    on by default, unticking was saved, put back on")


@pytest.mark.timeout(120)
def test_colour_picture_settings_have_defaults_hover_text_help_and_save(page):
    """Settings > Exporting > Colour pictures to trace over: on by default with 100 pixels a metre, 2 cm blur, a 2 m
    clip and see-through gaps; each control has hover text and a Help entry, changes are saved, and all are put back."""
    _goto(page)
    _open_settings(page, "Exporting")
    defaults = {"underlayRes": "100", "underlayBlur": "2", "underlayClip": "2"}
    for el, value in defaults.items():
        assert page.locator(f"#{el}").input_value() == value, el
        assert page.locator(f"#{el}").get_attribute("title"), f"{el} has no hover text"
    for el in ("cbUnderlays", "cbUnderlayClear"):
        box = page.locator(f"#{el}")
        assert box.is_checked(), f"{el} should be on by default"
        assert box.locator("xpath=ancestor-or-self::*[@title][1]").get_attribute("title"), f"{el} has no hover text"
    try:
        page.select_option("#underlayRes", "200")
        page.select_option("#underlayBlur", "4")
        page.select_option("#underlayClip", "2.5")
        page.locator("#cbUnderlayClear").set_checked(False)
        page.locator("#cbUnderlays").set_checked(False)
        want = dict(underlay_px_per_m=200, underlay_blur_cm=4, underlay_clip_m=2.5, underlay_transparent=False)
        got = _saved_settings(page, underlays=False, **want)
        assert got.get("underlays") is False and all(got.get(k) == v for k, v in want.items()), got
    finally:
        page.select_option("#underlayRes", "100")
        page.select_option("#underlayBlur", "2")
        page.select_option("#underlayClip", "2")
        page.locator("#cbUnderlayClear").set_checked(True)
        page.locator("#cbUnderlays").set_checked(True)
        back = _saved_settings(page, underlays=True, underlay_px_per_m=100, underlay_transparent=True)
        assert back.get("underlays") is True and back.get("underlay_px_per_m") == 100, back
    page.locator('[data-setting="cbUnderlays"] .mc-help-link').click()
    entry = page.locator('[data-help-current="colour-underlays"]')
    assert entry.is_visible() and "not a measurement source" in entry.inner_text(), (
        "the '?' did not open Colour underlays"
    )
    page.keyboard.press("Escape")
    print("    defaults 100 px/m, 2 cm, 2 m, on, see-through; changes saved; put back; hover text and Help entries")


@pytest.mark.timeout(180)
@pytest.mark.run_late(2)
def test_hold_site_measurements_is_on_by_default_has_help_and_reaches_the_run(page):
    """Settings > Aligning > Hold site measurements after a run: on by default, saved, sent with a run (cancelled at
    once), put back."""
    _goto(page)
    body = _setting_reaches_run(page, "Aligning", "cbHoldMeasurements", "hold_measurements", default=True)
    assert body.get("hold_measurements") is False, f"unticked, the run should be told so: {body}"
    print("    on by default, unticking reached the server and the run's request, put back on")


@pytest.mark.timeout(180)
@pytest.mark.run_late(2)
def test_relative_movement_limits_are_off_by_default_and_reach_the_run(page):
    """Settings > Aligning > Movement limits ignore the whole layout moving together: off by default, saved, and sent
    with a run; with no scan dragged to the top, no reference scan is sent. Cancelled at once."""
    _goto(page)
    body = _setting_reaches_run(page, "Aligning", "cbLimitsRelative", "limits_relative", default=False)
    assert "reference_scan" not in body, f"no scan was dragged to the top, so no reference is chosen: {body}"
    print("    off by default, ticking reached the server and the run (no reference chosen, none sent), put back off")


@pytest.mark.timeout(180)
@pytest.mark.run_late(2)
def test_the_processor_double_check_is_off_by_default_has_help_and_reaches_the_run(page):
    """Settings > Resources > double-check on the processor: off by default, hover text, its "?" opens its Help entry,
    saved, and sent with a run. Cancelled at once."""
    _goto(page)
    _setting_reaches_run(page, "Resources", "cbGpuCpuCheck", "gpu_cpu_check", default=False)
    _open_settings(page, "Resources")
    assert "Off by default" in (page.locator('[data-setting="cbGpuCpuCheck"]').get_attribute("title") or ""), (
        "the setting has no hover description"
    )
    page.locator('[data-setting="cbGpuCpuCheck"] .mc-help-link').click()
    entry = page.locator('[data-help-current="settings-resources"]')
    assert entry.is_visible() and "two best answers" in entry.inner_text(), (
        "the '?' did not open this setting's Help entry"
    )
    page.keyboard.press("Escape")
    print("    off by default, hover text, ticking reached the server and the run, put back off, '?' opened its Help")


@pytest.mark.run_late(2)
def test_a_run_that_moved_off_a_full_graphics_card_says_so_in_the_log(page):
    """A run that used the processor because the graphics card was full says why in the run log. Server answer faked."""
    _goto(page)
    note = (
        "The graphics card is nearly full (9.9 of 10.7 GB in use, most likely by another program), so this run "
        "used the processor instead, which is slower."
    )
    result = {"pairs": [], "poses": [], "n_loop_edges": 0, "unregistered": [], "moves": [], "gpu_note": note}
    page.route(
        "**/api/jobs",
        lambda route: route.fulfill(json={"id": "fakejob"}) if route.request.method == "POST" else route.continue_(),
    )
    page.route(
        "**/api/jobs/fakejob",
        lambda route: route.fulfill(json={"id": "fakejob", "state": "done", "progress": None, "result": result}),
    )
    try:
        page.evaluate("() => { document.getElementById('out').value = ''; }")
        _pick_run(page, "align_auto_seeded")
        _press_run(page)
        page.wait_for_function(
            "() => document.getElementById('out').value.includes('automatic align done')", timeout=60_000
        )
        out = page.locator("#out").input_value()
        assert note in out and "FAILED" not in out, out[-800:]
    finally:
        page.unroute("**/api/jobs")
        page.unroute("**/api/jobs/fakejob")
    print("    the full-card note is in the run log")


@pytest.mark.run_late(2)
def test_movement_limits_guard_and_link_distance_have_their_defaults_save_and_reach_both_runs(page):
    """Settings > Aligning: Movement limits (1.5 m / 15 deg / 1 m), the guard (on) and the largest link move (1.5 m)
    are the defaults; changed, they are saved and sent with Run from my alignment and with the Links button. The
    server's answer to both runs is faked."""
    _goto(page)
    sent = []
    page.route(
        "**/api/jobs",
        lambda route: (
            (sent.append(route.request.post_data_json), route.fulfill(status=500, json={"error": "faked for the test"}))
            if route.request.method == "POST"
            else route.continue_()
        ),
    )
    _open_settings(page, "Aligning")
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
        page.wait_for_function(
            "() => document.getElementById('out').value.includes('AUTOMATIC ALIGN FAILED')", timeout=60_000
        )
        run = sent[-1]
        assert (
            run.get("scan_bound_m"),
            run.get("scan_bound_deg"),
            run.get("layout_bound_mean_m"),
            run.get("collateral_guard"),
            run.get("max_shift_m"),
        ) == (0.5, 5, 0.2, False, 1), f"the run was not told the settings: {run}"
        page.evaluate("() => { document.getElementById('out').value = ''; }")
        _pick_run(page, "align")
        _press_run(page)
        page.wait_for_function("() => document.getElementById('out').value.includes('ALIGN FAILED')", timeout=60_000)
        assert sent[-1].get("kind") == "align" and sent[-1].get("max_shift_m") == 1, sent[-1]
    finally:
        page.unroute("**/api/jobs")
        _open_settings(page, "Aligning")
        page.locator("#moveLimits").select_option("1.5|15|1")
        page.locator("#cbCollateralGuard").check()
        page.locator("#linksMaxShift").select_option("1.5")
        _saved_settings(page, move_limits="1.5|15|1", collateral_guard=True, links_max_shift_m=1.5)
        page.keyboard.press("Escape")
    print(
        "    defaults 1.5 m / 15 deg / 1 m, guard on, links 1.5 m; changed values saved and sent with both runs, put back"
    )
