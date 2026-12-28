"""One command that answers "is the tool working", at three speeds (the named suites in tests/suites.toml):
  --quick   pure checks, run side by side; no real scans, no browser
  --medium  the browser suite, split across two workspacees on two copies of the QA project
  --slow    the real scans: regression, acceptance and (when present) the venue canaries
Ends with one plain verdict: safe to update the workspace, or not and why."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_layers  # noqa: E402
import quality  # noqa: E402
from workspace_api import call, request, wait_for_http  # noqa: E402

QA_PROJECT_NAME = "qa"
# Test processes running at once. The Docker VM has 15 GB and a test may use 3 GB (quality.MEMORY_BUDGET_MB): 5 of them.
MAX_LANES = 5
_lanes = threading.BoundedSemaphore(MAX_LANES)

HERE = "/app"  # matches WORKDIR in the Dockerfile; qa.py always runs inside the container
_print_lock = threading.Lock()
COVERAGE_RC = """[run]
parallel = True
data_file = {data}/cov
source = /app/open_point_stitch, /app/tools
concurrency = multiprocessing, thread
sigterm = True
"""


def _start_coverage(out: str) -> str:
    """Every Python process this run starts records what it runs (the QA image's zz_coverage.pth reads
    COVERAGE_PROCESS_START), and the browser suite records the page's own calls."""
    folder = os.path.join(out, "coverage")
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, "data"))
    rc = os.path.join(folder, "coveragerc")
    with open(rc, "w") as fh:
        fh.write(COVERAGE_RC.format(data=os.path.join(folder, "data")))
    os.environ["COVERAGE_PROCESS_START"] = rc
    os.environ["JS_COVERAGE_DIR"] = os.path.join(folder, "js")
    return folder


def _run(cmd: list[str], env: dict | None = None, stream: bool = True, prefix: str = "") -> tuple[int, str]:
    """Run a subprocess, streaming its combined output live (each line after prefix), or only collecting it."""
    proc = subprocess.Popen(
        cmd, cwd=HERE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
    )
    lines: list[str] = []
    for line in proc.stdout:
        if stream:
            with _print_lock:
                print(prefix + line, end="", flush=True)
        lines.append(line)
    proc.wait()
    return proc.returncode, "".join(lines)


def _last_meaningful_line(text: str) -> str:
    for line in reversed(text.strip().splitlines()):
        if line.strip():
            return line.strip()
    return "(no output)"


class Check:
    def __init__(self, name: str, layer: str = ""):
        self.name = name
        self.layer = layer
        self.ok = False
        self.detail = ""
        self.seconds = 0.0
        self.skipped: list[str] = []  # "SKIP ..." lines: a skip is not a failure, but a slow-layer skip is PARTIAL


def result_lines(out: str) -> list[str]:
    """The "PASS test_x" / "FAIL test_x: why" / "SKIP test_x: why" lines tests/conftest.py prints.

    A colour code counts as a line break: Open3D's warnings end in one with no newline, and the next PASS line
    then lands on the end of the warning's line."""
    out = re.sub(r"\x1b\[[0-9;]*m", "\n", out)
    prefixes = ("PASS test_", "FAIL test_", "SKIP test_")
    return [ln for ln in (line.strip() for line in out.splitlines()) if ln.startswith(prefixes)]


def result_name(line: str) -> str:
    return line.split(" ", 1)[1].split(":")[0].replace(" (isolated)", "")


