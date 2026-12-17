"""project.py: which saved versions a tidy keeps, the tidy's pins, and the hand-move log."""
from __future__ import annotations

import datetime
import json
import os
import shutil
import tempfile

from open_point_stitch import project as pj  # noqa: E402
from open_point_stitch.project import BackupInfo, backups_to_remove, dry_run_summary  # noqa: E402


# --- which saved versions a tidy keeps -----------------------------------------------------------------------------


NOW = datetime.datetime(2026, 9, 30, 12, 0, 0, tzinfo=datetime.timezone.utc)


def _at(hours_ago: float) -> datetime.datetime:
    return NOW - datetime.timedelta(hours=hours_ago)


def test_everything_within_the_recent_window_is_kept():
    backups = [BackupInfo(id=f"b{i}", at=_at(i * 0.1), size=100) for i in range(10)]
    assert backups_to_remove(backups, NOW) == []


def test_newest_is_always_kept_even_if_very_old():
    backups = [BackupInfo(id="only", at=_at(500), size=100)]
    assert backups_to_remove(backups, NOW) == []


def test_pinned_is_never_removed_regardless_of_age():
    # keeper, pinned_old and unpinned_mid share one day bucket, so bucketing alone keeps only keeper; the pin must
    # save pinned_old.
    backups = [
        BackupInfo(id="newest", at=_at(0), size=100),
        BackupInfo(id="keeper", at=_at(200), size=100),
        BackupInfo(id="pinned_old", at=_at(200.3), size=100, pinned=True),
        BackupInfo(id="unpinned_mid", at=_at(200.6), size=100),
    ]
    removed = {b.id for b in backups_to_remove(backups, NOW)}
    assert "pinned_old" not in removed
    assert "unpinned_mid" in removed


def test_hourly_bucket_keeps_one_and_drops_the_rest():
    # Five backups inside the same hour (09:xx UTC), all older than the 1h
    # recent window. 2.0h ago lands in the PREVIOUS hour bucket - start at 2.05.
    backups = [BackupInfo(id="newest", at=_at(0), size=100)]
    backups += [BackupInfo(id=f"h{i}", at=_at(2.05 + i * 0.05), size=100) for i in range(5)]
    removed = backups_to_remove(backups, NOW)
    kept_from_bucket = [b.id for b in backups if b.id.startswith("h")
                        and b.id not in {r.id for r in removed}]
    assert len(kept_from_bucket) == 1, kept_from_bucket
    assert len(removed) == 4


def test_daily_bucket_keeps_one_per_day_past_the_hourly_window():
    backups = [BackupInfo(id="newest", at=_at(0), size=100)]
    # Three backups on the same calendar day, all past the 1-day hourly window.
    backups += [BackupInfo(id=f"d{i}", at=_at(30 + i), size=100) for i in range(3)]
    removed = backups_to_remove(backups, NOW)
    kept = [b.id for b in backups if b.id.startswith("d")
           and b.id not in {r.id for r in removed}]
    assert len(kept) == 1, kept
    assert len(removed) == 2


def test_dry_run_summary_reports_bytes_freed_and_counts():
    backups = [
        BackupInfo(id="newest", at=_at(0), size=1000),
        BackupInfo(id="old1", at=_at(200), size=500),
        BackupInfo(id="old2", at=_at(200.5), size=700),  # same day bucket as old1
    ]
    summary = dry_run_summary(backups, NOW)
    assert summary["n_total"] == 3
    assert summary["n_remove"] == 1
    assert summary["n_keep"] == 2
    assert summary["bytes_freed"] in (500, 700)  # whichever of old1/old2 sorts later is kept


def test_empty_list_is_a_noop():
    assert backups_to_remove([], NOW) == []
    assert dry_run_summary([], NOW) == {
        "n_total": 0, "n_remove": 0, "n_keep": 0, "bytes_freed": 0, "remove_ids": []}


# --- the tidy: pins and what other files name ----------------------------------------------------------------------


def _make(pdir, hours_ago_list):
    """One backup file per age in `hours_ago_list`; returns the listing, newest first, as the server gives it."""
    folder = os.path.join(pdir, "backups")
    os.makedirs(folder, exist_ok=True)
    rows = []
    for h in hours_ago_list:
        at = NOW - datetime.timedelta(hours=h)
        name = f"placement.backup-{at:%Y%m%dT%H%M%S}.000Z.json"
        with open(os.path.join(folder, name), "w") as fh:
            fh.write("{}" + " " * 98)
        rows.append({"id": name, "at": f"{at:%Y-%m-%dT%H:%M:%S}.000Z", "size": 100})
    rows.sort(key=lambda r: r["at"], reverse=True)
    return rows


