"""What every pytest run here shares: the PASS/FAIL lines tools/qa.py reads, file splitting, browser-suite filtering
and the order of the few tests that must run late."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import pytest
import quality

# Developer-only test files, not in the public repository. They used to sit in tests/; one still there is collected with
# its old layer and a warning says where it belongs (a file is in a suite by its folder).
LOCAL_ONLY = {
    "test_check_docs.py": "quick",
    "test_bug_library.py": "quick",
    "test_score_walls.py": "quick",
    "test_cancel_stages.py": "slow",
}
ISOLATED_TIMEOUT_S = 90  # own browser launch adds a few seconds over the normal 60s cap


def pytest_addoption(parser):
    parser.addoption("--part", default="", help="k/n: run every n-th test starting at k")
    parser.addoption("--qa-manifest", default="", help="write every collected test and its marks to this JSON file")


def _memory_mb() -> tuple[float, float] | None:
    """(in use now, highest since the last reset) for this process in MB, from Linux's /proc; None elsewhere."""
    try:
        with open("/proc/self/status", encoding="ascii") as fh:
            text = fh.read()
    except OSError:
        return None
    kb = {key: int(m.group(1)) for key in ("VmRSS", "VmHWM") if (m := re.search(rf"^{key}:\s+(\d+) kB", text, re.M))}
    return (kb["VmRSS"] / 1024, kb["VmHWM"] / 1024) if len(kb) == 2 else None


@pytest.fixture(autouse=True)
def memory_budget(request):
    """Fails a test that uses more than quality.MEMORY_BUDGET_MB at once, unless it is marked
    @pytest.mark.memory_heavy(reason=...). Also appends "MB<TAB>test" to $QA_MEMORY_LOG for the QA summary's ten
    heaviest. Sees this process only (not a server or child process the test starts)."""
    before = _memory_mb()
    try:  # Linux: start the high-water mark afresh, so one test's peak is not blamed on the next
        with open("/proc/self/clear_refs", "w", encoding="ascii") as fh:
            fh.write("5")
        reset = True
    except OSError:
        reset = False
    yield
    after = _memory_mb()
    if before is None or after is None:
        return
    used = after[1] - (before[0] if reset else before[1])
    log = os.environ.get("QA_MEMORY_LOG")
    if log:
        fd = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
        os.write(fd, f"{max(used, 0):.0f}\t{request.node.nodeid}\n".encode())  # one write: processes do not interleave
        os.close(fd)
    why = quality.memory_verdict(used, request.node.get_closest_marker("memory_heavy"))
    if why:
        pytest.fail(why, pytrace=False)


def _names(env: str) -> set[str]:
    return {n for n in os.environ.get(env, "").split(",") if n}


def _narrow(config, items, keep) -> None:
    dropped = [i for i in items if i not in keep]
    items[:] = keep
    config.hook.pytest_deselected(items=dropped)


def pytest_itemcollected(item):
    """A developer-only file still in the tests/ root gets its old layer, before -m picks tests by layer."""
    layer = LOCAL_ONLY.get(item.path.name)
    if layer and item.path.parent == item.config.rootpath / "tests":
        item.add_marker(getattr(pytest.mark, layer))
        if item.path not in _WARNED:
            _WARNED.add(item.path)
            print(
                f"WARNING: tests/{item.path.name} is still in the tests/ root: move it to tests/backend/{layer}/ "
                f"(it runs as a {layer} test until then)",
                flush=True,
            )


_WARNED: set = set()


