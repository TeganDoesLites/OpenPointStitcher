"""A skipped test must never count as a pass: tests/conftest.py prints SKIP for it, and tools/qa.py turns a skip in
the slow layer, or a missing venue canary script, into a PARTIAL verdict instead of SAFE."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest
import qa
from folders import ROOT

SKIPPING_TESTS = """
import pytest

def test_skips_itself():
    pytest.skip("no scans here")

@pytest.mark.isolated
def test_skips_in_its_own_process():
    pytest.skip("no browser here")

def test_passes():
    pass
"""


def _check(layer: str, skipped: list[str] | None = None) -> qa.Check:
    c = qa.Check(f"tests/backend/{layer}/test_x.py", layer)
    c.ok = True
    c.skipped = skipped or []
    return c


def test_conftest_prints_skip_for_a_skipped_test(tmp_path):
    shutil.copy(os.path.join(ROOT, "tests", "conftest.py"), tmp_path / "conftest.py")
    (tmp_path / "test_skipping.py").write_text(SKIPPING_TESTS)
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "tools"), QA_MEMORY_LOG="", QA_ISOLATED_CHILD="")
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "test_skipping.py", "-q", "-s", "-p", "no:cacheprovider", "-W", "ignore"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    lines = qa.result_lines(run.stdout)
    assert "SKIP test_skips_itself: no scans here" in lines, run.stdout + run.stderr
    assert "SKIP test_skips_in_its_own_process (isolated): no browser here" in lines, run.stdout + run.stderr
    assert "PASS test_passes" in lines and len(lines) == 3, lines


def test_a_skip_in_the_slow_layer_makes_qa_partial():
    ran = dict.fromkeys(qa.qa_layers.LAYERS, True)
    text, code = qa.verdict([_check("quick"), _check("slow", ["SKIP test_regression: no scans mounted"])], ran, [], 1)
    assert "QA PARTIAL" in text and "SAFE" not in text.replace("NOT SAFE", ""), text
    assert "SKIP test_regression: no scans mounted" in text and code == 0, text

    text, _ = qa.verdict([_check("quick"), _check("slow")], ran, [], 1)
    assert "QA PASSED" in text, text


def test_a_missing_canary_script_makes_qa_partial(monkeypatch, tmp_path):
    monkeypatch.setattr(qa, "HERE", str(tmp_path))  # no tools/qa_canary.py here
    checks = qa.run_canaries(SimpleNamespace(venues=str(tmp_path)))
    assert len(checks) == 1 and checks[0].ok and checks[0].skipped, [vars(c) for c in checks]
    text, _ = qa.verdict([_check("slow")] + checks, dict.fromkeys(qa.qa_layers.LAYERS, True), [], 1)
    assert "QA PARTIAL" in text and "qa_canary.py" in text, text


def test_the_browser_scans_are_written_once_and_a_stopped_write_is_done_again(tmp_path, monkeypatch):
    runs = []

    def write(folder):
        os.makedirs(folder, exist_ok=True)
        runs.append(folder)
        with open(os.path.join(folder, "a.pts"), "w") as fh:
            fh.write("1")
        if len(runs) == 1:
            raise KeyboardInterrupt  # stopped with only some of the scans written

    monkeypatch.setattr(qa, "_apartment", lambda: SimpleNamespace(write_qa_set=write))
    args = SimpleNamespace(out=str(tmp_path))
    with pytest.raises(KeyboardInterrupt):
        qa.browser_scans(args)
    folder = qa.browser_scans(args)
    assert qa.browser_scans(args) == folder and os.listdir(folder) == ["a.pts"]
    assert len(runs) == 2, "a part-written set was kept, or a whole one was written again"
