"""The server side of a job, for tests that run stand-in jobs in their own process (jobs.run_job_in_process)."""

from __future__ import annotations

import threading
import time

from open_point_stitch.jobs import JobStore, run_job_in_process


class JobApp:
    """Just enough of the server's app for a job process: folders, previews, a lock and the job store."""

    def __init__(self, out_dir, payloads=None):
        self.scans_dir = self.out_dir = str(out_dir)
        self.payloads, self.build_errors, self.build_events = payloads or {}, {}, {}
        self._lock = threading.Lock()
        self.jobs = JobStore()


def wait_phase(app, job, phase, limit=60):
    t0 = time.time()
    while app.jobs.get(job)["progress"]["phase"] != phase:
        assert time.time() - t0 < limit, app.jobs.get(job)
        time.sleep(0.05)


def launch(app, target, wait_for=None, params=None):
    """(job id, thread): runs target ("module:function") as a job in its own process, from a thread as the server
    does; waits until the job reports phase wait_for, if given."""
    job = app.jobs.create("test")
    th = threading.Thread(target=run_job_in_process, args=(app, job, target, params or {}))
    th.start()
    if wait_for:
        wait_phase(app, job, wait_for)
    return job, th
