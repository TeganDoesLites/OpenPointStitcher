"""The open project: build identity, the page, preview building and the session that opens projects."""

from __future__ import annotations

import concurrent.futures
import copy
import json
import logging
import multiprocessing
import os
import threading
import time

import numpy as np

from open_point_stitch import __version__, align_gravity, find_floors_ceilings, project as project_mod
from open_point_stitch.jobs import JobStore
from open_point_stitch.lib.poses import yaw_matrix2
from open_point_stitch.pts_file import quick_point_count
from open_point_stitch.server_placement import (
    _auto_tidy_backups,
    _list_backups,
    _placement_path,
    _read_placement,
    _write_placement_merged,
)
from open_point_stitch.server_reprocess import (
    _describe_reprocess,
    _freeze_wall_edits,
    _preview_options_for,
    _reprocessed_exclusions,
)
from open_point_stitch.server_tools import build_workspace

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Build and version identity
# ---------------------------------------------------------------------------


def build_info() -> dict:
    return {
        "version": __version__,
        "build_time": os.environ.get("OPENPOINT_BUILD_TIME", "unknown (not a built image)"),
        "mode": "dev (mounted source)" if os.environ.get("OPENPOINT_DEV_MODE") else "release (baked in)",
    }


def _apply_process_settings(settings: dict) -> None:
    """Make the project's levelling tilt limit the process default, so previews and alignments use it."""
    try:
        tilt = float(settings.get("level_tilt_deg", 15.0))
        if tilt != 0:  # 0: no scan is levelled to its floor; previews handle that themselves
            align_gravity.set_default_max_tilt(tilt)
    except (TypeError, ValueError):
        log.warning("ignoring an unusable levelling tilt setting: %r", settings.get("level_tilt_deg"))


# ---------------------------------------------------------------------------
# the app: holds the built page and payloads, owns the HTTP handler
# ---------------------------------------------------------------------------

# Payloads stay nested in memory; only the HTTP response flattens them (build_workspace.flatten_xy_for_wire).


def _build_page_html() -> bytes:
    """Build the workspace page once at startup (nothing in it is project-specific)."""
    with open(build_workspace.TEMPLATE, encoding="utf-8") as fh:
        template = fh.read()
    # count=1: only the first marker, in the page head, is filled in.
    template = template.replace(
        "<!--BUILD_INFO-->",
        "<script>window.BUILD_INFO=" + json.dumps(build_info()) + ";</script>",
        1,
    )
    return template.encode("utf-8")


def _scans_fingerprint(scans_dir: str, pattern: str) -> tuple:
    """Each scan file's name, size and time: what a project's loaded previews were built from."""
    out = []
    for p in sorted(build_workspace.find_scans(scans_dir, pattern)):
        st = os.stat(p)
        out.append((os.path.basename(p), st.st_size, int(st.st_mtime)))
    return tuple(out)


THUMBNAIL_FILENAME = "thumbnail.png"


