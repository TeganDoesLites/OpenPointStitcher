"""The budgets QA holds the code to, in one place: memory per test, file size and the near-copy ceilings.
The near-copy ratchet, which only lets each area go down, is dupscan.py."""

from __future__ import annotations

import os

import dupscan

MEMORY_BUDGET_MB = 3072  # 15 GB of Docker memory / 3 GB = five tests side by side (qa.py MAX_LANES)
SOURCE_WARN_LINES = 1000  # a source file longer than this is listed in every QA summary
TEST_FAIL_LINES = 800  # a test file longer than this fails QA
PACKAGE_FAIL_LINES = 1500  # a source file in open_point_stitch/ longer than this fails QA
# Fixed near-copy ceilings (percent per area) for 1.0.0. Unlike the ratchet they never move on their own.
NEAR_COPY_CEILING_PERCENT = {"package": 7.5, "page": 0.5, "tests": 2.5, "tools": 1.5, "ui-src": 1.5}


def memory_verdict(used_mb: float, marker) -> str | None:
    """Why a test that peaked at used_mb is over budget, or None. marker is its memory_heavy mark, if any."""
    if marker is not None:
        return None if marker.kwargs.get("reason") else "memory_heavy needs a reason: memory_heavy(reason='...')"
    if used_mb > MEMORY_BUDGET_MB:
        return (
            f"used {used_mb:.0f} MB, over the {MEMORY_BUDGET_MB} MB budget. Use less (a dense N x N matrix is the "
            "usual cause), or mark the test @pytest.mark.memory_heavy(reason='why it needs this much')"
        )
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
    """(warnings, failures): source files over SOURCE_WARN_LINES; test files over TEST_FAIL_LINES and package files
    over PACKAGE_FAIL_LINES."""
    warnings, failures = [], []
    for path in dupscan.source_files(root):
        with open(os.path.join(root, path), "rb") as fh:
            lines = fh.read().count(b"\n")
        if path.startswith("tests/"):
            if path.endswith(".py") and lines > TEST_FAIL_LINES:
                failures.append(f"{path}: {lines} lines, over {TEST_FAIL_LINES}: split it by what it checks")
            continue
        if lines > SOURCE_WARN_LINES:
            warnings.append(f"{path}: {lines} lines")
        if path.startswith("open_point_stitch/") and lines > PACKAGE_FAIL_LINES:
            failures.append(f"{path}: {lines} lines, over {PACKAGE_FAIL_LINES}: split it into modules of one job each")
    return warnings, failures


def over_ceilings(percent: dict[str, float], copied: dict[str, set[int]], n: int = 5) -> list[str]:
    """One line per area above its near-copy ceiling: its share, the ceiling and the n files with most near-copy
    lines. percent and copied are dupscan.scan()'s; an area the scan could not see is not judged."""
    out = []
    for area, ceiling in NEAR_COPY_CEILING_PERCENT.items():
        if area in percent and percent[area] > ceiling:
            files = sorted((p for p in copied if dupscan.area_of(p) == area), key=lambda p: (-len(copied[p]), p))[:n]
            top = ", ".join(f"{p} ({len(copied[p])} lines)" for p in files)
            out.append(f"{area}: {percent[area]}% near-copy, above its {ceiling}% ceiling. Most copied: {top}")
    return out
