# OPS-05 Job stall watchdog (3 pts)

Findings B1, B6. Independent. Branch `feat/OPS-05-job-watchdog`.

## Now

`open_point_stitch/jobs.py` `run_job_in_process` runs each job in a spawned child (own process group; Cancel kills the
group, which is good). The parent loop only reacts to Cancel or to the child exiting. If the child hangs (stuck CUDA
call, a pair that never converges, a deadlock in a thread pool) and stops sending progress, it keeps the GPU at 100 %
until a person notices.

## Do

1. **Heartbeat:** in `_child_main`, start a daemon thread that puts `("beat", time.time())` on the queue every 5 s. The
   parent records the last beat and the last *progress* time separately. A beat with no progress means "alive but stuck
   in one step"; no beat at all means the process is wedged.
2. **Stall rule:** if there's no progress message for `OPENPOINT_STALL_S` (default 600 s; also a Settings field under
   Resources), set progress detail to "no progress for N min in <phase>; it may be stuck. Cancel to stop it". If
   `OPENPOINT_STALL_KILL=1`, stop it as Cancel does and finish it as failed with that text. Never auto-kill while
   committing (state COMMITTING).
3. **Per-pair budget:** in `pipeline.register_pairs` (the pair loop around line 130), log and report any pair that runs
   longer than `pair_time_budget_s` (config; default 300). Report it; don't kill threads mid-CUDA.
4. **Cancel race (B6):** if `killpg` fails because the child hasn't called `setpgid` yet, retry for up to 1 s before
   falling back to `proc.kill()`.
5. Show the stall state in the bench's job status (wherever progress detail is shown now).

## Tests

`tests/test_server.py` or a new `tests/test_jobs_watchdog.py`: a dummy job fn that sleeps without progress. With
`OPENPOINT_STALL_S=2` it's reported stalled; with `STALL_KILL=1` it ends failed within ~3 s; a job sending progress every
second is never flagged. Mark as QUICK if under 10 s.

## Acceptance

Tests pass, `qa-quick` passes, Help has a short "When a run seems stuck" entry; README troubleshooting mentions the env vars.
