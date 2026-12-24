"""Browser tests: Exporting from the Export menu and the run window."""

from __future__ import annotations

import json
import os
import pytest

from helpers import _open_settings, PROJECT_DIR, _goto, _menu_item, _pick_run, _press_run, _saved_settings


@pytest.mark.timeout(320)
def test_plan_view_export_from_the_export_menu_writes_a_dxf(page):
    """Export > Plan view (DXF) cuts the placed scans and writes a DXF and a picture into the project. The band is
    the Z clip when it is on."""
    _goto(page)
    assert "not built yet" not in page.locator("#menuExport").inner_text(), (
        "the Export menu still says the export is not built"
    )
    _menu_item(page, "mExportPlan")
    page.wait_for_function("() => /PLAN VIEW EXPORTED|PLAN EXPORT FAILED/.test($('out').value)", timeout=280_000)
    text = page.locator("#out").input_value()
    assert "PLAN VIEW EXPORTED" in text, text
    assert "1.0 to 1.6 m above the typical floor" in text, "with no Z clip the default band should be said"
    assert "doors and windows:" in text and "wall faces seen from one side only:" in text, text
    if PROJECT_DIR:
        # Exports go in exports/ with a time in the name; latest.json names the newest.
        exports = os.path.join(PROJECT_DIR, "exports")
        with open(os.path.join(exports, "latest.json")) as fh:
            latest = json.load(fh)
        dxf = os.path.join(exports, latest["plan_view_dxf"])
        assert latest["plan_view_dxf"].startswith("plan_view-"), latest
        with open(dxf, encoding="ascii") as fh:
            body = fh.read()
        assert "AC1009" in body and "WALLS" in body and "PLAN_CUT" not in body and body.rstrip().endswith("EOF"), (
            "the DXF is not a whole R12 file"
        )
        assert body.count("POLYLINE") >= 4, f"only {body.count('POLYLINE')} outline markers in the DXF"
        assert os.path.getsize(os.path.join(exports, latest["plan_view_png"])) > 2000
        assert not os.path.exists(os.path.join(PROJECT_DIR, "plan_view.dxf")), "an export landed at the top level"
    print("    " + [l for l in text.splitlines() if "PLAN VIEW EXPORTED" in l][0].strip())


@pytest.mark.timeout(320)
def test_floors_ceilings_and_walls_export_in_3d_from_the_run_window(page):
    """Run > Export floors, ceilings and walls in 3D writes a DXF whose surfaces are closed 3D polylines on layers by
    kind, and a picture, into exports/, and the log says what it holds. Read from the file written."""
    _goto(page)
    _pick_run(page, "surfaces_3d")
    _press_run(page)
    page.wait_for_function("() => /3D EXPORTED|3D EXPORT FAILED/.test($('out').value)", timeout=280_000)
    text = page.locator("#out").input_value()
    assert "3D EXPORTED" in text, text[-600:]
    line = [l for l in text.splitlines() if "3D EXPORTED" in l][-1]
    if PROJECT_DIR:
        exports = os.path.join(PROJECT_DIR, "exports")
        with open(os.path.join(exports, "latest.json")) as fh:
            latest = json.load(fh)
        assert latest["surfaces_3d_dxf"].startswith("surfaces_3d-"), latest
        with open(os.path.join(exports, latest["surfaces_3d_dxf"]), encoding="ascii") as fh:
            body = fh.read().splitlines()
        assert body[-1].strip() == "EOF" and "AC1009" in body, "the DXF is not a whole R12 file"
        layers = {body[k + 1].strip() for k in range(len(body) - 1) if body[k].strip() == "8"}
        assert {"FLOOR", "CEILING", "WALLS", "LABELS"} <= layers, layers
        flags = [body[k + 1].strip() for k in range(len(body) - 1) if body[k].strip() == "70"]
        assert flags.count("9") >= 10 and flags.count("32") >= 40, "too few closed 3D outlines in the DXF"
        heights = {round(float(body[k + 1]), 1) for k in range(len(body) - 1) if body[k].strip() == "30"}
        assert len(heights) > 5, f"the outlines are not 3D: heights {sorted(heights)[:10]}"
        assert os.path.getsize(os.path.join(exports, latest["surfaces_3d_png"])) > 2000
    print("    " + line.strip())