def run_python_test_file(path: str, layer: str, tests: list[dict], stream: bool = True) -> Check:
    """Run one test file in its own process. Fails unless every test pytest collected in it reported a result."""
    c = Check(path, layer)
    if stream:
        print(f"--- {path} (running) ---", flush=True)
    t0 = time.time()
    parts = min(tests[0]["split"], len(tests))
    cmd = qa_layers.PYTEST + [path, "-m", layer, "-q", "-s", "--tb=short"]

    def one_process(extra: list[str], live: bool) -> tuple[int, str]:
        with _lanes:  # however many files and parts are waiting, MAX_LANES run
            return _run(cmd + extra, stream=live)

    if parts == 1:
        rc, out = one_process([], stream)
    else:  # every n-th test per process; the count below adds the parts up
        with ThreadPoolExecutor(max_workers=parts) as pool:
            got = list(pool.map(lambda k: one_process(["--part", f"{k}/{parts}"], False), range(parts)))
        rc, out = max(r for r, _ in got), "".join(o for _, o in got)
        if stream:
            print(out, end="", flush=True)
    c.seconds = time.time() - t0
    c.ok = rc == 0
    first_fail = next((ln.strip() for ln in out.splitlines() if ln.strip().startswith("FAIL")), "")
    lines = result_lines(out)
    c.skipped = [ln for ln in lines if ln.startswith("SKIP ")]
    c.detail = first_fail or (c.skipped or lines or [_last_meaningful_line(out)])[-1]
    declared = len(tests)
    reported = len({result_name(ln) for ln in lines} & {t["name"] for t in tests})
    if reported < declared:
        c.ok = False
        c.detail = (
            f"{reported} of {declared} declared test(s) actually ran - "
            f"{declared - reported} never executed\n" + c.detail
        )
    if not c.ok:
        c.detail += "\n" + out[-2000:]  # enough to see WHY, not the whole log
    footer = f"--- {path} done in {c.seconds:.1f}s ({reported}/{declared} tests ran) ---"
    with _print_lock:
        if not stream:
            print(f"--- {path} ---\n{out.rstrip()}", flush=True)
        print(footer, flush=True)
    return c


def run_files_side_by_side(files: dict[str, list[dict]], layer: str, lanes: int) -> list[Check]:
    """Shared-nothing files on `lanes` workers at once (never more than MAX_LANES processes); the files marked gpu one
    after another on a lane of their own, so two of them never share the graphics card."""
    own = [f for f in files if "gpu" in files[f][0]["marks"]]
    shared = [f for f in files if f not in own]
    print(
        f"{len(shared)} file(s) side by side on {lanes} lanes; {len(own)} on a lane of their own "
        f"({', '.join(f'{f}: the graphics card' for f in own) or 'none'})",
        flush=True,
    )
    longest_first = sorted(shared, key=lambda f: -_last_seconds().get(f, 0.0))
    with ThreadPoolExecutor(max_workers=max(1, lanes) + 1) as pool:
        own_f = pool.submit(lambda: [run_python_test_file(f, layer, files[f], stream=False) for f in own])
        shared_f = [pool.submit(run_python_test_file, f, layer, files[f], False) for f in longest_first]
        done = [f.result() for f in shared_f] + own_f.result()
    order = {f: i for i, f in enumerate(files)}
    return sorted(done, key=lambda c: order[c.name])


_TIMINGS_PATH = ""


def _last_seconds() -> dict:
    """Each file's time on the last run, so the longest start first. Only an ordering hint."""
    try:
        with open(_TIMINGS_PATH) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def ensure_qa_project(base_url: str, name: str = QA_PROJECT_NAME) -> None:
    """Create (or reopen), import into and open a QA project. Idempotent."""
    status, body = request(base_url, "POST", "/api/projects", {"name": name}, timeout=30)
    if status not in (200, 409):
        raise RuntimeError(f"could not create the QA project {name!r}: {status} {body}")
    status, body = request(base_url, "POST", f"/api/projects/{name}/import", {}, timeout=30)
    if status != 200:
        raise RuntimeError(f"could not import scans into the QA project {name!r}: {status} {body}")
    print(f"QA project {name!r}: imported {body.get('n', 0)} scan(s)")
    status, body = request(base_url, "POST", f"/api/projects/{name}/open", {}, timeout=30)
    if status != 200:
        raise RuntimeError(f"could not open the QA project {name!r}: {status} {body}")


def wait_for_all_scans_ready(base_url: str, timeout_s: float) -> tuple[float, int]:
    """Poll /api/scans until every row is ready (or failed, which still counts as not pending)."""
    t0 = time.time()
    n = 0
    rows: list = []
    while time.time() - t0 < timeout_s:
        data = call(base_url, "GET", "/api/scans", timeout=5)
        rows = data.get("scans", [])
        n = len(rows)
        if rows and all(r.get("ready") or r.get("error") for r in rows):
            return time.time() - t0, n
        time.sleep(1.0)
    raise TimeoutError(
        f"scan previews never finished building within {timeout_s:.0f}s "
        f"({sum(1 for r in rows if r.get('ready') or r.get('error'))}/{n} ready)"
    )


# The browser layer runs on generated scans (tests/support/synthetic_apartment.py), the same on every machine, so it needs no
# real scans. Bump the version when the scan set changes: a new folder means no project or cache from the old set.
BROWSER_SET = "browser-v6"


