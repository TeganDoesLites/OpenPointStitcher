# Changelog

All notable changes, newest first. Versions follow `major.minor.patch`: a new minor version for new features, a
patch for fixes. One line per change.

## Unreleased

You can now go back and clean any scans you like, at any time, whether or not you have reviewed them before. While you
clean one, the rest of the aligned scans can show faintly behind it, so you can see where it sits in the building.

- Choosing scans to clean
  - **Choose scans to clean...** above the scan list lets you tick any number of scans and go through them in turn.
  - **Previous** joins Next scan in the review panel, and the scans you picked stay selected after Done.
  - A green tick in the scan list marks the scans you have reviewed.
  - Review selected no longer skips selected scans that sit inside a closed layer.
- Seeing the other scans
  - **show other scans** in the review panel draws the rest of the placed scans faintly, with a slider for how strongly.
  - They are only for looking at: selecting and removing still touch one scan only.

You can now pick which tests to run, so checking a small change no longer means waiting for all of them.

- Pick your own tests
  - `.\stitch.ps1 qa pick` shows a menu of areas, such as cleaning, doors, layers or export, and runs only those tests.
  - You can also name them: `.\stitch.ps1 qa pick cleaning doors`. `./stitch.sh qa pick` works the same.
  - Every picked run says it is not a full check. `qa all` is still the one to run before updating the workspace.

## 0.70.36

- Right panel in a small window: Move step keeps the room its controls need, Selected gets the rest and scrolls with a
  visible scrollbar, so the turn buttons and pitch and roll are always reachable. A Selected height you drag is kept
  whenever it fits; double-click the divider to go back to the automatic split.

## 0.70.35

- Floors that do not line up are kept apart: walls on different layers are no longer measured as one thick wall in the
  wall thickness report (and so in the wall thickness settling uses), joined into one tall face in the 3D drawing and
  the wall pictures, or paired as two sides of one wall in the plan, unless an anchor joins their scans. A plan of
  every layer cuts each floor 1.0 to 1.6 m above its own floor. Projects without layers are unchanged.
- Nothing floats over the scan any more. What the placement is (Mixed, unsaved changes), the tool hint, job notices
  and the view readout moved to the status bar; the last automatic align's seed summary heads the Messages tab; the
  version is in the view readout's hover text. Notices with buttons (review the next one, floor preview, scans that
  did not connect, the measure form) sit above the view, under the review panel.
- In a small window the review panel is shorter: short labels (More, Reviewed) with the full wording on hover, and the
  tools and history share a row, so the scan name and buttons are no longer cut off. With the review panel open the
  bottom tabs give way first, and the Y and Z slice bars sit between the zoom slider and the X bar at a usable length.
- The right panel shows MOVE STEP once.

## 0.70.34

- The Progress window opens centred, moves and resizes (remembered, kept on screen, with a reset); so does the
  held-back move panel, which now opens at the top right, clear of the slice bars and the scan list. Every dialog opens
  centred; Help shows each topic's title once and moves and resizes too. Messages moved to a bottom tab beside Links from runs, and the newest one shows on the status bar; the
  right panel's lower zone is Move step. The "did not connect" notice is one line with a list to pick from.
- The review panel is docked above the view instead of covering the scan, and reorganised: the scan and the
  finishing buttons on top, then the tool, that tool's controls only, and history, then whole-scan jobs; one-line hint.
- The workspace fits small windows: the view keeps at least half the window, the top bar fits in two rows (icons only
  when narrow), and side and bottom panels narrow, then shut for now, coming back at their sizes on a bigger window.
- Slice bars: dragging an end now moves only that end; the other end stays put. Dragging the middle still moves the
  whole slice. Thin slices keep both ends and the middle easy to grab.
- The app name in the top left is larger and on one line. The open project's name is now in the browser tab title.
- The check for bent scans compares a scan's walls only with scans on the same layer, or joined to it by an anchor,
  so floors that do not line up are no longer reported as bent. Projects without layers are checked as before.
- **Unlink selected** and **Unlink all** on the Links from runs tab and in the Edit menu: the matches are forgotten so
  the next run tries those scans again, and no scan moves. Unlinking, one row or many, can now be undone.
- Saving no longer empties the Links from runs table: the last run's results, and the pairs you unlinked, are still
  there after a reload. Linking a row again brings its result back.
