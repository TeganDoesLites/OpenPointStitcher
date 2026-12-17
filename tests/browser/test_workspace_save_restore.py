"""Browser tests: Saving, reloading, backups and the move log."""
from __future__ import annotations

import json
import os
import pytest

from helpers import (
    LOAD_TIMEOUT_MS,
    PROJECT_DIR,
    _click_empty_props_area,
    _goto,
    _pose,
    _saved_settings,
    _select_scan_row,
    _type_x,
)


def test_fresh_load_preserves_saved_pose(page):
    """A scan with a saved pose must reload exactly where it was saved, not be spread out like a new import.

    Plants the sample venue's saved poses into this run's QA project, reloads, and compares every pose. A project of
    other scans gets the venue's poses in turn, one per scan. Needs PROJECT_DIR; skips without it."""
    if not PROJECT_DIR:
        print("    PROJECT_DIR not set, skipping (need filesystem access to plant the fixture placement)")
        return
    fixture_path = os.path.join(os.path.dirname(__file__), "..", "support", "fixtures", "wedding_venue_1_placement.json")
    with open(fixture_path) as fh:
        fixture = json.load(fh)
    # The fixture names scans by room; match each to the project's scan file of that room, whatever its prefix.
    raw_dir = os.path.join(PROJECT_DIR, "scans-raw")
    on_disk = [f[:-4] for f in os.listdir(raw_dir) if f.endswith(".pts")] if os.path.isdir(raw_dir) else []
    for s in fixture["scans"]:
        s["name"] = next((n for n in on_disk if n == s["name"] or n.endswith(" " + s["name"])), s["name"])
    if not set(on_disk) & {s["name"] for s in fixture["scans"]}:   # not the venue's scans: lend its poses out
        fixture["scans"] = [dict(s, name=n) for s, n in zip(fixture["scans"], sorted(on_disk))]
    # Put back afterwards: on other scans the venue's poses would scatter them for every later test.
    placement_path = os.path.join(PROJECT_DIR, "placement.json")
    with open(placement_path, "rb") as fh:
        original = fh.read()
    with open(placement_path, "w") as fh:
        json.dump(fixture, fh)
    try:
        _goto(page)
        n_expected = len(fixture["scans"])
        page.wait_for_function(
            "(n) => Array.isArray(S) && S.filter(s => s.hasSavedPose).length === n",
            arg=n_expected, timeout=LOAD_TIMEOUT_MS,
        )

        live = page.evaluate(
            "() => Object.fromEntries(S.map(s => "
            "[s.name, {x: s.x, y: s.y, yawDeg: s.yaw * 180 / Math.PI, z: s.dz}]))"
        )

        missing = [s["name"] for s in fixture["scans"] if s["name"] not in live]
        assert not missing, f"fresh load lost {len(missing)} scan(s) that had a saved pose: {missing}"

        worst = 0.0
        for s in fixture["scans"]:
            got = live[s["name"]]
            dx, dy, dz = abs(got["x"] - s["x_m"]), abs(got["y"] - s["y_m"]), abs(got["z"] - s["z_m"])
            dyaw = abs(((got["yawDeg"] - s["yaw_deg"]) + 180) % 360 - 180)
            worst = max(worst, dx, dy, dz, dyaw)
            assert dx < 1e-6 and dy < 1e-6 and dz < 1e-6, (
                f"{s['name']}: fresh load moved a scan that already had a saved pose - "
                f"x {got['x']!r} vs saved {s['x_m']!r}, y {got['y']!r} vs {s['y_m']!r}, "
                f"z {got['z']!r} vs {s['z_m']!r}"
            )
            assert dyaw < 1e-6, (
                f"{s['name']}: yaw moved on fresh load - {got['yawDeg']!r} vs saved {s['yaw_deg']!r} deg"
            )
        print(f"    all {n_expected} scans reloaded with their saved pose "
              f"unchanged (largest deviation {worst:.2e})")
    finally:
        with open(placement_path, "wb") as fh:
            fh.write(original)