def _apartment():
    if os.path.join(HERE, "tests", "support") not in sys.path:
        sys.path[:0] = [HERE, os.path.join(HERE, "tests", "support")]
    import synthetic_apartment

    return synthetic_apartment


def place_where_they_belong(placement: dict) -> None:
    """Every generated scan's pose set to where it really is in the venue, as a placed project's would be. Solved
    from the scan's known frame through the workspace's own levelling, so the flat's floor lands at height 0."""
    import numpy as np

    walks = _apartment().QA_WALKS  # first: it puts the app on the path
    from open_point_stitch.lib.poses import levelled_points, solve_yaw_translation

    g = np.linspace(0.0, 10.0, 6)
    venue = np.array([[x, y, z] for x in g for y in g for z in (0.0, 1.5, 3.0)])
    for s in placement["scans"]:
        frame = walks[s["name"]][1]  # venue -> the scan's raw frame
        raw = venue @ frame[:3, :3].T + frame[:3, 3]
        local = levelled_points(raw, s["level_rotation"], s.get("floor_z_local_m"))
        yaw, t = solve_yaw_translation(local, venue)
        for prefix in ("", "human_"):  # rounded as the page saves them, or its first save would move every scan
            s.update(
                {
                    prefix + "yaw_deg": round(yaw, 3),
                    prefix + "x_m": round(float(t[0]), 4),
                    prefix + "y_m": round(float(t[1]), 4),
                    prefix + "z_m": round(float(t[2]), 4),
                }
            )


def browser_scans(args) -> str:
    """The generated QA scans under <out>, written once and kept: the same seed gives the same files, so later runs
    reuse them and their warm preview cache."""
    folder = os.path.join(args.out, BROWSER_SET, "scans")
    # A note beside the folder says the set is whole. The folder is never renamed into place: Windows refuses that
    # while a sync or antivirus program has one of the new files open.
    whole = folder + ".whole"
    if not os.path.isfile(whole):
        apartment = _apartment()
        t0 = time.time()
        apartment.write_qa_set(folder)
        with open(whole, "w", encoding="utf-8") as fh:
            fh.write("every scan was written\n")
        print(
            f"generated the browser QA scans in {time.time() - t0:.1f}s: {', '.join(sorted(os.listdir(folder)))}",
            flush=True,
        )
    return folder


def shard_projects_root(args, k: int) -> str:
    """Each shard its own projects folder, so nothing a workspace keeps about "the last project" is shared between
    workspacees."""
    return os.path.join(args.out, BROWSER_SET, f"lane-{k + 1}")


def seed_shard_project(args, root: str) -> None:
    """A later shard's copy starts warm with the first shard's preview cache. The cache is keyed on each scan's own
    size and time, so a stale entry is rebuilt rather than served. Scans are imported by the server as usual."""
    src = os.path.join(shard_projects_root(args, 0), QA_PROJECT_NAME, ".workspace_cache")
    dst = os.path.join(root, QA_PROJECT_NAME, ".workspace_cache")
    if os.path.isdir(src) and not os.path.isdir(dst):
        shutil.copytree(src, dst)


def declared_browser_tests(files: dict[str, list[dict]], only: str, skip: str) -> list[str]:
    names = [t["name"] for tests in files.values() for t in tests]
    only_set = {n for n in only.split(",") if n}
    skip_set = {n for n in skip.split(",") if n}
    return [n for n in names if (not only_set or n in only_set) and n not in skip_set]


def start_workspace(args, root: str, port: int, log_path: str):
    """A workspace on the generated scans with root as its projects folder. Returns (process, its log file)."""
    workspace_env = dict(os.environ, WORKSPACE_PREVIEW_BUILD_WORKERS="4")
    # Server output goes to a file, never an unread pipe, which would fill and hang the server.
    log_fh = open(log_path, "w", encoding="utf-8")
    workspace = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "open_point_stitch.server",
            "--scans",
            browser_scans(args),
            "--out",
            args.out,
            "--projects",
            root,
            "--port",
            str(port),
        ],
        cwd=HERE,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
        text=True,
        env=workspace_env,
    )
    return workspace, log_fh


def _stop(server: subprocess.Popen, log_fh) -> None:
    """Stop a QA server started here and close its log."""
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
    log_fh.close()


