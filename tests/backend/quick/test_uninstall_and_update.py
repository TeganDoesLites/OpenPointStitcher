"""uninstall.ps1 / uninstall.sh and the launchers' `update`, run against a stand-in `docker` that only writes down what
it was asked. The Windows scripts run too where PowerShell is installed. Docker itself is never touched."""

from __future__ import annotations

import os
import shutil
import subprocess

import dupscan
import pytest

POWERSHELL = shutil.which("pwsh")
SHELLS = [
    pytest.param("sh", id="linux"),
    pytest.param("ps1", id="windows", marks=pytest.mark.skipif(not POWERSHELL, reason="PowerShell is not installed")),
]
OURS = "c1|open-point-workspace|open-point-stitcher:1.0\nc2|tool-workspace-1|open-point-stitcher:1.0\n"
OTHERS = "c8|database|postgres:16\nc9|my-open-point-workspace-notes|notes:1\n"
IMAGES = "open-point-stitcher:1.0|9GB\nopen-point-stitcher-qa:1.0|10GB\npostgres:16|400MB\n"
FAKE_DOCKER = """#!/bin/sh
echo "$*" >> "$FAKE_LOG"
case "$1" in
  ps) [ -z "$FAKE_DOWN" ] || { echo "cannot connect" >&2; exit 1; }; printf '%s' "$FAKE_PS" ;;
  images) printf '%s' "$FAKE_IMAGES" ;;
  rm) [ -z "$FAKE_RM_FAILS" ] || { echo "in use" >&2; exit 1; } ;;
  build) [ -z "$FAKE_BUILD_FAILS" ] || { echo "no space" >&2; exit 1; } ;;
esac
"""


def _script(name: str) -> str:
    path = os.path.join(dupscan.ROOT, name)
    if not os.path.exists(path):
        pytest.skip(f"{name} is not in this image (working-tree QA mounts it)")
    return path


@pytest.fixture
def tool(tmp_path):
    """A pretend tool folder with a project, a scan and an output, and stand-in docker and winget on the PATH."""
    root, fake = tmp_path / "tool folder", tmp_path / "bin"
    fake.mkdir()
    for name in ("projects/Venue", "scans", "out"):
        (root / name).mkdir(parents=True)
        (root / name / "keep.pts").write_text("1 2 3\n")
    for name, text in (("docker", FAKE_DOCKER), ("winget", '#!/bin/sh\necho "winget $*" >> "$FAKE_LOG"\n')):
        (fake / name).write_text(text)
        (fake / name).chmod(0o755)
    return root


def _run(root, script, args=(), answers="", **env):
    """(exit code, output, what docker and winget were asked) for one script copied into the pretend folder."""
    if not (root / script).exists():
        shutil.copy(_script(script), root / script)
    log = root.parent / "asked.txt"
    log.write_text("")
    shell = ["bash"] if script.endswith(".sh") else [POWERSHELL, "-NoProfile", "-File"]
    full = {**os.environ, "PATH": f"{root.parent / 'bin'}{os.pathsep}{os.environ['PATH']}", "FAKE_LOG": str(log)}
    full |= {"FAKE_PS": OURS + OTHERS, "FAKE_IMAGES": IMAGES, **env}
    done = subprocess.run(
        [*shell, str(root / script), *args], input=answers, env=full, capture_output=True, text=True, timeout=120
    )
    return done.returncode, done.stdout + done.stderr, log.read_text().splitlines()


def _files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*.pts"))


def _changes(asked):
    return [a for a in asked if not a.startswith(("ps ", "images "))]


@pytest.mark.parametrize("kind", SHELLS)
@pytest.mark.parametrize("answers", ["", "\n\n\n\n", "no\n\n\n\n"], ids=["no-keyboard", "enter", "no"])
def test_uninstall_changes_nothing_unless_told_to(tool, kind, answers):
    before = _files(tool)
    code, said, asked = _run(tool, f"uninstall.{kind}", answers=answers)
    assert code == 0 and _changes(asked) == [], said
    assert _files(tool) == before, said


@pytest.mark.parametrize("kind", SHELLS)
def test_uninstall_yes_then_enter_removes_only_the_tools_containers(tool, kind):
    before = _files(tool)
    code, said, asked = _run(tool, f"uninstall.{kind}", answers="y\n\n\n\n")
    assert code == 0 and _changes(asked) == ["rm -f c1", "rm -f c2"], said
    assert _files(tool) == before and "database" not in said, said


