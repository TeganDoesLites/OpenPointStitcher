"""Tests for the job watchdog (OPS-05): a job that goes quiet is reported as stuck, and with OPENPOINT_STALL_KILL=1
stopped as failed; a job that keeps reporting is never flagged; a job saving its results is never stopped; Cancel keeps
trying while the job has not made its process group yet; pairs that run past their time budget are reported."""
from __future__ import annotations

import logging
import os
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from open_point_stitch import jobs  # noqa: E402
from open_point_stitch import pipeline  # noqa: E402
from open_point_stitch.config import PipelineConfig  # noqa: E402
from open_point_stitch.jobs import JobStore, run_job_in_process  # noqa: E402

ME = "test_jobs_watchdog"            # this file, as the job processes import it


# ---- stand-in jobs, run in the job's own process --------------------------------------------------------------
def quiet_job(app, job_id, params):
    """Says one thing, then sits in one step without a word."""
    app.jobs.set_progress(job_id, "one long step", "")
    time.sleep(30)
    app.jobs.finish(job_id, {"never": True})


def chatty_job(app, job_id, params):
    """Reports twice a second for 4 s: longer than the stall limit in total, never quiet for that long."""
    for k in range(8):
        app.jobs.set_progress(job_id, "busy", f"step {k}")
        time.sleep(0.5)
    app.jobs.finish(job_id, {"ok": True})


def quiet_while_saving(app, job_id, params):
    app.jobs.set_progress(job_id, "saving", "")
    app.jobs.commit(job_id)
    time.sleep(3)
    app.jobs.finish(job_id, {"saved": True})


# ---- the server side ----------------------------------------------------------------------------------------------
class _App:
    def __init__(self, out_dir):
        self.scans_dir, self.out_dir = out_dir, out_dir
        self.payloads, self.build_errors, self.build_events = {}, {}, {}
        self._lock = threading.Lock()
        self.jobs = JobStore()


class _Env:
    """Set the watchdog's environment variables for one test."""

    def __init__(self, **values):
        self.values, self.saved = values, {}

    def __enter__(self):
        for k, v in self.values.items():
            self.saved[k] = os.environ.get(k)
            os.environ[k] = v
        return self

    def __exit__(self, *exc):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _start(app, fn):
    job = app.jobs.create("test")
    th = threading.Thread(target=run_job_in_process, args=(app, job, f"{ME}:{fn}", {}))
    th.start()
    return job, th


def _wait_phase(app, job, phase, limit=60):
    t0 = time.time()
    while app.jobs.get(job)["progress"]["phase"] != phase:
        assert time.time() - t0 < limit, app.jobs.get(job)
        time.sleep(0.05)


# ---- the tests -----------------------------------------------------------------------------------------------------
def test_a_quiet_job_is_reported_as_stuck_and_keeps_running():
    with tempfile.TemporaryDirectory() as tmp, _Env(OPENPOINT_STALL_S="2", OPENPOINT_STALL_KILL="0"):
        app = _App(tmp)
        job, th = _start(app, "quiet_job")
        _wait_phase(app, job, "one long step")
        t0 = time.time()
        while not app.jobs.get(job).get("stalled"):
            assert time.time() - t0 < 4, app.jobs.get(job)
            time.sleep(0.05)
        j = app.jobs.get(job)
        assert j["state"] == "running", j
        assert j["progress"]["phase"] == "one long step", j
        detail = j["progress"]["detail"]
        assert detail.startswith("no progress for") and "in one long step" in detail and "Cancel" in detail, detail
        assert j["stalled"]["beating"] is True, j      # the heartbeat says the process is alive, just stuck
        app.jobs.request_cancel(job)
        th.join(10)
        assert app.jobs.get(job)["state"] == "cancelled"


def test_with_stall_kill_a_quiet_job_ends_failed_within_a_few_seconds():
    with tempfile.TemporaryDirectory() as tmp, _Env(OPENPOINT_STALL_S="2", OPENPOINT_STALL_KILL="1"):
        app = _App(tmp)
        job, th = _start(app, "quiet_job")
        _wait_phase(app, job, "one long step")
        t0 = time.time()
        th.join(10)
        took = time.time() - t0
        j = app.jobs.get(job)
        assert j["state"] == "error", j
        assert "stopped automatically" in j["error"] and "one long step" in j["error"], j
        assert took < 5.0, f"took {took:.1f} s after the last progress"   # 2 s limit + margin for a busy QA box


