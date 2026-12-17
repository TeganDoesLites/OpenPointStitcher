"""The budgets QA holds the code to, in one place: memory per test, and file size. The near-copy ratchet is dupscan.py."""
from __future__ import annotations

import os

import dupscan

MEMORY_BUDGET_MB = 3072          # 15 GB of Docker memory / 3 GB = five tests side by side (qa.py MAX_LANES)
SOURCE_WARN_LINES = 1000         # a source file longer than this is listed in every QA summary
TEST_FAIL_LINES = 800            # a test file longer than this fails QA


def memory_verdict(used_mb: float, marker) -> str | None:
    """Why a test that peaked at used_mb is over budget, or None. marker is its memory_heavy mark, if any."""
    if marker is not None:
        return None if marker.kwargs.get("reason") else "memory_heavy needs a reason: memory_heavy(reason='...')"
    if used_mb > MEMORY_BUDGET_MB:
        return (f"used {used_mb:.0f} MB, over the {MEMORY_BUDGET_MB} MB budget. Use less (a dense N x N matrix is the "
                "usual cause), or mark the test @pytest.mark.memory_heavy(reason='why it needs this much')")
    return None


def heaviest_tests(log_path: str, n: int = 10) -> list[tuple[int, str]]:
    """The n tests that used most memory, from the "MB<TAB>test id" lines every pytest process appends to log_path."""
    try:
        with open(log_path, encoding="utf-8") as fh:
            rows = [line.rstrip("\n").split("\t", 1) for line in fh if "\t" in line]
    except OSError:
        return []
    return sorted(((int(mb), name) for mb, name in rows), reverse=True)[:n]


def size_report(root: str = dupscan.ROOT) -> tuple[list[str], list[str]]:
    """(warnings, failures): source files over SOURCE_WARN_LINES, and test files over TEST_FAIL_LINES."""
    warnings, failures = [], []
    for path in dupscan.source_files(root):
        with open(os.path.join(root, path), "rb") as fh:
            lines = fh.read().count(b"\n")
        if path.startswith("tests/"):
            if path.endswith(".py") and lines > TEST_FAIL_LINES:
                failures.append(f"{path}: {lines} lines, over {TEST_FAIL_LINES}: split it by what it checks")
        elif lines > SOURCE_WARN_LINES:
            warnings.append(f"{path}: {lines} lines")
    return warnings, failures
