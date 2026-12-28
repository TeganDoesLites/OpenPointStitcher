"""The pick-your-own test menu (qa pick): its areas cover every test file, a picked run never reads as a full check, and
stitch.sh shows the areas tests/suites.toml defines and passes on the ones asked for."""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest
import qa
import qa_layers
from folders import ROOT

AREAS = qa_layers.suites_toml()["area"]


def _test_files() -> dict[str, list]:
    found = {}
    for folder in ("tests/backend/quick", "tests/browser"):
        names = os.listdir(os.path.join(ROOT, folder))
        found |= {f"{folder}/{n}": [] for n in names if n.startswith("test_") and n.endswith(".py")}
    return found


def test_picking_every_area_reaches_every_quick_and_browser_file():
    files = _test_files()
    assert set(qa_layers.in_areas(files, list(AREAS), AREAS)) == set(files)
    empty = [a for a in AREAS if a != "other" and not qa_layers.in_areas(files, [a], AREAS)]
    assert not empty, f"areas in tests/suites.toml that match no test file: {empty}"


def test_an_area_runs_its_own_files_and_a_file_no_area_names_is_in_other():
    files = {"tests/backend/quick/test_exclusions.py": [], "tests/backend/quick/test_brand_new.py": []}
    assert list(qa_layers.in_areas(files, ["cleaning"], AREAS)) == ["tests/backend/quick/test_exclusions.py"]
    assert list(qa_layers.in_areas(files, ["other"], AREAS)) == ["tests/backend/quick/test_brand_new.py"]


@pytest.mark.parametrize("ok", [True, False])
def test_a_picked_run_never_reads_as_a_full_check(ok):
    c = qa.Check("tests/backend/quick/test_x.py", "quick")
    c.ok = ok
    ran = {"quick": True, "medium": True, "slow": False}
    text, code = qa.verdict([c], ran, ["only the tests picked for doors ran"], 1)
    assert "only the tests picked for doors ran" in text and "QA PASSED" not in text, text
    assert ("NOT A FULL CHECK" if ok else "not a full check") in text and code == (0 if ok else 1), text


@pytest.fixture
def launcher(tmp_path):
    """Runs a copy of stitch.sh with a stand-in docker that only prints what it was asked to run."""
    if not os.path.exists(os.path.join(ROOT, "stitch.sh")):
        pytest.skip("stitch.sh is not in this image (working-tree QA mounts it)")
    for name in ("stitch.sh", "open_point_stitch/__init__.py", "tests/suites.toml"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(os.path.join(ROOT, name), tmp_path / name)
    for name in (
        "Dockerfile",
        "Dockerfile.qa",
        "requirements-lock.txt",
        "requirements-dev.txt",
        "docker-entrypoint.sh",
    ):
        (tmp_path / name).write_text("")
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text('#!/bin/sh\necho "docker $*"\n')
    docker.chmod(0o755)

    def run(*words: str) -> tuple[int, str]:
        env = dict(os.environ, PATH=f"{docker.parent}:{os.environ['PATH']}")
        cmd = ["bash", str(tmp_path / "stitch.sh"), "qa", "pick", *words]
        got = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        return got.returncode, got.stdout + got.stderr

    return run


def test_the_launcher_lists_the_areas_and_passes_on_the_picked_ones(launcher):
    code, menu = launcher()
    assert code == 0 and "docker" not in menu and "not a full check" in menu, menu
    assert all(f" {name} " in menu and spec["about"] in menu for name, spec in AREAS.items()), menu

    code, out = launcher("cleaning,3", "Doors", "-KeepGoing")  # a name, a menu number, and that area again by name
    assert code == 0 and out.rstrip().endswith("tools/qa.py --areas cleaning,doors --keep-going"), out

    code, out = launcher("cleaning", "nosuch")
    assert code == 2 and "no test area 'nosuch'" in out and "docker" not in out, out
