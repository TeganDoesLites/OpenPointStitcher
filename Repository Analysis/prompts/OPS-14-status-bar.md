# OPS-14 Always-visible status: job, GPU, accuracy (3 pts)

After OPS-05 and OPS-11. Branch `feat/OPS-14-status-bar`.

## Do

A slim bar at the bottom of the bench (React, `ui-src/src`; the page script feeds it through `bridge.js`, the way other
panels are fed):

- **Job:** phase + detail + elapsed time; the stall warning from OPS-05 in amber; click opens the run log.
- **GPU:** on/off and device name from `/api/gpu-status` (`limits.gpu_status`); "GPU busy" while a GPU job runs.
- **Accuracy:** from OPS-11, "Measurements: median 3.2 mm · LOO 4.1 mm · 5/6 within ¼"", coloured green ≤ 6.35 mm,
  amber ≤ 15 mm, red above. Click opens the Measurements tab. Updates live as scans move (reuse `measureReading`;
  throttle to ~4 Hz while dragging).
- **Selection:** n scans selected, locked count.

Keep it to one line at 1280 px wide. Hide the parts that have no data. Units follow the measurement unit setting
(`openpoint_measure_unit`).

## Acceptance

Browser test asserts the bar shows the job phase during a dummy job and the accuracy figure on a project with
measurements. Screenshot in the PR. Help entry "The status bar".
