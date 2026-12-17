"""project.py: project folders, imports and uploads, and removing a scan from a project and putting it back."""
from __future__ import annotations

import json
import os
import tempfile

from open_point_stitch import project as pj  # noqa: E402


# --- project folders, imports and uploads --------------------------------------------------------------------------


def _make_pts(path: str, n: int = 3) -> None:
    with open(path, "w") as fh:
        fh.write(f"{n}\n")
        for i in range(n):
            fh.write(f"{i}.0 {i}.0 0.0 -1 200 200 200\n")


def test_sanitize_rejects_traversal_and_empty():
    for bad in ("", "   ", "../evil", "/etc/passwd", "a" * 65, "..", "."):
        try:
            pj.sanitize_project_name(bad)
            raise AssertionError(f"expected {bad!r} to be rejected")
        except pj.InvalidProjectName:
            pass


def test_sanitize_accepts_ordinary_names():
    assert pj.sanitize_project_name("  My Venue  ") == "My Venue"
    assert pj.sanitize_project_name("theatre_2026-09") == "theatre_2026-09"


def test_create_project_makes_scans_raw_and_empty_file():
    with tempfile.TemporaryDirectory() as root:
        pdir = pj.create_project(root, "My Venue")
        assert os.path.isdir(pj.scans_raw_dir(pdir))
        with open(pj.project_file_path(pdir)) as fh:
            data = json.load(fh)
        assert data["schema"] == "open_point_stitch.placement.v1"
        assert data["scans"] == []
        assert data["exclusions"] == []


def test_create_project_twice_refuses():
    with tempfile.TemporaryDirectory() as root:
        pj.create_project(root, "My Venue")
        try:
            pj.create_project(root, "My Venue")
            raise AssertionError("expected FileExistsError on the second create")
        except FileExistsError:
            pass


def test_import_copies_without_touching_source():
    with tempfile.TemporaryDirectory() as root:
        source = os.path.join(root, "scans")
        os.makedirs(source)
        _make_pts(os.path.join(source, "Point Cloud A.pts"))
        _make_pts(os.path.join(source, "Point Cloud B.pts"))

        pdir = pj.create_project(root, "Venue")
        imported = pj.import_scans(source, pdir)

        assert sorted(imported) == ["Point Cloud A", "Point Cloud B"]
        raw = pj.scans_raw_dir(pdir)
        assert os.path.exists(os.path.join(raw, "Point Cloud A.pts"))
        assert os.path.exists(os.path.join(raw, "Point Cloud B.pts"))
        # the source files are untouched - still there, still readable
        assert os.path.exists(os.path.join(source, "Point Cloud A.pts"))
        assert os.path.exists(os.path.join(source, "Point Cloud B.pts"))


def test_import_can_be_scoped_to_names():
    with tempfile.TemporaryDirectory() as root:
        source = os.path.join(root, "scans")
        os.makedirs(source)
        _make_pts(os.path.join(source, "A.pts"))
        _make_pts(os.path.join(source, "B.pts"))

        pdir = pj.create_project(root, "Venue")
        imported = pj.import_scans(source, pdir, names=["A"])

        assert imported == ["A"]
        raw = pj.scans_raw_dir(pdir)
        assert os.path.exists(os.path.join(raw, "A.pts"))
        assert not os.path.exists(os.path.join(raw, "B.pts"))


def test_list_projects_reports_scan_and_placed_counts():
    with tempfile.TemporaryDirectory() as root:
        source = os.path.join(root, "scans")
        os.makedirs(source)
        _make_pts(os.path.join(source, "A.pts"))

        pdir = pj.create_project(root, "Venue")
        pj.import_scans(source, pdir)
        with open(pj.project_file_path(pdir), "w") as fh:
            json.dump({"schema": "open_point_stitch.placement.v1",
                      "scans": [{"name": "A"}], "anchors": []}, fh)

        listed = pj.list_projects(root)
        assert len(listed) == 1
        assert listed[0]["name"] == "Venue"
        assert listed[0]["n_scans_raw"] == 1
        assert listed[0]["n_placed"] == 1


