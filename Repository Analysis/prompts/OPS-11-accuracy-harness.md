# OPS-11 Accuracy harness: an honest mm number (5 pts)

Finding A8. Do this first in Sprint 2: it's the yardstick for OPS-06/08/09. Branch `feat/OPS-11-accuracy-harness`.

## Why

The goal is ¼" (6.35 mm) between walls of different scans once a few site measurements are entered. Today nothing
measures that honestly. A settle that fits all measurements will read near zero on the measurements it fitted.

## Do

1. Python module `open_point_stitch/accuracy.py`: given a project (placement + payloads + measurements), compute for each
   cross-scan measurement:
   - `diff_mm`: the layout reading minus site (port `measureReading` from `placement_bench.html` around 3043, including
     the face handling from OPS-01/03; first check whether OPS-06 already ported the venue walls and reuse it).
   - `loo_mm`: settle on **all other** measurements, then read this one (leave one out). Port the settle solve (or call
     OPS-06's server-side version if it has landed).
   - Summary: median and 90th percentile of |diff| and |loo|, count, and how many are within ¼".
2. CLI: `python -m open_point_stitch accuracy <project>` prints the table. Add it to the CLI help and both launchers'
   help (as `ml-status` was).
3. Add the summary to the run report (`reports/*.json`) and to the Measurements tab header ("LOO median 4.1 mm, 5/6
   within ¼").
4. QA: a synthetic project (`tests/synthetic_apartment.py`) with known truth, noise of 10–30 mm per scan and 4–6 fake
   measurements. Assert the LOO median after settle is below a threshold you measure and then lock in (start honest, e.g.
   current value + 10 %). This becomes the regression gate for later tickets.

## Acceptance

Numbers for *My Apartment* (read only, scratch copy) in the PR: diff and LOO, before any Sprint-2 change. Test in
`qa-medium`.
