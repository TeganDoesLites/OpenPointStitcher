"""The local web server behind the workspace: serves the page and a JSON API.

Long jobs run in their own process; the page polls for progress. Binds 0.0.0.0 inside the container; what keeps
it off the network is publishing the port on 127.0.0.1 only.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING

from open_point_stitch import learn_choices, limits, preferences, project as project_mod
from open_point_stitch.jobs import run_job_in_process
from open_point_stitch.placement import SCHEMA as PLACEMENT_SCHEMA, is_placement_schema
from open_point_stitch.server_align import _run_align, _run_align_auto
from open_point_stitch.server_export import (
    _run_export,
    _run_export_3d,
    _run_export_plan,
    _run_export_surfaces,
    _run_wall_report,
)
from open_point_stitch.server_learn import _learn_from_hand_moves, _record_choice
from open_point_stitch.server_placement import (
    _backup_file_path,
    _list_backups,
    _normalise_incoming_placement,
    _placement_path,
    _read_placement,
    _tidy_backups,
    _write_placement_merged,
    _write_whole_placement,
)
from open_point_stitch.server_session import (
    ProjectHasNoScans,
    Session,
    THUMBNAIL_FILENAME,
    _apply_process_settings,
    build_info,
)
from open_point_stitch.server_suggest import _compute_deviation, _compute_layer_stacking, _compute_tilt_suggestion
from open_point_stitch.server_tools import build_workspace

if TYPE_CHECKING:
    from open_point_stitch.server_session import App


log = logging.getLogger(__name__)


class _CountedReader:
    """A request body that remembers how much has been read, so the rest can be drained after a refusal."""

    def __init__(self, f):
        self.f, self.n = f, 0

    def read(self, k: int) -> bytes:
        b = self.f.read(k)
        self.n += len(b)
        return b

    def drain(self, length: int) -> None:
        while self.n < length and self.read(min(length - self.n, 1 << 20)):
            pass


def make_handler(session: Session):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            log.info("%s - %s", self.address_string(), fmt % args)

        def _json(self, status: int, payload) -> None:
            # Raise here on a stray NaN rather than send invalid JSON.
            self._json_bytes(status, json.dumps(payload, allow_nan=False).encode("utf-8"))

        def _json_bytes(self, status: int, body: bytes) -> None:
            self._reply(status, body, "application/json")

        def _reply(self, status: int, body: bytes, content_type: str, **headers: str) -> None:
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name.replace("_", "-"), value)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b"{}"
            return json.loads(raw or b"{}")

        def _open_app(self) -> App | None:
            """Every route below that needs a project open goes through
            this - one place that writes the 409, instead of nine copies of
            the same three lines."""
            app = session.app
            if app is None:
                self._json(
                    409, {"error": "no project open", "hint": "GET /api/projects, then POST /api/projects/<name>/open"}
                )
                return None
            return app

        def do_GET(self):
            try:
                # Route on the path without its query string.
                path = urllib.parse.urlsplit(self.path).path
                if path == "/" or path == "/index.html":
                    # Never cached: it carries the preferences as they are now.
                    page = session.page_html.replace(
                        b"<!--PREFERENCES-->", preferences.page_script(session.projects_root), 1
                    )
                    self._reply(200, page, "text/html; charset=utf-8", Cache_Control="no-store")
                elif path == "/api/preferences":
                    self._json(
                        200, preferences.read_preferences(session.projects_root) or {"view": {}, "new_projects": {}}
                    )
                elif path == "/api/projects":
                    # Needs no open project; reports any running job for the switch-project dialog.
                    running = session.app.jobs.running_job() if session.app else None
                    if running is not None:
                        running["project"] = session.active_project
                        running["elapsed_s"] = round(time.time() - running.get("started_at", time.time()), 1)
                    self._json(
                        200,
                        {
                            "projects": project_mod.list_projects(session.projects_root),
                            "active": session.active_project,
                            "legacy": session.legacy_status(),
                            "running_job": running,
                        },
                    )
                elif path in ("/start-bg.webp", "/start-title-1.webp", "/start-title-2.webp", "/start-title-3.webp"):
                    # Start-screen art; a file swap replaces it, no code change.
                    art_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", path[1:])
                    if not os.path.isfile(art_path):
                        self._json(404, {"error": f"no {path[1:]} shipped"})
                        return
                    with open(art_path, "rb") as fh:
                        body = fh.read()
                    self._reply(200, body, "image/webp")
                elif path.startswith("/fonts/") or path == "/CHANGELOG.md":
                    # The page's fonts and the Help window's release notes; only names listed in the folder are served.
                    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
                    name = path[len("/fonts/") :] if path.startswith("/fonts/") else None
                    fonts_dir = os.path.join(root, "fonts")
                    if name is None:
                        file_path, ctype = os.path.join(root, "CHANGELOG.md"), "text/markdown; charset=utf-8"
                    elif os.path.isdir(fonts_dir) and name in os.listdir(fonts_dir):
                        file_path = os.path.join(fonts_dir, name)
                        ctype = {".otf": "font/otf", ".ttf": "font/ttf"}.get(os.path.splitext(name)[1], "text/plain")
                    else:
                        file_path = None
                    if not file_path or not os.path.isfile(file_path):
                        self._json(404, {"error": f"no {path[1:]} shipped"})
                        return
                    with open(file_path, "rb") as fh:
                        body = fh.read()
                    self._reply(200, body, ctype)
                elif path.startswith("/api/projects/") and path.endswith("/" + THUMBNAIL_FILENAME):
                    # Per-project preview for the Open-existing modal; 404 if none yet.
                    name = urllib.parse.unquote(path[len("/api/projects/") : -len("/" + THUMBNAIL_FILENAME)])
                    tpath = os.path.join(project_mod.project_dir(session.projects_root, name), THUMBNAIL_FILENAME)
                    if not os.path.isfile(tpath):
                        self._json(404, {"error": "no thumbnail yet"})
                        return
                    with open(tpath, "rb") as fh:
                        body = fh.read()
                    self._reply(200, body, "image/png")
                elif path == "/api/import-source":
                    self._json(200, {"scans": project_mod.list_import_source(session.import_source)})
                elif path.startswith("/api/projects/") and path.endswith("/removed-scans"):
                    name = urllib.parse.unquote(path[len("/api/projects/") : -len("/removed-scans")])
                    pdir = project_mod.project_dir(session.projects_root, name)
                    if not os.path.isdir(pdir):
                        self._json(404, {"error": f"no project named {name!r}"})
                        return
                    self._json(
                        200,
                        {"removed": project_mod.list_removed_scans(pdir), "folder": project_mod.REMOVED_SCANS_DIRNAME},
                    )
                elif path == "/api/scans":
                    app = self._open_app()
                    if app is None:
                        return
                    # Always fast: the scan list, which the page also polls to see which previews are ready. Never
                    # blocks on a build.
                    with app._lock:
                        rows = []
                        for meta in app.scan_meta:
                            name = meta["name"]
                            row = {
                                "name": name,
                                "points": meta["points"],
                                "ready": name in app.payloads,
                                # null until that scan's fast pass lands
                                "quickBbox": app.quick_bbox.get(name),
                            }
                            if name in app.build_errors:
                                row["error"] = app.build_errors[name]
                            rows.append(row)
                    self._json(200, {"scans": rows})
                elif path.startswith("/api/scans/") and path.endswith("/floors-ceilings"):
                    app = self._open_app()
                    if app is None:
                        return
                    name = urllib.parse.unquote(path[len("/api/scans/") : -len("/floors-ceilings")])
                    try:
                        pieces = app.floors_ceilings(name)
                    except KeyError:
                        self._json(404, {"error": f"no scan named {name!r} in this project"})
                        return
                    if pieces is None:
                        self._json(202, {"ready": False})  # its preview is still building
                    else:
                        self._json(200, {"name": name, "pieces": pieces})
                elif path.startswith("/api/scans/"):
                    app = self._open_app()
                    if app is None:
                        return
                    # One scan's full preview payload, fetched once the list
                    # above says it is ready. 202 means "still building, ask
                    # again"; the page's poll loop already expects that.
                    name = urllib.parse.unquote(path[len("/api/scans/") :])
                    with app._lock:
                        payload = app.payloads.get(name)
                        error = app.build_errors.get(name)
                        kept = app.wire_cache.get(name)
                    if payload is not None:
                        if kept is None or kept[0] is not payload:  # encoded once per preview
                            kept = (
                                payload,
                                json.dumps(build_workspace.flatten_xy_for_wire(payload), allow_nan=False).encode(
                                    "utf-8"
                                ),
                            )
                            with app._lock:
                                app.wire_cache[name] = kept
                        self._json_bytes(200, kept[1])
                    elif error is not None:
                        self._json(500, {"error": error})
                    else:
                        self._json(202, {"ready": False})
                elif path == "/api/version":
                    self._json(200, build_info())
                elif path == "/api/gpu-status":
                    # The Settings GPU checkbox reads this.
                    self._json(200, limits.gpu_status())
                elif path == "/api/placement":
                    app = self._open_app()
                    if app is None:
                        return
                    data = _read_placement(app.out_dir)
                    if data is None:
                        self._json(404, {"error": "no saved placement yet"})
                    else:
                        self._json(200, data)
                elif path == "/api/placement/backups":
                    # List only: the page already holds the current placement and can compare a backup itself.
                    app = self._open_app()
                    if app is None:
                        return
                    self._json(200, {"backups": _list_backups(app.out_dir)})
                elif path == "/api/placement/backups-tidy":
                    app = self._open_app()
                    if app is None:
                        return
                    self._json(200, _tidy_backups(app.out_dir, dry_run=True))
                elif path.startswith("/api/placement/backups/"):
                    app = self._open_app()
                    if app is None:
                        return
                    backup_id = urllib.parse.unquote(path[len("/api/placement/backups/") :])
                    backup_path = _backup_file_path(app.out_dir, backup_id)
                    if backup_path is None:
                        self._json(404, {"error": f"no such backup {backup_id!r}"})
                        return
                    with open(backup_path) as fh:
                        self._json(200, json.load(fh))
                elif path == "/api/choices":
                    app = self._open_app()
                    if app is None:
                        return
                    self._json(200, learn_choices.status(app.out_dir))
                elif path == "/api/settings":
                    # Per-project settings, stored in the project file; {} when none have been changed.
                    app = self._open_app()
                    if app is None:
                        return
                    data = _read_placement(app.out_dir) or {}
                    self._json(200, data.get("settings", {}))
                elif path == "/api/deviation":
                    app = self._open_app()
                    if app is None:
                        return
                    # Computed on demand: it needs the saved placement and every preview, and is too slow to redo on
                    # every poll.
                    self._json(200, _compute_deviation(app))
                elif path == "/api/jobs":
                    app = self._open_app()
                    if app is None:
                        return
                    self._json(200, {"jobs": app.jobs.recent()})
                elif path.startswith("/api/jobs/"):
                    app = self._open_app()
                    if app is None:
                        return
                    job_id = path.rsplit("/", 1)[-1]
                    job = app.jobs.get(job_id)
                    if job is None:
                        self._json(404, {"error": f"no such job {job_id}"})
                    else:
                        self._json(200, job)
                else:
                    self._json(404, {"error": "not found"})
            except Exception as exc:  # noqa: BLE001
                log.exception("GET %s failed", self.path)
                self._json(500, {"error": str(exc)})

        def do_POST(self):
            try:
                # Route on the path without its query string, as in do_GET.
                _split = urllib.parse.urlsplit(self.path)
                path, query = _split.path, urllib.parse.parse_qs(_split.query)
                if path == "/api/preferences":
                    # {"view": {key: text or null}}, {"new_projects": {...}} or {"reset": true}; see update_preferences.
                    try:
                        self._json(200, preferences.update_preferences(session.projects_root, self._body()))
                    except ValueError as exc:
                        self._json(400, {"error": str(exc)})
                elif path == "/api/projects":
                    body = self._body()
                    try:
                        pdir = project_mod.create_project(
                            session.projects_root,
                            body.get("name", ""),
                            preferences.new_project_settings(session.projects_root),
                        )
                    except project_mod.InvalidProjectName as exc:
                        self._json(400, {"error": str(exc)})
                        return
                    except FileExistsError as exc:
                        self._json(409, {"error": str(exc)})
                        return
                    self._json(200, {"created": True, "name": os.path.basename(pdir)})
                elif path.startswith("/api/projects/") and path.endswith("/import"):
                    name = urllib.parse.unquote(path[len("/api/projects/") : -len("/import")])
                    body = self._body()
                    pdir = project_mod.project_dir(session.projects_root, name)
                    if not os.path.isdir(pdir):
                        self._json(404, {"error": f"no project named {name!r}"})
                        return
                    skipped: list = []
                    imported = project_mod.import_scans(session.import_source, pdir, body.get("names"), skipped)
                    self._json(200, {"imported": imported, "n": len(imported), "skipped_already_there": skipped})
                elif path.startswith("/api/scans/") and path.endswith("/reprocess"):
                    # Rebuild one scan's preview with its saved exclusions.
                    app = self._open_app()
                    if app is None:
                        return
                    if app.jobs.any_running():
                        self._json(409, {"error": "a run is in progress; re-process this scan when it has finished"})
                        return
                    name = urllib.parse.unquote(path[len("/api/scans/") : -len("/reprocess")])
                    try:
                        self._json(200, app.reprocess(name))
                    except KeyError:
                        self._json(404, {"error": f"no scan named {name!r} in this project"})
                elif path.startswith("/api/scans/") and path.endswith("/remove"):
                    # Take a scan out of the open project; {"dry_run": true} only says what would come out with it.
                    if self._open_app() is None:
                        return
                    name = urllib.parse.unquote(path[len("/api/scans/") : -len("/remove")])
                    try:
                        self._json(200, session.remove_scan(name, dry_run=bool(self._body().get("dry_run"))))
                    except LookupError as exc:
                        if isinstance(exc, KeyError):
                            self._json(404, {"error": f"no scan named {name!r} in this project"})
                        else:
                            self._json(409, {"error": str(exc)})
                    except RuntimeError as exc:
                        self._json(409, {"error": str(exc)})
                elif path.startswith("/api/projects/") and "/removed-scans/" in path and path.endswith("/restore"):
                    name, _, removed_file = path[len("/api/projects/") : -len("/restore")].partition("/removed-scans/")
                    name, removed_file = urllib.parse.unquote(name), urllib.parse.unquote(removed_file)
                    try:
                        self._json(200, session.restore_scan(name, removed_file))
                    except project_mod.InvalidProjectName as exc:
                        self._json(400, {"error": str(exc)})
                    except project_mod.DuplicateScan as exc:
                        self._json(409, {"error": f"{exc}; rename or remove that one first", "duplicate": True})
                    except FileNotFoundError as exc:
                        self._json(404, {"error": str(exc)})
                    except KeyError:
                        self._json(404, {"error": f"no removed scan {removed_file!r} in project {name!r}"})
                    except RuntimeError as exc:
                        self._json(409, {"error": str(exc)})
                elif path.startswith("/api/scans/") and path.endswith("/rebuild"):
                    # Rebuild one scan's preview with the project's current settings (its levelling switch).
                    app = self._open_app()
                    if app is None:
                        return
                    if app.jobs.any_running():
                        self._json(
                            409, {"error": "a run is in progress; change this scan's levelling when it has finished"}
                        )
                        return
                    name = urllib.parse.unquote(path[len("/api/scans/") : -len("/rebuild")])
                    try:
                        self._json(200, app.rebuild(name))
                    except KeyError:
                        self._json(404, {"error": f"no scan named {name!r} in this project"})
                elif path.startswith("/api/projects/") and path.endswith("/upload"):
                    # One .pts per request, the raw file as the body.
                    name = urllib.parse.unquote(path[len("/api/projects/") : -len("/upload")])
                    pdir = project_mod.project_dir(session.projects_root, name)
                    if not os.path.isdir(pdir):
                        self._json(404, {"error": f"no project named {name!r}"})
                        return
                    length = int(self.headers.get("Content-Length", 0))
                    filename = (query.get("file") or [""])[0]
                    keep_both = (query.get("keep_both") or ["0"])[0] == "1"
                    body_in = _CountedReader(self.rfile)
                    try:
                        filename = project_mod.upload_name(pdir, filename, keep_both)
                        got = project_mod.import_upload(pdir, filename, body_in, length)
                    except project_mod.DuplicateScan as exc:
                        got = {"error": str(exc), "duplicate": True, "suggested": exc.suggested}
                    except ValueError as exc:
                        got = {"error": str(exc)}
                    body_in.drain(length)  # a refused upload is still read, or the browser sees a reset
                    self._json(409 if got.get("duplicate") else 400 if "error" in got else 200, got)
                elif path.startswith("/api/projects/") and path.endswith("/open"):
                    name = urllib.parse.unquote(path[len("/api/projects/") : -len("/open")])
                    try:
                        session.open_project(name)
                    except ProjectHasNoScans as exc:
                        self._json(409, {"error": str(exc), "no_scans": True})
                        return
                    except FileNotFoundError as exc:
                        self._json(404, {"error": str(exc)})
                        return
                    except RuntimeError as exc:
                        self._json(409, {"error": str(exc)})
                        return
                    self._json(200, {"opened": name})
                elif path == "/api/projects/legacy-import":
                    body = self._body()
                    status = session.legacy_status()
                    if not status["available"]:
                        self._json(404, {"error": "no legacy placement.json to import"})
                        return
                    try:
                        pdir = project_mod.create_project(session.projects_root, body.get("name", ""))
                    except project_mod.InvalidProjectName as exc:
                        self._json(400, {"error": str(exc)})
                        return
                    except FileExistsError as exc:
                        self._json(409, {"error": str(exc)})
                        return
                    imported = project_mod.import_scans(session.import_source, pdir)
                    # Same file, same schema (see project.py's module
                    # docstring) - carrying it forward is a straight copy,
                    # not a field-by-field migration.
                    shutil.copy2(_placement_path(session.legacy_out_dir), _placement_path(pdir))
                    self._json(
                        200,
                        {
                            "created": True,
                            "name": os.path.basename(pdir),
                            "imported": imported,
                            "n_imported": len(imported),
                        },
                    )
                elif path == "/api/placement":
                    app = self._open_app()
                    if app is None:
                        return
                    data = self._body()
                    if not is_placement_schema(data.get("schema")):
                        self._json(400, {"error": f"expected schema {PLACEMENT_SCHEMA!r}"})
                        return
                    data["schema"] = PLACEMENT_SCHEMA
                    data = _normalise_incoming_placement(data)
                    _write_whole_placement(app.out_dir, data)
                    self._json(200, {"saved": True, "path": _placement_path(app.out_dir)})
                elif path.startswith("/api/placement/backups/") and path.endswith("/pin"):
                    app = self._open_app()
                    if app is None:
                        return
                    backup_id = urllib.parse.unquote(path[len("/api/placement/backups/") : -len("/pin")])
                    if _backup_file_path(app.out_dir, backup_id) is None:
                        self._json(404, {"error": f"no such saved version {backup_id!r}"})
                        return
                    pins = project_mod.set_pinned(app.out_dir, backup_id, bool(self._body().get("pinned", True)))
                    self._json(200, {"pinned": backup_id in pins})
                elif path == "/api/placement/backups-tidy":
                    app = self._open_app()
                    if app is None:
                        return
                    self._json(200, _tidy_backups(app.out_dir, dry_run=False))
                elif path.startswith("/api/placement/backups/") and path.endswith("/restore"):
                    # Restoring is a save through the ordinary path, so whatever was current is backed up first and the
                    # restore can be undone like any save.
                    app = self._open_app()
                    if app is None:
                        return
                    if app.jobs.any_running():
                        self._json(409, {"error": "a job is running; wait for it to finish before restoring a backup"})
                        return
                    backup_id = urllib.parse.unquote(path[len("/api/placement/backups/") : -len("/restore")])
                    backup_path = _backup_file_path(app.out_dir, backup_id)
                    if backup_path is None:
                        self._json(404, {"error": f"no such backup {backup_id!r}"})
                        return
                    with open(backup_path) as fh:
                        data = json.load(fh)
                    if not is_placement_schema(data.get("schema")):
                        self._json(
                            400, {"error": f"backup {backup_id!r} has an unrecognised schema, refusing to restore it"}
                        )
                        return
                    data["schema"] = PLACEMENT_SCHEMA
                    _write_whole_placement(app.out_dir, data)
                    self._json(200, {"restored": True, "path": _placement_path(app.out_dir)})
                elif path == "/api/tilt-suggestion":
                    app = self._open_app()
                    if app is None:
                        return
                    self._json(200, _compute_tilt_suggestion(app, self._body()))
                elif path == "/api/layer-stacking":
                    app = self._open_app()
                    if app is None:
                        return
                    self._json(200, _compute_layer_stacking(app, self._body()))
                elif path == "/api/hand-moves":
                    # Append-only log of finished hand moves.
                    app = self._open_app()
                    if app is None:
                        return
                    moves = self._body().get("moves", [])
                    written = project_mod.append_hand_moves(app.out_dir, moves)
                    learned = _learn_from_hand_moves(app, moves)
                    self._json(200, {"written": written, "file": project_mod.HAND_MOVES_FILE, "learned": learned})
                elif path == "/api/choice":
                    app = self._open_app()
                    if app is None:
                        return
                    try:
                        self._json(200, _record_choice(app, self._body()))
                    except ValueError as exc:
                        self._json(400, {"error": str(exc)})
                elif path == "/api/choices":
                    # {"learn": bool} turns learning on or off; {"forget": true} removes what it was taught.
                    app = self._open_app()
                    if app is None:
                        return
                    body = self._body()
                    if "learn" in body:
                        learn_choices.set_learning(learn_choices.user_dir(app.out_dir), bool(body["learn"]))
                    if body.get("forget"):
                        learn_choices.forget(app.out_dir)
                    self._json(200, learn_choices.status(app.out_dir))
                elif path == "/api/settings":
                    app = self._open_app()
                    if app is None:
                        return
                    incoming = self._body()

                    def _apply(fresh: dict) -> None:
                        fresh["settings"] = incoming

                    _write_placement_merged(app.out_dir, _apply)
                    _apply_process_settings(incoming)
                    self._json(200, {"saved": True})
                elif path == "/api/jobs":
                    app = self._open_app()
                    if app is None:
                        return
                    body = self._body()
                    kind = body.get("kind")
                    if kind not in (
                        "align",
                        "align_auto",
                        "export",
                        "export_plan",
                        "export_3d",
                        "export_surfaces",
                        "wall_report",
                    ):
                        self._json(
                            400,
                            {"error": "kind must be 'align', 'align_auto', 'export', 'export_plan' or 'wall_report'"},
                        )
                        return
                    # One lock acquisition for the check and the create (try_start), so two starts cannot race.
                    job_id = app.jobs.try_start(kind)
                    if job_id is None:
                        self._json(409, {"error": "a job is already running; wait for it to finish"})
                        return
                    fn = {
                        "align": _run_align,
                        "align_auto": _run_align_auto,
                        "export": _run_export,
                        "export_plan": _run_export_plan,
                        "export_3d": _run_export_3d,
                        "export_surfaces": _run_export_surfaces,
                        "wall_report": _run_wall_report,
                    }[kind]
                    try:
                        # The job runs in its own process so Cancel can stop it anywhere.
                        threading.Thread(
                            target=run_job_in_process,
                            args=(app, job_id, f"{fn.__module__}:{fn.__name__}", body),
                            daemon=True,
                        ).start()
                    except Exception:
                        # Fail the job so no phantom "running" job remains.
                        app.jobs.fail(job_id, "could not start the job thread")
                        raise
                    self._json(202, {"id": job_id})
                elif path.startswith("/api/jobs/") and path.endswith("/cancel"):
                    # Sets the flag only: the job checks it between steps, so it stops soon, not instantly.
                    app = self._open_app()
                    if app is None:
                        return
                    job_id = urllib.parse.unquote(path[len("/api/jobs/") : -len("/cancel")])
                    if not app.jobs.request_cancel(job_id):
                        self._json(404, {"error": "no running job with that id"})
                        return
                    self._json(202, {"cancelling": True})
                else:
                    self._json(404, {"error": "not found"})
            except json.JSONDecodeError as exc:
                # Malformed JSON is the caller's error: answer 400, not 500.
                log.warning("POST %s: malformed JSON body (%s)", self.path, exc)
                self._json(400, {"error": f"malformed JSON body: {exc}"})
            except Exception as exc:  # noqa: BLE001
                log.exception("POST %s failed", self.path)
                self._json(500, {"error": str(exc)})

    return Handler


def serve(
    projects_root: str,
    import_source: str,
    legacy_out_dir: str,
    host: str = "0.0.0.0",
    port: int = 8080,
    pattern: str = "*.pts",
) -> None:
    info = build_info()
    log.info("open-point-stitcher %s, built %s, %s", info["version"], info["build_time"], info["mode"])
    session = Session(projects_root, import_source, legacy_out_dir, pattern)
    httpd = ThreadingHTTPServer((host, port), make_handler(session))
    log.info("serving on http://%s:%d (open http://localhost:%d in a browser)", host, port, port)
    log.info(
        "%d project(s) found in %s%s",
        len(project_mod.list_projects(projects_root)),
        projects_root,
        " (legacy placement.json available to import)" if session.legacy_status()["available"] else "",
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--scans",
        default="/scans",
        help="import SOURCE only - .pts files here are copied into a "
        "project's own scans-raw/ by Import, never read directly otherwise",
    )
    ap.add_argument(
        "--out",
        default="/out",
        help="legacy single-folder placement.json location, kept only so an "
        "existing session's work can be imported into a project once "
        "(see /api/projects/legacy-import) - a project's real output lives "
        "inside its own folder under --projects, not here",
    )
    ap.add_argument("--projects", default="/projects", help="where project folders live")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--pattern", default="*.pts")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)-7s %(message)s")
    serve(args.projects, args.scans, args.out, args.host, args.port, args.pattern)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
