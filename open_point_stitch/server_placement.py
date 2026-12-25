"""The project's placement file: read, locked write, saved versions and their tidying, and run stamps."""

from __future__ import annotations

import contextlib
import datetime
import json
import logging
import os
import re
import shutil
import threading
import time

from open_point_stitch import project as project_mod
from open_point_stitch.lib.files import write_json_atomic
from open_point_stitch.placement import Anchor, anchors_from_landmarks

try:
    import fcntl  # the container is Linux; on Windows the thread lock alone is used
except ImportError:
    fcntl = None

log = logging.getLogger(__name__)


# Raw JSON on purpose, not via placement.Placement.


def _placement_path(out_dir: str) -> str:
    return os.path.join(out_dir, "placement.json")


def _read_placement(out_dir: str):
    path = _placement_path(out_dir)
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        return json.load(fh)


def _stamped_path(folder: str, prefix: str, ext: str) -> str:
    """A free <prefix>-<UTC stamp>.<ms>Z[-n].<ext> path in folder, so two fast writes never share a name."""
    now = time.time()
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime(now)) + f".{int((now % 1) * 1000):03d}Z"
    path, n = os.path.join(folder, f"{prefix}-{stamp}.{ext}"), 1
    while os.path.exists(path):
        path, n = os.path.join(folder, f"{prefix}-{stamp}-{n}.{ext}"), n + 1
    return path


def _same_bytes(a: str, b: str | None) -> bool:
    if not b or os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        return fa.read() == fb.read()


def _backup_placement(out_dir: str) -> str | None:
    """Copy placement.json into backups/ before any overwrite; called from _write_placement so every writer is
    covered. None on a first save, or when the newest backup already holds these exact bytes."""
    path = _placement_path(out_dir)
    if not os.path.exists(path):
        return None
    newest = _list_backups(out_dir)[:1]
    if newest and _same_bytes(path, _backup_file_path(out_dir, newest[0]["id"])):
        return None
    folder = project_mod.backups_dir(out_dir)
    os.makedirs(folder, exist_ok=True)
    backup_path = _stamped_path(folder, "placement.backup", "json")
    shutil.copy2(path, backup_path)
    return backup_path


def _backup_folders(out_dir: str) -> list[str]:
    """backups/ first, then the project top level, where older projects kept them."""
    return [project_mod.backups_dir(out_dir), out_dir]


def _list_backups(out_dir: str) -> list[dict]:
    """Every backup for this project, newest first. The id is the file name; its stamp is when that save happened."""
    rows, seen, pins = [], set(), project_mod.read_pins(out_dir)
    for folder in _backup_folders(out_dir):
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            if name in seen or not project_mod.BACKUP_RE.match(name):
                continue
            m = re.match(r"^placement\.backup-(\d{8}T\d{6})\.(\d{3})Z", name)
            try:
                at = time.strftime("%Y-%m-%dT%H:%M:%S", time.strptime(m.group(1), "%Y%m%dT%H%M%S")) + f".{m.group(2)}Z"
            except ValueError:
                continue
            seen.add(name)
            rows.append(
                {"id": name, "at": at, "size": os.path.getsize(os.path.join(folder, name)), "pinned": name in pins}
            )
    rows.sort(key=lambda r: (r["at"], r["id"]), reverse=True)
    return rows


def _backup_file_path(out_dir: str, backup_id: str) -> str | None:
    """The full path for a backup id from a URL, or None if it is not a real backup of THIS project.
    The id must match the exact backup filename shape, so it can never reach outside the project."""
    if not project_mod.BACKUP_RE.match(backup_id):
        return None
    for folder in _backup_folders(out_dir):
        path = os.path.join(folder, backup_id)
        if os.path.isfile(path):
            return path
    return None


def _tidy_rules(settings: dict | None) -> tuple[float, float]:
    s = settings or {}
    return float(s.get("backup_keep_all_hours", 1.0)), float(s.get("backup_hourly_days", 1.0))


