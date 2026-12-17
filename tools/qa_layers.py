"""What each QA layer runs, asked of pytest rather than listed by hand: a test is in a layer because of its
`pytestmark`. Also which quick test files a change can reach (--touched)."""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LAYERS = ("quick", "medium", "slow")
PYTEST = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-p", "no:warnings", "-p", "no:logging"]


def collect() -> tuple[list[dict], str]:
    """Every test pytest finds (file, name, marks, split), and what it printed while finding them."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "tests.json")
        proc = subprocess.run(PYTEST + ["--collect-only", "-q", "--qa-manifest", path], cwd=ROOT,
                              capture_output=True, text=True)
        try:
            with open(path, encoding="utf-8") as fh:
                rows = json.load(fh)
        except (OSError, ValueError):
            rows = []
    return rows, "" if proc.returncode == 0 else (proc.stdout + proc.stderr)


def layer_files(rows: list[dict], layer: str) -> dict[str, list[dict]]:
    """The layer's test files, each with its collected tests."""
    files: dict[str, list[dict]] = {}
    for row in rows:
        if layer in row["marks"]:
            files.setdefault(row["file"], []).append(row)
    return files


def unlisted(rows: list[dict], error: str) -> list[str]:
    """What no layer would run: a test without exactly one layer mark, a test file pytest found nothing in."""
    bad = [f"{r['file']}::{r['name']}" for r in rows if sum(m in LAYERS for m in r["marks"]) != 1]
    found = {r["file"] for r in rows}
    bad += [f"tests/{f} (no tests collected)" for f in sorted(os.listdir(os.path.join(ROOT, "tests")))
            if f.startswith("test_") and f.endswith(".py") and f"tests/{f}" not in found]
    if error:
        bad.append("pytest could not collect:\n" + error[-3000:])
    return bad


def _imports(path: str) -> set[str]:
    """Repo modules a Python file imports, as repo-relative paths (open_point_stitch/x.py, tools/x.py)."""
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            mod = node.module
            if node.level and path.startswith("open_point_stitch/"):
                mod = "open_point_stitch." + mod
            names.add(mod)
            names.update(f"{mod}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
    out = set()
    for n in names:
        for cand in (n.replace(".", "/") + ".py", "tools/" + n.replace(".", "/") + ".py"):
            if os.path.exists(os.path.join(ROOT, cand)):
                out.add(cand)
    return out


def touched_tests(changed: list[str], quick: list[str]) -> list[str] | None:
    """The quick test files a change can reach, following imports through the repo. None means "cannot tell, run
    everything" (a change outside Python source, such as the Dockerfile or the requirements)."""
    reach: dict[str, set[str]] = {}

    def closure(path: str) -> set[str]:
        if path not in reach:
            reach[path] = {path}
            for dep in _imports(path):
                reach[path] |= closure(dep)
        return reach[path]

    out = set()
    for c in changed:
        c = c.replace("\\", "/")
        if c in quick:
            out.add(c)
        elif c.endswith(".py") and (c.startswith("open_point_stitch/") or c.startswith("tools/")):
            out.update(t for t in quick if c in closure(t))
        elif c.startswith(("notes/", "runs/", "golden/")) or c.endswith(".md"):
            continue                                        # records, not code; check_docs still runs
        else:
            return None
    return sorted(out | ({"tests/test_check_docs.py", "tests/test_bug_library.py"} & set(quick)))