- The Links from runs tab lists only links in use (matched, kept placement, fine-tuned, stale); rejected, unlinked and
  untried pairs show with **Show all pairs**, which is remembered.

## 0.70.33 (2026-12-24)

- New in-app help content in `ui-src/src/help/`: 59 short topics in 12 sections, from getting started to
  troubleshooting, with a topic list (`index.json`) for the Help window.
- The interface is rebuilt on Mantine with a new layout: File, Edit, View, Settings and Help menus; a right sidebar in
  two resizable, hideable zones; a two-panel start screen; a progress window with the log and Cancel; a Help window
  with a topic list; Licences and terms of use; Report a bug (opens a prefilled GitHub issue in your browser).
- Colour themes are data in `ui-src/src/theme.js` and the CSS is plain, sectioned files in `ui-src/src/styles/`;
  `stitch.ps1 ui` / `stitch.sh ui` rebuild the interface. Synthwave is the default look; Higher contrast and a
  Colour-blind mode (Okabe-Ito colours, line styles on the view) are new in Settings > Appearance.
- Fonts (Oami, Exo 2.0) ship in `fonts/` and are served by the workspace, so the page stays offline.
- A stitch where one pair of scans hits an error records that pair as not linked, with the error, and carries on, so
  the report is always written. QA counts a skipped test as skipped, not passed, and says PARTIAL instead of SAFE
  when a real-scan test skips or the venue canaries are missing.

## 0.70.32 (2026-12-24)

- The workspace server is split into modules by job; QA now fails a package file over 1,500 lines and holds each
  area under a fixed near-copy ceiling.

## 0.70.31 (2026-12-24)

- Settle to measurements, and the run's hold to them, compare two scans' copies of a wall where they overlap and pull
  at both ends, so a scan turned a degree or two is turned back instead of slid; copies are joined the same way.

## 0.70.30 (2026-12-24)

- `python tools/dupscan.py --volume` reports comment, docstring and code lines per file; stale code comments
  corrected.

## 0.70.29 (2026-12-24)

- QA fails when a function name is defined in two modules without a listed reason (`python tools/dupscan.py --names`).

## 0.70.28 (2026-12-24)

- The start screen and its New project, Open, Import existing work and Import scans dialogs use the same controls as
  the rest of the workspace. Escape closes a dialog, and a missing project name is now said inside the dialog.

## 0.70.27 (2026-12-24)

- Plan view: doors and windows drawn on an OPENINGS layer when a scan saw through them, and on OPENINGS_UNSURE
  (switched off) when it did not; wall faces seen from one side only on ONE_SIDED, ticked on the unscanned side.

## 0.70.26 (2026-12-24)

- Line up floors: each layer turned and shifted as one piece onto the layers already placed, from the full-height walls
  they share, with a preview, undo and a report; a layer is left alone, with the reason, when the walls cannot tell.

## 0.70.25 (2026-12-24)

- Layers (floors): group scans that are meant to line up. Runs only match scans within one layer unless an anchor joins
  two, the report lists layers, and the plan and 3D exports can draw one layer or all of them.
- Layers: the merged points (.pts) export can take one layer, site measurements join wall copies only within a layer,
  and deleting a layer moves its scans to the layer above.

## 0.70.24 (2026-12-24)

- The X, Y and Z slice bars no longer shift sideways as their numbers change.

## 0.70.23 (2026-12-23)

- A status bar along the bottom of the workspace: the running job (amber when stuck), the graphics card, how the
  layout reads against your site measurements, live as you move scans, and the selection.

## 0.70.22 (2026-12-23)

- Export surfaces (OBJ): every flat surface the scans saw as a flat polygon, low and mid detail, with gaps left open and
  no polygon passing through another; also as a DXF of 3D faces. Export > Surfaces (OBJ): low / mid.

## 0.70.21 (2026-12-23)

- Learn from my choices: the held-back panel asks A, B, a blend or No difference, and after 20 answers the tool tunes
  its judge to them on this computer, only when that agrees with you more often. Settings shows how often; Forget resets it.

## 0.70.20 (2026-12-23)

- Walls seen from both sides: settle keeps the two sides one wall's thickness apart instead of pulling them together,
  and a run from your placement scores them the same way. Check wall thickness saves the project's own thickness.

