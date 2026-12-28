# OpenPointStitcher

**Version 0.73.1** · [what changed](CHANGELOG.md) · [coming next](#coming-next)

Stitch a set of indoor LiDAR scans into one accurately placed model of a building, and turn it into drawings.

OpenPointStitcher takes many separate scans of a space, the kind an iPhone or iPad LiDAR app produces room by
room, and lines them up into one coordinate system. You place each scan roughly by hand in a browser; the tool
then finds the exact fit from the geometry the scans share (walls, floors, ceilings, corners) without ever
overruling where you put things. The result exports as a merged point cloud, a plan-view drawing and a 3D model
of the building's real surfaces.

It was built for lighting designers who survey venues, but works for any room-scale indoor scan set.

- **Runs entirely offline.** No accounts, no cloud services, no network access at runtime. Your scans never
  leave your machine.
- **Lossless.** Scans are always processed at full resolution, and exports keep every point, colour and
  intensity value. Any reduction is yours to do downstream.
- **You stay in charge.** Your rough placement is the backbone of every alignment. Automatic alignment refines
  it; it cannot move a scan into the wrong room.

## Features

- Browser-based workspace with plan, side and isometric views: drag, spin and lift scans into place
- Automatic alignment from your placement, using walls, floors, ceilings, corners and shared surfaces
- Anchors: box the same feature in two or more scans and align from them
- Unlink: **unlink** on a row of the Links from runs tab, **Unlink selected** (every match involving a selected scan) and
  **Unlink all**, also in the Edit menu. The match is forgotten so the next run tries those scans again from where they
  are; no scan moves, and Undo brings the matches back. The tab lists only links in use (matched, kept placement,
  fine-tuned, stale) unless **Show all pairs** is ticked
- Layers, such as the floors of a building: **+ New layer** under the scan list, then drag scans onto a layer or
  right-click a selection and pick **Move to layer**. A run only matches scans in the same layer, so the basement is
  never lined up with the ground floor; an anchor drawn between two layers (a stairwell) is the one way across, and the
  run's report marks it. The check for bent scans also compares walls only within a layer (or across an anchor). Each layer has a name (double click), a colour (View > Colour scans by layer), an eye that hides
  it in every view and a lock that holds it still while you place the others. Deleting a layer moves its scans to the
  layer above. Site measurements join the copies of a wall only within one layer; one taken across two layers on purpose
  is kept and marked. **Exports draw**, in the File menu and the Export window, chooses whether the merged points, the
  plan and the 3D exports take one layer or every layer (one layer's points stay full resolution and full colour).
  Walls on different layers are never measured or joined as one in the wall thickness report, the 3D drawing, the plan
  or the wall pictures unless an anchor joins their scans, and a plan of every layer cuts each floor 1.0 to 1.6 m
  above its own floor. A project with no layers works as before
- **Line up floors**, under the scan list: each layer is turned and shifted as one piece until its full-height walls
  sit over the walls of the layers already placed. Only walls that stand over each other count, so floors with
  different outlines still line up. A layer is left where it is, with the reason, when too little wall agrees, when two
  positions fit equally well, or when the move is smaller than the walls can tell. Heights are kept; the difference in
  wall thickness between floors is measured, not assumed. Shows the move first, with Preview, Apply and Undo
- Resizable panels: drag the edge of the scan list, the right panel or the links table, or click it and use the arrow keys
  (Shift for bigger steps). Double-click an edge for the usual size. Each project keeps its own sizes and which panels are shut.
  On a small window the view keeps at least half of it: panels narrow, then shut for now (their arrow tabs open them),
  and come back at their own sizes on a bigger window; the top bar fits in two rows
- Right sidebar in two zones, Selected and Move step: Move step keeps the height its controls need and Selected gets
  the rest, scrolling when it runs out. Drag the bar between them to give Selected a height of your own (kept while
  it fits; double-click the bar for the automatic split), and hide
  either one to its title bar with the button there (the same button brings it back). Each project remembers both
- Start screen in two panels: the title (one of three neon styles, Title style at the bottom), project buttons, a
  workspace status line, recent projects, and the version with its build date and UTC time on the left, the
  point-cloud picture on the right. Its New project, Open and
  Import dialogs close with Escape or Cancel
- Progress window while a run or export works: its live log, a progress bar and Cancel. It opens by itself in the middle
  of the window, moves by its title bar and resizes from its corner (remembered, kept on screen, ↺ resets); Hide puts it
  away and clicking the job in the status bar brings it back. The held-back move panel and Help move and resize the same way
- Messages tab at the bottom, beside Links from runs; between jobs the status bar shows the newest message
- Colours and adjustments (Settings > Appearance): Synthwave, Dark, Light or Solarized dark, Higher contrast, and a
  Colour-blind mode (Okabe-Ito colours in the panels and on the view, with line styles on match lines and walls; scan
  colours and exports never change). Text size too
- Preferences that stay: colours, text size, units, the View menu's switches, the Display sliders (point size, opacity),
  step sizes, and panel and window sizes are kept in `.openpointstitcher/preferences.json` beside the projects, so a
  page refresh, a restart, an update or another browser keeps them. Settings has Use these settings for new projects
  and Reset to defaults
- Status bar along the bottom: the tool in use and its hint, what the placement is (Mixed, unsaved changes), the
  running job and how long it has run (amber if it looks stuck), the graphics card and whether a job is using it, how
  the layout reads against your site measurements (updated as you move scans), how many scans are selected and locked,
  and the view readout. Nothing floats over the scan: notices with buttons sit above the view, which shrinks for them
- Menus: File, Edit, View, Settings and Help, with each item's keyboard shortcut shown beside it; Run, Cancel run, Save
  placement, Undo and Redo sit at the top right
- X, Y and Z slices: a bar on each edge of the view keeps the points between its ends. Drag the middle to move the
  slice, drag an end to move just that end (the other end stays put). Both ends and the middle stay grabbable
  however thin the slice, down to 0.5 cm (Settings > Appearance > Thinnest slice)
- Help window: topics in sections down the side, from getting started to troubleshooting, all built in (works offline).
  Every control has hover text, and the "?" beside a setting, a menu item or the Measurements tab's buttons opens Help at
  its topic. The Help menu also opens windows of their own for Release notes, Licences (this program's licence, the
  open-source software and fonts it uses), Terms and conditions, Software update, which opens the list of versions on
  GitHub and shows the command that updates your copy, and Report a bug, which opens a filled-in report on the project's
  GitHub page. Both open in your browser when you press them (the workspace itself sends nothing and never checks by
  itself)
- Wall finder and review tools: correct, label and measure walls; tag doorways and fixtures
- Review panel docked above the view (never over the scan): tool, that tool's controls, history, then whole-scan jobs,
  with Reviewed, Next scan and Done always top right
  Furniture the point classifier recognises (a TV, a cabinet) is left out of the walls; a setting turns this off
- Clean any scans at any time: highlight any number of them, already reviewed or not, right-click and pick **Review and
  clean up ... scans**, then go through them with Previous and Next. **show other scans** in the review panel shows the rest of the placed scans
  faintly behind the one being cleaned; they are only for looking at
- Tape-measure check: enter distances measured on site and compare them with the model. Each scan's copy of a wall
  is put on the side whose floor that scan saw, and Measure mode shows that side with a small arrow.
  A measurement's two ends must be walls of two different scans, since it checks how the scans were put together;
  the pinned scan shows beside the mouse and Tab steps to another scan's copy. The reading is taken on the two copies
  that were clicked, and the row says so when the copies of a joined wall disagree by more than 5 cm.
  A tape runs inside one room: an end clicked on the side of a wall facing the next room moves to that wall's
  other side, the side facing the other end, when a scan saw that side
- Fix a measurement: **edit** on its row in the Measurements tab shows a handle at each end in the Plan view. Drag
  a handle, or click a wall to move the white end there; pick which scan each end is pinned to; or retype the distance.
  The two ends must still be walls of two different scans. Enter keeps it (one undo step), Esc puts it back. A change
  after a settle marks that settle out of date
- Hold site measurements (Settings > Aligning, on by default): an automatic run ends by settling its layout to your
  tape measurements, so a run cannot undo a layout that reads true; it never slides a scan more than 25 cm, and the run's
  report lists each measurement before and after
- Settle to measurements: nudge scans (turn and x, y) until the tape measurements read true, keeping each wall's
  copies together, and the two sides of a wall seen from both rooms one wall's thickness apart (this project's own,
  saved by Check wall thickness; 11 cm until then). Which copies belong to which wall is fixed when it starts. Copies
  are compared along the stretch of wall they share, so a scan turned a degree or two is turned back, not slid. A copy
  that is more than 5 cm from the other scans' copies all along that stretch is ignored and named, and each
  measurement is listed before and after. One undo step
- Check accuracy (Measurements tab): how close the layout is to your tape measurements, judged fairly. Each
  measurement between two scans is read as placed, and again after settling to all the others, so a measurement the
  settle fitted cannot mark its own work. Shows the median, how many are within a quarter inch, and moves nothing.
  The same check runs from the command line (`.\stitch.ps1 accuracy "My Project"`) and is added to each alignment
  run's saved report
- Exports
  - merged point cloud (`.pts`, lossless; `.ply`, `.pcd`, `.xyz` also supported)
  - plan view as DXF, in metres, ready to draw a plot over; floors, ceilings and walls on a WALLS layer, furniture and
    clutter on CLUTTER_LOW, CLUTTER_MID and CLUTTER_HIGH layers you can switch off (Settings > Exporting); your site
    measurements as MEASUREMENTS lines, the floor and ceiling pieces (each labelled with its height) on FLOORS and CEILINGS, and a 1 m scale bar with a list of the scans on NOTES;
    doors and windows on OPENINGS when a scan saw through them, and on OPENINGS_UNSURE (switched off) when not; wall
    faces no scan saw the back of on ONE_SIDED, ticked on the side nobody scanned. Vectorworks imports DXF layers as
    classes; the file does not state its units, so check the import uses metres
  - soft colour pictures of the scans to trace over, written with the plan view (Settings > Exporting): two from
    above and one per wall face the scans saw, blurry on purpose so doors, windows and furniture read at a glance.
    Each plan picture has a world file (`.pgw`) placing it in metres, and the DXF's UNDERLAY layer has the frame it
    fills; the wall pictures also come as a 3D `.obj` with each picture in place and a `.json` of corners. A picture
    is reference, not a measurement source
  - 3D surfaces as DXF: floors, ceilings (flat, dropped and sloped) and walls as real planes
  - surfaces as flat polygons (Export > Surfaces (OBJ): low / mid): every flat surface the scans saw, walls,
    floors, ceilings and furniture faces, as an OBJ in two levels of detail (plus a DXF of 3D faces on WALLS, FLOORS,
    CEILINGS and OBJECTS). Gaps in the scans stay open and no polygon passes through another
  - a full report of every alignment, with quality numbers for each pair of scans
- Optional NVIDIA GPU acceleration; a setting (Settings > Resources, off by default) repeats the graphics card's
  best answers on the processor as a double check

## How it works

```mermaid
flowchart TD
    A[".pts scans<br/>(read only)"] --> B["Prepare<br/>level each scan, thin,<br/>normals, FPFH"]
    B --> K["Clean up scans (you)<br/>review view: cut out people,<br/>clutter and noise with box,<br/>lasso or brush; mark exclude<br/>regions; remove or put back a scan"]
    K --> C["Your rough placement<br/>(workspace: drag, spin, lift)"]
    C --> D["Starting poses per pair<br/>walls, gravity sweep, RANSAC;<br/>optional: corner keypoints,<br/>density grid, landmarks"]
    D --> E["Refine and judge<br/>ICP, surface agreement,<br/>tilt and overlap gates"]
    E --> F["Weighted placement<br/>every scan solved together;<br/>well-overlapping, crisp pairs count most;<br/>locked scans stay put;<br/>movement limits"]
    F --> R["Check and fix (you)<br/>drag and spin, lock scans,<br/>anchors, landmarks, tape measurements,<br/>revert a scan to your placement"]
    R -- "Run from my alignment<br/>(starts from your fixes)" --> D
    R -- "happy with it" --> G["Exports<br/>merged cloud, plan DXF,<br/>3D surfaces DXF, report"]
    B -.-> H["Detectors<br/>walls, floors, ceilings,<br/>openings, slice stack"]
    H -.-> D
    H -.-> G
```

Your placement is the backbone: every automatic step starts from it and is bounded by it. Before aligning you can
clean each scan in the review view: points you remove (people, stray furniture, noise) are left out of alignment
and the export but never deleted from the scan, and exclude regions keep flawed but real areas, such as a wall that
scanned as a thick band, out of alignment only.

Alignment is a loop, not a one-shot. After a run, check the result in the workspace and fix anything it got wrong by
hand: move or spin a scan, lock the ones you trust, draw anchors between scans, name landmarks, or enter distances you
measured on site. **Run from my alignment** then starts again from your corrected layout and only refines near it,
and a scan whose best answer is where you put it simply stays there. Repeat until you are happy, then export.

The final placement is weighted. All scans are solved together, and each matched pair counts by how much the two
scans overlap and how closely they fit; with "Trust thin, crisp surfaces" on (the default), pairs matched on thick,
fuzzy surfaces count for less. The reference scan and any locked scans never move, no scan may move further than
the movement limits, and a move that makes a good match with a neighbour worse is kept back as a suggestion instead:
after the run a panel steps through each one, flipping the scan between where it stayed (A) and where the run
wanted it (B). A slider, a 50/50 button and Best blend (which trusts thin, crisp surfaces over thick, fuzzy ones)
put it anywhere in between, with each neighbour's fit shown live; when both sides are crisp and still disagree, the
panel says one scan may be bent instead. Accept the pose shown, keep A, or say No difference (Run > Review
held-back moves brings it back later).

With Learn from my choices on (Settings > Saved versions, the default), every answer in that panel, and a hand move
soon after a run that takes back most of a scan's move, is remembered on this computer. After 20 answers the tool
fits a small adjustment to its trained judge, and uses it only if, tested on answers it was not fitted to, it agrees
with you clearly more often than before; site measurements outrank answers. Answers live in each project's
`choices.jsonl` and in a shared `.openpointstitcher` folder beside the projects. Forget what I taught it deletes them.
Dashed lines are the detectors that feed alignment and drawings.

## Supported scans

Today: `.pts` text point clouds (`X Y Z [I] [R G B]`, one point per line). Most LiDAR apps and scanner software
can export this, including Vectorworks Nomad. Support for PLY, E57 and LAS/LAZ input is planned.

Scans are expected to be gravity-levelled, which every phone and tablet LiDAR app does. That lets alignment work
with 4 degrees of freedom (position plus turn) instead of 6, which is a big part of why it is reliable.

## Requirements

- Docker: Docker Desktop on Windows 11, or Docker Engine on Linux (macOS is untested)
- 16 GB of RAM or more; 32 GB is comfortable for a full venue
- Optional: an NVIDIA RTX 20-series or newer GPU with a current driver. Older cards (GTX 10-series and earlier)
  are not supported by the GPU build and the tool runs on the CPU instead.

## Quick start

The launchers (`stitch.ps1` on Windows, `stitch.sh` on Linux) build the image, check your folders and mount them.
Docker Compose runs the same image if you prefer it; set your folders in a `.env` file first (copy `.env.example`).

| step | Windows launcher | Linux launcher | Docker Compose |
|---|---|---|---|
| get the code | `git clone https://github.com/TeganDoesLites/OpenPointStitcher.git` | same | same |
| build | `.\stitch.ps1 build` | `./stitch.sh build` | `docker compose build` |
| open the workspace | `.\stitch.ps1 workspace` | `./stitch.sh workspace` | `docker compose up workspace` |
| stop the workspace | `.\stitch.ps1 workspace-stop` | `./stitch.sh workspace-stop` | `docker compose down` |
| stitch from the command line | `.\stitch.ps1 stitch` | `./stitch.sh stitch` | `docker compose run --rm stitcher stitch` |
| GPU check | `.\stitch.ps1 gpu-info` | `./stitch.sh gpu-info` | `docker compose run --rm gpu gpu-info` |
| update to the newest version | `.\stitch.ps1 update` | `./stitch.sh update` | `git pull`, then `docker compose up --build workspace` |
| uninstall | `.\uninstall.ps1` | `./uninstall.sh` | (use the script) |
| rebuild the interface after editing `ui-src/` | `.\stitch.ps1 ui` | `./stitch.sh ui` | (use a launcher) |

The workspace was called the "bench" before 0.70.0. `stitch.ps1 bench`, `bench-stop`, `bench-logs` and `bench-update` still work for one release: they print a warning and run the renamed command.

Then open <http://localhost:8080>, create a project and import your scans. The workspace only listens on your own
machine, never your network.

No NVIDIA card, or no NVIDIA container support? Set `OPENPOINT_NO_GPU=1` before running the script and
everything runs on the CPU.

On Windows, Docker Desktop gives its Linux VM half your RAM by default. For large venues raise it in
`%UserProfile%\.wslconfig`:

```ini
[wsl2]
memory=24GB
```

## Uninstalling

Run `.\uninstall.ps1` on Windows or `./uninstall.sh` on Linux, with Docker running. It asks one question at a time, and
pressing Enter always means no.

- **The container** is what it offers to remove first. Your projects and scans are ordinary folders, so they stay.
- **The images** (the built program, several GB) are a separate question.
- **Your project and scan files** are deleted only if you type `delete my files`. Folders kept somewhere else with
  `SCANS`, `PROJECTS` or `OUT` are never touched.
- **Docker** is kept. On Windows it is uninstalled only if you type `remove docker`; on Linux the script never does it.

## Folders

| folder | what it holds |
|---|---|
| `scans/` | where you drop scans to import (read only to the tool) |
| `projects/` | one folder per project: its copy of the scans, placement, backups and exports |
| `out/` | output of the command-line tools |

None of these are tracked by git. Set `SCANS`, `PROJECTS` or `OUT` to use other locations.

To take a scan out of a project, right-click it in the workspace and choose **Remove from project**. Nothing is
deleted: its file moves from the project's `scans-raw/` folder to `removed-scans/`, next to a small `.json` note of
everything the placement said about it (its position, anchors, exclusions, landmarks, measurements). The placement is
saved as a version first, as with any save. File > Import scans lists removed scans with a **Put back** button that
brings the file and all of that back. Removing the last scan closes the project and opens the import pane. Removing
and putting back both wait until a running job has finished.

## Sample data

A sample project (a wedding venue, 14 scans) will be published as a separate download on the
[Releases](../../releases) page, with its SHA-256 checksum. Unzip it into `scans/` and import it from the workspace.
The tool itself never downloads anything.

## Command line

Everything the workspace does is also available without the browser:

```powershell
.\stitch.ps1 inspect                    # load every scan in scans/ and print its stats
.\stitch.ps1 stitch                     # align and merge scans/ into out/merged.pts with a report
.\stitch.ps1 place-merge                # merge using a saved placement, no alignment
.\stitch.ps1 gpu-info                   # what this machine's GPU can do for the tool
```

`stitch.sh` takes the same commands on Linux.

Useful `stitch` options (all off or at their defaults unless given): `--voxel-size`, `--min-fitness`, `--max-rmse`,
`--keypoints` (also try wall-corner keypoints with a robust 4-degree-of-freedom solver, for pairs that share little
surface), `--grid-align` (also compare point-density boxes of the two scans band by band at every turn, then finer
boxes where they agree), `--landmarks`. Both experimental aligners are also checkboxes in the workspace's Settings (Aligning).
`--pairs-per-scan K` (default 4): before the slow pair-by-pair matching, every pair gets a quick density-box score,
and only each scan's K best partners are matched, plus any pair needed to keep every scan joined up. `0` matches
every pair, as before. In the workspace this is the Settings slider "Pairs per scan to try" (Aligning), saved with the
project.
FAILURE_MODES.md has a tuning table and Docker troubleshooting.

## Learned models (optional, offline)

Some steps can use a small trained model: the point classifier (wall, floor, ceiling, furniture, door and more),
the door and cabinet judge, and the trust map. The repo ships them as JSON networks trained on labels drawn in the
workspace's review view, run with numpy. Nothing is ever downloaded.

- `python -m open_point_stitch.cli ml-status` says which model each step would use on this machine: a quantized
  TensorFlow Lite file if one is present and a TFLite runtime is installed, otherwise the JSON network, otherwise
  the classical geometric path (plane fits, RANSAC and ICP), which always works.
- `tools/train_point_labels.py` retrains the point classifier from your own review labels and reports how it does
  on scans it was not trained on.
- Self-training (`open_point_stitch/ml/self_train.py`) adds scans nobody labelled: a point is used only where the
  classifier is sure and a geometric test agrees, and a new model is kept only if it does at least as well on your
  hand-drawn labels.

## Comparing detectors

The slice stack reads a scan like a CT scan: horizontal bands 5 cm thick, so each 10 cm plan cell has a height
profile. New detectors built on it find ceiling drops (soffits, duct runs, things hanging below the ceiling), sloped
and vaulted ceilings, curved walls, and doors, doorways and windows, including whether a door stands open or closed
and whether it leads to a closet, outside or another room. They sit beside the existing detectors, so the two can be
compared on the same scans:

```bash
python tools/compare_detectors.py "/projects/My Project" --out /out/compare
```

It reads the project only, and writes a report plus a plan picture of each scan.

## Testing

```powershell
.\stitch.ps1 qa                   # list the suites
.\stitch.ps1 qa fast              # run one, on the working tree
.\stitch.ps1 qa all -FreshImage   # everything, on a freshly built image
```

The launcher also works with its output piped or captured, for example `.\stitch.ps1 qa fast 2>&1 | Select-Object -Last 25`.
On Linux and Mac use `./stitch.sh qa <suite>`. The suites are defined in `tests/suites.toml`:

| suite | what it runs, in order | rough time |
|---|---|---|
| `fast` | quick checks | 1.5 min |
| `backend` | quick checks, then the slow registrations | 7 min |
| `frontend` | the browser tests | 6 min |
| `medium` | quick checks, then the browser tests | 7 min |
| `slow` | the slow registrations (real scans and venues) | 5 min |
| `all` | quick checks, browser tests, slow registrations | 13 min |

Times are from a 32-core machine with an NVIDIA card and no real scans or venue projects; with those, `slow` takes longer.

A run stops at the first step that fails; add `-KeepGoing` to run the rest too. `-Changed` limits the quick checks to
those your edits can reach. `qa-quick`, `qa-medium` and `qa-slow` still work as before.

The tests run under pytest. A new `test_*` function is picked up without being registered anywhere, and a test file is in
a suite by the folder it lives in: `tests/backend/quick/`, `tests/backend/slow/` or `tests/browser/` (the workspace page,
one module per feature). Shared helpers (generated scans, fixtures) are in `tests/support/`.

### Guards against bloat and memory hogs

The `fast` suite (so every other suite that starts with it) also holds the code to these. Each fails the run with a message
saying what to do.

- **Lint:** `ruff check .` with ruff's default rules plus `B` and `UP`, set in `pyproject.toml` (the undefined-name check
  is ruff's F821). `ruff format --check .` must pass too: run `ruff format .` before you commit.
- **Near-copies may not go up.** `tools/dupscan.py` blanks names and numbers and counts code that sits in a run of six
  lines found twice or more, per area (package, page, ui-src, tests, tools). `tools/quality_baseline.json` holds today's
  percentages and QA fails if any area is higher. When your change lowers one, run
  `python tools/dupscan.py --update-baseline`: it refuses to write a higher number. Without the QA image, `python
  tools/dupscan.py` prints the numbers and the files with the most copies. Each area also has a fixed ceiling for
  1.0.0 in `tools/quality.py` (package 7.5 %, page 0.5 %, tests 2.5 %, tools 1.5 %, ui-src 1.5 %); QA fails an area
  above it and names the five files with the most copied lines.
- **One name, one job.** A top-level function name defined in more than one module of `open_point_stitch/` or `tools/`
  fails QA unless it is in the `repeated_function_names` list in `tools/quality_baseline.json`, with the modules and a
  one-line reason. Reuse the existing function or pick a name that says what yours does. The list may only shrink;
  an entry that no longer applies fails too. `python tools/dupscan.py --names` lists every repeat.
- **How much is comment:** `python tools/dupscan.py --volume` prints raw, code, comment, docstring and blank lines
  per area and per file, and the share that is not code. It is a report only; QA does not check it.
- **Memory per test:** a test that uses more than 3 GB fails, unless it is marked
  `@pytest.mark.memory_heavy(reason="why it needs this much")`. Docker has 15 GB and QA runs at most five test processes
  side by side. Each QA summary lists the heaviest ten tests. The figure is the test process's own peak; a server or child
  process a test starts is not counted.
- **File size:** QA warns about a source file over 1,000 lines, fails a test file over 800 and fails a file in
  `open_point_stitch/` over 1,500.
- **Coverage:** the quick checks record which lines of `open_point_stitch/` and `tools/` they run, and QA prints the
  report after the summary. There is no minimum yet.

None of the layers needs scans of your own. The browser layer runs on a generated family flat
(`tests/support/synthetic_apartment.py`): eight phone-style scans of its rooms, terrace and garden, each with its own paint,
floors and furniture, built into `out-qa/` the first time (about 70 MB, 20 seconds) and reused after. Every workspace in
the run starts from the same saved layout, with each scan where it really is in the flat.

The slow layer always runs `tests/backend/slow/test_regression_synth.py`, which aligns two generated scans of a two-room venue
against their exactly known answer and checks that two separate processes agree to the bit. The real-scan regression
test (`tests/backend/slow/test_regression_real.py`) needs a pair of real scans kept in their own repository, and skips cleanly
without them. Clone it as `scans-regression` inside this checkout and the launchers mount it:

```powershell
git clone https://github.com/TeganDoesLites/OpenPointStitcher-regression-scans.git scans-regression
```

The real pair catches alignment mistakes that the generated pair does not, so run with it before changing anything
in registration.

## Project layout

| path | contents |
|---|---|
| `open_point_stitch/` | the Python package: loading, alignment, wall finding, export, and the workspace server |
| `open_point_stitch/ml/` | optional learned helpers: model loading with fallback, structure vs clutter, self-training |
| `workspace.html` | the browser workspace |
| `ui-src/` | source for the workspace's interface (built into `workspace.html` with `stitch.ps1 ui`); `ui-src/STYLING.md` says where colours, fonts and spacing live |
| `fonts/` | the interface fonts and their licences, served by the workspace |
| `tests/` | the test suite |
| `tools/` | QA runner and development tools |
| `stitch.ps1`, `stitch.sh` | launchers for Windows and Linux |

## Contributing

Issues and pull requests are welcome. Please run `qa fast` before sending a change, and `qa all` for anything that
touches alignment.

While you work, add a line to [Coming next](#coming-next) for anything a user would notice. A release then raises the
version in three places at once, and `qa fast` fails if they differ:

1. `__version__` in `open_point_stitch/__init__.py`
2. the version at the top of this README
3. a new section at the top of `CHANGELOG.md`, which takes over the lines from Coming next: a short paragraph of
   highlights, then bullets with sub-bullets, a sentence or two each

By submitting a contribution you agree that it may be distributed under the AGPL and under any other license the
project maintainer offers OpenPointStitcher under.

## License

Copyright (C) 2026 the OpenPointStitcher authors.

OpenPointStitcher is free software, licensed under the GNU Affero General Public License v3.0; see
[LICENSE](LICENSE). It comes with no warranty. If you run a modified version as a service for others, the AGPL
requires you to offer them its source.

Commercial licenses for use outside the AGPL's terms may be available from the maintainer.

Third-party components and their licenses are listed in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md); all of
them are compatible with the AGPL.

## Coming next

Nothing is waiting for a release right now.