def test_list_projects_on_missing_root_is_empty_not_an_error():
    assert pj.list_projects("/does/not/exist/anywhere") == []


def test_list_import_source_reports_point_counts():
    with tempfile.TemporaryDirectory() as root:
        source = os.path.join(root, "scans")
        os.makedirs(source)
        _make_pts(os.path.join(source, "A.pts"), n=7)

        listed = pj.list_import_source(source)
        assert listed == [{"name": "A", "points": 7}]


def test_list_import_source_counts_past_a_leading_geodata_line():
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, "G.pts"), "w") as fh:
            fh.write(';{"GeoData":{"Lat":45.0,"Lon":-93.1}}\n2\n0 0 0\n1 1 1\n')
        assert pj.list_import_source(root) == [{"name": "G", "points": 2}]


def test_a_project_with_no_scans_says_so_and_stays_closed():
    """The page offers its import pane on this answer, so it must be told apart from a missing project."""
    from open_point_stitch.server import ProjectHasNoScans, Session
    with tempfile.TemporaryDirectory() as root:
        pj.create_project(root, "empty")
        s = Session(root, root, root)
        try:
            s.open_project("empty")
        except ProjectHasNoScans:
            pass
        else:
            raise AssertionError("an empty project opened")
        assert s.app is None and s.active_project is None
        try:
            s.open_project("missing")
        except ProjectHasNoScans:
            raise AssertionError("a missing project was reported as an empty one") from None
        except FileNotFoundError:
            pass


def test_a_missing_file_while_loading_a_project_with_scans_is_not_called_empty():
    from open_point_stitch import server
    with tempfile.TemporaryDirectory() as root:
        pdir = pj.create_project(root, "has_scans")
        _make_pts(os.path.join(pj.scans_raw_dir(pdir), "A.pts"))
        s = server.Session(root, root, root)
        real_app = server.App

        def broken_app(*args, **kwargs):
            raise FileNotFoundError("some cache file")
        server.App = broken_app
        try:
            s.open_project("has_scans")
        except server.ProjectHasNoScans:
            raise AssertionError("a project with scans was reported as having none") from None
        except FileNotFoundError as exc:
            assert "some cache file" in str(exc), exc
        else:
            raise AssertionError("the load error was swallowed")
        finally:
            server.App = real_app


def test_migrate_project_layout_moves_flat_backups_reports_and_exports():
    """An old-layout project's loose files move into their subfolders; nothing is deleted, and files of no known shape
    are left alone."""
    with tempfile.TemporaryDirectory() as root:
        pdir = pj.create_project(root, "Venue")
        flat = {
            "placement.backup-20260930T010000.000Z.json": "backups",
            "align_auto_pairs-20260930T010000.000Z.json": "reports",
            "align_anchors_pairs-20260930T010000.000Z.json": "reports",
            "merged.pts": "exports",
            "plan_view.dxf": "exports",
            "plan_view.png": "exports",
        }
        for name in flat:
            with open(os.path.join(pdir, name), "w") as fh:
                fh.write("x")
        with open(os.path.join(pdir, "placement.json"), "w") as fh:
            fh.write("{}")  # the live file - must NOT be moved anywhere

        moved = pj.migrate_project_layout(pdir)
        assert moved == {"backups": 1, "reports": 2, "exports": 3}

        for name, kind in flat.items():
            dest_dir = {"backups": pj.backups_dir, "reports": pj.reports_dir,
                       "exports": pj.exports_dir}[kind](pdir)
            assert os.path.isfile(os.path.join(dest_dir, name)), f"{name} not moved to {kind}/"
            assert not os.path.isfile(os.path.join(pdir, name)), f"{name} still sitting flat"
        assert os.path.isfile(pj.project_file_path(pdir)), "placement.json must stay at the project root"