def _render_project_thumbnail(app: App, out_dir: str) -> bool:
    """Write a small top-down thumbnail from the preview arrays (the one render allowed to be thinned; never touches
    exports). True if written."""
    payloads = dict(app.payloads)  # snapshot: builds may still be running for other scans
    if not payloads:
        return False
    saved = _read_placement(out_dir) or {}
    poses = {s["name"]: s for s in saved.get("scans", [])}

    W, H = 480, 360
    canvas = np.full((H, W, 3), (17, 20, 26), dtype=np.uint8)  # matches --bg

    pts_all, rgb_all = [], []
    for name, payload in payloads.items():
        xy = np.asarray(payload.get("xy") or [], dtype=float)
        if xy.size == 0:
            continue
        rgb = np.asarray(payload.get("rgb") or [], dtype=float)
        pose = poses.get(name)
        if pose:
            xy = xy @ yaw_matrix2(float(pose.get("yaw_deg", 0.0))).T + [
                float(pose.get("x_m", 0.0)),
                float(pose.get("y_m", 0.0)),
            ]
        pts_all.append(xy)
        rgb_all.append(rgb)
    if not pts_all:
        return False
    pts = np.concatenate(pts_all, axis=0)
    rgb = np.concatenate(rgb_all, axis=0)

    lo, hi = pts.min(axis=0), pts.max(axis=0)
    span = np.maximum(hi - lo, 0.1)
    margin = 0.92  # fraction of the canvas the data spans, leaving a quiet border
    scale = min(W * margin / span[0], H * margin / span[1])
    ox = W / 2 - (lo[0] + hi[0]) / 2 * scale
    oy = H / 2 + (lo[1] + hi[1]) / 2 * scale  # +row is DOWN in image space, so Y flips

    px = np.round(pts[:, 0] * scale + ox).astype(int)
    py = np.round(oy - pts[:, 1] * scale).astype(int)
    # A 3x3 stamp per point, not a bare 1px dot - at 480x360 for a
    # multi-scan venue a single pixel per point is too faint to read as
    # anything but noise.
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            nx, ny = px + dx, py + dy
            m = (nx >= 0) & (nx < W) & (ny >= 0) & (ny < H)
            canvas[ny[m], nx[m]] = np.clip(rgb[m], 0, 255).astype(np.uint8)

    try:
        import open3d as o3d

        o3d.io.write_image(os.path.join(out_dir, THUMBNAIL_FILENAME), o3d.geometry.Image(canvas))
    except Exception:
        log.exception("could not write project thumbnail to %s", out_dir)
        return False
    return True


class _IdleStoppingPool:
    """Worker processes started when work arrives and stopped after IDLE_S idle: an idle worker holds about 400 MB
    and opening a project starts a dozen. Same submit/shutdown interface as ProcessPoolExecutor."""

    IDLE_S = 30.0

    def __init__(self, max_workers: int):
        self._n = max_workers
        self._pool: concurrent.futures.ProcessPoolExecutor | None = None
        self._busy = 0
        self._timer: threading.Timer | None = None
        self._closed = False
        self._lock = threading.Lock()

    def workers(self) -> int:
        """How many worker processes are running now."""
        with self._lock:
            return len(self._pool._processes or {}) if self._pool is not None else 0

    def submit(self, fn, *args, **kwargs) -> concurrent.futures.Future:
        with self._lock:
            if self._closed:
                raise RuntimeError("cannot schedule new futures after shutdown")
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            if self._pool is None:
                self._pool = concurrent.futures.ProcessPoolExecutor(
                    max_workers=self._n, mp_context=multiprocessing.get_context("spawn")
                )
            self._busy += 1
            fut = self._pool.submit(fn, *args, **kwargs)
        fut.add_done_callback(self._one_done)
        return fut

    def _one_done(self, _fut) -> None:
        with self._lock:
            self._busy -= 1
            if self._busy == 0 and self._pool is not None and self._timer is None:
                self._timer = threading.Timer(self.IDLE_S, self._stop_if_idle)
                self._timer.daemon = True
                self._timer.start()

    def _stop_if_idle(self) -> None:
        with self._lock:
            self._timer = None
            if self._busy or self._pool is None:
                return
            pool, self._pool = self._pool, None
        pool.shutdown(wait=False)

    def shutdown(self, wait: bool = False, cancel_futures: bool = False) -> None:
        with self._lock:
            self._closed = True
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            pool, self._pool = self._pool, None
        if pool is not None:
            pool.shutdown(wait=wait, cancel_futures=cancel_futures)