def _tidy_backups(out_dir: str, dry_run: bool, settings: dict | None = None) -> dict:
    """Plan (dry run) or carry out a tidy of saved versions by the project's rules."""
    if settings is None:
        settings = (_read_placement(out_dir) or {}).get("settings", {})
    keep_all, hourly = _tidy_rules(settings)
    now = datetime.datetime.now(datetime.UTC)
    listing = _list_backups(out_dir)
    got = (
        project_mod.plan_tidy(out_dir, listing, now, keep_all, hourly)
        if dry_run
        else project_mod.tidy_backups(out_dir, listing, lambda i: _backup_file_path(out_dir, i), now, keep_all, hourly)
    )
    return dict(got, keep_all_hours=keep_all, hourly_days=hourly)


def _auto_tidy_backups(out_dir: str, settings: dict | None = None) -> None:
    """The automatic tidy after a save or on open, when the setting is on. Never raises into its caller."""
    try:
        if settings is None:
            settings = (_read_placement(out_dir) or {}).get("settings", {})
        if not settings.get("backup_auto_tidy", True):
            return
        got = _tidy_backups(out_dir, dry_run=False, settings=settings)
        if got["n_removed"]:
            log.info(
                "tidied %d older saved versions (%.1f MB) in %s",
                got["n_removed"],
                got["bytes_removed"] / 1048576,
                out_dir,
            )
    except Exception:  # noqa: BLE001
        log.exception("automatic tidy of saved versions failed in %s (nothing else affected)", out_dir)


def _write_timestamped_report(out_dir: str, prefix: str, result: dict) -> str:
    """Write a job's full result to a timestamped file in reports/."""
    folder = project_mod.reports_dir(out_dir)
    os.makedirs(folder, exist_ok=True)
    path = _stamped_path(folder, prefix, "json")
    write_json_atomic(path, result, indent=2)
    log.info("wrote %s report to %s", prefix, path)
    return path


def _stamp_align(data: dict, kind: str) -> None:
    """Stamp the placement with the run kind ('align' or 'align_auto'), time, and how many scans moved."""
    n_moved = sum(1 for s in data.get("scans", []) if s.get("align_moved_m", 0) > 0.001)
    data["align_stamp"] = {
        "kind": kind,
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "n_moved": n_moved,
        "n_scans": len(data.get("scans", [])),
    }


def _stamp_last_run(data: dict, kind: str, summary: dict) -> None:
    """Write the short last-run summary into the project file so the workspace can show it on open."""
    data["last_run"] = {"kind": kind, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **summary}


def _record_as_imported(data: dict, scan: dict) -> None:
    """Record the pose a scan had when first built (gravity levelled only), once and never overwritten. x/y/yaw
    are the scan's current grid position, pitch/roll zero."""
    table = data.setdefault("as_imported", {})
    table.setdefault(
        scan["name"],
        {
            "yaw_deg": float(scan.get("yaw_deg", 0.0)),
            "pitch_deg": 0.0,
            "roll_deg": 0.0,
            "x_m": float(scan.get("x_m", 0.0)),
            "y_m": float(scan.get("y_m", 0.0)),
            "z_m": float(scan.get("z_m", 0.0)),
        },
    )


# One module-level lock serialises every placement writer, so _write_placement stays a plain function.
_placement_write_lock = threading.Lock()


@contextlib.contextmanager
def _placement_lock(out_dir: str):
    """_placement_write_lock plus a file lock in the project folder, because jobs write from their own process."""
    with _placement_write_lock:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, ".placement.lock"), "a") as fh:
            if fcntl:
                fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                if fcntl:
                    fcntl.flock(fh, fcntl.LOCK_UN)


def _write_placement(out_dir: str, data: dict) -> None:
    """Locked, atomic (temp file plus os.replace) overwrite of the whole placement, for Save, Clear links and
    Revert. Alignment results must use _write_placement_merged instead."""
    os.makedirs(out_dir, exist_ok=True)
    with _placement_lock(out_dir):
        _write_placement_locked(out_dir, data)


_REGION_KEYS = ("points", "centroid", "extent")


def _round_floats(v, places: int = 4):
    if isinstance(v, float):
        return round(v, places)
    if isinstance(v, (list, tuple)):
        return [_round_floats(x, places) for x in v]
    return v