def test_migrate_project_layout_is_idempotent_and_never_overwrites():
    with tempfile.TemporaryDirectory() as root:
        pdir = pj.create_project(root, "Venue")
        name = "placement.backup-20260930T010000.000Z.json"
        with open(os.path.join(pdir, name), "w") as fh:
            fh.write("first")

        pj.migrate_project_layout(pdir)
        # A second file lands flat under the same name after the first migrated -
        # migration must not clobber what is already in backups/.
        with open(os.path.join(pdir, name), "w") as fh:
            fh.write("second")
        moved = pj.migrate_project_layout(pdir)

        assert moved == {"backups": 0, "reports": 0, "exports": 0}
        with open(os.path.join(pj.backups_dir(pdir), name)) as fh:
            assert fh.read() == "first"
        with open(os.path.join(pdir, name)) as fh:
            assert fh.read() == "second"  # left flat, not silently lost


def test_migrate_project_layout_on_missing_project_is_a_noop():
    assert pj.migrate_project_layout("/does/not/exist/anywhere") == {
        "backups": 0, "reports": 0, "exports": 0}


def test_reopening_the_open_project_keeps_it_loaded_until_a_scan_file_changes():
    from open_point_stitch.server import Session
    # A preview cache write can land as the folder is removed; removing it is not what this tests.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        pdir = pj.create_project(root, "p")
        raw = pj.scans_raw_dir(pdir)
        _make_pts(os.path.join(raw, "a.pts"))
        s = Session(root, root, root)
        try:
            s.open_project("p")
            first = s.app
            first.wait_for_all()
            s.open_project("p")
            assert s.app is first, "re-opening the open project rebuilt it"
            _make_pts(os.path.join(raw, "a.pts"), n=5)          # a different file: size changes
            s.open_project("p")
            assert s.app is not first, "a changed scan file was not picked up on re-open"
        finally:
            if s.app is not None:
                s.app.wait_for_all()                            # no build may outlive the temporary folder
                s.app.shutdown()


def test_opening_reads_saved_previews_without_a_worker_and_makes_no_saved_version():
    from open_point_stitch.server import Session
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        pdir = pj.create_project(root, "p")
        _make_pts(os.path.join(pj.scans_raw_dir(pdir), "a.pts"))
        backups = pj.backups_dir(pdir)
        n_saved = lambda: len(os.listdir(backups)) if os.path.isdir(backups) else 0
        s = Session(root, root, root)
        s.open_project("p")
        s.app.wait_for_all()
        assert s.app.build_cached == {"a": False}, s.app.build_cached
        s.app.shutdown()
        before = n_saved()
        s2 = Session(root, root, root)                           # a restart: nothing loaded
        try:
            s2.open_project("p")
            s2.app.wait_for_all()
            assert s2.app.build_cached == {"a": True}, s2.app.build_cached
            assert not s2.app._preview_pool.workers(), "a saved preview started a worker process"
            assert "a" not in s2.app.quick_bbox, "the rough box ran although the saved preview was valid"
            s2.open_project("p")
            assert n_saved() == before, "opening made a saved version"
        finally:
            s2.app.wait_for_all()
            s2.app.shutdown()


def _pts_bytes(n: int = 4) -> bytes:
    return (f"{n}\n" + "".join(f"{i}.5 {i}.25 1.0 -1 10 20 30\n" for i in range(n))).encode()


def test_an_uploaded_scan_is_copied_byte_for_byte_and_counted():
    # A scan from anywhere on the computer, sent by the page.
    import io
    with tempfile.TemporaryDirectory() as root:
        pdir = pj.create_project(root, "Venue")
        body = _pts_bytes(4)
        got = pj.import_upload(pdir, "Lobby.pts", io.BytesIO(body), len(body))
        assert got == {"name": "Lobby", "file": "Lobby.pts", "points": 4, "bytes": len(body)}, got
        with open(os.path.join(pj.scans_raw_dir(pdir), "Lobby.pts"), "rb") as fh:
            assert fh.read() == body, "the copy is not byte for byte"
        assert os.listdir(os.path.join(pdir, pj.INCOMING_DIRNAME)) == [], "a half-received file was left behind"