## 0.70.19 (2026-12-23)

- Measure: an end clicked on the side of a wall facing the next room moves to that wall's other side, the side facing
  the other end, when a scan saw that side. The status line says so.

## 0.70.18 (2026-12-23)

- Help shows every entry it has, in a new Tools, explained tab; tools in the Measure, Run and View menus and the
  Measurements tab get a "?" to it, and every menu and Settings control has hover text. The levelling, wall search
  and furniture settings now say correctly that Rebuild previews keeps previews already built.

## 0.70.17 (2026-12-23)

- Start screen: full-window art with a neon title, in one of three styles you pick at the bottom of the panel.

## 0.70.16 (2026-12-23)

- New start screen art: one of two point-cloud pictures, picked each time the page loads.

## 0.70.15 (2026-12-23)

- Slice sliders are bars: drag the middle to move a slice, an end to thicken or thin it around its middle (Shift: one
  end). A slice can be made as thin as the Thinnest slice setting, now down to 0.5 cm, and stays grabbable.

## 0.70.14 (2026-12-23)

- Menus grouped by task (File, Edit, Scan, Measure, Run, Export, View), with icons and each item's keyboard shortcut
  shown. The boxes you draw between scans are called anchors everywhere; the unused mouse snapping switch is gone.

## 0.70.13 (2026-12-23)

- Plan view: soft colour pictures of the scans to trace over (from above, and one per wall face seen), placed by a
  world file and an UNDERLAY frame in the DXF, with the wall pictures as a 3D OBJ. Settings > Exporting.

## 0.70.12 (2026-12-23)

- Fix a measurement: edit a saved measurement's ends (drag a handle, click a wall, or pick the scan from a list) or its
  distance, with the same two-scan rule as a new one. Enter keeps, Esc puts it back; a change after a settle marks it out of date.

## 0.70.11 (2026-12-23)

- Plan view (DXF): the floor and ceiling pieces the scans agree on are drawn on FLOORS and CEILINGS layers, each labelled with
  its height (sloped ceilings give their range). A piece that cannot be found is left out; the drawing is never held up.

## 0.70.10 (2026-12-23)

- Plan view (DXF): the project's site measurements are drawn as lines on a MEASUREMENTS layer (each labelled with the tape
  and the layout's distance), and a NOTES layer carries a 1 m scale bar, the list of scans used, and a reminder that a gap in
  a wall line means that face was not scanned.

## 0.70.9 (2026-12-23)

- Plan view (DXF): floors, ceilings and full-height walls are on a WALLS layer, and furniture and other clutter are on
  CLUTTER_LOW, CLUTTER_MID and CLUTTER_HIGH layers by height, so they can be switched off in a drawing program. Settings >
  Exporting can turn it off for the single PLAN_CUT layer. The split is a guess from shape and height. Nothing is removed
  from the scans or the point export.

## 0.70.8 (2026-12-23)

- Settings > Aligning: "Hold site measurements after a run" (on by default). An automatic run now ends by settling its layout to
  the project's site measurements, so it cannot undo a layout that reads true. It never slides a scan more than 25 cm and
  leaves the run's answer alone if the measurements do not come closer. The run's report lists each measurement before
  and after.

## 0.70.7 (2026-12-23)

- The scan list, the right panel and the links table all resize the same way: drag, arrow keys (Shift for bigger steps) or
  double-click for the usual size. A side panel can be up to 40% of the window wide. Each project remembers its panel
  sizes and which panels were shut, and a smaller window pulls them back inside.

## 0.70.6 (2026-12-22)

- Settings > Aligning: a "Pairs per scan to try" slider. Align first scores every pair quickly and matches only each
  scan's best few partners (4 by default, 0 for every pair), so big projects run faster. It is saved with the project.

## 0.70.5 (2026-12-22)

- Measurements tab: "check accuracy" reads every measurement between two scans as placed and again with that
  measurement left out of the settle, and reports the median, the 90th percentile and how many are within a quarter
  inch. It moves nothing. The same check is a command (`accuracy <project name>`) and is added to each alignment
  run's saved report.

## 0.70.4 (2026-12-22)