class App:
    """One open project: builds scan previews in the background while the page is served at once."""

    def __init__(self, scans_dir: str, out_dir: str, pattern: str = "*.pts"):
        self.scans_dir = scans_dir
        self.out_dir = out_dir
        self.jobs = JobStore(os.path.join(out_dir, "jobs"))
        self._lock = threading.Lock()
        self.payloads: dict[str, dict] = {}  # name -> full payload, once built
        self.wire_cache: dict[str, tuple] = {}  # name -> (that payload, its encoded reply)
        self.build_errors: dict[str, str] = {}  # name -> error message, if a build failed
        self.build_events: dict[str, threading.Event] = {}
        self.build_cached: dict[str, bool] = {}  # name -> True if served from cache
        self._tilt_inputs: dict[str, dict] = {}  # name -> every point, levelled, for the tilt solve
        self._tilt_lock = threading.Lock()
        # Near-instant raw bounding box per scan, shown before the real preview is ready.
        self.quick_bbox: dict[str, dict] = {}
        self._first_pass_done: dict[str, threading.Event] = {}  # saved preview read, or rough box done

        saved = _read_placement(out_dir) or {}
        _apply_process_settings(saved.get("settings", {}))  # before any preview builds
        paths = build_workspace.find_scans(scans_dir, pattern)
        self._cache_dir = build_workspace.cache_dir_for(out_dir)
        self._paths = {os.path.splitext(os.path.basename(p))[0]: p for p in paths}
        if not paths:
            raise FileNotFoundError(f"No .pts files in {scans_dir}")
        saved = _freeze_wall_edits(out_dir, saved, self._paths, self._cache_dir)
        self.scans_fingerprint = _scans_fingerprint(scans_dir, pattern)

        self.scan_meta = []  # stable order for the initial list
        for p in paths:
            name = os.path.splitext(os.path.basename(p))[0]
            # Untrusted header count for the first paint only; replaced when the real preview arrives.
            self.scan_meta.append({"name": name, "points": quick_point_count(p)})
            self.build_events[name] = threading.Event()
            self._first_pass_done[name] = threading.Event()

        log.info(
            "serving instantly: %d scan(s) found in %s, previews building in the background", len(paths), scans_dir
        )

        cache_dir = build_workspace.cache_dir_for(out_dir)
        # One worker per scan up to the CPU count; WORKSPACE_PREVIEW_BUILD_WORKERS caps it for QA.
        env_cap = os.environ.get("WORKSPACE_PREVIEW_BUILD_WORKERS") or os.environ.get(
            "BENCH_PREVIEW_BUILD_WORKERS"
        )  # BENCH_*: old name
        n_workers = max(1, int(env_cap)) if env_cap else max(1, min(len(paths), os.cpu_count() or 4))
        self._executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=n_workers, thread_name_prefix="workspace-build"
        )
        # Real builds (cache misses) run in worker processes, not these threads, because Open3D calls hold the GIL
        # for seconds. spawn, so a worker never inherits a running OpenMP pool.
        self._preview_pool = _IdleStoppingPool(n_workers)
        # The fast pass is submitted first so every scan gets a box early. It reads a valid saved preview on this
        # thread, and computes the rough box only on a miss.
        for p in paths:
            name = os.path.splitext(os.path.basename(p))[0]
            self._executor.submit(
                self._cached_or_quick_bbox_one,
                p,
                cache_dir,
                _reprocessed_exclusions(saved, name),
                _reprocessed_exclusions(saved, name, "stairs"),
            )
        for p in paths:
            name = os.path.splitext(os.path.basename(p))[0]
            self._executor.submit(
                self._build_one,
                p,
                cache_dir,
                _reprocessed_exclusions(saved, name),
                _reprocessed_exclusions(saved, name, "stairs"),
            )
        # The thumbnail renders once, after every build, on the same pool.
        self._executor.submit(self._render_thumbnail_when_ready)

    def _render_thumbnail_when_ready(self) -> None:
        self.wait_for_all()
        try:
            _render_project_thumbnail(self, self.out_dir)
        except Exception:  # noqa: BLE001 - a missing thumbnail is not worth failing anything over
            log.exception("project thumbnail render failed (not fatal)")

    def _cached_or_quick_bbox_one(
        self, path: str, cache_dir: str, exclusions: list | None = None, stairs: list | None = None
    ) -> None:
        name = os.path.splitext(os.path.basename(path))[0]
        t0 = time.time()
        try:
            payload = build_workspace.load_cached_payload(path, cache_dir, exclusions, stairs, self.preview_options())
        except Exception:  # noqa: BLE001 - the real build below still runs
            log.exception("%s: reading the saved preview failed, building it instead", name)
            payload = None
        try:
            if payload is None:
                self._build_quick_bbox_one(path)
            else:
                self._record_payload(name, payload, True, t0)
        finally:
            self._first_pass_done[name].set()

    def _record_payload(self, name: str, payload: dict, was_cached: bool, t0: float) -> None:
        with self._lock:
            self.payloads[name] = payload
            self.build_cached[name] = was_cached
        # Log per-scan footprint: 7 floats (28 bytes) per preview point, matching STRIDE in glRebuildPoints.
        n_preview = len(payload.get("xy", []))
        log.info(
            "%s: %s in %.1fs - %s points full-res, %s preview points sent to the "
            "browser (~%.1f KB in the WebGL buffer)",
            name,
            "loaded from cache" if was_cached else "built",
            time.time() - t0,
            f"{payload.get('points', 0):,}",
            f"{n_preview:,}",
            n_preview * 28 / 1024,
        )
        self.build_events[name].set()

    def _build_quick_bbox_one(self, path: str) -> None:
        name = os.path.splitext(os.path.basename(path))[0]
        t0 = time.time()
        try:
            payload = build_workspace.quick_bbox_payload(path)
            with self._lock:
                self.quick_bbox[name] = payload
            # Log the full-resolution point count here too, the first thing known about a scan's size.
            log.info(
                "%s: quick bbox in %.2fs - %s points full-res", name, time.time() - t0, f"{payload.get('points', 0):,}"
            )
        except Exception:  # noqa: BLE001 - the real build is what actually matters
            log.exception("%s: quick bbox failed (not fatal, the real preview is still coming)", name)

    def reprocess(self, name: str) -> dict:
        """Rebuild one scan's preview with all its exclusions cut first (re-finding its level, walls and bands),
        record that in the project file so the next open does the same, and say what changed."""
        if name not in self._paths:
            raise KeyError(name)
        self.build_events[name].wait()
        saved = _read_placement(self.out_dir) or {}
        ids = [e["id"] for key in ("exclusions", "stairs") for e in saved.get(key, []) if e.get("scan") == name]

        def _record(fresh: dict) -> None:
            for s in fresh.get("scans", []):
                if s.get("name") == name:
                    s["reprocessed_with"] = ids

        _write_placement_merged(self.out_dir, _record)
        before, payload = self._rebuild_preview(name, {**saved, "scans": [{"name": name, "reprocessed_with": ids}]})
        return {"name": name, "reprocessed_with": ids, "changes": _describe_reprocess(before, payload)}

    def _rebuild_preview(self, name: str, saved: dict) -> tuple[dict, dict]:
        """(old payload, new payload): one scan's preview rebuilt with the exclusions and stairs `saved` re-processes
        it with, stored, and its tilt-solve points dropped since its levelling may have changed."""
        before = self.payloads.get(name) or {}
        payload, _ = self._preview_pool.submit(
            build_workspace.build_scan_payload_cached,
            self._paths[name],
            self._cache_dir,
            _reprocessed_exclusions(saved, name),
            _reprocessed_exclusions(saved, name, "stairs"),
            self.preview_options(),
        ).result()
        with self._lock:
            self.payloads[name] = payload
        with self._tilt_lock:
            self._tilt_inputs.pop(name, None)
        return before, payload

    def preview_options(self) -> dict:
        """The project's preview settings, read from its file each time so a changed setting reaches the next build in
        its worker process."""
        return _preview_options_for(_read_placement(self.out_dir) or {})

    def rebuild(self, name: str) -> dict:
        """Rebuild one scan's preview with the project's current settings (for example after its levelling switch
        changed), keeping its re-processed state as it is."""
        if name not in self._paths:
            raise KeyError(name)
        self.build_events[name].wait()
        before, payload = self._rebuild_preview(name, _read_placement(self.out_dir) or {})
        return {
            "name": name,
            "tilt_before": before.get("tilt"),
            "tilt": payload.get("tilt"),
            "levelled_to_floor": not np.allclose(payload["level_rotation"], np.eye(3)),
        }

    def floors_ceilings(self, name: str) -> list | None:
        """This scan's floor and ceiling pieces (computed in a worker process the first time, then read from the cache).
        None while its preview is still building."""
        if name not in self._paths:
            raise KeyError(name)
        with self._lock:
            payload = self.payloads.get(name)
        if payload is None:
            return None
        saved = _read_placement(self.out_dir) or {}
        return self._preview_pool.submit(
            find_floors_ceilings.cached_pieces,
            self._paths[name],
            self._cache_dir,
            payload["level_rotation"],
            payload["floor_z"],
            find_floors_ceilings.scan_exclusions(saved, name),
        ).result()

    def _build_one(self, path: str, cache_dir: str, exclusions: list | None = None, stairs: list | None = None) -> None:
        name = os.path.splitext(os.path.basename(path))[0]
        # Queued after every first pass, so this wait never blocks on a task that has not started.
        self._first_pass_done[name].wait()
        if self.build_events[name].is_set():
            return  # the first pass already loaded its saved preview
        t0 = time.time()
        try:
            # Runs in self._preview_pool, not this thread.
            payload, was_cached = self._preview_pool.submit(
                build_workspace.build_scan_payload_cached, path, cache_dir, exclusions, stairs, self.preview_options()
            ).result()
            self._record_payload(name, payload, was_cached, t0)
        except Exception as exc:  # noqa: BLE001 - one bad scan must not take the others down
            log.exception("%s: preview build failed", name)
            with self._lock:
                self.build_errors[name] = f"{type(exc).__name__}: {exc}"
        finally:
            self.build_events[name].set()

    def wait_for_all(self, timeout: float | None = None) -> None:
        """Block until every scan has built or failed. Alignment needs every preview; export does not call this,
        since place_merge reads full-resolution scans from disk."""
        for ev in self.build_events.values():
            ev.wait(timeout)

    def shutdown(self) -> None:
        """Drop unstarted preview builds when a different project is opened; do not wait for running ones."""
        self._executor.shutdown(wait=False, cancel_futures=True)
        self._preview_pool.shutdown(wait=False, cancel_futures=True)


