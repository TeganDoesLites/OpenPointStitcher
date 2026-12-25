"""What each QA layer runs, asked of pytest rather than listed by hand: a test is in a layer because of its
`pytestmark`. Also which quick test files a change can reach (--touched)."""

from __future__ import annotations

import ast
import fnmatch
import json
import os
import subprocess
import sys
import tempfile
import tomllib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LAYERS = ("quick", "medium", "slow")
PYTEST = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-p", "no:warnings", "-p", "no:logging"]


def collect() -> tuple[list[dict], str]:
    """Every test pytest finds (file, name, marks, split), and what it printed while finding them."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "tests.json")
        proc = subprocess.run(
            PYTEST + ["--collect-only", "-q", "--qa-manifest", path], cwd=ROOT, capture_output=True, text=True
        )
        try:
            with open(path, encoding="utf-8") as fh:
                rows = json.load(fh)
        except (OSError, ValueError):
            rows = []
    return rows, "" if proc.returncode == 0 else (proc.stdout + proc.stderr)


def suites_toml() -> dict:
    with open(os.path.join(ROOT, "tests", "suites.toml"), "rb") as fh:
        return tomllib.load(fh)


def folders() -> dict[str, str]:
    """Each layer's folder, as tests/suites.toml names it: a test is in a layer by where its file lives."""
    return {s["layer"]: s["folder"] for s in suites_toml()["step"].values()}


def in_areas(files: dict[str, list[dict]], picked: list[str], areas: dict[str, dict]) -> dict[str, list[dict]]:
    """The test files in the picked areas of tests/suites.toml. A file that no area names is in "other"."""

    def homes(path: str) -> set[str]:
        stem = os.path.splitext(os.path.basename(path))[0]
        named = {a for a, spec in areas.items() if any(fnmatch.fnmatch(stem, p) for p in spec["files"])}
        return named or {"other"}

    return {f: tests for f, tests in files.items() if homes(f) & set(picked)}


def layer_files(rows: list[dict], layer: str) -> dict[str, list[dict]]:
    """The layer's test files (the ones in its folder), each with its collected tests."""
    folder = folders()[layer] + "/"
    files: dict[str, list[dict]] = {}
    for row in rows:
        if (row["file"].startswith(folder) or row["file"].count("/") == 1) and layer in row[
            "marks"
        ]:  # tests/x.py: see conftest
            files.setdefault(row["file"], []).append(row)
    return files


def unlisted(rows: list[dict], error: str) -> list[str]:
    """What no layer would run: a test without exactly one layer mark, a test file pytest found nothing in."""
    bad = [f"{r['file']}::{r['name']}" for r in rows if sum(m in LAYERS for m in r["marks"]) != 1]
    found = {r["file"] for r in rows}
    homes = tuple(f + "/" for f in folders().values())
    for base, _, names in os.walk(os.path.join(ROOT, "tests")):
        for name in sorted(names):
            path = os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/")
            if name.startswith("test_") and name.endswith(".py") and path not in found:
                bad.append(f"{path} (no tests collected)")
    bad += [
        f"{f} (not in a suite folder: {', '.join(folders().values())})"
        for f in sorted(found)
        if not f.startswith(homes) and f.count("/") > 1
    ]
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
            continue  # records, not code; check_docs still runs
        else:
            return None
    return sorted(
        out
        | (
            {f"tests/{d}test_{n}.py" for d in ("", "backend/quick/") for n in ("check_docs", "bug_library")}
            & set(quick)
        )
    )
