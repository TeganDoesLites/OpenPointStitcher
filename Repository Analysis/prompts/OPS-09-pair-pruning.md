# OPS-09 Faster runs: register likely neighbours, not every pair (5 pts)

Findings B2, B3. After OPS-11 (to prove accuracy doesn't drop). Branch `perf/OPS-09-pair-pruning`.

## Now

A full stitch of *TEST* (14 scans) plans 91 pairs at about 2 min each, roughly 3 h (`claude-logs/upgrade-log.md`). The
server path already filters by surfaces (`server.py` around 1090-1128, `candidate_pairs`,
`adjacency_feature_min_frac`); the CLI `stitch_folder` path may not (check). The new grid aligner
(`open_point_stitch/align_grid.py`) scores a pair in 1–15 s with an FFT and found the right pose in its top-5 on most
Apartment pairs.

## Do

1. Measure first: time per stage for a full *TEST* run (the logs in `out/stitch-TEST/` may already have it). Write the
   baseline in the PR.
2. Screen: score every pair with the grid aligner's coarse FFT only (no refinement), keep for each scan its top k (default
   4) partners plus any pair the surface filter keeps, and make sure the kept graph is connected (add the best bridging
   pairs if not). Config `pair_screen_k`, Settings slider "Pairs per scan to try".
3. Check that `ransac_max_iteration = 4_000_000` (`config.py:40`) exits early on real pairs. Log the iteration count. If it
   often runs to the cap, lower it or add a time cap, and measure the effect.
4. Keep the result deterministic (`tools/hunt_nondeterminism.py`).

## Acceptance

Full *TEST* run time and OPS-11 metrics (on *My Apartment*) before/after in the PR. Target ≥3× faster with LOO not
worse than +0.5 mm. `qa-medium` passes. README: a sentence on the new setting.
