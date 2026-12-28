"""Personal preferences: one file beside the projects that outlives the server, and settings for new projects."""

import json
import os
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from open_point_stitch import preferences, project
from open_point_stitch.server import make_handler
from open_point_stitch.server_session import Session


@pytest.fixture(autouse=True)
def _own_user_folder(monkeypatch):
    monkeypatch.delenv("OPENPOINT_USER_DIR", raising=False)


@pytest.fixture
def serve(tmp_path):
    """serve() starts a server on tmp_path and returns its call(path, body); calling it again is a restart."""
    running = []

    def stop():
        while running:
            httpd = running.pop()
            httpd.shutdown()
            httpd.server_close()

    def start():
        stop()
        root = str(tmp_path)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Session(root, root, root)))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        running.append(httpd)

        def call(path, body=None):
            req = urllib.request.Request(
                f"http://127.0.0.1:{httpd.server_address[1]}{path}",
                data=None if body is None else json.dumps(body).encode(),
            )
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as exc:
                return exc.code, exc.read().decode()

        return call

    yield start
    stop()


def _in_page(call):
    text = call("/")[1]
    return json.loads(text.split("window.savedPreferences=", 1)[1].split(";</script>", 1)[0])


def test_preferences_are_in_the_page_after_a_restart(serve):
    call = serve()
    assert _in_page(call) is None, "nothing saved yet must read as null, so the browser's own are carried over"
    assert call("/api/preferences", {"view": {"openpoint_view_pointSize": "30", "x": "</script><b>"}})[0] == 200
    call = serve()
    assert _in_page(call) == {"openpoint_view_pointSize": "30", "x": "</script><b>"}


def test_changes_merge_and_null_forgets(tmp_path):
    root = str(tmp_path)
    preferences.update_preferences(root, {"view": {"a": "1", "b": "2"}})
    preferences.update_preferences(root, {"view": {"a": None, "c": "3"}})
    assert preferences.read_preferences(root)["view"] == {"b": "2", "c": "3"}
    assert os.listdir(tmp_path / ".openpointstitcher") == ["preferences.json"]
    assert project.list_projects(root) == [], "the user folder must not show up as a project"


def test_reset_clears_everything_but_is_not_a_first_visit(tmp_path):
    root = str(tmp_path)
    preferences.update_preferences(root, {"view": {"a": "1"}, "new_projects": {"threads": 3}})
    preferences.update_preferences(root, {"reset": True})
    assert preferences.read_preferences(root) == {"view": {}, "new_projects": {}}


def test_unusable_values_are_refused_and_change_nothing(serve, tmp_path):
    call = serve()
    call("/api/preferences", {"view": {"a": "1"}})
    for bad in ({"view": {"a": 2}}, {"view": []}, {"new_projects": "x"}):
        assert call("/api/preferences", bad)[0] == 400, bad
    assert preferences.read_preferences(str(tmp_path))["view"] == {"a": "1"}


def test_a_damaged_file_reads_as_none_saved(tmp_path):
    root = str(tmp_path)
    preferences.update_preferences(root, {"view": {"a": "1"}})
    (tmp_path / ".openpointstitcher" / "preferences.json").write_text("{")
    assert preferences.read_preferences(root) is None


def test_new_projects_start_with_the_chosen_settings(serve, tmp_path):
    call = serve()
    call("/api/projects", {"name": "before"})
    call("/api/preferences", {"new_projects": {"threads": 3, "level_tilt_deg": 5}})
    call("/api/projects", {"name": "after"})

    def settings(name):
        with open(project.project_file_path(str(tmp_path / name))) as fh:
            return json.load(fh).get("settings")

    assert settings("before") is None
    assert settings("after") == {"threads": 3, "level_tilt_deg": 5}
