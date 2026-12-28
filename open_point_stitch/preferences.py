"""Personal preferences: how the workspace looks and what the view shows, for every project and any browser.

One file in the user folder beside the projects, so it outlives page reloads, container restarts and updates:
{"view": {key: text}, "new_projects": {run and export settings a new project starts with}}. The keys and texts in
"view" belong to the page (window.opsPrefs in workspace.html); nothing here interprets them."""

from __future__ import annotations

import json
import logging
import os
import threading

from .learn_choices import user_dir_beside
from .lib.files import write_json_atomic

log = logging.getLogger(__name__)

PREFERENCES_FILE = "preferences.json"
_lock = threading.Lock()  # the server answers each request on a thread of its own


def _path(projects_root: str) -> str:
    return os.path.join(user_dir_beside(projects_root), PREFERENCES_FILE)


def read_preferences(projects_root: str) -> dict | None:
    """The saved preferences, or None when none have ever been saved (or the file cannot be read)."""
    try:
        with open(_path(projects_root), encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        log.warning("could not read the saved preferences: %s", exc)
        return None
    if not isinstance(data, dict):
        return None
    return {k: data[k] if isinstance(data.get(k), dict) else {} for k in ("view", "new_projects")}


def update_preferences(projects_root: str, body: dict) -> dict:
    """Save what body names and return the result: "view" {key: text, or None to forget it} is merged key by key, so
    two open pages do not undo each other; "new_projects" replaces the last one; "reset" true clears everything first.
    ValueError on anything else."""
    view, new_projects = body.get("view", {}), body.get("new_projects")
    if not isinstance(view, dict) or not all(v is None or isinstance(v, str) for v in view.values()):
        raise ValueError("view must be an object of texts")
    if new_projects is not None and not isinstance(new_projects, dict):
        raise ValueError("new_projects must be an object")
    with _lock:
        # An emptied file stays, so a browser's older settings are not carried over again after a reset.
        data = (None if body.get("reset") else read_preferences(projects_root)) or {"view": {}, "new_projects": {}}
        merged = {**data["view"], **view}
        data["view"] = {k: v for k, v in merged.items() if v is not None}
        if new_projects is not None:
            data["new_projects"] = new_projects
        write_json_atomic(_path(projects_root), data, indent=1)
    return data


def new_project_settings(projects_root: str) -> dict:
    """The run and export settings a new project starts with; {} for the built-in ones."""
    return (read_preferences(projects_root) or {}).get("new_projects", {})


def page_script(projects_root: str) -> bytes:
    """The saved view preferences as a script for the page's head, so they are in place before anything draws; null
    when none were ever saved."""
    saved = read_preferences(projects_root)
    text = json.dumps(None if saved is None else saved["view"]).replace("<", "\\u003c")
    return f"<script>window.savedPreferences={text};</script>".encode()