def test_a_duplicate_upload_is_refused_and_keep_both_uses_a_new_name():
    import io
    with tempfile.TemporaryDirectory() as root:
        pdir = pj.create_project(root, "Venue")
        first, second = _pts_bytes(4), _pts_bytes(6)
        pj.import_upload(pdir, "Lobby.pts", io.BytesIO(first), len(first))
        try:
            pj.import_upload(pdir, "Lobby.pts", io.BytesIO(second), len(second))
            raise AssertionError("a second Lobby.pts was accepted")
        except pj.DuplicateScan as exc:
            assert exc.suggested == "Lobby (2).pts" and "already has a scan" in str(exc), (exc.suggested, str(exc))
        with open(os.path.join(pj.scans_raw_dir(pdir), "Lobby.pts"), "rb") as fh:
            assert fh.read() == first, "the scan already there was overwritten"
        got = pj.import_upload(pdir, "Lobby.pts", io.BytesIO(second), len(second), keep_both=True)
        assert got["file"] == "Lobby (2).pts" and got["points"] == 6, got


def test_an_unreadable_or_misnamed_upload_leaves_nothing_behind():
    import io
    with tempfile.TemporaryDirectory() as root:
        pdir = pj.create_project(root, "Venue")
        for name, body in (("Broken.pts", b"this is not a scan\nat all\n"), ("notes.txt", _pts_bytes(3)),
                           ("../escape.pts", b"")):
            try:
                pj.import_upload(pdir, name, io.BytesIO(body), len(body))
                raise AssertionError(f"{name!r} was accepted")
            except ValueError as exc:
                assert not isinstance(exc, pj.DuplicateScan), exc
        raw = pj.scans_raw_dir(pdir)
        assert os.listdir(raw) == [], os.listdir(raw)
        incoming = os.path.join(pdir, pj.INCOMING_DIRNAME)
        assert not os.path.isdir(incoming) or os.listdir(incoming) == [], os.listdir(incoming)


def test_importing_from_the_folder_never_overwrites_a_scan_already_there():
    with tempfile.TemporaryDirectory() as root:
        source = os.path.join(root, "scans")
        os.makedirs(source)
        _make_pts(os.path.join(source, "A.pts"), n=3)
        pdir = pj.create_project(root, "Venue")
        pj.import_scans(source, pdir)
        _make_pts(os.path.join(source, "A.pts"), n=7)          # the source changed since
        skipped: list = []
        assert pj.import_scans(source, pdir, skipped=skipped) == [] and skipped == ["A"], skipped
        with open(os.path.join(pj.scans_raw_dir(pdir), "A.pts")) as fh:
            assert fh.readline().strip() == "3", "the project's own copy was overwritten"


# --- removing a scan from a project, and putting it back ------------------------------------------------------------


def _member(scan):
    return {"scan": scan, "points": [], "centroid": [0.0, 0.0, 1.0], "extent": [0.1, 0.1, 0.1], "n_points": 1}