def test_save_reload_same_pose(page):
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    original_x = _pose(page, scan_i)["x"]
    try:
        _type_x(page, "3.14159")
        saved_x = _pose(page, scan_i)["x"]
        assert abs(saved_x - 3.14159) < 1e-4, f"typing into the x box did not set x (got {saved_x})"

        page.locator("#bSave").click()
        page.wait_for_function("() => $('out').value.includes('saved to')", timeout=10_000)

        page.reload(wait_until="domcontentloaded", timeout=LOAD_TIMEOUT_MS)
        page.wait_for_function(
            """() => {
                const rows = document.querySelectorAll('#scanlist .scan');
                if (!rows.length) return false;
                return [...rows].every(r => !r.textContent.includes('building preview'));
            }""",
            timeout=LOAD_TIMEOUT_MS,
        )
        reloaded_x = _pose(page, scan_i)["x"]
        assert abs(reloaded_x - saved_x) < 1e-4, (
            f"after Save + reload, x={reloaded_x!r}, expected the saved {saved_x!r}"
        )
        print(f"    saved x={saved_x:.5f}, reload shows x={reloaded_x:.5f}")
    finally:
        # Put the scan back: a later test re-checks this scan's links.
        _select_scan_row(page, 0)
        _type_x(page, repr(original_x))
        with page.expect_response(lambda r: r.url.endswith("/api/placement") and r.request.method == "POST"):
            page.locator("#bSave").click()


def test_backup_list_and_restore_work_from_the_file_menu(page):
    """File > Restore a backup lists backups in backups/ and restores one."""
    _goto(page)
    page.on("dialog", lambda d: d.accept())
    name, x0 = page.evaluate("() => { const s = S.find(q => !q.lock && q.ready && !q.deleted); return [s.name, s.x]; }")

    def save_at(x):
        page.evaluate("([n, x]) => setPose(S.find(q => q.name === n), {x})", [name, x])
        with page.expect_response(lambda r: r.url.endswith("/api/placement") and r.request.method == "POST"):
            page.locator("#bSave").click()

    save_at(x0 + 1.0)
    save_at(x0 + 2.0)     # this save backs up the x0 + 1 layout
    page.locator('.menubtn[data-menu="menuFile"]').click()
    page.locator("#mRestoreBackup").click()
    page.locator("#backupsList [data-restore]").first.wait_for(timeout=15_000)
    backup_id = page.locator("#backupsList [data-restore]").first.get_attribute("data-restore")
    page.locator("#backupsList [data-restore]").first.click()
    page.wait_for_function("() => /restored the backup|RESTORE FAILED/.test($('out').value)", timeout=30_000)
    assert "restored the backup" in page.locator("#out").input_value()
    x = page.evaluate("(n) => S.find(q => q.name === n).x", name)
    assert abs(x - (x0 + 1.0)) < 1e-6, f"restored x {x}, expected the backed-up {x0 + 1.0}"
    if PROJECT_DIR:
        assert os.path.isfile(os.path.join(PROJECT_DIR, "backups", backup_id)), f"{backup_id} is not in backups/"
    save_at(x0)           # leave the shared QA project as it was
    print(f"    restored {backup_id} from backups/: {name} back at x {x:.3f} m")


def test_saved_versions_can_be_pinned_and_tidied_from_the_restore_list(page):
    """Pin keeps a version through a tidy; Tidy up shows what goes before removing it."""
    if not PROJECT_DIR:
        print("    SKIP: needs the QA project folder to plant old saved versions")
        return
    _goto(page)                          # opening tidies automatically, so plant the old versions after
    folder = os.path.join(PROJECT_DIR, "backups")
    os.makedirs(folder, exist_ok=True)
    old = [f"placement.backup-20260101T10{m}00.000Z.json" for m in ("00", "10", "20")]   # one old day
    for name in old:
        with open(os.path.join(folder, name), "w") as fh:
            fh.write('{"schema": "x"}')
    page.locator('.menubtn[data-menu="menuFile"]').click()
    page.locator("#mRestoreBackup").click()
    pin = page.locator(f'#backupsList [data-pin="{old[0]}"]')
    pin.wait_for(timeout=15_000)
    pin.click()
    page.locator(f'#backupsList [data-pin="{old[0]}"][data-pinned="1"]').wait_for(timeout=10_000)
    page.locator("#backupsTidy").click()
    page.locator("#backupsTidyPreview").wait_for(state="visible", timeout=30_000)
    preview = page.locator("#backupsTidyPreview").inner_text()
    assert "Tidying would remove" in preview and "1 pinned" in preview, preview
    assert all(os.path.exists(os.path.join(folder, n)) for n in old), "the preview removed something"
    page.locator("#backupsTidyConfirm").click()
    page.wait_for_function("() => /removed \\d+ older saved versions|TIDY FAILED/.test($('out').value)", timeout=60_000)
    assert "removed" in page.locator("#out").input_value(), page.locator("#out").input_value()
    left = [n for n in old if os.path.exists(os.path.join(folder, n))]
    assert left == [old[0], old[2]], f"expected the pinned one and that day's newest to stay, got {left}"
    page.locator(f'#backupsList [data-pin="{old[0]}"]').click()     # unpin, then leave the project as it was
    page.locator(f'#backupsList [data-pin="{old[0]}"][data-pinned="0"]').wait_for(timeout=10_000)
    page.locator("#backupsCancel").click()
    for n in left:
        os.remove(os.path.join(folder, n))
    print(f"    pinned {old[0]}, tidy removed {old[1]}, kept the pinned one and {old[2]}")


