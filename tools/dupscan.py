"""How much of each area is near-copy code, and a ratchet so it can only go down. Stdlib only, offline.

A "near-copy" line sits in a run of WINDOW code lines that appears more than once once names and numbers are
blanked out. A Python statement counts as one line however it is wrapped, so the formatter cannot move the numbers.
The percentage is per area (package, page, ui-src, tests, tools), against tools/quality_baseline.json.

  python tools/dupscan.py                     print the numbers and the files with most near-copies
  python tools/dupscan.py --check             fail if any area is above its baseline (the QA guard)
  python tools/dupscan.py --update-baseline   lower the baseline; refuses if any area went up
  python tools/dupscan.py --names             top-level function names defined in more than one module
"""

from __future__ import annotations

import argparse
import ast
import collections
import hashlib
import io
import json
import os
import re
import sys
import tokenize

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
BASELINE = os.path.join(ROOT, "tools", "quality_baseline.json")
WINDOW = 6
AREAS = ("package", "page", "ui-src", "tests", "tools")
SOURCE_FOLDERS = ("open_point_stitch", "tools", "tests", "ui-src/src")
EXTENSIONS = (".py", ".js", ".jsx", ".html")
SKIP_FOLDERS = {"__pycache__", "node_modules", "dist", "fixtures"}
NOT_CODE = ("#", "//", '"""', "import ", "from ")
FILLER = {"}", "{", ")", "]", "});", "else:", "try:", "return"}
KEEP_WORDS = r"if|for|in|def|return|and|or|not|else|elif|while|with|as|np|const|let|function"


def source_files(root: str = ROOT) -> list[str]:
    """The code files, as root-relative paths. The same list on the host and in the QA container (which has no git)."""
    found = [f for f in os.listdir(root) if f.endswith(".html")]
    for folder in SOURCE_FOLDERS:
        for base, dirs, names in os.walk(os.path.join(root, folder)):
            dirs[:] = [d for d in dirs if d not in SKIP_FOLDERS]
            found += [
                os.path.relpath(os.path.join(base, n), root).replace(os.sep, "/")
                for n in names
                if n.endswith(EXTENSIONS)
            ]
    return sorted(found)


def area_of(path: str) -> str:
    first = path.split("/")[0]
    return {"tests": "tests", "tools": "tools", "ui-src": "ui-src", "open_point_stitch": "package"}.get(first, "page")


def normalise(line: str) -> str | None:
    """The line with names and numbers blanked, or None for blanks, comments, imports and bare brackets."""
    line = line.strip()
    if not line or line.startswith(NOT_CODE) or line in FILLER:
        return None
    line = re.sub(r"\b\d+(\.\d+)?\b", "N", line)
    line = re.sub(rf"\b(?!({KEEP_WORDS})\b)[A-Za-z_]\w*\b", "x", line)
    return re.sub(r"\s+", " ", line)


_SKIP_TOKENS = {tokenize.COMMENT, tokenize.NL, tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING, tokenize.ENDMARKER}
_COMPOUND = {"if", "elif", "else", "for", "while", "try", "except", "finally", "with", "def", "class", "async"}


def statements(text: str) -> list[tuple[int, str]]:
    """(first line, text) per Python statement, wrapped lines joined and trailing commas dropped, so that where a
    formatter breaks a call does not change the count."""
    out, parts, start, end, depth, head = [], [], 0, None, 0, ""

    def flush() -> None:
        nonlocal parts, start, end, head
        if parts:
            joined = re.sub(r"([(\[{])\s+", r"\1", "".join(parts))
            out.append((start, re.sub(r",?\s*([)\]}])", r"\1", joined)))
        parts, start, end, head = [], 0, None, ""

    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type in _SKIP_TOKENS:
            continue
        if tok.type == tokenize.NEWLINE:
            flush()
            continue
        if not parts:
            start, head = tok.start[0], tok.string
        elif tok.start != end:
            parts.append(" ")
        if tok.string in ("(", "[", "{"):
            depth += 1
        elif tok.string in (")", "]", "}"):
            depth -= 1
        parts.append(tok.string)
        end = tok.end
        # `a; b` and `if x: y` are split by a formatter, so they are split here too
        if depth == 0 and (tok.string == ";" or (tok.string == ":" and head in _COMPOUND)):
            if tok.string == ";":
                parts.pop()
            flush()
    return out


def code_lines(path: str, text: str) -> list[tuple[int, str]]:
    """The lines to compare: statements for Python, physical lines for the rest (and for Python that will not parse)."""
    if path.endswith(".py"):
        try:
            return [(n, t) for n, t in statements(text) if len(t) <= 2000]
        except (tokenize.TokenError, SyntaxError):
            pass
    return [(n, t) for n, t in enumerate(text.splitlines(), 1) if len(t) <= 2000]