- A project left open and idle no longer slowly eats memory. The zoom, scale, clip and settings controls were asking
  the browser to redraw themselves every frame even when nothing had changed; they now do nothing until something
  changes. Idle memory growth in the test browser went from about 7.6 MB a minute to none, and idle script work
  fell by about three quarters.

## 0.70.3 (2026-12-21)

- Furniture is no longer drawn as a wall. A wall whose points the point classifier calls 90% furniture or more (a TV,
  a speaker cabinet, a hutch) is left out of the walls and listed as rejected with the reason. A real wall partly
  hidden behind furniture, and any wall standing floor to ceiling, always stays. The points themselves are never
  touched. Setting: "Leave furniture out of the walls" (Preparing scans), on by default; it takes effect when previews
  are rebuilt.

## 0.70.2 (2026-12-21)

- Settle to measurements keeps each wall's copies grouped as they were when it started, so moving scans can no longer
  change which copies pull on each other part-way through.
- A measurement now reads the same in the Measurements tab and in the settle: on the two wall copies you clicked. The
  tab used to read the joined walls while the settle read the clicked copies, so one measurement could show two
  different numbers. A row says when the copies of a joined wall disagree by more than 5 cm.

## 0.70.1 (2026-12-21)

- The launcher (`stitch.ps1`) no longer stops on Docker's ordinary progress messages when its output is piped or
  redirected, and a Docker failure during `workspace-update` now stops it before the running workspace is replaced.

## 0.70.0 (2026-12-17)

The main screen is now called the workspace, and alignment is faster and measures walls more carefully.

### Accuracy

- Site measurements read the right walls. Each scan's copy of a wall now knows the side it was seen from, so a
  wall's two faces are no longer joined into one (copies used to be turned one way round and joined within 5 cm,
  averaging across a thin wall, trim or a door face). Copies of one face are joined within 7 cm of the group's
  middle copy, and the joined wall sits at that middle copy instead of the average, so one scan's stray copy no
  longer drags it. The Measurements tab marks a measurement whose clicked wall was seen from the room behind it.
  On My Apartment the typical error against the tape went from 21 to 18 mm and the worst from 56 to 38 mm.
- Settle to measurements (Measurements tab): moves scans in plan, turn and x, y, so the site measurements read as
  taped while each wall's copies from different scans stay together. The reference scan and locked scans stay
  still, Undo puts everything back, and nothing is saved until Save. Only measurements between walls of two
  different scans pull: an error inside one scan cannot be fixed by moving scans. On My Apartment it moved scans
  up to 45 mm and 0.8 degrees; judged on each measurement left out of the settle in turn, the typical error went
  from 18 to 15 mm and the worst from 38 to 27 mm, and copies of one wall face agree more closely (48 to 28 mm).
