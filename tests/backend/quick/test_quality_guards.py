"""The guards that keep the code small and clean: lint, near-copies, repeated function names, file size, and the
memory budget's own rule.
Memory per test is enforced by the memory_budget fixture in tests/conftest.py; the QA summary lists the heaviest ten."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from types import SimpleNamespace

import dupscan
import pytest
import quality


def test_ruff_finds_nothing_to_fix():
    run = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--no-cache", "--output-format", "concise", "."],
        cwd=dupscan.ROOT,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, (
        "ruff (rules in pyproject.toml, F821 is the undefined-name check):\n" + run.stdout + run.stderr
    )


def test_ruff_format_is_applied():
    run = subprocess.run(
        [sys.executable, "-m", "ruff", "format", "--check", "--no-cache", "."],
        cwd=dupscan.ROOT,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, (
        "run `python -m ruff format .` (settings in pyproject.toml):\n" + run.stdout + run.stderr
    )


def test_near_copy_code_is_not_above_the_baseline():
    baseline = dupscan.load_baseline()
    assert baseline, "tools/quality_baseline.json is missing: python tools/dupscan.py --update-baseline"
    worse = dupscan.raised(dupscan.scan()[0], baseline)
    assert not worse, (
        "\n".join(worse) + "\nShare the code instead of copying it (python tools/dupscan.py lists the files)"
    )


def test_near_copy_code_is_under_the_fixed_ceilings():
    percent, _, copied = dupscan.scan()
    over = quality.over_ceilings(percent, copied)
    assert not over, "\n".join(over) + "\nShare the code instead of copying it (tools/quality.py holds the ceilings)"


def test_the_ceiling_message_names_the_area_its_share_the_ceiling_and_five_files():
    copied = {f"tools/t{i}.py": set(range(i)) for i in range(1, 8)} | {"tests/x.py": set(range(50))}
    ceiling = quality.NEAR_COPY_CEILING_PERCENT["tools"]
    [line] = quality.over_ceilings({"tools": ceiling + 0.1, "tests": 0.0}, copied)
    assert line.startswith(f"tools: {ceiling + 0.1}% near-copy, above its {ceiling}% ceiling")
    assert [f"tools/t{i}.py" in line for i in range(1, 8)] == [False, False, True, True, True, True, True]
    assert "tests/x.py" not in line, "only the area's own files are listed"
    assert quality.over_ceilings({"tools": ceiling}, copied) == [], "at the ceiling is allowed"
    assert quality.over_ceilings({}, copied) == [], "an area the scan could not see is not judged"


def test_no_new_function_name_is_defined_in_two_modules():
    """A top-level function name in two modules of the package or tools is often the same job written twice. Each
    known repeat is in tools/quality_baseline.json with its reason; that list may only shrink."""
    problems = dupscan.name_problems(dupscan.repeated_function_names(), dupscan.load_allowed_names())
    assert not problems, (
        "\n".join(problems) + "\nReuse the existing function or rename yours (python tools/dupscan.py --names)"
    )


def test_the_name_guard_flags_a_new_repeat_and_a_stale_allowance(tmp_path):
    for folder, body in (("open_point_stitch", "def fit(): pass\ndef solo(): pass\n"), ("tools", "def fit(): pass\n")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "a.py").write_text(body + "class C:\n    def solo(self): pass\n")
    found = dupscan.repeated_function_names(str(tmp_path))
    assert found == {"fit": ["open_point_stitch/a.py", "tools/a.py"]}, "only top-level functions, across modules"
    assert dupscan.name_problems(found, {}), "a repeat not in the allowlist fails"
    assert not dupscan.name_problems(found, {"fit": {"reason": "why", "modules": found["fit"]}})
    assert dupscan.name_problems(found, {"fit": {"reason": "", "modules": found["fit"]}}), "a reason is required"
    stale = {"fit": {"reason": "why", "modules": found["fit"]}, "gone": {"reason": "why", "modules": ["tools/b.py"]}}
    assert dupscan.name_problems(found, stale), "an entry that no longer applies must be removed"


def test_updating_the_near_copy_baseline_keeps_the_name_allowlist(tmp_path, monkeypatch):
    path = tmp_path / "quality_baseline.json"
    path.write_text('{"near_copy_percent": {"package": 100.0}, "repeated_function_names": {"main": {}}}')
    monkeypatch.setattr(dupscan, "BASELINE", str(path))
    assert dupscan.main(["--update-baseline"]) == 0
    assert dupscan.load_allowed_names() == {"main": {}}


def test_the_duplication_scan_ignores_how_a_statement_is_wrapped():
    one_line = "x = f(a, b)\nif y: z = 1; w = 2\n"
    wrapped = "x = f(\n    a,\n    b,\n)\nif y:\n    z = 1\n    w = 2\n"
    expected = ["x = f(a, b)", "if y:", "z = 1", "w = 2"]
    assert [t for _, t in dupscan.statements(one_line)] == expected
    assert [t for _, t in dupscan.statements(wrapped)] == expected


def test_no_file_is_over_its_size_budget():
    warnings, failures = quality.size_report()
    assert not failures, "\n".join(failures)
    print(f"    {len(warnings)} source file(s) over {quality.SOURCE_WARN_LINES} lines (a warning, see the QA summary)")


def test_a_package_file_over_the_line_ceiling_fails_and_a_tool_file_only_warns(tmp_path):
    for folder in ("open_point_stitch", "tools"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "big.py").write_text("x = 1\n" * (quality.PACKAGE_FAIL_LINES + 1))
    (tmp_path / "open_point_stitch" / "ok.py").write_text("x = 1\n" * quality.PACKAGE_FAIL_LINES)
    warnings, failures = quality.size_report(str(tmp_path))
    assert [f.split(":")[0] for f in failures] == ["open_point_stitch/big.py"]
    assert len(warnings) == 3, "all three are over the warning size"


def test_memory_budget_fails_a_test_over_it_unless_it_says_why():
    heavy = quality.MEMORY_BUDGET_MB + 1
    assert quality.memory_verdict(heavy, None)
    assert quality.memory_verdict(heavy - 2, None) is None
    assert quality.memory_verdict(heavy, SimpleNamespace(kwargs={"reason": "one big scan"})) is None
    assert quality.memory_verdict(1, SimpleNamespace(kwargs={})), "a memory_heavy mark with no reason is refused"


ATTRIBUTION_SUFFIXES = (".py", ".md", ".js", ".jsx", ".html", ".ps1", ".sh")


def test_no_code_or_doc_credits_the_owner_by_name():
    """State the reason, not who decided it: no "per <name>", "<name> says", "<name>'s call" or "(<name>, 2026-..)".
    The name is the git user's, read here, so it is not written in the repo. Links and URLs that hold it are fine."""

    def git(*args):
        return subprocess.run(["git", *args], cwd=dupscan.ROOT, capture_output=True, text=True, encoding="utf-8")

    try:
        name, tracked = git("config", "user.name").stdout.strip(), git("ls-files")
    except FileNotFoundError:  # the QA container has no git
        pytest.skip("needs git")
    if not name or tracked.returncode != 0:
        pytest.skip("needs a git user.name and a git checkout")
    who = re.escape(name.split()[0])
    shape = re.compile(
        rf"\bper {who}\b|\b{who}(?:'s (?:call|idea|rule|decision)| (?:says|said|wants|asked|decided))\b"
        rf"|\({who}[,)]|\bidea \({who}",
        re.IGNORECASE,
    )
    found = [
        f"{path}:{n}: {line.strip()[:100]}"
        for path in tracked.stdout.split()
        if path.endswith(ATTRIBUTION_SUFFIXES)
        for n, line in enumerate(open(os.path.join(dupscan.ROOT, path), encoding="utf-8", errors="replace"), 1)
        if shape.search(line)
    ]
    assert not found, "credit the reason, not the person:\n" + "\n".join(found)