def _resolve(pdir):
    return lambda i: os.path.join(pdir, "backups", i) if os.path.exists(os.path.join(pdir, "backups", i)) else None


def test_tidy_removes_the_extra_old_versions_and_keeps_the_rest():
    with tempfile.TemporaryDirectory() as pdir, tempfile.TemporaryDirectory() as golden:
        rows = _make(pdir, [0.1, 0.5, 5.1, 5.2, 5.4, 50.0, 50.5, 51.0])   # 3 in one hour, 3 on one old day
        got = pj.tidy_backups(pdir, rows, _resolve(pdir), NOW, 1.0, 1.0, golden_dir=golden)
        assert got["n_removed"] == 4 and got["bytes_removed"] == 400, got
        left = sorted(os.listdir(os.path.join(pdir, "backups")))
        assert len(left) == 4 and rows[0]["id"] in left, left


def test_pinned_and_named_versions_are_never_removed():
    with tempfile.TemporaryDirectory() as pdir, tempfile.TemporaryDirectory() as golden:
        rows = _make(pdir, [0.1, 50.0, 50.2, 50.4, 50.6, 50.8])
        old = [r["id"] for r in rows[1:]]
        pj.set_pinned(pdir, old[0], True)
        os.makedirs(os.path.join(pdir, "reports"))
        with open(os.path.join(pdir, "reports", "align_auto_pairs-x.json"), "w") as fh:
            json.dump({"started_from": old[1]}, fh)
        with open(os.path.join(golden, old[2]), "w") as fh:
            fh.write("{}")
        plan = pj.plan_tidy(pdir, rows, NOW, 1.0, 1.0, golden_dir=golden)
        assert plan["remove_ids"] == [old[4]], plan   # old[3] stays as that day's one kept version
        assert plan["n_pinned"] == 1 and plan["n_named_elsewhere"] == 2, plan


def test_pins_survive_a_reread_and_can_be_undone():
    with tempfile.TemporaryDirectory() as pdir:
        name = "placement.backup-20260930T010151.870Z.json"
        assert pj.set_pinned(pdir, name, True) == {name}
        assert pj.read_pins(pdir) == {name}
        assert pj.set_pinned(pdir, name, False) == set() and pj.read_pins(pdir) == set()


def test_a_path_outside_the_project_is_never_removed():
    with tempfile.TemporaryDirectory() as pdir, tempfile.TemporaryDirectory() as elsewhere, \
            tempfile.TemporaryDirectory() as golden:
        rows = _make(pdir, [0.1, 50.0, 50.2])
        outside = os.path.join(elsewhere, rows[-1]["id"])
        with open(outside, "w") as fh:
            fh.write("{}")
        got = pj.tidy_backups(pdir, rows, lambda i: outside, NOW, 1.0, 1.0, golden_dir=golden)
        assert got["n_removed"] == 0 and os.path.exists(outside), got


def test_a_dry_run_changes_nothing():
    with tempfile.TemporaryDirectory() as pdir, tempfile.TemporaryDirectory() as golden:
        rows = _make(pdir, [0.1, 50.0, 50.2, 50.4])
        before = sorted(os.listdir(os.path.join(pdir, "backups")))
        plan = pj.plan_tidy(pdir, rows, NOW, 1.0, 1.0, golden_dir=golden)
        assert plan["n_remove"] == 2 and sorted(os.listdir(os.path.join(pdir, "backups"))) == before


# --- the hand-move log ---------------------------------------------------------------------------------------------


try:
    from hand_moves_summary import summarise  # noqa: E402  (a developer tool, not in the public repository)
except ImportError:
    summarise = None


def pose(x=0.0, yaw=0.0):
    return {"x": x, "y": 1.0, "z": 0.0, "yaw": yaw, "pitch": 0.0, "roll": 0.0}


def move(scan="kitchen", x=0.5, kind="nudge", source="hand"):
    return {"scan": scan, "kind": kind, "how": "drag", "view": "plan", "before": pose(0.0), "after": pose(x, 2.0),
            "before_source": {"kind": source, "run": "align_auto at 2026-10-02T20:02:38Z" if source != "hand" else ""}}


