"""The guards that keep the code small and clean: lint, near-copies, file size, and the memory budget's own rule.
Memory per test is enforced by the memory_budget fixture in tests/conftest.py; the QA summary lists the heaviest ten."""
from __future__ import annotations

import subprocess
import sys
from types import SimpleNamespace

import dupscan
import quality


def test_ruff_finds_nothing_to_fix():
    run = subprocess.run([sys.executable, "-m", "ruff", "check", "--no-cache", "--output-format", "concise", "."], cwd=dupscan.ROOT,
                         capture_output=True, text=True)
    assert run.returncode == 0, "ruff (rules in pyproject.toml, F821 is the undefined-name check):\n" + run.stdout + run.stderr


def test_near_copy_code_is_not_above_the_baseline():
    baseline = dupscan.load_baseline()
    assert baseline, "tools/quality_baseline.json is missing: python tools/dupscan.py --update-baseline"
    worse = dupscan.raised(dupscan.scan()[0], baseline)
    assert not worse, "\n".join(worse) + "\nShare the code instead of copying it (python tools/dupscan.py lists the files)"


def test_no_test_file_is_over_the_size_budget():
    warnings, failures = quality.size_report()
    assert not failures, "\n".join(failures)
    print(f"    {len(warnings)} source file(s) over {quality.SOURCE_WARN_LINES} lines (a warning, see the QA summary)")


def test_memory_budget_fails_a_test_over_it_unless_it_says_why():
    heavy = quality.MEMORY_BUDGET_MB + 1
    assert quality.memory_verdict(heavy, None)
    assert quality.memory_verdict(heavy - 2, None) is None
    assert quality.memory_verdict(heavy, SimpleNamespace(kwargs={"reason": "one big scan"})) is None
    assert quality.memory_verdict(1, SimpleNamespace(kwargs={})), "a memory_heavy mark with no reason is refused"