def test_readme_and_changelog_show_the_current_version():
    """Raising the version means the README's top line and a new CHANGELOG section too. Work with no number yet is
    listed at the end of the README, never in the changelog."""

    def read(path):
        with open(os.path.join(dupscan.ROOT, path), encoding="utf-8") as f:
            return f.read()

    version = re.search(r'^__version__ = "([^"]+)"', read("open_point_stitch/__init__.py"), re.MULTILINE).group(1)
    readme, releases = read("README.md"), re.findall(r"^## (.+)$", read("CHANGELOG.md"), re.MULTILINE)
    assert re.findall(r"^\*\*Version (\S+)\*\*", readme, re.MULTILINE) == [version], (
        f"the line under the README's title should say **Version {version}**"
    )
    unnumbered = [title for title in releases if not re.match(r"\d+\.\d+\.\d+", title)]
    assert not unnumbered, f"CHANGELOG.md holds numbered releases only; move to the README's Coming next: {unnumbered}"
    assert releases[0].split()[0] == version, f"the newest section in CHANGELOG.md should be ## {version}"
    assert re.findall(r"^## (.+)$", readme, re.MULTILINE)[-1] == "Coming next", (
        "Coming next is the README's last section"
    )


VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-(?:alpha|beta|rc)[0-9.]*)?")
MINOR_MAX, PATCH_MAX = 10, 100