- A scan's side of a wall is read from its floor points. A copy that cannot tell is kept apart from copies that can, and
  measure mode draws which side each joined wall was seen from (#2).
- The wall report reads each face of a wall apart, and gives the body thickness from the paired faces (#5).
- A face's thickness is measured on the surface itself, not on the furniture and trim near it (#7).
- A site measurement's two ends must be walls of two different scans; the page says so when the second pick is the same
  scan as the first (#6).
- Settle to measurements ignores a wall copy more than 5 cm from every other scan's copy, and leaves out a measurement
  read from behind its wall, saying which (#12).

### Speed

- Each scan tries its best four partners instead of every pair, and per-scan work is done once, not once per pair: 3.6
  times faster on My Apartment (#14).
- A job that stops making progress is flagged as stuck after 10 minutes (`OPENPOINT_STALL_S`), can be stopped
  automatically, and has a time budget per pair; Cancel retries if the first try fails (#3).

### Workspace

- **Renamed: the bench is now the workspace** (#17). `stitch.ps1 workspace`, `workspace-update`, `workspace-stop` and
  `workspace-logs` (and the same in `stitch.sh`), compose service `workspace`, container `open-point-workspace`, page
  `workspace.html`, environment `WORKSPACE_*`. The old `bench`, `bench-update`, `bench-stop` and `bench-logs` commands, the
  `build-bench` command, the `BENCH_*` environment names and the `open-point-bench` container still work for this release:
  they print a warning and run the renamed one, and `workspace-update` removes the old container. A project's preview
  cache folder `.bench_cache` is moved to `.workspace_cache` on first open. Saved projects are unchanged.
- Moves the guard kept back have an A to B slider, 50/50, and a best blend weighted by surface thickness (#8).
- Points can be labelled as a person or a pet in review, and "hanging" now reads "hanging wall, beam or duct".
- A point classifier learned from the labels drawn in review (`open_point_stitch/point_labels.py`, trained by
  `tools/train_point_labels.py`): wall, floor, ceiling, furniture, door, cabinet, hanging, curtain and more, from
  each point's shape, height and colour. On My Apartment, judged scan by scan on scans it was not trained on, it gets
  78% of labelled points right (floor and ceiling 96%, walls 79%). The trainer lists labels whose points sit at an
  unlikely height and can skip them. Nothing in alignment or export uses it yet.
- Suggested door and cabinet labels (`tools/suggest_panels.py`): upright flat rectangles at any angle (open leaves,
  cabinet and fridge fronts) and closed doors stepping in or out from their wall's own line, fitted beside each door
  so a twisted wall plane cannot hide a 2.5 cm closet step. Handles are not looked for. A small forest trained on
  review labels (`tools/train_panels.py`) judges each, using size, height below the ceiling, colour, the header
  above and the wall beside. Candidates also come from the scans stitched together, which are denser where they
  overlap. The workspace shows suggestions paler than drawn labels, listed with keep and drop, and training only uses
  the ones kept. On My Apartment, judged on parts of the floor plan it was not trained on, it finds about half the
  labelled doors and most cabinets, with roughly half of what it calls a door or cabinet right.
### Developer

- Tests run under pytest, with named suites: `stitch.ps1 qa` lists them, `stitch.ps1 qa <suite>` runs one.
- The fast suite also checks lint (ruff), that near-copy code does not go up, a 3 GB memory limit per test and a file size
  limit, and prints coverage. QA runs at most five test processes at once.
- Repeated code in the Python package, tools, workspace page and React panels was merged, and the test helpers are
  shared: the page script is smaller and test near-copies went from 7.1 % to 2.4 % (#15, #16).
- A fast-suite guard fails on credits to a person by name in code and docs ("per <name>", "<name>'s call"), so comments
  give the reason instead.
- Libraries updated: OpenCV 5.1.0.95, NumPy 2.4.6 and Open3D's dependencies; SciPy is now listed directly. Open3D
  stays at 0.19.0: 0.20.0 is several times faster but lands the regression pair 3.5 cm off instead of 0.4 cm.
- The generated flat can be scanned the way a real phone leaves it, for training data (`synthetic_apartment.
  write_training_set`): heading, position and tilt drift that wander over the walk, small scale errors, tracking
  snaps that double a wall, bowed walls, noisier returns at grazing angles, dark surfaces returning fewer points,
  depth-smoothing ripple, ceilings reading lower with distance, and a GPS GeoData line per scan. Its sizes are measured
  on a real aligned flat, and `tests/test_phone_scanner.py` holds them there. The QA scans do not change.- `test_find_panels` no longer needs 12 GB (#10). `stitch.sh qa` refuses to run from Git Bash on Windows (#1).

## 0.60.1 (2026-12-15)

- A touchpad zooms three times faster than before: its small scroll steps moved the view far less than a hand
  expects. A mouse-wheel click still zooms 10%.

## 0.60.0 (2026-10-29)

- The browser tests run on any machine with no scans of your own: QA generates a family flat of eight room scans
  (living room, terrace and garden, hall, two bedrooms, bathroom, kids' room, kitchen), each with its own paint,
  floors and furniture, and starts every test from the flat as it really is.
- `stitch.ps1 qa` and `stitch.sh qa` run without a `scans` folder.
- The browser tests can drive Firefox instead of Chromium (`BENCH_BROWSER=firefox`), on a machine with a display:
  Firefox has no WebGL when headless in the QA container.
- The Floor height panel finds the floor and ceiling of a room of ordinary height: its bands now count only flat
  surfaces, where before the walls filled every height and merged everything into one band (no ceiling found).
  Previews rebuild once to pick this up.
- Browser tests fixed where they relied on the old sample venue: the saved-pose test no longer leaves the project
  scattered for the tests after it, and the site-measurement test finds the wall across even when the two walls face
  opposite ways.

## 0.56.0 (2026-10-26)

- A scan can be taken out of an open project: right-click it and choose "Remove from project". Its file moves to
  the project's removed-scans folder (never deleted), and its position, links and exclusions come out in a saved
  version. File > Import scans lists removed scans and puts one back with all of that.

## 0.55.4 (2026-10-29)

- Zooming with a touchpad or a fast scroll wheel no longer lags in Firefox: the view redraws once per frame however
  many scroll or mouse events arrive, instead of once per event.
- The wheel zooms by how far you scroll, so the same scroll zooms the same amount in every browser, and a touchpad's
  small steps zoom smoothly instead of 10% each.
- Excluded-region markers draw two to three times faster.
- The scan points take less graphics memory, and a frame that changes only the markers or outlines leaves the points
  as they are.
- On a laptop with two graphics chips, the page asks the browser for the faster one.
- The real-scan regression pair now lives in its own repository; the README says how to clone it.

## 0.55.3 (2026-10-28)

- A new regression test aligns two generated phone-style scans of a two-room venue (drift, noise, a door closed in one
  scan and open in the other) against their known answer and checks that two separate runs agree to the bit, so the
  slow test layer needs no real scans.
- A project you just created shows in the project list straight away if you cancel its import.
- Choosing your own files to import unticks the folder list, so its scans no longer come along unasked.
- The real-scan regression test skips when no scans are mounted, instead of failing on every machine without them.
- A bookmarked link to a project with no scans yet opens its import window, as clicking it does.
- A project whose scans are present but whose loading hits another missing file reports that file, instead of
  saying it has no scans.
- Saved links read the same way everywhere: one with no id no longer stops the merge export from loading the project.

## 0.55.2 (2026-10-26)

- Scans that start with a ";" or "#" comment line, such as the GeoData location line newer iPhone scanner exports
  write before the point count, now import and show their point count instead of failing to read.
- Clicking a project that has no scans yet opens its import window, instead of an error with no way to add any.

## 0.55.1 (2026-10-23)

- Excluded regions and review removals are now left out of every alignment step (height settle, links, tilt
  suggestion), not only pair matching.
- The processor and the graphics card build each alignment step's rotation the same way, so with mid-air or learned
  trust they give the same answer.
- Shared code for writing DXF files, reading trained models and a few smaller helpers, instead of copies.

## 0.55.0 (2026-10-23)

- Settling heights now pairs only flat points on surfaces that face the same way and sit within 30 cm, and measures
  the height above the other scan's surface, so a step, stage edge or seat beside the floor no longer pulls a scan
  up or down. Floors and ceilings of overlapping scans agree better on both test venues.

## 0.54.0 (2026-10-23)

- The graphics card now weights each pair the way the processor does: "Trust thin, crisp surfaces" (and the mid-air
  and learned trust options) apply on the card too, and its full-detail alignment gives the processor's answer.
- The careful double-check runs on the card when it is free, so runs with it on take about a third less time.

## 0.53.0 (2026-10-21)

- "Run from my alignment" with the GPU on now takes the graphics card's answer for each pair instead of repeating
  the best two on the processor, so runs take about half as long with the same accuracy on both test venues. A new
  setting, off by default, brings the processor double-check back.

## 0.52.1 (2026-10-20)

- A run no longer slows to a crawl when another program fills the graphics card: while the card is full, pairs are
  matched on the processor, and the log says how many moved.
- A job's saved record now names the stage it reached, so a run cut off by a restart says where it stopped.

## 0.52.0 (2026-10-20)

- "Run from my alignment" may move a scan up to 1.5 m and 15 degrees (was 0.5 m and 5), and the whole layout by
  1 m on average (was 20 cm). A new setting, Movement limits, picks strict, normal or wide.
- A move that makes a good match worse is now kept back by default, and listed so you can apply it by hand (new
  setting, on by default).
- How far a link may move a scan (Links button, and links after a run) is a setting, 1.5 m by default (was a
  fixed 1 m).

## 0.51.0 (2026-10-19)

- New setting, off by default: movement limits can ignore the whole layout moving together, so only scans moving
  against each other count. Every correction a limit refuses is now listed in the run report.
- A scan can keep the level the iPhone recorded instead of being levelled to its floor (review bar), and the
  Levelling setting has an "Off" choice for a whole project, for raked and sloped floors.
- The scan dragged to the top of the list is the reference that runs keep still; until one is chosen, runs behave
  as before.
- Scan pairs never to be matched are set per project, not in the shipped settings.
- The optional colour and full-resolution refine steps keep a change only if surface fit agrees.
- Export can tighten the merge with your links (Settings, Exporting; off by default).

## 0.50.4 (2026-10-18)

- The run summary, log messages, command help and test messages no longer refer to internal development notes.

## 0.50.3 (2026-10-17)

- The package is 38 modules instead of 60: each group of small modules that did one job together is now one file
  (walls, wall checks, floors and ceilings, projects, the graphics card, the pose graph, jobs, explanations,
  merging). Results are unchanged.
- The server's jobs share one frame for the saved-placement check, errors, thread caps and Cancel reports.

## 0.50.2 (2026-10-17)

- Shared code moved into `open_point_stitch/lib/` (poses, geometry, file saving, grouping, point clouds) and the
  copies of it removed; alignment results are unchanged.
- Every saved file (placements, reports, job records, caches, DXF and PNG drawings) is now written whole or not at
  all, so a crash or a stopped job can no longer leave a half-written file.
- The page's job buttons and the test and QA tools share one request and job-running path.

## 0.50.1 (2026-10-16)

- Licensed under the GNU AGPL v3. `LICENSE` and the third-party license list ship inside the Docker image.

## 0.50.0 (2026-10-16)

- Renamed the project to **OpenPointStitcher**: package `open_point_stitch`, image `open-point-stitcher`, bench
  container `open-point-bench`, settings `OPENPOINT_*`. Versions 0.30 to 0.49 were skipped to mark the rename.
- Projects saved by earlier versions still open; they are saved in the new format from then on.
- Viewer settings saved in the browser (theme, text size, measuring unit, open panels) carry over.
- `bench-update` also removes the bench container left by earlier versions.
- New README, changelog and third-party license list.
- Code comments rewritten as short, conventional comments.

## 0.29.8 (2026-10-16)

- A GPU too old for this build (GTX 10-series and earlier) is detected and the tool stays on the CPU instead of
  failing a run.
- Every Python package in the image is pinned to an exact version, so a rebuild on another machine is identical.
- `NOMAD_NO_GPU=1` (now `OPENPOINT_NO_GPU`) runs the launchers without requesting a GPU.
- `stitch.sh`: Linux launcher with the same commands as `stitch.ps1`.

## 0.29.7 (2026-10-16)

- Hand edits to walls are kept when previews are rebuilt by a newer wall finder.
- Wall runs that overshoot a corner are cut back correctly across both wall finders, including runs needing
  several cuts and walls hidden behind curtains.
- Lower memory use when finding walls from above.

## 0.29.6 (2026-10-16)

- Wall finder gives the same walls for a scan however it is moved or turned, and finds walls more accurately.

## 0.29.5 (2026-10-15)

- Review tools: label doorways, cabinets, sinks, tubs, showers and toilets; walls are tagged with what they
  contain; keyboard shortcuts shown on hover.
- Labelling moved into the main bench; the separate labelling bench was removed.

## 0.29.4 (2026-10-15)

- Wall finder retuned against a second reference venue.

## 0.29.3 (2026-10-15)

- Test suite audit: coverage measured, a broken GPU path fixed, untested controls covered.

## 0.29.2 (2026-10-15)

- Site measurements: a Measure tool on the venue's walls and a Measurements tab comparing tape measurements with
  the model.

## 0.29.1 (2026-10-15)

- Codebase audit: dead code removed, faster page, lower memory use.

## 0.29.0 (2026-10-15)

- New wall finder, scored against hand-corrected walls; hand corrections are kept through it.

## 0.28.1 (2026-10-09)

- Bulkheads found as ceiling pieces; walls keep their full height; the levelling setting applies to previews and
  runs.

## 0.28.0 (2026-10-09)

- Floors and ceilings found as pieces (flat, dropped and sloped), shown in the bench and optionally used for
  alignment.
- 3D DXF export of floors, ceilings and walls as planes.
- Named landmarks that link scans.
- Excluded regions stay in the export by default; removed points are listed separately.
- Links explain why they hold; Run button in the top bar; bottom tabs; CT-style slicing; wall end points.
- Review several selected scans one after another.
- An exclusion box no longer spins its scan; panel fold tabs on the view.

## 0.27.2 (2026-10-08)

- Opening a project is fast and takes one click.

## 0.27.1 (2026-10-06)

- Scans that fail to connect point to the review tool; a re-check where no link holds says so.

## 0.27.0 (2026-10-06)

- Cancel stops any job at any point.

## 0.26.0 (2026-10-05)

- Import scans from anywhere, into a new or open project.
- Review one scan alone: remove points by box, lasso or brush; mark floor, ceiling and stairs; correct its walls;
  re-process it and re-check only its links.
- Links table can be resized; scans with a bent wall are flagged, with which face of the wall each scan saw.

## 0.25.4 (2026-10-05)

- QA runs at three speeds; a library of past bugs is re-checked on every run; bent-scan flag.

## 0.25.3 (2026-10-03)

- Walls behind curtains are found.

## 0.25.2 (2026-10-03)

- Log of hand nudges after an alignment.

## 0.25.1 (2026-10-02)

- Noise and surface thickness measured per scan.

## 0.25.0 (2026-10-01)

- Confidence reported for every pair; markers checked on slices and hidden scans; layout file five times smaller.

## 0.24.1 (2026-09-30)

- Height settle: scans settle onto shared floors and ceilings as the last stage of every alignment.

## 0.24.0 (2026-09-30)

- Links take height from floors and hand tilt; saved-version cleaner; settings kept on Save; dropping a tilt
  keeps the scan's centre.

## 0.23.2 (2026-09-29)

- Real progress reporting inside each pair's alignment; GPU problems in the container fixed.

## 0.23.1 (2026-09-29)

- Landmarks vote in alignment; optional evidence-weighted pose graph; organic shapes rejected as landmarks.

## 0.23.0 (2026-09-29)

- Fixed scans jumping in height after alignment; whole-layout bound on how far a run may move scans; Settings and
  Help as tabbed dialogs.

## 0.22.0 (2026-09-28)

- Combined run mode, wall tightness weighting, zoom and brightness controls, rebuilt link tool.

## 0.21.1 (2026-09-28)

- Docs checked against the code; overlapping text and buttons fixed.

## 0.21.0 (2026-09-27)

- Align from links matches the points inside the boxes at full resolution.

## 0.20.3 (2026-09-27)

- Cancel and progress for every job kind; restore from backup.

## 0.20.2 (2026-09-27)

- Warning before leaving with unsaved changes; autosave; unsaved-changes indicator.

## 0.20.1 (2026-09-27)

- Server no longer hangs when opening a project: previews build in worker processes.
- "Run from my alignment" screens candidates on the GPU; the CPU confirms the answer.

## 0.20.0 (2026-09-26)

- Tilt solve from floors and ceilings; plan-view DXF export; doors and windows; GPU on by default; settings
  grouped by stage; themes.

## 0.14.0 (2026-09-26)

- Detector voting on by default for "Run from my alignment".

## 0.13.2 (2026-09-24)

- Exactly level side view, vertical wall lines, clearer run status; QA deadlock fixed.
- React-based menus, toolbar, scan list, sidebars and bottom panel.

## 0.12.1 (2026-09-21)

- Links table persists across reloads; clip cube; left-drag pans outside plan view; zoom slider; edge clip sliders.

## 0.12.0 (2026-09-14)

- Corners, colour families and edges vote on candidate alignments.
- Plan-cut tools with a two-handle slice bar; settings explanations moved to hover and Help.
- Alignment declines rather than moving scans without evidence.

## 0.10.0 (2026-09-07)

- Pairs chosen by shared surface; coarse-to-fine refinement for seeded runs; per-scan false colour; rotation pivot
  fixed; scans arranged around the origin at import.

## 0.9.0 (2026-09-05)

- Projects: folders, a project file and a start screen.
- Exclusion regions.
- As-imported pose (record, label, view, revert) and a right-click menu.
- Acceptance test on synthetic scans.
- Cancel stops the worker pool; fail loudly on non-finite coordinates.

## 0.8.0 (2026-08-31)

- First tracked version: `.pts` loading, gravity levelling, wall-based and feature-based pairwise alignment, pose
  graph, lossless merge, the browser placement bench, and "Run from my alignment".