def scan(root: str = ROOT) -> tuple[dict[str, float], dict[str, int], dict[str, set[int]]]:
    """(percent near-copy per area present, code lines per area, near-copy line numbers per file)."""
    code: dict[str, list[str]] = {}
    seen = collections.defaultdict(list)
    for path in source_files(root):
        with open(os.path.join(root, path), encoding="utf-8", errors="ignore") as fh:
            lines = [(n, normalise(text)) for n, text in code_lines(path, fh.read())]
        code[path] = [(n, t) for n, t in lines if t]
        for k in range(len(code[path]) - WINDOW + 1):
            window = "\n".join(t for _, t in code[path][k : k + WINDOW])
            seen[hashlib.md5(window.encode()).hexdigest()].append((path, k))
    copied: dict[str, set[int]] = collections.defaultdict(set)
    for places in seen.values():
        if len(places) > 1:
            for path, k in places:
                copied[path].update(range(k, k + WINDOW))
    total, dup = collections.Counter(), collections.Counter()
    for path, rows in code.items():
        total[area_of(path)] += len(rows)
        dup[area_of(path)] += len(copied.get(path, ()))
    percent = {a: round(100 * dup[a] / total[a], 1) for a in AREAS if total[a]}
    return percent, dict(total), copied


NAMED_FOLDERS = ("open_point_stitch", "tools")


def repeated_function_names(root: str = ROOT) -> dict[str, list[str]]:
    """{name: modules} for each top-level function defined in more than one module of the package and tools.
    Read with ast, nothing imported."""
    where = collections.defaultdict(list)
    for path in source_files(root):
        if not path.endswith(".py") or path.split("/")[0] not in NAMED_FOLDERS:
            continue
        with open(os.path.join(root, path), encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), path)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                where[node.name].append(path)
    return {name: sorted(set(paths)) for name, paths in sorted(where.items()) if len(set(paths)) > 1}


def name_problems(found: dict[str, list[str]], allowed: dict[str, dict]) -> list[str]:
    """New repeats, repeats in a module the allowlist does not name, and allowlist entries that no longer apply."""
    out = []
    for name, paths in found.items():
        extra = sorted(set(paths) - set(allowed.get(name, {}).get("modules", [])))
        if extra:
            out.append(f"{name}() is defined in {', '.join(paths)}; not allowed in {', '.join(extra)}")
    for name, entry in allowed.items():
        gone = sorted(set(entry.get("modules", [])) - set(found.get(name, [])))
        if gone:
            out.append(f"allowlist entry {name}() no longer applies to {', '.join(gone)}: remove it from the list")
        if not entry.get("reason"):
            out.append(f"allowlist entry {name}() has no reason")
    return out


def _read_baseline_file() -> dict:
    try:
        with open(BASELINE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def load_baseline() -> dict[str, float]:
    return _read_baseline_file().get("near_copy_percent", {})


def load_allowed_names() -> dict[str, dict]:
    return _read_baseline_file().get("repeated_function_names", {})


def raised(percent: dict[str, float], baseline: dict[str, float]) -> list[str]:
    """Areas above their baseline; an area the scan could not see (ui-src outside the repo checkout) is not judged."""
    return [
        f"{a}: {percent[a]}% is above the baseline {baseline[a]}%"
        for a in baseline
        if a in percent and percent[a] > baseline[a]
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 if any area is above the baseline")
    ap.add_argument("--update-baseline", action="store_true", help="write the baseline; refuses a higher number")
    ap.add_argument("--top", type=int, default=10, help="how many files with most near-copy lines to list")
    ap.add_argument("--names", action="store_true", help="list repeated top-level function names and exit")
    args = ap.parse_args(argv)
    if args.names:
        allowed, found = load_allowed_names(), repeated_function_names()
        for name, paths in found.items():
            print(f"{name}(){'' if name in allowed else '   NOT IN THE ALLOWLIST'}\n    " + "\n    ".join(paths))
        problems = name_problems(found, allowed)
        print("\n".join(problems) if problems else "every repeat is in the allowlist")
        return 1 if problems else 0
    percent, total, copied = scan()
    baseline = load_baseline()
    print(f"near-copy code ({WINDOW}-line runs, names and numbers blanked)   now   baseline")
    for area in AREAS:
        now = f"{percent[area]:5.1f}%" if area in percent else "  not in this checkout"
        print(f"  {area:8} {total.get(area, 0):6} code lines {'':>22}{now}   {baseline.get(area, '-')}")
    if args.top and not args.check:
        print("files with most near-copy lines:")
        for path, lines in sorted(copied.items(), key=lambda kv: -len(kv[1]))[: args.top]:
            print(f"  {len(lines):5}  {path}")
    worse = raised(percent, baseline)
    if args.update_baseline:
        if worse:
            print("NOT updated, the baseline only moves down:\n  " + "\n  ".join(worse))
            return 1
        kept = {**_read_baseline_file(), "window_lines": WINDOW, "near_copy_percent": {**baseline, **percent}}
        with open(BASELINE, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(kept, fh, indent=2)
            fh.write("\n")
        print("baseline written")
        return 0
    if worse:
        print(
            "DUPLICATION WENT UP: share the code instead of copying it, or delete what the change made dead.\n  "
            + "\n  ".join(worse)
        )
        return 1
    if any(percent.get(a, 1e9) < baseline[a] for a in baseline):
        print("Lower than the baseline: run `python tools/dupscan.py --update-baseline` to keep the gain.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