def _for_disk(data: dict) -> dict:
    """A copy with link and exclusion coordinates rounded to 0.1 mm (hand-drawn boxes, never scan points)."""
    out = dict(data)
    for key in ("anchors", "exclusions", "landmarks"):
        if not isinstance(data.get(key), list):
            continue
        items = []
        for item in data[key]:
            item = dict(item)
            if "members" in item:
                item["members"] = [
                    {k: (_round_floats(v) if k in _REGION_KEYS else v) for k, v in m.items()} for m in item["members"]
                ]
            for k in _REGION_KEYS:
                if k in item:
                    item[k] = _round_floats(item[k])
            items.append(item)
        out[key] = items
    return out


def _write_placement_locked(out_dir: str, data: dict, backup_first: bool = True) -> None:
    """The backup and atomic-replace write. The caller must already hold _placement_write_lock, so
    _write_placement_merged can read, modify and write in one critical section."""
    path = _placement_path(out_dir)
    backup = _backup_placement(out_dir) if backup_first else None
    if backup:
        log.info("backed up the previous placement to %s before overwriting it", backup)
    write_json_atomic(path, _for_disk(data), separators=(",", ":"))  # compact
    if backup:
        _auto_tidy_backups(out_dir, data.get("settings", {}))


def _write_placement_merged(out_dir: str, apply, backup_first: bool = True) -> dict:
    """Re-read the placement under the write lock, change it with apply(fresh) and write it back as one step, so
    an alignment landing cannot undo a Save made meanwhile. Returns the data written. backup_first=False is only for
    bookkeeping that changes no layout (the open stamp)."""
    path = _placement_path(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    with _placement_lock(out_dir):
        fresh = None
        if os.path.exists(path):
            with open(path) as fh:
                fresh = json.load(fh)
        if fresh is None:
            fresh = {}
        apply(fresh)
        _write_placement_locked(out_dir, fresh, backup_first)
    return fresh


# The page never sends these, so a Save keeps them. last_align_pairs is the last run's per-pair results.
_SERVER_OWNED_KEYS = ("settings", "last_run", "excluded_pairs", "wall_model", "last_align_pairs")


def _record_run_pairs(data: dict, rows: list) -> None:
    """Store a run's per-pair results. The run tried every pair afresh, so pairs the user unlinked before it are
    no longer unlinked ("unlinked_pairs" is the page's list of [name, name] it hid; runs never read it)."""
    data["last_align_pairs"] = rows
    data.pop("unlinked_pairs", None)


def _project_excluded_pairs(data: dict) -> frozenset:
    """The scan pairs this project never tries to match, from its file's "excluded_pairs" list of [name, name]."""
    return frozenset(frozenset(pair) for pair in data.get("excluded_pairs", []) if len(set(pair)) == 2)


def _write_whole_placement(out_dir: str, data: dict) -> dict:
    """A Save or a restore: data replaces the layout, but the settings and last run already on disk are kept,
    since the page never sends them."""

    def _apply(fresh: dict) -> None:
        kept = {k: fresh[k] for k in _SERVER_OWNED_KEYS if k in fresh}
        fresh.clear()
        fresh.update(data)
        fresh.update(kept)

    return _write_placement_merged(out_dir, _apply)


def _normalise_incoming_placement(data: dict) -> dict:
    """Fill in human_* on first save, leave it alone after; the backstop for a fresh page or an
    old workspace build that never sends it."""
    for s in data.get("scans", []):
        if "human_yaw_deg" not in s:
            s["human_yaw_deg"] = s.get("yaw_deg", 0.0)
            s["human_x_m"] = s.get("x_m", 0.0)
            s["human_y_m"] = s.get("y_m", 0.0)
            s["human_z_m"] = s.get("z_m", 0.0)
        s.setdefault("align_moved_m", 0.0)
        s.setdefault("align_moved_deg", 0.0)
        # Older files and pages without these load at zero hand-set tilt.
        s.setdefault("pitch_deg", 0.0)
        s.setdefault("roll_deg", 0.0)
        # as_imported is filled in on Save, never from _build_one.
        _record_as_imported(data, s)
    return data


def _anchors_from_placement(data: dict) -> list:
    """The saved anchors as Anchor objects, exactly as stored (raw local frame). Shared by align-from-links and the
    links stage of a combined run, so the two never drift apart."""
    return [Anchor.from_dict(a, i) for i, a in enumerate(data.get("anchors", []))] + anchors_from_landmarks(
        data.get("landmarks", [])
    )  # same name in two scans