def _placement_naming_a():
    """A placement where scan "a" appears in every place a scan name can."""
    return {
        "schema": "open_point_stitch.placement.v1",
        "scans": [{"name": n, "x_m": i, "y_m": 0.0, "yaw_deg": 0.0, "reprocessed_with": ["ex-" + n]}
                  for i, n in enumerate("abc")],
        "anchors": [{"id": "ab", "label": "", "members": [_member("a"), _member("b")]},
                    {"id": "abc", "label": "door", "members": [_member("a"), _member("b"), _member("c")]},
                    {"id": "bc", "label": "", "members": [_member("b"), _member("c")]}],
        "exclusions": [{"id": "ex-a", "scan": "a", "centroid": [0, 0, 0]}, {"id": "ex-b", "scan": "b", "centroid": [0, 0, 0]}],
        "stairs": [{"id": "st-a", "scan": "a"}],
        "landmarks": [{"id": "lm-a", "scan": "a", "name": "boiler"}],
        "labels": [{"id": "lb-a", "scan": "a", "cls": "wall"}],
        "measurements": [{"id": "m-ab", "a": {"scan": "a"}, "b": {"scan": "b"}, "site_m": 3.0},
                         {"id": "m-bc", "a": {"scan": "b"}, "b": {"scan": "c"}, "site_m": 2.0}],
        "excluded_pairs": [["a", "c"], ["b", "c"]],
        "pins": [{"a": "a", "a_xy": [0, 0], "b": "b", "b_xy": [1, 1]}],
        "as_imported": {n: {"x_m": 0.0} for n in "abc"},
        "reference_scan": "a",
        "last_align_pairs": [{"source_name": "a", "target_name": "b"}, {"source_name": "b", "target_name": "c"}],
        "settings": {"gpu": True},
    }


def _sorted_view(data):
    """The placement with every list in a fixed order, so a round trip can be compared whatever order it re-adds in."""
    key = lambda e: json.dumps(e, sort_keys=True)  # noqa: E731
    out = {}
    for k, v in data.items():
        if isinstance(v, list):
            v = sorted(({**e, "members": sorted(e["members"], key=key)} if isinstance(e, dict) and "members" in e else
                        sorted(e) if isinstance(e, list) else e for e in v), key=key)
        out[k] = v
    return out


def test_taking_a_scan_out_removes_every_mention_and_keeps_links_that_still_join_two():
    data = _placement_naming_a()
    removed = pj.take_scan_out(data, "a")
    assert [s["name"] for s in data["scans"]] == ["b", "c"]
    assert {a["id"]: [m["scan"] for m in a["members"]] for a in data["anchors"]} == {"abc": ["b", "c"], "bc": ["b", "c"]}
    for key in ("exclusions", "stairs", "landmarks", "labels"):
        assert all(e["scan"] != "a" for e in data[key]), key
    assert [m["id"] for m in data["measurements"]] == ["m-bc"]
    assert data["excluded_pairs"] == [["b", "c"]] and data["pins"] == []
    assert "a" not in data["as_imported"] and "reference_scan" not in data
    assert data["last_align_pairs"] == [{"source_name": "b", "target_name": "c"}]
    assert data["settings"] == {"gpu": True}
    assert pj.describe_removal(removed) == {
        "placed": True, "links": 2, "links_dropped": 1, "exclusions": 1, "stairs": 1, "landmarks": 1, "labels": 1,
        "measurements": 1, "excluded_pairs": 1, "reference": True}


def test_putting_a_scan_back_restores_what_came_out_except_the_last_runs_pair_table():
    original = _placement_naming_a()
    data = _placement_naming_a()
    removed = pj.take_scan_out(data, "a")
    pj.put_scan_back(data, "a", json.loads(json.dumps(removed)), present={"a", "b", "c"})
    original["last_align_pairs"] = [{"source_name": "b", "target_name": "c"}]     # a run record, not put back
    assert _sorted_view(data) == _sorted_view(original)


def test_putting_back_skips_links_and_measurements_to_a_scan_that_has_gone_since():
    data = _placement_naming_a()
    removed = pj.take_scan_out(data, "a")
    pj.take_scan_out(data, "b")
    pj.put_scan_back(data, "a", removed, present={"a", "c"})
    assert {a["id"]: sorted(m["scan"] for m in a["members"]) for a in data["anchors"]} == {"abc": ["a", "c"]}
    assert data["measurements"] == [] and data["excluded_pairs"] == [["a", "c"]] and data["pins"] == []
    assert data["reference_scan"] == "a"