def save_start_layout(args, start: str) -> None:
    """The first run on a new scan set imports it once, saves the page's own layout of it and puts every scan where it
    belongs, so every test starts from a placed project, as a real one is. Kept at start, reused after."""
    from playwright.sync_api import sync_playwright

    root = os.path.join(args.out, BROWSER_SET, "layout")  # a fresh project: nothing an earlier run left can reach it
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    base_url = f"http://127.0.0.1:{args.port}"
    workspace, log_fh = start_workspace(args, root, args.port, os.path.join(args.out, "qa_workspace_server_layout.log"))
    try:
        wait_for_http(f"{base_url}/api/version", 60.0, "workspace server startup")
        ensure_qa_project(base_url)
        wait_for_all_scans_ready(base_url, args.scan_build_timeout)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(f"{base_url}/?project={QA_PROJECT_NAME}", wait_until="domcontentloaded")
            page.wait_for_function("() => Array.isArray(S) && S.length && S.every(s => s.ready)", timeout=120_000)
            page.evaluate("() => savePlacement()")
            browser.close()
    finally:
        _stop(workspace, log_fh)
    with open(os.path.join(root, QA_PROJECT_NAME, "placement.json"), encoding="utf-8") as fh:
        placement = json.load(fh)
    if not placement.get("scans"):
        raise RuntimeError("saving the QA project's starting layout wrote no scans")
    place_where_they_belong(placement)
    with open(start, "w", encoding="utf-8") as fh:
        json.dump(placement, fh, indent=2)
    print(f"saved the browser QA starting layout: {len(placement['scans'])} scans", flush=True)


def run_browser_shard(args, files: list[str], k: int, n: int, port: int, results: dict) -> None:
    """Start a workspace on this shard's copy of the QA project, wait for its previews, run this shard's tests on it."""
    root = shard_projects_root(args, k)
    project = QA_PROJECT_NAME
    base_url = f"http://127.0.0.1:{port}"
    log_path = os.path.join(args.out, f"qa_workspace_server{'' if k == 0 else f'_{k + 1}'}.log")
    workspace, log_fh = start_workspace(args, root, port, log_path)
    timing = {}
    try:
        try:
            t0 = time.time()
            timing["server start"] = wait_for_http(f"{base_url}/api/version", 60.0, "workspace server startup")
            if k > 0:
                seed_shard_project(args, root)
            ensure_qa_project(base_url, project)
            timing["scan previews"], n_scans = wait_for_all_scans_ready(base_url, args.scan_build_timeout)
            print(
                f"[shard {k + 1}] workspace on {root}/{project} ready after {time.time() - t0:.1f}s ({n_scans} scans)",
                flush=True,
            )
        except (TimeoutError, RuntimeError) as exc:
            c = Check(f"workspace server readiness (shard {k + 1})", "medium")
            c.detail = str(exc)
            if workspace.poll() is not None:
                log_fh.flush()
                with open(log_path, encoding="utf-8", errors="replace") as fh:
                    c.detail += "\nworkspace server output:\n" + fh.read()[-4000:]
            results[k] = ([c], "", 1, timing)
            return
        t0 = time.time()
        env = {
            **os.environ,
            "WORKSPACE_URL": base_url,
            "ONLY_TESTS": args.only,
            "SKIP_TESTS": args.skip,
            "WORKSPACE_PROJECT": project,
            "PROJECT_DIR": os.path.join(root, project),
        }
        if n > 1:
            env["BROWSER_SHARD"] = f"{k}/{n}"
        rc, out = _run(
            qa_layers.PYTEST + files + ["-m", "medium", "-q", "-s", "--tb=short"],
            env=env,
            prefix=f"[shard {k + 1}] " if n > 1 else "",
        )
        if rc == 5 and (args.only or args.areas):  # a short selection can leave this shard nothing to run
            rc = 0
        timing["browser tests"] = time.time() - t0
        checks = []
        for line in result_lines(out):
            c = Check(result_name(line), "medium")
            c.ok = not line.startswith("FAIL ")
            c.skipped = [line] if line.startswith("SKIP ") else []
            c.detail = line
            try:
                c.seconds = float(line.rsplit(" ", 1)[1].rstrip("s"))
            except ValueError:
                pass
            checks.append(c)
        results[k] = (checks, out, rc, timing)
    finally:
        _stop(workspace, log_fh)