@pytest.mark.parametrize("kind", SHELLS)
def test_uninstall_removes_only_the_tools_images_when_asked(tool, kind):
    _, said, asked = _run(tool, f"uninstall.{kind}", answers="y\ny\n\n\n")
    assert _changes(asked)[2:] == ["rmi open-point-stitcher:1.0", "rmi open-point-stitcher-qa:1.0"], said
    assert len(_files(tool)) == 3, said


@pytest.mark.parametrize("kind", SHELLS)
def test_uninstall_needs_the_exact_words_to_delete_files_and_never_follows_a_link(tool, kind):
    elsewhere = tool.parent / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "original.pts").write_text("1 2 3\n")
    shutil.rmtree(tool / "scans")
    (tool / "scans").symlink_to(elsewhere)
    (tool / "projects" / "linked").symlink_to(elsewhere)
    _run(tool, f"uninstall.{kind}", answers="y\n\nyes\n\n")
    assert (tool / "projects" / "Venue" / "keep.pts").exists(), "a plain yes deleted the project files"
    code, said, asked = _run(tool, f"uninstall.{kind}", answers="y\n\ndelete my files\n\n")
    assert code == 0 and not (tool / "projects").exists() and not (tool / "out").exists(), said
    assert (elsewhere / "original.pts").exists() and (tool / "scans").is_symlink(), said
    assert not [a for a in asked if a.startswith("winget")], asked


@pytest.mark.parametrize("kind", SHELLS)
def test_uninstall_says_so_when_docker_is_not_running_or_refuses(tool, kind):
    code, said, asked = _run(tool, f"uninstall.{kind}", answers="y\ny\ndelete my files\n", FAKE_DOWN="1")
    assert code == 1 and "Nothing was changed" in said and _changes(asked) == [], said
    code, said, asked = _run(tool, f"uninstall.{kind}", answers="y\ny\ndelete my files\n", FAKE_RM_FAILS="1")
    assert code == 1 and "could not remove open-point-workspace" in said, said
    assert not [a for a in asked if a.startswith("rmi")] and len(_files(tool)) == 3, said


@pytest.mark.skipif(not POWERSHELL, reason="PowerShell is not installed")
def test_docker_desktop_goes_only_on_the_exact_words(tool):
    _, said, asked = _run(tool, "uninstall.ps1", answers="y\n\n\ny\n")
    assert not [a for a in asked if a.startswith("winget")], said
    _, said, asked = _run(tool, "uninstall.ps1", answers="y\n\n\nremove docker\n")
    assert asked[-1] == "winget uninstall -e --id Docker.DockerDesktop", said


def _git(folder, *args):
    who = ["-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "-C", str(folder), *who, *args], check=True, capture_output=True)


@pytest.mark.parametrize("kind", SHELLS)
def test_update_fetches_then_rebuilds_and_leaves_the_workspace_alone_on_a_failure(tool, kind):
    if not shutil.which("git"):
        pytest.skip("git is not installed")
    script, version = f"stitch.{kind}", "open_point_stitch/__init__.py"
    (tool / "open_point_stitch").mkdir()
    (tool / version).write_text('__version__ = "1.0"\n')
    code, said, asked = _run(tool, script, ["update"])
    assert code == 1 and "cannot update itself" in said and not asked, said

    origin = tool.parent / "origin"
    (origin / "open_point_stitch").mkdir(parents=True)
    shutil.copy(_script(script), origin / script)
    (origin / version).write_text('__version__ = "1.0"\n')
    _git(origin, "init", "-q")
    _git(origin, "add", ".")
    _git(origin, "commit", "-qm", "one")
    copy = tool.parent / "copy"
    _git(origin, "clone", "-q", str(origin), str(copy))
    (copy / "scans").mkdir()
    (origin / version).write_text('__version__ = "2.0"\n')
    _git(origin, "commit", "-qam", "two")

    code, said, asked = _run(copy, script, ["update"], FAKE_BUILD_FAILS="1")
    assert code != 0 and [a.split()[0] for a in asked] == ["build"], f"the old container was touched: {asked}\n{said}"
    code, said, asked = _run(copy, script, ["update"])
    assert code == 0 and asked[0].startswith("build -t open-point-stitcher:2.0 "), f"{asked}\n{said}"
    assert "rm -f open-point-workspace" in asked and asked[-1].endswith("open-point-stitcher:2.0 workspace"), asked

    (copy / version).write_text('__version__ = "mine"\n')
    (origin / version).write_text('__version__ = "3.0"\n')
    _git(origin, "commit", "-qam", "three")
    code, said, asked = _run(copy, script, ["update"])
    assert code == 1 and "Nothing was changed" in said and not asked, said
    assert "mine" in (copy / version).read_text(), "update overwrote a local edit"