def test_valid_moves_are_appended_one_line_each_and_bad_ones_dropped():
    d = tempfile.mkdtemp()
    try:
        still = {**move(), "after": pose(0.0)}
        n = pj.append_hand_moves(d, [move(), still, {"scan": "x"}, "nonsense", move(source="automatic run")])
        assert n == 2, n                                        # unchanged pose, missing poses and junk are dropped
        lines = [json.loads(l) for l in open(os.path.join(d, pj.HAND_MOVES_FILE))]
        assert [l["before_source"]["kind"] for l in lines] == ["hand", "automatic run"]
        assert set(lines[0]) == {"at", "scan", "kind", "how", "view", "before", "after", "before_source"}
    finally:
        shutil.rmtree(d)
    print("    two good moves written as two lines; an unchanged pose and malformed input are not written")


def test_a_full_log_rolls_over_instead_of_growing():
    d = tempfile.mkdtemp()
    saved = pj.HAND_MOVES_MAX_BYTES
    try:
        line = len(json.dumps(pj.clean_hand_move(move()))) + 1
        pj.HAND_MOVES_MAX_BYTES = 2 * line                         # two lines fill it
        for _ in range(3):
            pj.append_hand_moves(d, [move()])
        assert os.path.exists(os.path.join(d, pj.HAND_MOVES_OLD_FILE))
        assert len(pj.read_hand_moves(d)) == 3                     # nothing lost at the first roll-over
        for _ in range(5):
            pj.append_hand_moves(d, [move()])
        assert os.path.getsize(os.path.join(d, pj.HAND_MOVES_FILE)) <= 2 * line   # never grows past the cap
    finally:
        pj.HAND_MOVES_MAX_BYTES = saved
        shutil.rmtree(d)
    print("    past the cap the file is renamed .old and a new one starts")


def test_reader_counts_moves_corrections_and_undos():
    if summarise is None:
        print("    SKIP: tools/measurements/hand_moves_summary.py is not in this checkout")
        return
    lines = [pj.clean_hand_move(m) for m in (move(), move(source="automatic run"), move(kind="undo"))]
    s = summarise(lines)
    assert s["kitchen"]["moves"] == 2 and s["kitchen"]["corrections"] == 1 and s["kitchen"]["undone"] == 1
    assert abs(s["kitchen"]["mean_m"] - 0.5) < 1e-6 and abs(s["kitchen"]["mean_deg"] - 2.0) < 1e-6
    print("    the reader counts 2 moves, 1 of them fixing an automatic run, and 1 undo kept apart")


def test_tidying_saved_versions_never_touches_the_log():
    d = tempfile.mkdtemp()
    try:
        pj.append_hand_moves(d, [move()])
        open(os.path.join(d, pj.HAND_MOVES_OLD_FILE), "w").write("{}\n")
        now = datetime.datetime(2026, 10, 2, 22, 0, tzinfo=datetime.timezone.utc)
        old = "placement.backup-20260101T000000.000Z.json"
        open(os.path.join(d, old), "w").write("{}")
        listing = [{"id": pj.HAND_MOVES_FILE, "at": "2026-01-01T00:00:00.000Z", "size": 10},
                   {"id": pj.HAND_MOVES_OLD_FILE, "at": "2026-01-01T00:00:01.000Z", "size": 10},
                   {"id": old, "at": "2026-01-01T00:00:02.000Z", "size": 2},
                   {"id": "placement.backup-20260101T000003.000Z.json", "at": "2026-01-01T00:00:03.000Z", "size": 2},
                   {"id": "placement.backup-20261002T215959.000Z.json", "at": "2026-10-02T21:59:59.000Z", "size": 2}]
        for b in listing[3:]:
            open(os.path.join(d, b["id"]), "w").write("{}")
        planned = pj.plan_tidy(d, listing, now, 1.0, 1.0)["remove_ids"]
        assert pj.HAND_MOVES_FILE in planned        # the retention rules alone WOULD pick it; the guard is what saves it
        result = pj.tidy_backups(d, listing, lambda i: os.path.join(d, i), now, 1.0, 1.0)
        assert os.path.exists(os.path.join(d, pj.HAND_MOVES_FILE)) and os.path.exists(os.path.join(d, pj.HAND_MOVES_OLD_FILE))
        assert pj.HAND_MOVES_FILE not in result["removed_ids"] and pj.HAND_MOVES_OLD_FILE not in result["removed_ids"]
        assert old in result["removed_ids"], result["removed_ids"]   # the tidy still does its own job
    finally:
        shutil.rmtree(d)
    print("    the tidy-up of saved versions leaves hand-moves.jsonl and its .old file alone, even if handed them")