def test_a_removed_scan_file_is_moved_never_deleted_and_comes_back_under_its_own_name():
    with tempfile.TemporaryDirectory() as root:
        pdir = pj.create_project(root, "p")
        raw = pj.scans_raw_dir(pdir)
        _make_pts(os.path.join(raw, "kitchen.pts"), n=4)
        with open(os.path.join(raw, "kitchen.pts"), "rb") as fh:
            body = fh.read()
        for bad in ("../kitchen", "kitchen.pts", "nope", ""):
            try:
                pj.move_scan_out(pdir, bad)
                raise AssertionError(f"{bad!r} was taken out")
            except KeyError:
                pass
        src, dest = pj.move_scan_out(pdir, "kitchen")
        assert not os.path.exists(src) and os.path.dirname(dest) == pj.removed_scans_dir(pdir)
        pj.write_removal_note(dest, "kitchen", "kitchen.pts", {"scans": [{"name": "kitchen"}]}, None)
        # The same name removed a second time sits beside the first, never over it.
        _make_pts(os.path.join(raw, "kitchen.pts"), n=2)
        _src2, dest2 = pj.move_scan_out(pdir, "kitchen")
        assert os.path.basename(dest2) == "kitchen (2).pts"
        pj.write_removal_note(dest2, "kitchen", "kitchen.pts", {}, None)
        listed = pj.list_removed_scans(pdir)
        assert {r["file"] for r in listed} == {"kitchen.pts", "kitchen (2).pts"}
        assert {r["name"] for r in listed} == {"kitchen"}
        for bad in ("../scans-raw/x.pts", "kitchen.pts.json", "missing.pts"):
            try:
                pj.move_scan_back(pdir, bad)
                raise AssertionError(f"{bad!r} was put back")
            except KeyError:
                pass
        name, removed, note = pj.move_scan_back(pdir, "kitchen.pts")
        assert name == "kitchen" and removed == {"scans": [{"name": "kitchen"}]}
        with open(os.path.join(raw, "kitchen.pts"), "rb") as fh:
            assert fh.read() == body
        # The second copy cannot come back while one called kitchen is in the project.
        try:
            pj.move_scan_back(pdir, "kitchen (2).pts")
            raise AssertionError("put back over a scan already there")
        except pj.DuplicateScan:
            pass
        assert [r["taken"] for r in pj.list_removed_scans(pdir)] == [True]


def _project_with_two_scans(root):
    pdir = pj.create_project(root, "p")
    for n in "ab":
        _make_pts(os.path.join(pj.scans_raw_dir(pdir), n + ".pts"), n=4)
    data = _placement_naming_a()
    data["scans"] = [s for s in data["scans"] if s["name"] != "c"]
    for key in ("anchors", "measurements", "excluded_pairs", "last_align_pairs"):
        data[key] = []
    data["anchors"] = [{"id": "ab", "label": "", "members": [_member("a"), _member("b")]}]
    with open(pj.project_file_path(pdir), "w") as fh:
        json.dump(data, fh)
    return pdir


def test_removing_a_scan_from_the_open_project_saves_a_version_first_and_restoring_undoes_it():
    from open_point_stitch.server import Session
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        pdir = _project_with_two_scans(root)
        with open(pj.project_file_path(pdir)) as fh:
            before = json.load(fh)
        s = Session(root, root, root)
        try:
            s.open_project("p")
            s.app.wait_for_all()
            dry = s.remove_scan("a", dry_run=True)
            assert dry["n_left"] == 1 and dry["summary"]["links"] == 1
            assert os.path.exists(os.path.join(pj.scans_raw_dir(pdir), "a.pts")), "a dry run moved the file"
            try:
                s.remove_scan("nope")
                raise AssertionError("an unknown scan was removed")
            except KeyError:
                pass
            got = s.remove_scan("a")
            assert got["n_left"] == 1 and got["summary"]["links_dropped"] == 1
            assert sorted(os.listdir(pj.removed_scans_dir(pdir))) == ["a.pts", "a.pts.json"]
            with open(pj.project_file_path(pdir)) as fh:
                after = json.load(fh)
            assert [x["name"] for x in after["scans"]] == ["b"] and after["anchors"] == []
            # The version saved just before holds the scan, and the note names it, so a tidy keeps it.
            with open(os.path.join(pj.backups_dir(pdir), got["saved_version"])) as fh:
                assert [x["name"] for x in json.load(fh)["scans"]] == ["a", "b"]
            assert got["saved_version"] in pj.referenced_ids(pdir, golden_dir=root)
            s.open_project("p")                                    # what the page does next
            s.app.wait_for_all()
            assert [m["name"] for m in s.app.scan_meta] == ["b"]
            s.restore_scan("p", "a.pts")
            assert os.listdir(pj.removed_scans_dir(pdir)) == []
            with open(pj.project_file_path(pdir)) as fh:
                back = json.load(fh)
            for key in ("scans", "anchors", "exclusions", "as_imported", "reference_scan"):
                assert _sorted_view({key: back[key]}) == _sorted_view({key: before[key]}), key
        finally:
            if s.app is not None:
                s.app.wait_for_all()
                s.app.shutdown()