class ProjectHasNoScans(FileNotFoundError):
    """The project exists but scans-raw/ holds no .pts yet, so the page offers to import some instead of opening it."""


class Session:
    """Holds whichever project is open (self.app) plus the project routes' roots: projects_root, import_source
    (/scans) and legacy_out_dir."""

    def __init__(self, projects_root: str, import_source: str, legacy_out_dir: str, pattern: str = "*.pts"):
        self.projects_root = projects_root
        self.import_source = import_source
        self.legacy_out_dir = legacy_out_dir
        self.pattern = pattern
        self._page_html_cached = _build_page_html()
        self.app: App | None = None
        self.active_project: str | None = None
        self._lock = threading.Lock()
        os.makedirs(projects_root, exist_ok=True)

    @property
    def page_html(self) -> bytes:
        # Dev mode rebuilds per request so edits show on reload; release serves the startup copy.
        if os.environ.get("OPENPOINT_DEV_MODE"):
            return _build_page_html()
        return self._page_html_cached

    def legacy_status(self) -> dict:
        path = _placement_path(self.legacy_out_dir)
        return {"available": os.path.exists(path), "path": path}

    def open_project(self, name: str) -> None:
        """Swap in `name` as the active project; refuses while a job is running."""
        pdir = project_mod.project_dir(self.projects_root, name)
        raw_dir = project_mod.scans_raw_dir(pdir)
        if not os.path.isdir(raw_dir):
            raise FileNotFoundError(f"no project named {name!r} in {self.projects_root}")
        with self._lock:
            # Re-opening the open project with the same scan files keeps what is loaded, so a page reload does not
            # reload every preview. No tidy here; the first open already did it.
            if (
                self.app is not None
                and self.active_project == name
                and not self.app.build_errors
                and self.app.scans_fingerprint == _scans_fingerprint(raw_dir, self.pattern)
            ):
                self._stamp_opened(pdir, name)
                return
            if self.app is not None and self.app.jobs.any_running():
                raise RuntimeError(
                    "a job is running in the current project; wait for it to finish before switching projects"
                )
            try:  # moves only, never deletes; a failure leaves the old flat layout, which still loads
                moved = project_mod.migrate_project_layout(pdir)
                if any(moved.values()):
                    log.info("%s: moved into subfolders: %s", name, moved)
            except OSError:
                log.exception("%s: folder tidy-up failed, keeping the old layout (not fatal)", name)
            _auto_tidy_backups(pdir)
            # Checked here rather than by catching App's FileNotFoundError, which a missing cache file also raises.
            if not build_workspace.find_scans(raw_dir, self.pattern):
                raise ProjectHasNoScans(f"project {name!r} has no scans yet - add some to open it")
            new_app = App(raw_dir, pdir, self.pattern)
            old_app = self.app
            self.app = new_app
            self.active_project = name
        if old_app is not None:
            old_app.shutdown()
        self._stamp_opened(pdir, name)

    def remove_scan(self, scan: str, dry_run: bool = False) -> dict:
        """Take one scan out of the open project: its file moves to removed-scans/ (never deleted) and everything
        placement.json says about it comes out in a saved version, noted beside the file so restore_scan can put
        it back. dry_run only says what would come out. Refuses while a job runs. The page re-opens the project
        afterwards; removing the last scan closes it, since an empty project cannot be open."""
        with self._lock:
            app = self.app
            if app is None:
                raise LookupError("no project open")
            if app.jobs.any_running():
                raise RuntimeError("a run is in progress; remove this scan when it has finished")
            pdir = app.out_dir
            if project_mod.find_scan_file(pdir, scan) is None:
                raise KeyError(scan)
            saved = _read_placement(pdir)
            if dry_run:
                removed = project_mod.take_scan_out(copy.deepcopy(saved or {}), scan)
                return {
                    "name": scan,
                    "dry_run": True,
                    "n_left": len(project_mod.scan_names(pdir)) - 1,
                    "summary": project_mod.describe_removal(removed),
                }
            src, dest = project_mod.move_scan_out(pdir, scan)
            removed: dict = {}
            try:
                if saved is not None:
                    _write_placement_merged(pdir, lambda fresh: removed.update(project_mod.take_scan_out(fresh, scan)))
            except BaseException:
                os.replace(dest, src)  # the placement is unchanged, so the file goes back too
                raise
            newest = _list_backups(pdir)[:1]  # the version saved just before this write
            saved_version = newest[0]["id"] if newest and removed else None
            project_mod.write_removal_note(dest, scan, os.path.basename(src), removed, saved_version)
            n_left = len(project_mod.scan_names(pdir))
            old_app = None
            if n_left == 0:
                old_app, self.app, self.active_project = app, None, None
        if old_app is not None:
            old_app.shutdown()
        log.info("removed scan %s from %s into %s (saved version %s)", scan, pdir, dest, saved_version)
        return {
            "name": scan,
            "removed_file": os.path.basename(dest),
            "n_left": n_left,
            "saved_version": saved_version,
            "summary": project_mod.describe_removal(removed),
            "folder": project_mod.REMOVED_SCANS_DIRNAME,
        }

    def restore_scan(self, project: str, removed_file: str) -> dict:
        """Put a removed scan back into scans-raw/ and what its note holds back into placement.json. The project
        need not be open (an emptied project is not); when it is, the page re-opens it to load the scan."""
        pdir = project_mod.project_dir(self.projects_root, project)
        if not os.path.isdir(project_mod.scans_raw_dir(pdir)):
            raise FileNotFoundError(f"no project named {project!r}")
        with self._lock:
            if self.app is not None and self.active_project == project and self.app.jobs.any_running():
                raise RuntimeError("a run is in progress; put this scan back when it has finished")
            name, removed, note_path = project_mod.move_scan_back(pdir, removed_file)
            if removed and os.path.exists(_placement_path(pdir)):
                present = project_mod.scan_names(pdir)
                _write_placement_merged(pdir, lambda fresh: project_mod.put_scan_back(fresh, name, removed, present))
            if os.path.exists(note_path):
                os.remove(note_path)
        log.info("put scan %s back into %s", name, pdir)
        return {"name": name, "restored": True, "summary": project_mod.describe_removal(removed)}

    @staticmethod
    def _stamp_opened(pdir: str, name: str) -> None:
        """Merge-write an open-time stamp; a failure here must not fail the open. Only the stamp changes, so no saved
        version is made first."""
        try:
            _write_placement_merged(
                pdir,
                lambda fresh: fresh.__setitem__("last_opened", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
                backup_first=False,
            )
        except Exception:  # noqa: BLE001 - see the docstring
            log.exception("%s: could not record last_opened (not fatal)", name)