@pytest.mark.timeout(320)
def test_surfaces_export_as_flat_polygons_from_the_export_menu(page):
    """Export > Surfaces (OBJ): low / mid writes a low and a mid OBJ (each with its .mtl, a DXF of 3D faces and a
    picture) and a .json into exports/, and the log names both. Read from the files written."""
    _goto(page)
    page.locator('.menubtn[data-menu="menuExport"]').click()
    page.locator("#mExportSurfaces").click()
    page.wait_for_function("() => /SURFACES EXPORTED|SURFACES EXPORT FAILED/.test($('out').value)", timeout=280_000)
    text = page.locator("#out").input_value()
    assert "SURFACES EXPORTED" in text, text[-600:]
    line = [l for l in text.splitlines() if "SURFACES EXPORTED" in l][-1]
    if PROJECT_DIR:
        exports = os.path.join(PROJECT_DIR, "exports")
        with open(os.path.join(exports, "latest.json")) as fh:
            latest = json.load(fh)
        faces = {}
        for level in ("low", "mid"):
            name = latest[f"surfaces_{level}_obj"]
            assert name.startswith("surfaces-") and name.endswith(f"_{level}.obj"), latest
            with open(os.path.join(exports, name)) as fh:
                obj = fh.read().splitlines()
            assert obj[0] == f"mtllib {name[:-4]}.mtl" and os.path.exists(os.path.join(exports, name[:-4] + ".mtl"))
            faces[level] = sum(1 for l in obj if l.startswith("f "))
            assert any(l == "g WALLS" for l in obj) and any(l == "g FLOORS" for l in obj), (
                f"{level}: no walls or floors"
            )
            with open(os.path.join(exports, name[:-4] + ".dxf"), encoding="ascii") as fh:
                assert fh.read().count("3DFACE") == faces[level], f"{level}: the DXF and the OBJ disagree"
        assert 0 < faces["low"] < faces["mid"], faces
        with open(os.path.join(exports, latest["surfaces_low_obj"][: -len("_low.obj")] + ".json")) as fh:
            listed = json.load(fh)
        assert listed["found"]["points"] > 0 and len(listed["polygons"]["mid"]) > len(listed["polygons"]["low"])
    print("    " + line.strip())


def test_export_from_the_export_menu_saves_then_starts_the_export_and_reports_it(page):
    """Export > Merged points (.pts) saves, requests an export with the page's settings, and reports the finished file. The
    server's answer is faked; tests/backend/quick/test_export_job.py runs the real job."""
    _goto(page)
    sent = []
    page.route(
        "**/api/jobs",
        lambda route: (
            (sent.append(route.request.post_data_json), route.fulfill(json={"id": "fakeexport"}))
            if route.request.method == "POST"
            else route.continue_()
        ),
    )
    page.route(
        "**/api/jobs/fakeexport",
        lambda route: route.fulfill(
            json={
                "id": "fakeexport",
                "state": "done",
                "progress": None,
                "result": {
                    "points": 1234567,
                    "output_path": "/projects/qa/exports/merged-x.pts",
                    "skipped_no_placement": [],
                },
            }
        ),
    )
    page.locator('.menubtn[data-menu="menuExport"]').click()
    with page.expect_response(lambda r: r.url.endswith("/api/placement") and r.request.method == "POST"):
        page.locator("#mExport").click()
    page.wait_for_function("() => /EXPORTED|EXPORT FAILED/.test($('out').value)", timeout=30_000)
    out = page.locator("#out").input_value()
    assert "EXPORTED: 1,234,567 points -> /projects/qa/exports/merged-x.pts" in out, out[-400:]
    assert sent and sent[0]["kind"] == "export" and {"threads", "gpu", "remove_strays"} <= set(sent[0]), sent
    page.unroute("**/api/jobs")
    page.unroute("**/api/jobs/fakeexport")
    print(f"    saved, asked for {sent[0]}, reported the file")


def test_export_tightened_with_anchors_is_off_by_default_and_reaches_the_export(page):
    """Settings > Exporting > Tighten the export with my anchors: off by default, saved, and sent as refine with Export >
    Merged points; the export's per-anchor lines are reported. The server's answer is faked."""
    _goto(page)
    sent = []
    page.route(
        "**/api/jobs",
        lambda route: (
            (sent.append(route.request.post_data_json), route.fulfill(json={"id": "fakeexport"}))
            if route.request.method == "POST"
            else route.continue_()
        ),
    )
    page.route(
        "**/api/jobs/fakeexport",
        lambda route: route.fulfill(
            json={
                "id": "fakeexport",
                "state": "done",
                "progress": None,
                "result": {
                    "points": 1000,
                    "output_path": "/projects/qa/exports/merged-y.pts",
                    "skipped_no_placement": [],
                    "refine_log": [
                        {"scan": "nowhere", "against": "x", "icp_fitness": 0.42, "shift_mean_m": 0.03, "applied": True}
                    ],
                },
            }
        ),
    )
    _open_settings(page, "Export")
    assert not page.locator("#cbExportRefine").is_checked(), "tightening with links should be off by default"
    page.locator("#cbExportRefine").check()
    try:
        assert _saved_settings(page, export_refine=True).get("export_refine") is True, (
            "ticking did not reach the server"
        )
        page.keyboard.press("Escape")
        _menu_item(page, "mExport")
        page.wait_for_function("() => /EXPORTED|EXPORT FAILED/.test($('out').value)", timeout=30_000)
        assert sent and sent[-1].get("refine") is True, f"the export was not told to tighten with links: {sent}"
        assert "tightened with anchors: nowhere moved (fit 0.42" in page.locator("#out").input_value()
    finally:
        page.unroute("**/api/jobs")
        page.unroute("**/api/jobs/fakeexport")
        _open_settings(page, "Export")
        page.locator("#cbExportRefine").uncheck()
        assert _saved_settings(page, export_refine=False).get("export_refine") is False, "the setting was not put back"
        page.keyboard.press("Escape")
    print(f"    off by default, ticking saved and sent refine={sent[-1].get('refine')}, link line reported, put back")