def test_saved_versions_settings_survive_a_save_and_a_reload(page):
    """The Saved versions tab reaches the server, and a Save keeps the project's settings."""
    def saved_settings(**want) -> dict:
        return _saved_settings(page, **want)

    def open_tab():
        page.locator('.menubtn[data-menu="menuSettings"]').click()
        page.locator('button[role="tab"]:has-text("Saved versions")').click()

    _goto(page)
    open_tab()
    try:
        page.locator("#cbAutoTidy").uncheck()
        page.select_option("#backupKeepAll", "3")
        s = saved_settings(backup_auto_tidy=False, backup_keep_all_hours=3)
        assert s.get("backup_auto_tidy") is False and s.get("backup_keep_all_hours") == 3, s
        page.keyboard.press("Escape")
        with page.expect_response(lambda r: r.url.endswith("/api/placement") and r.request.method == "POST"):
            page.locator("#bSave").click()
        assert saved_settings(backup_auto_tidy=False).get("backup_auto_tidy") is False, "Save dropped the project's settings"
        _goto(page)
        open_tab()
        assert not page.locator("#cbAutoTidy").is_checked() and page.locator("#backupKeepAll").input_value() == "3", \
            "the saved-version settings did not come back after a Save and a reload"
    finally:
        page.locator("#cbAutoTidy").check()
        page.select_option("#backupKeepAll", "1")
        s = saved_settings(backup_auto_tidy=True, backup_keep_all_hours=1)
        assert s.get("backup_auto_tidy") is True and s.get("backup_keep_all_hours") == 1, s
    print("    auto tidy off and 3 hours reached the server, survived a Save and a reload, then put back")


@pytest.mark.run_late(1)
def test_hand_moves_are_logged_to_the_project_folder(page):
    """Arrow-key nudges write one line to hand-moves.jsonl in the project folder, an undo writes a line marked as an
    undo, and with the setting off nothing is written."""
    if not PROJECT_DIR:
        print("SKIP: PROJECT_DIR not set - this check needs direct file access to the project")
        return
    log = os.path.join(PROJECT_DIR, "hand-moves.jsonl")

    def lines():
        if not os.path.exists(log):
            return []
        with open(log) as fh:
            return [json.loads(x) for x in fh if x.strip()]

    if os.path.exists(log):
        os.remove(log)
    try:
        _goto(page)
        assert page.evaluate("() => $('cbHandLog').checked"), "the hand-move log should be on by default"
        title = page.evaluate("() => $('cbHandLog').closest('[title]') ? $('cbHandLog').closest('[title]').title : ''")
        scan_i = _select_scan_row(page, 0)
        name = page.evaluate("(i) => S.find(x => x.i === i).name", scan_i)
        _click_empty_props_area(page)
        for _ in range(5):
            page.keyboard.press("ArrowRight")
        page.wait_for_timeout(1800)                       # the 0.8 s quiet gap, then the write
        got = lines()
        assert len(got) == 1, f"5 arrow presses should be ONE logged move, got {len(got)}: {got}"
        assert got[0]["scan"] == name and got[0]["kind"] == "nudge" and got[0]["how"] == "arrow keys", got[0]
        assert got[0]["before"]["x"] != got[0]["after"]["x"], got[0]

        page.locator("#bUndo").click()
        page.wait_for_timeout(800)
        got = lines()
        assert len(got) == 2 and got[1]["kind"] == "undo", f"the undo was not logged as an undo: {got}"

        page.evaluate("() => { $('cbHandLog').click(); }")
        assert page.evaluate("() => $('cbHandLog').checked") is False
        _click_empty_props_area(page)
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(1800)
        assert len(lines()) == 2, "with the setting off a move was still written"
        page.evaluate("() => { $('cbHandLog').click(); }")  # back on; it is saved per project
        print(f"    5 arrow presses -> 1 line ({got[0]['how']}), undo -> 1 line marked undo, setting off -> nothing; "
              f"setting text: {title[:60]!r}")
    finally:
        if os.path.exists(log):
            os.remove(log)