@pytest.hookimpl(trylast=True)  # after -m has deselected, so a part is a share of what will really run
def pytest_collection_modifyitems(config, items):
    def order(item):
        late = item.get_closest_marker("run_late")
        # The browser file runs top to bottom; every other file in name order.
        browser = item.get_closest_marker("browser")
        return (late.args[0] if late else 0, str(item.path), "" if browser else item.name)

    items.sort(key=order)

    manifest = config.getoption("--qa-manifest")
    if manifest:
        rows = []
        for i in items:
            split = i.get_closest_marker("split")
            rows.append(
                {
                    "file": i.path.relative_to(config.rootpath).as_posix(),
                    "name": i.name,
                    "marks": sorted({m.name for m in i.iter_markers()}),
                    "split": split.args[0] if split else 1,
                }
            )
        with open(manifest, "w", encoding="utf-8") as fh:
            json.dump(rows, fh)

    part = config.getoption("--part")
    if part:
        k, n = (int(x) for x in part.split("/"))
        _narrow(config, items, items[k::n])

    # ONLY_TESTS / SKIP_TESTS (comma-separated names) narrow the browser suite; BROWSER_SHARD "k/n" is this workspace's
    # share of it, with the long tests dealt out evenly. tools/qa.py checks the shares add up.
    browser = [i for i in items if i.get_closest_marker("browser")]
    if not browser:
        return
    only, skip = _names("ONLY_TESTS"), _names("SKIP_TESTS")
    unknown = (only | skip) - {i.name for i in browser}
    if unknown:
        raise pytest.UsageError(f"ONLY_TESTS/SKIP_TESTS name test(s) that do not exist: {sorted(unknown)}")
    picked = [i for i in browser if (not only or i.name in only) and i.name not in skip]
    shard = os.environ.get("BROWSER_SHARD", "")
    if shard:
        k, n = (int(x) for x in shard.split("/"))
        heavy = [i for i in picked if i.get_closest_marker("timeout").args[0] != 60]
        light = [i for i in picked if i not in heavy]
        mine = set(heavy[k::n]) | set(light[(k + len(heavy)) % n :: n])
        picked = [i for i in picked if i in mine]
        print(f"BROWSER SHARD {k + 1} of {n}: {len(picked)} test(s)", flush=True)
    if only or skip:
        left_out = [i.name for i in browser if i not in picked]
        print(
            f"FILTERED RUN: {len(picked)} of {len(browser)} browser tests selected, NOT a full pass. "
            f"Not run: {', '.join(left_out)}",
            flush=True,
        )
    _narrow(config, items, [i for i in items if i in picked or i not in browser])


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem):
    """An isolated test runs in its own process, so a wedged browser cannot take the rest of the suite with it."""
    if not pyfuncitem.get_closest_marker("isolated") or os.environ.get("QA_ISOLATED_CHILD"):
        return None
    cmd = [sys.executable, "-m", "pytest", pyfuncitem.nodeid, "-q", "-s", "--tb=short", "-p", "no:cacheprovider"]
    env = dict(os.environ, QA_ISOLATED_CHILD="1", ONLY_TESTS="", SKIP_TESTS="", BROWSER_SHARD="")
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(pyfuncitem.config.rootpath),
            env=env,
            capture_output=True,
            text=True,
            timeout=ISOLATED_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"no answer after {ISOLATED_TIMEOUT_S}s in its own browser process", pytrace=False)
    if proc.returncode:
        lines = (proc.stdout + proc.stderr).splitlines()
        why = next((ln for ln in lines if ln.startswith("FAIL ")), "\n".join(lines[-15:]))
        pytest.fail(why.split(": ", 1)[-1], pytrace=False)
    skipped = next((ln for ln in proc.stdout.splitlines() if ln.startswith("SKIP ")), None)
    if skipped:
        pytest.skip(skipped.split(": ", 1)[-1])
    return True


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """One "PASS name", "FAIL name: why" or "SKIP name: why" line per test, which tools/qa.py counts."""
    report = (yield).get_result()
    if report.failed and not hasattr(item, "qa_error"):
        item.qa_error = str(call.excinfo.value) or repr(call.excinfo.value)
    if report.skipped and not hasattr(item, "qa_skip"):
        why = report.longrepr[2] if isinstance(report.longrepr, tuple) else report.longrepr
        item.qa_skip = str(why).removeprefix("Skipped: ")
    if report.when == "call":
        item.qa_seconds = report.duration
    quiet_child = os.environ.get("QA_ISOLATED_CHILD") and not hasattr(item, "qa_error") and not hasattr(item, "qa_skip")
    if report.when != "teardown" or quiet_child:
        return
    browser = item.get_closest_marker("browser")
    tag = " (isolated)" if item.get_closest_marker("isolated") else ""
    error = getattr(item, "qa_error", None)
    if error is None and hasattr(item, "qa_skip"):
        print(f"SKIP {item.name}{tag}: {item.qa_skip}", flush=True)
        return
    if error is None:
        took = f": {getattr(item, 'qa_seconds', 0.0):.1f}s" if browser else ""
        print(f"PASS {item.name}{tag}{took}", flush=True)
        return
    print(f"FAIL {item.name}{tag}: {error}", flush=True)
    if browser and error.startswith("Timeout >"):
        # The browser driver is presumably dead: stop here rather than let every remaining test hang the same way.
        print("suite stopped early by the timeout", flush=True)
        os._exit(1)


@pytest.hookimpl(tryfirst=True)
def pytest_report_teststatus(report):
    """No progress letters: they would land on the same lines as the PASS/FAIL lines."""
    if report.when == "call":
        return report.outcome, "", ""
    return ("error" if report.failed else "skipped" if report.skipped else ""), "", ""