def test_a_job_that_keeps_reporting_is_never_flagged():
    with tempfile.TemporaryDirectory() as tmp, _Env(OPENPOINT_STALL_S="2", OPENPOINT_STALL_KILL="1"):
        app = _App(tmp)
        job, th = _start(app, "chatty_job")
        flagged = False
        while th.is_alive():
            flagged = flagged or bool(app.jobs.get(job).get("stalled"))
            time.sleep(0.05)
        th.join()
        j = app.jobs.get(job)
        assert j["state"] == "done" and j["result"] == {"ok": True}, j
        assert not flagged and not j.get("stalled"), j


def test_a_job_saving_its_results_is_never_stopped_by_the_watchdog():
    with tempfile.TemporaryDirectory() as tmp, _Env(OPENPOINT_STALL_S="1", OPENPOINT_STALL_KILL="1"):
        app = _App(tmp)
        job, th = _start(app, "quiet_while_saving")
        th.join(30)
        j = app.jobs.get(job)
        assert j["state"] == "done" and j["result"] == {"saved": True}, j


def test_stall_settings_read_the_environment():
    with _Env(OPENPOINT_STALL_S="45", OPENPOINT_STALL_KILL="1"):
        assert jobs.stall_settings() == (45.0, True)
    with _Env(OPENPOINT_STALL_S="not a number", OPENPOINT_STALL_KILL=""):
        assert jobs.stall_settings() == (jobs.STALL_S_DEFAULT, False)
    assert "10 min" in jobs.stall_message(600, "pair 3/9", True)
    assert "stopped answering" in jobs.stall_message(5, "x", False)


# ---- Cancel pressed before the job made its process group ------------------------------------------------------
class _FakeProc:
    pid = 123456

    def __init__(self):
        self.killed = False

    def is_alive(self):
        return True

    def kill(self):
        self.killed = True


def _with_killpg(fake, fn):
    real = getattr(jobs.os, "killpg", None)
    jobs.os.killpg = fake
    try:
        return fn()
    finally:
        if real is None:
            del jobs.os.killpg
        else:
            jobs.os.killpg = real


def test_cancel_retries_the_group_until_the_job_has_made_it():
    calls = []

    def killpg(pid, sig):
        calls.append(pid)
        if len(calls) < 3:
            raise ProcessLookupError("no such group yet")

    proc = _FakeProc()
    _with_killpg(killpg, lambda: jobs._stop_group(proc))
    assert len(calls) == 3 and not proc.killed


def test_cancel_falls_back_to_the_process_after_a_second():
    def killpg(pid, sig):
        raise ProcessLookupError("no such group")

    proc = _FakeProc()
    t0 = time.time()
    _with_killpg(killpg, lambda: jobs._stop_group(proc))
    took = time.time() - t0
    assert proc.killed and 0.9 <= took < 2.0, took


# ---- the per-pair time budget ------------------------------------------------------------------------------------
def test_pairs_over_the_time_budget_are_logged_and_reported():
    prepared = [SimpleNamespace(name=f"s{k}", n_down=100 + k, index=k) for k in range(3)]

    def fake_register(a, b, cfg, **kw):
        time.sleep(0.3 if {a.name, b.name} == {"s0", "s2"} else 0.0)
        return SimpleNamespace(source=a.index, target=b.index, source_name=a.name, target_name=b.name)

    real = pipeline.register_pair
    pipeline.register_pair = fake_register
    records = []
    handler = logging.Handler()
    handler.emit = records.append
    pipeline.log.addHandler(handler)
    try:
        cfg = PipelineConfig(pair_time_budget_s=0.15)
        results = pipeline.run_pairwise(prepared, [(0, 1), (0, 2), (1, 2)], cfg)
    finally:
        pipeline.register_pair = real
        pipeline.log.removeHandler(handler)
    assert all(r.elapsed_s is not None for r in results)
    over = pipeline.slow_pairs(results, cfg.pair_time_budget_s)
    assert [s["pair"] for s in over] == ["s0 <-> s2"], over
    assert any("over the" in r.getMessage() and "s0 <-> s2" in r.getMessage() for r in records)
    summary = pipeline.pair_time_summary(results, cfg.pair_time_budget_s)
    assert summary["n_pairs"] == 3 and summary["slowest"][0]["pair"] == "s0 <-> s2" and summary["over_budget"] == over
    assert pipeline.slow_pairs(results, 0) == []            # 0 turns the report off


def test_the_default_budget_is_five_minutes():
    assert PipelineConfig().pair_time_budget_s == 300.0


if __name__ == "__main__":
    from support import run_tests
    raise SystemExit(run_tests(globals()))