def version_problem(version, previous=None):
    """What breaks the README's Versions rule, or None. Versions before 1.0.0 are exempt; a pre-release is not
    compared with the version before it."""
    match = VERSION.fullmatch(version)
    if not match:
        return f"{version} is not MAJOR.MINOR.PATCH, with -alpha, -beta or -rc at most"
    major, minor, patch = numbers = tuple(map(int, match.groups()))
    if major < 1:
        return None
    if minor > MINOR_MAX or patch > PATCH_MAX:
        return f"{version}: MINOR stops at {MINOR_MAX} and PATCH at {PATCH_MAX}; raise the number before it"
    if previous is None or "-" in version:
        return None
    a, b, c = map(int, VERSION.fullmatch(previous).groups())
    if numbers == (a, b, c) and "-" in previous:
        return None
    steps = [(a, b, c + 1), (a, b + 1, 0), (a + 1, 0, 0)]
    return None if numbers in steps else f"{version} skips ahead of or falls behind {previous}"


def test_versions_follow_the_rule_in_the_readme():
    """Each release from 1.0.0 on is the next step from the one listed under it. The changelog is read, not the git
    tags, because dev raises the version several times between tags."""
    with open(os.path.join(dupscan.ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        releases = re.findall(r"^## (\S+)", f.read(), re.MULTILINE)
    problems = [version_problem(new, old) for new, old in zip(releases, releases[1:] + [None], strict=True)]
    assert not any(problems), "\n".join(filter(None, problems))


@pytest.mark.parametrize(
    ("version", "previous", "allowed"),
    [
        ("1.0.0", "0.73.1", True),
        ("1.0.1", "1.0.0", True),
        ("1.4.0", "1.3.100", True),
        ("2.0.0", "1.10.7", True),
        ("1.2.0", "1.0.5", False),
        ("1.0.5", "1.0.5", False),
        ("1.1.3", "1.0.2", False),
        ("1.11.0", "1.10.7", False),
        ("1.3.101", "1.3.100", False),
        ("1.2.0-beta", "1.0.0", True),
        ("1.2.0", "1.2.0-rc", True),
        ("1.2.0-Beta", "1.1.0", False),
        ("1.2", "1.1.0", False),
    ],
)
def test_the_version_rule_allows_only_the_next_step(version, previous, allowed):
    assert (version_problem(version, previous) is None) == allowed
