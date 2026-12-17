"""Browser tests: Levelling a scan: the tilt suggestion and keeping the iPhone's level."""
from __future__ import annotations

import json
import math
import pytest

from helpers import (
    PROJECT_DIR,
    _goto,
    _keep_project_file,
    _pick_run,
    _press_run,
    _put_back,
    _select_scan_row,
)


def _tilt_state(page):
    return page.evaluate("() => S.map(s => ({i: s.i, x: s.x, y: s.y, dz: s.dz, pitch: s.pitch, roll: s.roll, hp: s.humanPitch, hr: s.humanRoll}))")


def _open_tilt_dialog(page):
    _pick_run(page, "tilt")
    _press_run(page)
    try:
        page.locator("#tiltModal").wait_for(state="visible", timeout=90_000)
    except Exception as exc:  # noqa: BLE001 - say what the page itself said
        raise AssertionError(f"the tilt dialog did not open; the page's status line says: {page.locator('#out').input_value()!r}") from exc


@pytest.mark.timeout(400)
def test_tilt_suggestion_can_be_cancelled_applied_and_undone(page):
    """Run > Suggest tilt and height: nothing moves until Apply, Undo restores it, hand tilt stays part of the placement,
    and applying leaves nothing more to suggest."""
    _goto(page)
    before = _tilt_state(page)
    _open_tilt_dialog(page)
    text = page.locator("#tiltModalBody").inner_text()
    assert "Floors of overlapping scans" in text and "within 5 cm" in text, text
    assert page.locator("#tiltModalBody tbody tr").count() >= 2, "the dialog lists no scans"
    assert _tilt_state(page) == before, "the dialog opened but a scan had already moved"
    page.locator("#tiltCancel").click()
    assert not page.locator("#tiltModal").is_visible() and _tilt_state(page) == before, "Cancel moved something"

    _open_tilt_dialog(page)
    page.locator("#tiltApply").click()
    after = _tilt_state(page)
    tipped = [a for a, b in zip(after, before) if abs(a["pitch"] - b["pitch"]) > 0.0005 or abs(a["roll"] - b["roll"]) > 0.0005]
    assert len(tipped) >= 2, f"Apply tipped only {len(tipped)} scan(s)"
    assert all(a["hp"] == b["hp"] and a["hr"] == b["hr"] for a, b in zip(after, before)), "Apply overwrote the hand tilt"

    again = page.evaluate("""async () => { const r = await fetch('/api/tilt-suggestion', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({scans: buildPlacementPayload().scans})});
        return await r.json(); }""")
    worst = max(max(abs(s["d_pitch_deg"]), abs(s["d_roll_deg"])) for s in again["suggestions"])
    first = max(max(abs(a["pitch"] - b["pitch"]), abs(a["roll"] - b["roll"])) for a, b in zip(after, before)) * 180 / math.pi
    movers = sorted(again["suggestions"], key=lambda s: -max(abs(s["d_pitch_deg"]), abs(s["d_roll_deg"])))[:3]
    detail = [(m["scan"][-18:], m["d_pitch_deg"], m["d_roll_deg"], m["cells"], m["partners"]) for m in movers]
    assert worst < 0.5 and worst < 0.25 * first, (f"after Apply the solve still wants {worst:.2f} degrees more (first pass moved {first:.2f}): "
                                                  f"units or conversion are off. Second pass movers {detail}, left alone {list(again.get('skipped', {}))}")

    page.locator("#bUndo").click()
    assert _tilt_state(page) == before, "Undo did not restore the poses from before Apply"
    print(f"    dialog shown, Cancel moved nothing, Apply tipped {len(tipped)} scans by up to {first:.2f} degrees, re-suggesting wanted at most {worst:.2f}, Undo restored all")


@pytest.mark.timeout(300)
def test_keep_the_iphones_level_rebuilds_that_scan_saves_it_and_unticking_levels_it_again(page):
    """Review bar > keep the iPhone's level: off by default; ticking saves the choice and rebuilds that scan's preview
    with no levelling turn; unticking levels it to its floor again. Restores the file."""
    if not PROJECT_DIR:
        print("SKIP: PROJECT_DIR not set")
        return
    kept = _keep_project_file()
    try:
        _goto(page)
        scan_i = _select_scan_row(page, 0)
        page.locator('.menubtn[data-menu="menuEdit"]').click()
        page.locator("#mReviewScan").click()
        assert not page.locator("#rvKeepLevel").is_checked(), "a scan should be levelled to its floor by default"
        page.locator("#rvKeepLevel").check()
        page.wait_for_function("() => /keeps the iPhone's level|could not/.test($('rvInfo').textContent)", timeout=240_000)
        info = page.locator("#rvInfo").inner_text()
        assert "keeps the iPhone's level" in info, info
        rot = page.evaluate("(i) => S[i].level_rotation", scan_i)
        assert all(abs(rot[r][c] - (1.0 if r == c else 0.0)) < 1e-9 for r in range(3) for c in range(3)), rot
        with open(kept[0]) as fh:
            name = page.evaluate("(i) => S[i].name", scan_i)
            entry = next(s for s in json.load(fh)["scans"] if s["name"] == name)
        assert entry.get("keep_scanner_level") is True, entry
        page.locator("#rvKeepLevel").uncheck()
        page.wait_for_function("() => /levelled to its floor again|could not/.test($('rvInfo').textContent)", timeout=240_000)
        rot = page.evaluate("(i) => S[i].level_rotation", scan_i)
        assert any(abs(rot[r][c] - (1.0 if r == c else 0.0)) > 1e-9 for r in range(3) for c in range(3)), \
            "unticking did not level the scan to its floor again"
        page.locator("#rvDone").click()
    finally:
        _put_back(page, kept)
    print("    off by default; ticking rebuilt the scan with no levelling turn and saved it; unticking levelled it again")
