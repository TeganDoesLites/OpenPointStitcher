# Audit findings — 2026-12-16

Read-only audit of `main` at 7023774 plus uncommitted work (held-back moves panel). Every finding cites the file and line it
comes from. Severity: **P0** breaks results, **P1** costs accuracy/speed/trust, **P2** polish.

## A. Accuracy: wall sides and site measurements (the Apartment bug)

| # | Sev | Finding | Evidence |
|---|---|---|---|
| A1 | P0 | The bench decides which face of a wall a scan saw by counting **all** of that scan's points 5–80 cm either side of the wall. A scan that sees through a doorway, past furniture or into the adjoining room can get it backwards. With no clear answer it silently returns `+1` (no "unsure"). The Python twin (`wall_checks._face_from_points`) already counts only points near the scan's **floor**, needs a 3:1 ratio and returns 0 when unsure ("through a window a scan sees things behind a wall, but not the floor right behind it"). The bench never got that fix. | `placement_bench.html:2959-2978` vs `open_point_stitch/wall_checks.py:200-211` |
| A2 | P0 | `venueWalls()` joins copies whose face normals agree and whose offsets are within 7 cm (`VW_OFFSET_M`) of the group median. A copy with a wrongly read face gets the far face's normal. It then joins that group whenever placement error plus wall thickness lands within 7 cm. With 10–30 mm placement noise and a 9–14 cm wall, that happens. | `placement_bench.html:2955, 2980-3031` |
| A3 | P0 | `settlePoses()` ties every same-group copy together at 1 cm weight (`SETTLE_FACE_M=0.01`) in plain least squares, with no outlier rejection. One wrong-face member pulls its whole scan by a wall thickness, and every measurement that touches it inherits the error. This matches "a scan whose wall is on the opposite side got added to a measurement group … completely throwing the alignments and measures". | `placement_bench.html:3059, 3085-3096` |
| A4 | P1 | `measureReading()` computes `facesAway` (a tape across the room would hit the wall's *other* face) but `settlePoses()` ignores it. The solve uses the clicked face either way. | `placement_bench.html:3046, 3098-3116` |
| A5 | P1 | Measuring only refuses the same *joined* wall. Both ends may be walls of the **same scan**, and `measureEndAt` silently picks whichever member copy is nearest the mouse. Product rule (Tegan): the two ends must come from different scans. In-app help says the opposite ("whether one scan sees both walls (a check on that scan)"). | `placement_bench.html:3161-3180`, `ui-src/src/helpText.js:18` |
| A6 | P1 | The wall-thickness report (`measure_walls` → `cluster_walls` → `_same_wall`) chains walls with **no face test at all**. Both faces of a partition merge into one "wall" and read as a thick, disagreeing band. `group_walls` (used for bent scans) has the face test and seed-only growth, but `measure_walls` doesn't use it. | `open_point_stitch/wall_checks.py:70-83, 106` vs `214-243` |
| A7 | P1 | Site measurements exist only in the browser. The server-side Run (`align_graph` 4-DOF solve) never sees them, so every automatic run can undo a settle. | `grep measurements open_point_stitch/` → only `project.py` bookkeeping |
| A8 | P1 | There is no honest accuracy number. Nothing reports leave-one-out error, i.e. each measurement predicted from the *others*. Without it "¼ inch" can't be claimed or tracked per PR. | — |
| A9 | P2 | Apartment data: 6 measurements, all between different scans. `Point Cloud 2026-10-26 17-44-10` is in 4 of 6, so it's the first suspect for A1/A2. | `projects/My Apartment/placement.json` (read only) |

## B. Speed, GPU and memory

| # | Sev | Finding | Evidence |
|---|---|---|---|
| B1 | P1 | **No stall watchdog.** A job child that hangs (stuck CUDA call, a pair that never converges) and sends no progress runs at full GPU load until a human presses Cancel. The parent loop only watches for cancel and for process exit. | `open_point_stitch/jobs.py:302-360` |
| B2 | P1 | Full stitch on TEST (14 scans) plans 91 pairs at about 2 min each, roughly 3 h a run (upgrade log). The grid aligner's FFT scoring (1–15 s/pair) and footprint overlap could prune to the k most likely neighbours first. | `claude-logs/upgrade-log.md`, `open_point_stitch/server.py:1090-1128`, `align_grid.py` |
| B3 | P2 | `ransac_max_iteration = 4_000_000`. Check that the confidence exit really fires on real scans; on poor pairs this is the CPU hog. | `open_point_stitch/config.py:40` |
| B4 | P2 | Each job pickles `dict(app.payloads)` (every scan's preview) into the child. Fine at 14 scans, a memory spike at 100+. | `open_point_stitch/jobs.py:313-316` |
| B5 | P2 | GPU clouds and NN indexes are cached on `Prepared` objects for each radius and never freed. Harmless while each job is its own process (it is today); it becomes a leak if anything starts running alignment in the server process. Add a guard/test. | `open_point_stitch/align_gpu.py:156-205` |
| B6 | P2 | Cancel race: if Cancel lands before the child calls `os.setpgid`, `killpg` fails and only the child is killed, not its ProcessPool workers. | `open_point_stitch/jobs.py:262-266, 289-293` |

Good news (verified): every job runs in its own process group and Cancel kills the group (`jobs.py:262-266`), so a stopped job doesn't keep the GPU busy.

## C. GUI, naming and in-app docs

| # | Sev | Finding | Evidence |
|---|---|---|---|
| C1 | P1 | Menus mix kinds of command. **File** holds exports *and* an analysis tool ("Check wall thickness (inches)"). **Edit** holds undo, selection, scan review *and* run review ("Review held-back moves"). There's no Measure/Tools/Export grouping. The measure workflow, the key accuracy tool, lives only in a toolbar tool plus a tab. | `ui-src/src/MenuBar.jsx:12-50` |
| C2 | P1 | Terminology drift: "anchors" (Edit > Clear all anchors), "links" (View > Links between scans; Settings "Largest move a link may make"). | `MenuBar.jsx:38,77`, `SettingsModal.jsx:197` |
| C3 | P2 | Dead control: View > Mouse > "Mouse snapping / magnetism" ("Reserved for later"), next to the real "Magnetic wall snapping". | `MenuBar.jsx:91-94` |
| C4 | P2 | "Rebuild previews" tooltip says it reloads the page; label and behaviour disagree. No menu item shows its keyboard shortcut. | `MenuBar.jsx:17` |
| C5 | P1 | New features have no Help entries: wall-corner keypoints, density-grid matching (no `helpAnchor`), live fit, magnetic wall snapping, held-back review, settle to measurements. | `SettingsModal.jsx:144-156`, `helpText.js` |
| C6 | P2 | `tools/check_docs.py` is referenced by `stitch.sh qa` but does not exist (upgrade log). No automated check that help, menus and README agree. | `claude-logs/upgrade-log.md` |
| C7 | P2 | Comment says Display is a modal, but Display is a section of the View popover. | `MenuBar.jsx:8-10` |

## D. Repo hygiene / process

| # | Sev | Finding |
|---|---|---|
| D1 | P1 | Uncommitted work on `main` (held-back moves panel: `server.py`, `placement_bench.html`, `MenuBar.jsx`, `README.md`, `tools/qa_layers.py`, new `tests/test_held_back.py`). Move it to a feature branch and open a PR before any sprint work starts. |
| D2 | P2 | Stray Windows path-conversion artefacts in the root: `out-qa;C`, `scans;C`, `tests;C`, `tools;C`, `placement_bench.html;C`, `projects-qa;C`, `scans-regression;C`. Inspect, then delete and git-ignore. |
| D3 | P2 | QA run from Git Bash silently tests the baked image, not the working tree (upgrade log). Workers on Windows must run `powershell.exe -File stitch.ps1 qa-quick`. Make `stitch.sh` detect MSYS and refuse. |