def test_removing_is_refused_while_a_job_runs_and_the_last_scan_closes_the_project():
    from open_point_stitch.server import Session
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        pdir = _project_with_two_scans(root)
        s = Session(root, root, root)
        try:
            s.open_project("p")
            s.app.wait_for_all()
            app = s.app
            app.jobs.any_running = lambda: True
            for attempt in (lambda: s.remove_scan("a"), lambda: s.restore_scan("p", "a.pts")):
                try:
                    attempt()
                    raise AssertionError("not refused while a job runs")
                except RuntimeError:
                    pass
            assert sorted(os.listdir(pj.scans_raw_dir(pdir))) == ["a.pts", "b.pts"]
            app.jobs.any_running = lambda: False
            s.remove_scan("a")
            s.remove_scan("b")
            assert s.app is None and s.active_project is None
            app.wait_for_all()
            assert pj.list_projects(root)[0]["n_scans_raw"] == 0
            try:
                s.open_project("p")
                raise AssertionError("an emptied project opened")
            except FileNotFoundError:
                pass
            s.restore_scan("p", "b.pts")                          # works with the project closed
            s.open_project("p")
            s.app.wait_for_all()
            assert [m["name"] for m in s.app.scan_meta] == ["b"]
        finally:
            if s.app is not None:
                s.app.wait_for_all()
                s.app.shutdown()


def test_the_remove_and_restore_routes():
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer
    from open_point_stitch.server import Session, make_handler
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        _project_with_two_scans(root)
        s = Session(root, root, root)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(s))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"

        def call(path, body=None):
            req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                         method="GET" if body is None else "POST")
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.load(r)
            except urllib.error.HTTPError as exc:
                return exc.code, json.load(exc)
        try:
            assert call("/api/scans/a/remove", {})[0] == 409            # nothing open
            assert call("/api/projects/p/open", {})[0] == 200
            s.app.wait_for_all()
            assert call("/api/scans/nope/remove", {})[0] == 404
            code, got = call("/api/scans/a/remove", {"dry_run": True})
            assert code == 200 and got["dry_run"] and got["summary"]["placed"]
            code, got = call("/api/scans/a/remove", {})
            assert code == 200 and got["removed_file"] == "a.pts" and got["n_left"] == 1
            code, got = call("/api/projects/p/removed-scans")
            assert code == 200 and [r["name"] for r in got["removed"]] == ["a"]
            assert call("/api/projects/p/removed-scans/..%2Fscans-raw%2Fb.pts/restore", {})[0] == 404
            assert call("/api/projects/nope/removed-scans/a.pts/restore", {})[0] == 404
            code, got = call("/api/projects/p/removed-scans/a.pts/restore", {})
            assert code == 200 and got["name"] == "a"
            assert call("/api/projects/p/removed-scans")[1]["removed"] == []
        finally:
            httpd.shutdown()
            httpd.server_close()
            if s.app is not None:
                s.app.wait_for_all()
                s.app.shutdown()
