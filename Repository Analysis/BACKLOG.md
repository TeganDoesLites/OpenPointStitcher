# Product backlog and sprint plan

Owner: Tegan (Product Owner). Analysis and prompts: the watchdog session (writes only in `Repository Analysis/`).
Workers: Claude Code sessions, one ticket each, each on its own branch. Points use the Fibonacci scale (1 2 3 5 8 13).
Findings referenced as A1, B2 … live in `FINDINGS.md`.

**Sprint goal north star:** indoor placement error ≤ 6.35 mm (¼") between walls of different scans once 3+ site
measurements are entered, measured as leave-one-out error (OPS-11), with no regressions in `qa-medium`.

## Sprint 0: housekeeping (do first, ½ day)

| ID | Story | Pts | Findings | Prompt |
|---|---|---|---|---|
| OPS-00 | Park the uncommitted held-back-moves work on its own branch with a PR; clean the `;C` path artefacts; make `stitch.sh` refuse to run QA under MSYS | 2 | D1 D2 D3 | `prompts/OPS-00-housekeeping.md` |

## Sprint 1: "the right side of the wall" (accuracy P0s + watchdog)

| ID | Story | Pts | Findings | Prompt |
|---|---|---|---|---|
| OPS-01 | As a user, a scan that only saw the far face of a wall is never joined to the near face's group | 5 | A1 A2 | `prompts/OPS-01-wall-face.md` |
| OPS-02 | As a user, a measurement's two ends always come from two different scans, and I can see and choose which scan's copy I'm pinning | 3 | A5 | `prompts/OPS-02-measure-picking.md` |
| OPS-03 | As a user, Settle to measurements ignores bad face copies, respects the "other face" case and tells me what it dropped | 5 | A3 A4 | `prompts/OPS-03-robust-settle.md` |
| OPS-04 | The wall-thickness report never merges the two faces of a partition | 2 | A6 | `prompts/OPS-04-wall-report-faces.md` |
| OPS-05 | As a user, a run that stops making progress is flagged as stalled (and can be auto-stopped) rather than redlining the GPU forever | 3 | B1 B6 | `prompts/OPS-05-job-watchdog.md` |

Order: OPS-01 → OPS-02 and OPS-03 (both touch the measure code in `placement_bench.html`, so run them **one after the
other**, not in parallel) → OPS-04 and OPS-05 can run in parallel with anything (different files).

## Sprint 2: measurable accuracy and speed

| ID | Story | Pts | Findings | Prompt |
|---|---|---|---|---|
| OPS-11 | Accuracy harness: leave-one-out measurement error in mm, per project, in the run report and in QA | 5 | A8 | `prompts/OPS-11-accuracy-harness.md` |
| OPS-06 | Site measurements become constraints in the server-side 4-DOF solve, so Run respects the tape | 8 | A7 | `prompts/OPS-06-measurements-in-solver.md` |
| OPS-08 | Room membership: each scan's floor region and each wall face get a room id; faces join only within a room; adjoining-room scans are told apart | 8 | A1 A2 | `prompts/OPS-08-room-membership.md` |
| OPS-09 | Prune pair planning to likely neighbours (footprint + grid-FFT screen); target ≥ 3× faster full TEST run at equal accuracy | 5 | B2 B3 | `prompts/OPS-09-pair-pruning.md` |

OPS-11 lands first: it's the yardstick for OPS-06/08/09.

## Sprint 3: GUI and docs

| ID | Story | Pts | Findings | Prompt |
|---|---|---|---|---|
| OPS-12 | Menu restructure, consistent names, visible shortcuts, dead controls removed | 5 | C1 C2 C3 C4 C7 | `prompts/OPS-12-menus.md` |
| OPS-13 | Help covers every control; `tools/check_docs.py` keeps menus, help and README in step | 3 | C5 C6 | `prompts/OPS-13-docs.md` |
| OPS-14 | Status bar: job phase, GPU state, and an accuracy badge (median and LOO measurement error) always visible | 3 | — | `prompts/OPS-14-status-bar.md` |

## Icebox (ideas, not yet groomed)

- Per-scan scale check: iPhone LiDAR scale error (~0.3–1 %) is visible once measurements exist. Report a per-scan
  scale estimate first; only consider correcting it after OPS-11 shows it's real.
- Fit wall faces as robust planes on full-res points in a 0.4–2.0 m band (point-to-plane with a Huber loss) rather than from
  segment midpoints, for sub-cm face offsets.
- Learned wall-face side classifier: features = floor-band point counts per side, free-space ray hits from the scan
  centre, ceiling continuity. Train on the hand-labelled Apartment, judged by OPS-11 (same self-training rules as before:
  keep only if held-out labels hold).
- Free-space carving from the scan origin to every point (a voxel ray cast) gives "empty air" per scan. A wall face is
  the boundary between this scan's air and solid, which gives the face side for free.
- Stream large payloads to the job child instead of pickling all previews (B4). Guard against GPU caches in the server
  process (B5).

## Definition of Done (every ticket)

1. Work on branch `feat/OPS-xx-short-name` (or `fix/…`) cut from current `main`; never commit to `main`.
2. Tests added or updated; on Windows run QA with `powershell.exe -File stitch.ps1 qa-quick` (never `./stitch.sh` from
   Git Bash, which silently tests the baked image). `qa-medium` too if alignment or measurement code changed.
3. UI changes: `npm run build` in `ui-src`, then `python tools/build_react_ui.py`; restart the container before checking.
4. In-app help and README updated in the same PR for any user-visible change.
5. `projects/TEST` and `projects/My Apartment` are opened **read-only** (copy to a scratch project to test edits).
6. Commit message: imperative summary, a body that says why, the ticket ID; PR description lists acceptance criteria with
   check marks and before/after numbers where relevant.
7. Update `claude-logs/upgrade-log.md` with a short entry: what landed, what's left.
8. Never merge your own PR; Tegan merges.
