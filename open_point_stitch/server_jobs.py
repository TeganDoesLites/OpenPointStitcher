"""The frame every workspace job runs in: thread cap, cancel and failure handling."""

from __future__ import annotations

import contextlib
import functools
import logging
import os
from typing import TYPE_CHECKING

from open_point_stitch import limits
from open_point_stitch.server_placement import _placement_path

if TYPE_CHECKING:
    from open_point_stitch.server_session import App

log = logging.getLogger(__name__)


def _thread_cap(params: dict):
    """A one-shot thread cap for one stage when the page asked for one; otherwise a context that does nothing."""
    threads = params.get("threads")
    return limits.limited_to(int(threads)) if threads else contextlib.nullcontext()


def _finish_cancelled(app: App, job_id: str, what: str, exc: BaseException) -> None:
    log.info("%s cancelled: %s", what, exc)
    app.jobs.finish_cancelled(job_id, {"cancelled": True, "reason": str(exc)})


def _job(failed: str, needs: str | None = None):
    """The frame every job function shares: when `needs` names the action, a saved placement must exist first; any
    error reaches the job, not the log alone. Cancelling stays inside each job, where it knows what is written."""

    def wrap(fn):
        @functools.wraps(fn)
        def run(app: App, job_id: str, params: dict) -> None:
            try:
                if needs and not os.path.exists(_placement_path(app.out_dir)):
                    app.jobs.fail(job_id, f"No saved placement yet. Save a placement before {needs}.")
                    return
                fn(app, job_id, params)
            except Exception as exc:  # noqa: BLE001 - job errors must reach the job, not the log alone
                log.exception(failed)
                app.jobs.fail(job_id, f"{type(exc).__name__}: {exc}")

        return run

    return wrap