def run_browser_layer(args, files: dict[str, list[dict]]) -> tuple[list[Check], dict]:
    """Every selected browser test must report exactly once across the shards, and each shard must exit cleanly."""
    n = max(1, args.browser_shards)
    # Every workspace starts from the same saved layout, so whatever one run leaves behind cannot reach the next.
    browser_scans(args)  # before the shards start, so two of them never write it at once
    start = os.path.join(args.out, BROWSER_SET, "start-placement.json")
    if not os.path.exists(start):
        save_start_layout(args, start)
    for k in range(n):
        pdir = os.path.join(shard_projects_root(args, k), QA_PROJECT_NAME)
        os.makedirs(pdir, exist_ok=True)
        shutil.copyfile(start, os.path.join(pdir, "placement.json"))
    results: dict = {}
    threads = [
        threading.Thread(target=run_browser_shard, args=(args, list(files), k, n, args.port + k, results))
        for k in range(n)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    checks: list[Check] = []
    timings = {}
    for k in range(n):
        ch, out, rc, timing = results[k]
        checks += ch
        timings[f"shard {k + 1}"] = timing
        if rc != 0 and all(c.ok for c in ch):
            c = Check(f"browser shard {k + 1} of {n}", "medium")
            c.detail = f"exited {rc} with no failing test line: it crashed or stopped early\n" + "\n".join(
                l for l in out.strip().splitlines()[-15:]
            )
            checks.append(c)
    expected = declared_browser_tests(files, args.only, args.skip)
    seen = [c.name for c in checks if c.name.startswith("test_")]
    missing = sorted(set(expected) - set(seen))
    twice = sorted({s for s in seen if seen.count(s) > 1})
    c = Check("every browser test reported once", "medium")
    c.ok = not missing and not twice
    c.detail = (
        f"{len(set(seen))} of {len(expected)} browser tests reported"
        + (f"; never reported: {', '.join(missing)}" if missing else "")
        + (f"; reported twice: {', '.join(twice)}" if twice else "")
    )
    checks.append(c)
    return checks, timings


def run_canaries(args) -> list[Check]:
    """Both venues: one run each on a copy, alarms past a stated band. A FAILING check when the venue projects are not
    mounted and a skipped one (PARTIAL) when the script is absent, so a slow pass never claims canaries it did not run."""
    script = os.path.join(HERE, "tools", "qa_canary.py")
    c = Check("venue canaries (both venues)", "slow")
    if not os.path.exists(script):
        c.ok = True
        c.detail = "SKIP venue canaries: tools/qa_canary.py is not in this checkout (it needs the venue data)"
        c.skipped = [c.detail]
        print(c.detail, flush=True)
        return [c]
    if not os.path.isdir(args.venues):
        c.detail = f"no venue projects mounted at {args.venues}; the canaries did not run"
        return [c]
    t0 = time.time()
    rc, out = _run(
        [sys.executable, script, "--venues", args.venues, "--golden", args.golden, "--work", args.canary_work]
    )
    c.seconds = time.time() - t0
    checks = []
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("PASS ") or line.startswith("FAIL "):
            k = Check(line.split(" ", 1)[1].split(":")[0], "slow")
            k.ok = line.startswith("PASS ")
            k.detail = line
            checks.append(k)
    if rc != 0 and all(k.ok for k in checks):
        c.detail = f"exited {rc} without a failing line\n" + out[-2000:]
        checks.append(c)
    if not checks:
        c.detail = "printed no results\n" + out[-2000:]
        checks.append(c)
    checks[-1].seconds = c.seconds
    return checks


def verdict(checks: list[Check], ran: dict, partial_reasons: list[str], elapsed: float) -> tuple[str, int]:
    """The one page: safe to update the workspace, or not and why, naming the failed layer and the first thing to read."""
    names = {"quick": "quick (pure checks)", "medium": "medium (browser)", "slow": "slow (real scans)"}
    lines = ["=" * 70, "VERDICT", "=" * 70]
    failed = [c for c in checks if not c.ok]
    skips = [s for c in checks if c.layer == "slow" and c.ok for s in c.skipped]
    if skips:
        partial_reasons = partial_reasons + [f"the slow layer skipped: {'; '.join(skips)}"]
    for layer in ("quick", "medium", "slow"):
        mine = [c for c in checks if c.layer == layer]
        if not ran.get(layer):
            lines.append(f"  {names[layer]}: NOT RUN")
        else:
            bad = [c for c in mine if not c.ok]
            n_skip = sum(len(c.skipped) for c in mine if c.ok)
            lines.append(
                f"  {names[layer]}: {len(mine) - len(bad)} of {len(mine)} passed"
                + (f" ({n_skip} test(s) skipped)" if n_skip else "")
                + ", "
                f"{sum(c.seconds for c in mine if c.seconds):.0f}s of work"
            )
    lines.append(f"  wall clock {elapsed:.0f}s")
    lines.append("")
    if failed:
        first = failed[0]
        lines.append(
            f"NOT SAFE to update the workspace: the {names.get(first.layer, first.layer)} layer failed "
            f"({len(failed)} check(s))."
        )
        lines.append(f"First thing to look at: {first.name}: {first.detail.splitlines()[0] if first.detail else ''}")
        if partial_reasons:
            lines.append(f"This was not a full check either: {'; '.join(partial_reasons)}.")
        lines.append("QA FAILED")
        code = 1
    elif partial_reasons or not all(ran.get(k) for k in ("quick", "medium", "slow")):
        lines.append(
            "NOT A FULL CHECK: everything that ran passed, but "
            + "; ".join(partial_reasons or ["not every layer ran"])
            + ". Run `.\\stitch.ps1 qa all` before updating the workspace."
        )
        lines.append("QA PARTIAL")
        code = 0
    else:
        lines.append("SAFE to update the workspace: all three layers ran and passed.")
        lines.append("QA PASSED")
        code = 0
    return "\n".join(lines), code


def main() -> int:
    global _TIMINGS_PATH
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scans", default="/scans")
    ap.add_argument("--out", default="/out")
    ap.add_argument("--projects", default="/projects")
    ap.add_argument("--venues", default="/venues", help="the two venue projects, mounted READ ONLY (slow canaries)")
    ap.add_argument("--golden", default="/golden")
    ap.add_argument("--canary-work", default="/out/canary", help="the canaries' copies, kept warm between runs")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--scan-build-timeout", type=float, default=900.0)
    ap.add_argument("--quick", action="store_true", help="pure checks only")
    ap.add_argument("--medium", action="store_true", help="the browser suite")
    ap.add_argument("--slow", action="store_true", help="the real scans: regression, acceptance, canaries")
    ap.add_argument("--lanes", type=int, default=MAX_LANES, help="quick-layer files run side by side (at most 5)")
    ap.add_argument("--browser-shards", type=int, default=2, help="workspacees the browser suite is split across")
    ap.add_argument(
        "--touched", default="", help="comma-separated changed files: quick runs only what they reach (PARTIAL)"
    )
    ap.add_argument("--no-canaries", action="store_true", help="slow layer without the venue canaries (PARTIAL)")
    ap.add_argument("--fast", action="store_true", help="skip the real-venue regression test (PARTIAL)")
    ap.add_argument("--browser-only", action="store_true", help="same as --medium (PARTIAL)")
    ap.add_argument("--only", default="", help="comma-separated browser test names to run (PARTIAL)")
    ap.add_argument("--skip", default="", help="comma-separated browser test names to skip (PARTIAL)")
    ap.add_argument("--coverage", action="store_true", help="also record which code no test reaches (slower)")
    ap.add_argument("--suite", default="", help="a suite from tests/suites.toml: its steps in order")
    ap.add_argument(
        "--areas",
        default="",
        help="comma-separated areas from tests/suites.toml: only their quick and browser tests (PARTIAL)",
    )
    ap.add_argument("--keep-going", action="store_true", help="with --suite or --areas, run on past a failing step")
    args = ap.parse_args()
    steps, quick_coverage = [], False
    toml = qa_layers.suites_toml()
    areas = [a for a in args.areas.split(",") if a]
    unknown = [a for a in areas if a not in toml["area"]]
    if unknown:
        ap.error(f"no test area {', '.join(unknown)}; pick from: {', '.join(toml['area'])}")
    if areas and (args.suite or args.quick or args.medium or args.slow or args.browser_only):
        ap.error("--areas picks its own tests: leave out --suite, --quick, --medium, --slow and --browser-only")
    if areas:
        steps = [toml["step"]["backend-quick"], toml["step"]["browser"]]
        args.quick = args.medium = True
    if args.suite:
        if args.suite not in toml["suite"]:
            ap.error(f"no suite {args.suite!r}; pick one of: {', '.join(toml['suite'])}")
        steps = [toml["step"][name] for name in toml["suite"][args.suite]["steps"]]
        args.quick, args.medium, args.slow = (any(s["layer"] == n for s in steps) for n in qa_layers.LAYERS)
        for step in steps:
            args.lanes = min(step.get("lanes", args.lanes), MAX_LANES)
            quick_coverage |= step.get("coverage", False) and step["layer"] == "quick"
            args.browser_shards = step.get("shards", args.browser_shards)
    _TIMINGS_PATH = os.path.join(args.out, "qa_timings.json")
    if args.browser_only:
        args.medium = True
    run = {"quick": args.quick, "medium": args.medium, "slow": args.slow}
    if not any(run.values()):
        run = {"quick": True, "medium": True, "slow": True}
    # A run that left anything out must never end in "safe".
    partial = []
    if args.only or args.skip:
        partial.append("browser tests were filtered with --only/--skip")
    if args.fast:
        partial.append("the regression test was skipped (--fast)")
    if args.touched:
        partial.append("the quick layer ran only the tests the changed files reach (--touched)")
    if areas:
        partial.append(f"only the tests picked for {', '.join(areas)} ran")
    if args.no_canaries:
        partial.append("the venue canaries were skipped (--no-canaries)")

    cov_folder = _start_coverage(args.out) if args.coverage or quick_coverage else None
    memory_log = os.path.join(args.out, "qa_memory.tsv")  # every pytest process appends to it (tests/conftest.py)
    with open(memory_log, "w"):
        pass
    os.environ["QA_MEMORY_LOG"] = memory_log
    t_start = time.time()
    checks: list[Check] = []

    c = Check("every test file is in a QA layer", "quick" if run["quick"] else ("medium" if run["medium"] else "slow"))
    rows, collect_error = qa_layers.collect()
    gaps = qa_layers.unlisted(rows, collect_error)
    c.ok = not gaps
    c.detail = "all listed" if not gaps else "never run by any layer: " + ", ".join(gaps)
    checks.append(c)

    def picked_files(layer: str) -> dict[str, list[dict]]:
        files = qa_layers.layer_files(rows, layer)
        return qa_layers.in_areas(files, areas, toml["area"]) if areas else files

    if areas:
        counts = {layer: sum(len(t) for t in picked_files(layer).values()) for layer in ("quick", "medium")}
        print(
            f"PICKED TESTS ONLY, not a full check: {', '.join(areas)} "
            f"({counts['quick']} quick and {counts['medium']} browser tests)",
            flush=True,
        )
        steps = [s for s in steps if counts[s["layer"]]]
        if not steps:
            c = Check(f"tests in {', '.join(areas)}")
            c.detail = "no tests found, so nothing was checked"
            checks.append(c)

    def quick_layer() -> list[Check]:
        print("=" * 70 + "\nQA QUICK: pure checks\n" + "=" * 70, flush=True)
        files = quick = picked_files("quick")
        if args.touched:
            reach = qa_layers.touched_tests([f for f in args.touched.split(",") if f], list(quick))
            if reach is None:
                print("a change outside Python source: running every quick test", flush=True)
            else:
                files = {f: quick[f] for f in reach}
                print(f"--touched: {len(files)} of {len(quick)} quick files reach the change", flush=True)
        t0 = time.time()
        out = run_files_side_by_side(files, "quick", args.lanes)
        if not args.coverage:  # the suite asked for the quick layer's coverage only
            os.environ.pop("COVERAGE_PROCESS_START", None)
        print(f"quick layer: {time.time() - t0:.1f}s wall clock", flush=True)
        return out

    # Slow and medium share nothing (own processes, own folders, the workspacees on their own ports): run together.
    def slow_layer() -> list[Check]:
        print("=" * 70 + "\nQA SLOW: real scans (each test its own process)\n" + "=" * 70, flush=True)
        files = qa_layers.layer_files(rows, "slow")
        slow = [f for f in files if not (args.fast and f.endswith("test_regression_real.py"))]
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=len(slow) + 1) as pool:
            parts = [pool.submit(run_python_test_file, f, "slow", files[f], False) for f in slow]
            canary = pool.submit(run_canaries, args) if not args.no_canaries else None
            out = [p.result() for p in parts] + (canary.result() if canary else [])
        print(f"slow layer: {time.time() - t0:.1f}s wall clock", flush=True)
        return out

    def medium_layer() -> list[Check]:
        print(
            "=" * 70 + f"\nQA MEDIUM: browser tests on {args.browser_shards} workspace(es), each on its own project "
            "copy\n" + "=" * 70,
            flush=True,
        )
        t0 = time.time()
        out, timings = run_browser_layer(args, picked_files("medium"))
        print(
            f"medium layer: {time.time() - t0:.1f}s wall clock; {json.dumps(timings, default=lambda x: round(x, 1))}",
            flush=True,
        )
        return out

    layers = {"quick": quick_layer, "medium": medium_layer, "slow": slow_layer}
    if steps or areas:  # a suite or picked areas: one step at a time, in its order, stopping at a failure
        run = dict.fromkeys(qa_layers.LAYERS, False)
        for step in steps:
            if not args.keep_going and any(not c.ok for c in checks):
                print("stopping: an earlier step failed (-KeepGoing runs the rest)", flush=True)
                break
            run[step["layer"]] = True
            checks += layers[step["layer"]]()
    else:
        if run["quick"]:
            checks += quick_layer()
        with ThreadPoolExecutor(max_workers=2) as pool:
            slow_f = pool.submit(slow_layer) if run["slow"] else None
            medium_f = pool.submit(medium_layer) if run["medium"] else None
            checks += (slow_f.result() if slow_f else []) + (medium_f.result() if medium_f else [])

    elapsed = time.time() - t_start
    print("=" * 70 + "\nQA SUMMARY\n" + "=" * 70)
    for c in checks:
        first_line = c.detail.splitlines()[0] if c.detail else ""
        print(f"  [{'FAIL' if not c.ok else 'SKIP' if c.skipped else 'PASS'}] {c.name}  {first_line}")
    n_fail = sum(1 for c in checks if not c.ok)
    print("-" * 70)
    print(f"{len(checks) - n_fail}/{len(checks)} checks passed, {elapsed:.1f}s total")
    timed = sorted((c for c in checks if c.seconds), key=lambda c: -c.seconds)
    work = sum(c.seconds for c in timed) or 1.0
    print("\nslowest ten (seconds, share of all test work):")
    for c in timed[:10]:
        print(f"  {c.seconds:7.1f}s  {100 * c.seconds / work:4.1f}%  {c.name}")
    try:
        prev = _last_seconds()
        prev.update({c.name: round(c.seconds, 1) for c in checks if c.seconds and c.name.startswith("tests/")})
        with open(_TIMINGS_PATH, "w") as fh:
            json.dump(prev, fh, indent=1)
    except OSError:
        pass
    print("\nheaviest ten tests (MB above where each started; over 3072 fails unless marked memory_heavy):")
    for mb, name in quality.heaviest_tests(memory_log):
        print(f"  {mb:7d}  {name}")
    big = quality.size_report()[0]
    if big:
        print(
            f"\nWARNING: {len(big)} source file(s) over {quality.SOURCE_WARN_LINES} lines, split them when you next touch them:"
        )
        print("  " + "\n  ".join(big))
    if n_fail:
        print("\nFAILURES, in full:")
        for c in checks:
            if not c.ok:
                print(f"--- {c.name} ---\n{c.detail}")
    if cov_folder and os.path.exists(os.path.join(HERE, "tools", "measurements", "test_coverage.py")):
        os.environ.pop("COVERAGE_PROCESS_START", None)
        print("\n" + "=" * 70 + "\nCOVERAGE: what no test reaches\n" + "=" * 70, flush=True)
        _run(
            [
                sys.executable,
                os.path.join(HERE, "tools", "measurements", "test_coverage.py"),
                "--py-data",
                os.path.join(cov_folder, "data"),
                "--rc",
                os.path.join(cov_folder, "coveragerc"),
                "--js",
                os.path.join(cov_folder, "js"),
                "--html",
                os.path.join(HERE, "workspace.html"),
                "--out",
                os.path.join(cov_folder, "report.json"),
            ]
        )
    elif cov_folder:
        os.environ.pop("COVERAGE_PROCESS_START", None)
        rc = os.path.join(cov_folder, "coveragerc")
        print(
            "\n" + "=" * 70 + "\nCOVERAGE: lines run by the tests, open_point_stitch and tools\n" + "=" * 70, flush=True
        )
        _run([sys.executable, "-m", "coverage", "combine", "--rcfile", rc, "--quiet"])
        _run([sys.executable, "-m", "coverage", "report", "--rcfile", rc, "--skip-covered", "--sort=cover"])
    text, code = verdict(checks, run, partial, elapsed)
    print("\n" + text)
    try:
        with open(os.path.join(args.out, "qa_verdict.txt"), "w") as fh:
            fh.write(text + "\n")
    except OSError:
        pass
    return code


if __name__ == "__main__":
    raise SystemExit(main())
