# Changelog

All notable changes, newest first. What the numbers mean: [Versions](README.md#versions).

## 1.0.1 (2026-12-28)

Nothing changes on screen. New developer tools make up furnished rooms, scan them the way a phone would, and use them to
teach the point classifier.

- Made-up rooms
  - Homes, offices, banquet halls, theatres, churches, bars, diners, restrooms and commercial kitchens, with every point
    labelled from what was put there.
  - Furniture is simple shapes, or real product models if you download them.
- Training
  - One command compares your own labels, the made-up rooms, and both together, on real scans that were held back.
  - The classifier that comes with the tool is the same as before.

## 1.0.0 (2026-12-28)

The first full release. You can bring in room-by-room scans, clean them up, place them roughly by hand, let the tool find
the exact fit, check it against a tape measure, and export the points and drawings. It gathers everything from the 0.7x
versions below, with a new README to start from.

- README
  - Short and easy to scan: a simple flow chart, and the few commands needed to get started.
  - The long lists moved to their own pages in `docs/`: every feature, how it works, install and commands, and developing.
- Version numbers
  - From here on they follow one rule, explained in the README under [Versions](README.md#versions).
- Command line
  - `stitch.ps1 accuracy` and `stitch.sh accuracy`, which check a project against its tape measurements, start again.
    They stopped with an error in recent versions.

## 0.73.1 (2026-12-28)

Nothing changes on screen. The checks that guard each release now give the same answer on every run, so a failure always
means something is broken.

- Checks
  - Window-size checks wait until the page has finished fitting itself to the new size, however busy the computer is.
  - Every browser check leaves the test project as it found it, so one check can no longer upset the next.
  - The check for a pair of scans that crashes compares two runs that are the same to the last digit.
  - The browser checks start even while a sync or antivirus program is reading their practice scans.

## 0.73.0 (2026-12-28)

The workspace now remembers how you like it. Point size, colours, view choices and window sizes stay the way you left
them after a page refresh, after stopping and starting the container, and in any browser on the computer.

- Settings that stay
  - Kept for every project: colours, text size, units, the View menu's switches, everything under **Display** (point
    size, opacity, brightness), the Move step sizes, and window sizes. Panel sizes are kept for each project.
  - What your browser already remembered is carried over the first time you open this version.
  - Compare, Show as imported and the heatmap still start switched off.
- Point size
  - The slider is in the **View** menu too, as well as under **Display**.
- Settings window
  - **Use these settings for new projects** starts every new project with this project's run and export settings.
  - **Reset to defaults** puts your preferences back to how they first were.

## 0.72.0 (2026-12-27)

The whole screen is easier to read and calmer to look at. Text is larger, every colour set is readable, and the busiest
panels show what you need first and keep the rest one click away. The A and S keys now skip scans you have hidden.

- Text and colours
  - Normal text is larger and nothing is smaller than 12 px. The Help window is larger again, with section names and page
    titles bold and underlined.
  - Every button can be read in Dark, Light, Solarized and Synthwave. In Light, some labels could not be seen before.
  - **Text size** now changes every bar, menu and window by the same amount. Before, it changed the scan list twice and
    skipped the top bar and the tabs.
- The view
  - Scan names have a dark edge, so they read over any colour, and there are twelve scan colours instead of six.
  - **Glow where scans agree** is off until you turn it on, because many scans in one place washed out to white.
  - The slice bars show only while **Clip** is on. The zoom slider has minus and plus buttons.
  - Opacity, point size and grid brightness are under **Display** at the top left of the view.
- Running and exporting
  - The Run window has one large button for the usual run, with the other ways to align under it.
  - Exports have their own **Export** button, and there are new Measure and Run menus.
- Cleaning up a scan
  - The review panel has three steps: clean up, floor and ceiling, labels. Each shows only its own buttons.
  - **Re-process this scan** and **Re-check its links** are under **When finished**.
- Selected panel and lists
  - Position, height and turn show first, with the step sizes beside them. Pitch, roll and the scan's facts are under
    **Tilt and details**.
  - Empty tabs say what to do next, and "rmse" in the links table is now **Typical gap**.
- Start screen
  - **Continue** comes first, with a picture of the project you had open last.
- Stepping through scans
  - The A and S keys go through the scans that are showing, and skip hidden scans and hidden layers. They also switch
    scans while you are cleaning one up in review.

## 0.71.1 (2026-12-26)

You can now label points as clutter in review, and messages in the Progress window stay on one line.

- Clutter label
  - Use it for bags, boxes, and odds and ends. It sits with the things that can move between scans.
  - Until there is enough of it to learn by itself, the tool learns it as furniture.
- Progress window
  - It opens wider, and longer messages scroll sideways instead of wrapping.
- README
  - The version is at the top, and finished work waiting for a release is listed at the end under Coming next.

## 0.71.0 (2026-12-25)

You can now go back and clean any scans you like, at any time, whether or not you have reviewed them before. While you
clean one, the rest of the aligned scans can show faintly behind it, so you can see where it sits in the building. You
can also label ten more things in review, from fridges to chairs, grouped by what is likely to move between scans. Runs
stop matching on doors standing open, which get bumped between scans. A layer now turns as one solid piece. The start
screen says when your copy was built, and release notes, licences and terms each have a window of their own. There
is a Software update window in the Help menu, and a script that uninstalls the tool without touching your files.

- Choosing scans to clean
  - Highlight several scans, right-click and pick **Review and clean up ... scans** to go through them in turn.
  - **Previous** joins Next scan in the review panel, and the scans you picked stay selected after Done.
  - A green tick in the scan list marks the scans you have reviewed.
  - Review selected no longer skips selected scans that sit inside a closed layer.
  - **Remove selected** and **Remove wall** light up when there is something to remove. Before, they always looked
    greyed out even though they worked.
- Seeing the other scans
  - **show other scans** in the review panel draws the rest of the placed scans faintly, with a slider for how strongly.
  - They are only for looking at: selecting and removing still touch one scan only.
- Open doors
  - Runs that align scans leave out doors standing open or ajar, and use the door frames and walls instead. The door
    stays in your scan and in every export.
  - The messages after a run list each door it left out. **Leave open doors out, use their frames** in the Aligning
    settings turns this off.
- More things to label
  - New: fridge, oven, dishwasher, washer, counter top, bed, bookshelf, sofa, table and chair.
  - The list has three groups: the building, usually stays put, and can move between scans.
  - "Furniture" now reads "other furniture". Labels already drawn are unchanged.
- Learning from the labels
  - A kind with too few labelled points to learn by itself is learned as furniture, so no label is wasted.
  - "Leave furniture out of the walls" treats every kind as furniture.
- Turning a layer, or any several selected scans
  - They turn together about the middle of the group and keep their places relative to each other. Before, each scan
    spun where it stood.
  - This holds for the ring, the Rotate tool, the turn and tilt keys, the turn buttons and typed angles. The ring is
    drawn at the middle of the group.
  - Dragging any one of the selected scans now moves or turns them all. Before, the press dropped the others from the
    selection. A click without a drag still picks just that scan.
  - Reset rotation still sets each scan to 0 on its own, and locked scans still stay put.
- Renaming a scan
  - The box opens with the current name in it, even when that is the file name, with the cursor at the end.
  - Emptying the box goes back to the file name.
- Help menu
  - **Release notes**, **Licences** and **Terms and conditions** each open in their own window.
- Start screen
  - The date and time of the build, in UTC, is under the version number.
  - It is the time the copy was made, not the time you open it. A copy with no recorded time says so.
- Updating
  - **Help > Software update** shows your version, opens the list of versions on GitHub, and gives you the one command
    that updates your copy. The workspace still never goes online by itself.
  - `stitch.ps1 update` and `stitch.sh update` get the newest version, then rebuild and restart the workspace.
- Uninstalling
  - `uninstall.ps1` (Windows) and `uninstall.sh` (Linux) remove the tool's container. Enter means no at every question.
  - The built images, your project and scan files, and Docker Desktop all stay unless you ask for them to go.

## 0.70.36

The turn buttons and pitch and roll are now always reachable in a small window.

- Right panel
  - Move step keeps the room its controls need, and Selected scrolls in the rest.
  - A Selected height you drag is kept when it fits. Double-click the divider for the automatic split.

## 0.70.35

Floors that do not line up are no longer mixed together, and nothing floats over the scan any more.

- Floors on different layers stay apart, unless an anchor joins their scans
  - Their walls are no longer measured as one thick wall, joined into one tall face in the 3D drawing and wall
    pictures, or paired as one wall in the plan.
  - A plan of every layer cuts each floor 1.0 to 1.6 m above its own floor.
- A clear view
  - Placement state, tool hint, job notices and the view readout moved to the status bar.
  - The last align's seed summary is in the Messages tab, and the version is in the view readout's hover text.
  - Notices with buttons sit above the view, under the review panel.
- Small windows
  - The review panel is shorter, so the scan name and buttons are no longer cut off.
  - With review open, the bottom tabs shrink first and the slice bars keep a usable length.
- The right panel shows Move step once.

## 0.70.34

Panels stay out of the way of the scan, the workspace fits small windows, and links from runs can be unlinked and
survive a save.

- Windows and messages
  - Progress, Help and the held-back move panel can be moved and resized. Progress remembers its place.
  - Dialogs open centred. The held-back panel opens top right, clear of the slice bars and scan list.
  - Messages is a bottom tab, with the newest on the status bar. Move step is the right panel's lower zone.
  - Help shows each title once, and "did not connect" is one line with a list to pick from.
- Review panel
  - It sits above the view instead of covering the scan, and shows only the current tool's controls.
- Small windows
  - The view keeps at least half the window, and the top bar fits in two rows.
  - Side and bottom panels narrow, then shut, and come back at their old sizes in a bigger window.
- Slice bars
  - Dragging an end moves only that end, and thin slices stay easy to grab.
- Links from runs
  - **Unlink selected** and **Unlink all** let the next run try those scans again. No scan moves, and you can undo it.
  - Results and unlinked pairs survive a save and reload, and linking a row again restores its result.
  - Only links in use are listed. **Show all pairs** shows the rest.
- The bent scan check compares only scans on the same layer or joined by an anchor, so floors that do not line up are
  no longer reported as bent.
- The app name is larger, and the browser tab shows the project's name.

## 0.70.33 (2026-12-24)

The interface is rebuilt with a new layout, new colour themes and a full Help window.

- Layout, built on Mantine
  - New File, Edit, View, Settings and Help menus, and a two-panel start screen.
  - The right sidebar has two zones you can resize or hide.
  - A progress window shows the log and Cancel.
- Help
  - 59 short topics cover getting started to troubleshooting.
  - New: Licences and terms of use, and Report a bug, which opens a prefilled GitHub issue in your browser.
- Appearance
  - Synthwave is the default look. Higher contrast and a Colour-blind mode are new.
  - Fonts ship with the tool, so the page stays offline.
- Runs and QA
  - A pair of scans that hits an error is recorded as not linked, and the run carries on and writes its report.
  - QA counts a skipped test as skipped, and says PARTIAL instead of SAFE when real-scan tests or the venue canaries
    are missing.
- Developer
  - Themes are in `ui-src/src/theme.js`, styles in `ui-src/src/styles/` and help in `ui-src/src/help/`.
  - `stitch.ps1 ui` or `stitch.sh ui` rebuilds the interface.

## 0.70.32 (2026-12-24)

The workspace server is split into modules by job. QA now fails a package file over 1,500 lines and limits near-copy
code in each area.

## 0.70.31 (2026-12-24)

Settle to measurements, and a run's hold to them, now turn back a scan that is a degree or two off instead of sliding
it. They compare two scans' copies of a wall where they overlap and pull at both ends. Copies are joined the same way.

## 0.70.30 (2026-12-24)

`python tools/dupscan.py --volume` reports comment, docstring and code lines per file. Out-of-date code comments are
corrected.

## 0.70.29 (2026-12-24)

QA fails when a function name is defined in two modules without a listed reason (`python tools/dupscan.py --names`).

## 0.70.28 (2026-12-24)

The start screen and its dialogs use the same controls as the rest of the workspace. Escape closes a dialog, and a
missing project name is pointed out inside it.

## 0.70.27 (2026-12-24)

The plan view now shows doors, windows and walls seen from one side only.

- New drawing layers
  - OPENINGS: doors and windows a scan saw through. OPENINGS_UNSURE, switched off, has those it did not.
  - ONE_SIDED: walls seen from one side, ticked on the unscanned side.

## 0.70.26 (2026-12-24)

Line up floors turns and shifts each layer as one piece onto the layers already placed, using the full-height walls
they share.

- You get a preview, undo and a report.
- A layer is left alone, with the reason, when the walls cannot tell.

## 0.70.25 (2026-12-24)

Scans can be grouped into layers, such as floors, that are meant to line up.

- Runs and measurements
  - Runs match scans only within one layer, unless an anchor joins two. The report lists the layers.
  - Site measurements join wall copies only within a layer.
- Exports
  - The plan and 3D exports can draw one layer or all, and merged points (.pts) can take one layer.
- Deleting a layer moves its scans to the layer above.

## 0.70.24 (2026-12-24)

The X, Y and Z slice bars no longer shift sideways as their numbers change.

## 0.70.23 (2026-12-23)

A status bar along the bottom shows the running job (amber when stuck), the graphics card and the selection. It also
shows how the layout reads against your site measurements, live as you move scans.

## 0.70.22 (2026-12-23)

Export > Surfaces (OBJ) saves every flat surface the scans saw as a flat polygon, in low or mid detail or as a DXF of
3D faces. Gaps are left open, and no polygon passes through another.

## 0.70.21 (2026-12-23)

The tool can learn from your choices about moves it held back. It stays on this computer.

- Learn from my choices
  - The held-back panel asks for A, B, a blend or No difference.
  - After 20 answers the tool tunes its judge, only when that agrees with you more often.
  - Settings shows how often it agrees, and Forget resets it.

## 0.70.20 (2026-12-23)

Settle keeps the two sides of a wall one wall's thickness apart instead of pulling them together. A run from your
placement scores them the same way, and Check wall thickness saves the project's own thickness.

## 0.70.19 (2026-12-23)

Measure: an end clicked on the wrong side of a wall moves to the side facing the other end, when a scan saw that side.
The status line says so.

## 0.70.18 (2026-12-23)

Help now covers every tool, and every menu and Settings control has hover text.

- A new Tools, explained tab shows every entry, and tools in the menus and the Measurements tab have a "?" to it.
- The levelling, wall search and furniture settings now say correctly that Rebuild previews keeps existing previews.

## 0.70.17 (2026-12-23)

The start screen has full-window art with a neon title, in three styles you pick at the bottom of the panel.

## 0.70.16 (2026-12-23)

The start screen has new art: one of two point-cloud pictures, picked each time the page loads.

## 0.70.15 (2026-12-23)

Slice sliders are now bars you can drag, and stay easy to grab when very thin.

- Drag the middle to move a slice, or an end to change its thickness around its middle. Shift moves one end only.
- The Thinnest slice setting now goes down to 0.5 cm.

## 0.70.14 (2026-12-23)

Menus are grouped by task: File, Edit, Scan, Measure, Run, Export and View.

- Items show an icon and their keyboard shortcut.
- The boxes you draw between scans are called anchors everywhere, and the unused mouse snapping switch is gone.

## 0.70.13 (2026-12-23)

The plan view can include soft colour pictures of the scans to trace over (Settings > Exporting).

- There is one from above and one for each wall face seen.
- A world file and an UNDERLAY frame in the DXF place them. Wall pictures also come as a 3D OBJ.

## 0.70.12 (2026-12-23)

You can fix a saved measurement instead of taking it again.

- Drag a handle, click a wall, pick the scan from a list, or change the distance. The ends must be on two scans.
- Enter keeps the change and Esc puts it back. A change after a settle marks it out of date.

## 0.70.11 (2026-12-23)

The plan view (DXF) draws the floor and ceiling pieces the scans agree on, on FLOORS and CEILINGS layers. Each is
labelled with its height, or its range if it slopes. A piece that cannot be found is left out.

## 0.70.10 (2026-12-23)

The plan view (DXF) shows your site measurements and notes on reading the drawing.

- MEASUREMENTS draws each one as a line with the tape's distance and the layout's.
- NOTES has a 1 m scale bar, the scans used, and a reminder that a gap in a wall line was not scanned.

## 0.70.9 (2026-12-23)

The plan view (DXF) keeps clutter on its own layers, so you can switch it off in a drawing program.

- WALLS has floors, ceilings and full-height walls. CLUTTER_LOW, CLUTTER_MID and CLUTTER_HIGH have the rest.
- The split is a guess from shape and height. Nothing is removed from the scans or the point export.
- Settings > Exporting can go back to the single PLAN_CUT layer.

## 0.70.8 (2026-12-23)

An automatic run can no longer undo a layout that matches your site measurements.

- Hold site measurements after a run (Settings > Aligning, on by default)
  - Each run ends by settling to the measurements, and its report lists each one before and after.
  - It never slides a scan more than 25 cm, and keeps the run's answer if the measurements do not come closer.

## 0.70.7 (2026-12-23)

The scan list, right panel and links table all resize the same way, and each project remembers sizes and shut panels.

- Drag, use the arrow keys (Shift for bigger steps), or double-click for the usual size.
- A side panel can take up to 40% of the window, and a smaller window pulls panels back inside.

## 0.70.6 (2026-12-22)

Big projects run faster, because Align scores every pair quickly and then matches only each scan's best few. Settings >
Aligning > Pairs per scan to try sets how many: 4 by default, 0 for every pair. It is saved with the project.

## 0.70.5 (2026-12-22)

"Check accuracy" on the Measurements tab tells you how close a layout is to your measurements, without moving anything.

- It reads each measurement between two scans as placed, and again with that one left out of the settle.
- It reports the median, the 90th percentile and how many are within a quarter inch.
- It is also a command (`accuracy <project name>`) and part of each run's saved report.

## 0.70.4 (2026-12-22)

A project left open and idle no longer slowly uses up memory, because controls redraw only when something changes. In
the test browser, growth went from about 7.6 MB a minute to none, and idle script work fell by about three quarters.

## 0.70.3 (2026-12-21)

Furniture is no longer drawn as a wall.

- Leave furniture out of the walls (Preparing scans, on by default)
  - A wall judged 90% furniture or more is listed as rejected, with the reason.
  - A real wall partly hidden by furniture, and any floor to ceiling wall, always stays. Points are never touched.
  - It takes effect when previews are rebuilt.

## 0.70.2 (2026-12-21)

A measurement now reads the same in the Measurements tab and in the settle.

- Both read the two wall copies you clicked. A row says when a joined wall's copies differ by more than 5 cm.
- Settling keeps each wall's copies grouped as they were at the start.

## 0.70.1 (2026-12-21)

The launcher (`stitch.ps1`) no longer stops on Docker's ordinary progress messages when its output is redirected. A
Docker failure during `workspace-update` now stops it before the running workspace is replaced.

## 0.70.0 (2026-12-17)

The main screen is now called the workspace. Alignment is 3.6 times faster, reads walls more carefully, and can settle
to your tape measurements. All figures come from one real apartment.

- Settle to measurements (Measurements tab)
  - It slides and turns scans in plan to match the tape, while each wall's copies stay together. The reference and
    locked scans stay still, Undo works, and nothing is saved until Save.
  - Only measurements between two scans pull. It skips stray wall copies and measurements read from behind a wall,
    and says which measurements (#12).
  - On measurements left out in turn, the typical error went from 18 to 15 mm and the worst from 38 to 27 mm.
- Reading walls
  - A wall's two faces are no longer joined into one, and a stray copy no longer drags a wall. The typical error went
    from 21 to 18 mm and the worst from 56 to 38 mm.
  - Measure mode draws which side each wall was seen from (#2), and the Measurements tab marks a wall seen from behind.
  - The wall report reads each face apart (#5), and thickness ignores nearby furniture and trim (#7).
  - A site measurement must join walls of two different scans (#6).
- Speed
  - Each scan tries its best four partners instead of every pair (#14).
  - A job stuck for 10 minutes (`OPENPOINT_STALL_S`) is flagged and can be stopped automatically. Each pair has a time
    budget, and Cancel retries (#3).
- **Renamed: the bench is now the workspace** (#17)
  - The launcher commands, compose service, container (`open-point-workspace`), page and `WORKSPACE_*` settings all
    use the new name.
  - The old `bench` commands, `BENCH_*` settings and `open-point-bench` container still work for this release, with a
    warning. `workspace-update` removes the old container.
  - The preview cache moves to `.workspace_cache` on first open. Saved projects are unchanged.
- Review and labels
  - Moves the guard kept back have an A to B slider, 50/50 and a best blend (#8).
  - New labels for a person or a pet, and "hanging" now reads "hanging wall, beam or duct".
  - A point classifier learns from your labels and gets 78% of points right on scans it had not seen. Alignment and
    export do not use it yet. Its trainer lists, and can skip, labels at an unlikely height.
  - Doors and cabinets are suggested in a paler colour to keep or drop, and only kept ones are used for training. It
    finds about half the doors and most cabinets, and about half its suggestions are right.
- Developer
  - Tests run under pytest in named suites. `stitch.ps1 qa` lists them and `stitch.ps1 qa <suite>` runs one.
  - The fast suite also checks lint, near-copy code, file sizes, a 3 GB memory limit per test and credits to a person
    by name, and prints coverage. QA runs at most five test processes at once.
  - Repeated code was merged, and test near-copies went from 7.1% to 2.4% (#15, #16).
  - OpenCV 5.1.0.95, NumPy 2.4.6 and Open3D's dependencies are updated, and SciPy is listed directly. Open3D stays at
    0.19.0, because 0.20.0 lands the regression pair 3.5 cm off instead of 0.4 cm.
  - The generated flat can be scanned with a real phone's flaws, such as drift and noise, for training data. The QA
    scans do not change.
  - `test_find_panels` no longer needs 12 GB (#10). `stitch.sh qa` refuses to run from Git Bash on Windows (#1).

## 0.60.1 (2026-12-15)

A touchpad zooms three times faster than before. A mouse-wheel click still zooms 10%.

## 0.60.0 (2026-10-29)

The browser tests now run on any machine, with no scans of your own.

- Tests
  - QA generates a furnished family flat of eight room scans, so `stitch.ps1 qa` and `stitch.sh qa` need no `scans`
    folder.
  - They can drive Firefox (`BENCH_BROWSER=firefox`) on a machine with a display.
  - The saved-pose and site-measurement tests no longer rely on the old sample venue.
- The Floor height panel finds the floor and ceiling of a room of ordinary height. Previews rebuild once for this.

## 0.56.0 (2026-10-26)

Right-click a scan and choose Remove from project to take it out, and put it back later.

- Its file moves to the project's removed-scans folder and is never deleted.
- Its position, links and exclusions come out in a saved version.
- File > Import scans lists removed scans and puts one back with all of that.

## 0.55.4 (2026-10-29)

Zooming no longer lags in Firefox, and the view draws faster.

- Zooming
  - The view redraws once per frame, however many scroll or mouse events arrive.
  - The same scroll zooms the same amount in every browser, and a touchpad zooms smoothly.
- Drawing
  - Excluded-region markers draw two to three times faster, and changing them leaves the points alone.
  - Points take less graphics memory, and the page asks for the faster chip on a laptop with two.
- The real-scan regression pair now has its own repository. The README says how to clone it.

## 0.55.3 (2026-10-28)

Importing scans is tidier, and the slow tests no longer need real scans.

- Projects and importing
  - A new project shows in the list straight away if you cancel its import.
  - Choosing your own files unticks the folder list, so its scans no longer come along.
  - A bookmarked link to a project with no scans opens its import window.
  - A project with a missing file names that file, instead of saying it has no scans.
  - A saved link with no id no longer stops the merge export.
- Tests
  - A new test aligns two generated phone-style scans against a known answer, and checks two runs agree exactly.
  - The real-scan test skips when no scans are mounted, instead of failing.

## 0.55.2 (2026-10-26)

Scans that start with a ";" or "#" comment line, such as the GeoData line in newer iPhone scanner exports, now import.
Clicking a project with no scans opens its import window instead of an error.

## 0.55.1 (2026-10-23)

Regions you exclude and points you remove in review are now left out of every alignment step.

- The processor and graphics card give the same answer with mid-air or learned trust on.
- Code for DXF files, trained models and a few helpers is shared instead of copied.

## 0.55.0 (2026-10-23)

A step, stage edge or seat beside the floor no longer pulls a scan up or down. Settling heights pairs only flat points
that face the same way within 30 cm. Floors and ceilings agree better on both test venues.

## 0.54.0 (2026-10-23)

The graphics card now gives the processor's answer, and careful runs are faster.

- "Trust thin, crisp surfaces" and the mid-air and learned trust options apply on the card too.
- The careful double-check runs on the card when it is free, taking about a third less time.

## 0.53.0 (2026-10-21)

"Run from my alignment" with the GPU on takes about half as long, with the same accuracy on both test venues. It no
longer repeats the best two answers on the processor. A new setting, off by default, brings that check back.

## 0.52.1 (2026-10-20)

A run no longer slows to a crawl when another program fills the graphics card.

- Pairs are matched on the processor while the card is full, and the log says how many.
- A job's saved record says which stage it reached if a restart cuts it off.

## 0.52.0 (2026-10-20)

Runs may move scans further, and you choose how far.

- Movement limits
  - "Run from my alignment" may move a scan 1.5 m and 15 degrees (was 0.5 m and 5), and the whole layout 1 m on average
    (was 20 cm). A new setting picks strict, normal or wide.
  - How far a link may move a scan is a setting, 1.5 m by default (was a fixed 1 m).
- A move that makes a good match worse is kept back for you to apply by hand. This is a setting, on by default.

## 0.51.0 (2026-10-19)

You have more control over what a run may change, from levelling to which scan stays still.

- Runs
  - Movement limits can ignore the whole layout moving together (off by default), and the report lists every correction
    a limit refused.
  - The scan you drag to the top of the list is the reference that runs keep still.
  - Pairs never to be matched are set per project.
  - The optional colour and full-resolution refine steps keep a change only if surface fit agrees.
- Levelling
  - A scan can keep the level the iPhone recorded, and a whole project can turn levelling off for sloped floors.
- Export can tighten the merge with your links (Settings, Exporting; off by default).

## 0.50.4 (2026-10-18)

The run summary, log, command help and test messages no longer refer to internal development notes.

## 0.50.3 (2026-10-17)

The package is 38 modules instead of 60, and the server's jobs share one frame for checks, errors and Cancel. Results
are unchanged.

## 0.50.2 (2026-10-17)

A crash or a stopped job can no longer leave a half-written file, because every file is saved whole or not at all.

- Shared code moved into `open_point_stitch/lib/`. Alignment results are unchanged.
- The page's job buttons and the test and QA tools share one way of running jobs.

## 0.50.1 (2026-10-16)

Licensed under the GNU AGPL v3. `LICENSE` and the third-party license list ship inside the Docker image.

## 0.50.0 (2026-10-16)

The project is renamed **OpenPointStitcher**. Versions 0.30 to 0.49 were skipped to mark the rename.

- New names
  - Package `open_point_stitch`, image `open-point-stitcher`, bench container `open-point-bench`, settings
    `OPENPOINT_*`. `bench-update` removes the old bench container.
- Your work carries over
  - Earlier projects still open and are saved in the new format from then on. Viewer settings are kept.
- There is a new README, changelog and third-party license list, and code comments are shorter.

## 0.29.8 (2026-10-16)

The tool now runs on computers with an older graphics card, and has a Linux launcher.

- A GPU too old for this build (GTX 10-series and earlier) is detected and the CPU is used, instead of failing.
- `NOMAD_NO_GPU=1` (now `OPENPOINT_NO_GPU`) runs without a GPU.
- `stitch.sh` has the same commands as `stitch.ps1`.
- Every Python package has an exact version, so a rebuild elsewhere is identical.

## 0.29.7 (2026-10-16)

Your hand edits to walls are kept when a newer wall finder rebuilds previews.

- Walls that overshoot a corner are cut back correctly, even with several cuts or behind curtains.
- Finding walls from above uses less memory.

## 0.29.6 (2026-10-16)

The wall finder is more accurate, and gives the same walls however a scan is moved or turned.

## 0.29.5 (2026-10-15)

Labelling moved into the main bench, and the separate labelling bench was removed.

- You can label doorways, cabinets, sinks, tubs, showers and toilets, and walls are tagged with what they contain.
- Keyboard shortcuts show on hover.

## 0.29.4 (2026-10-15)

The wall finder is retuned against a second reference venue.

## 0.29.3 (2026-10-15)

The test suite was audited: coverage is measured, a broken GPU path is fixed and untested controls are covered.

## 0.29.2 (2026-10-15)

Site measurements: a Measure tool works on the venue's walls, and a Measurements tab compares tape measurements with the
model.

## 0.29.1 (2026-10-15)

A code audit removed dead code, made the page faster and lowered memory use.

## 0.29.0 (2026-10-15)

A new wall finder, scored against hand-corrected walls. Your hand corrections are kept through it.

## 0.28.1 (2026-10-09)

Bulkheads are found as ceiling pieces, and walls keep their full height. The levelling setting applies to previews and
runs.

## 0.28.0 (2026-10-09)

Floors and ceilings are found as flat, dropped and sloped pieces, shown in the bench and optionally used for alignment.

- Links
  - Named landmarks can link scans, and links explain why they hold.
- Export
  - Floors, ceilings and walls export as planes in a 3D DXF.
  - Excluded regions stay in the export by default, and removed points are listed separately.
- Workspace
  - New Run button in the top bar, bottom tabs, CT-style slicing, wall end points and panel fold tabs.
  - Several selected scans can be reviewed one after another.
  - An exclusion box no longer spins its scan.

## 0.27.2 (2026-10-08)

Opening a project is fast and takes one click.

## 0.27.1 (2026-10-06)

Scans that fail to connect point to the review tool. A re-check where no link holds says so.

## 0.27.0 (2026-10-06)

Cancel stops any job at any point.

## 0.26.0 (2026-10-05)

Scans can be imported from anywhere, into a new or open project, and reviewed one at a time.

- Reviewing one scan
  - Remove points by box, lasso or brush, mark floor, ceiling and stairs, and correct its walls.
  - Re-process it and re-check only its links.
- The links table can be resized. Scans with a bent wall are flagged, with which face each scan saw.

## 0.25.4 (2026-10-05)

QA runs at three speeds and re-checks a library of past bugs every time. Bent scans are flagged.

## 0.25.3 (2026-10-03)

Walls behind curtains are found.

## 0.25.2 (2026-10-03)

Hand nudges after an alignment are logged.

## 0.25.1 (2026-10-02)

Noise and surface thickness are measured per scan.

## 0.25.0 (2026-10-01)

Every pair reports its confidence. Markers are checked on slices and hidden scans, and the layout file is five times
smaller.

## 0.24.1 (2026-09-30)

Every alignment now ends by settling scans onto shared floors and ceilings.

## 0.24.0 (2026-09-30)

Links take height from floors and hand tilt. There is a saved-version cleaner, settings are kept on Save, and dropping
a tilt keeps the scan's centre.

## 0.23.2 (2026-09-29)

Progress is reported inside each pair's alignment, and GPU problems in the container are fixed.

## 0.23.1 (2026-09-29)

Landmarks vote in alignment, and organic shapes are rejected as landmarks. An evidence-weighted pose graph is optional.

## 0.23.0 (2026-09-29)

Scans no longer jump in height after alignment. A limit covers how far a run may move the whole layout, and Settings and
Help are tabbed dialogs.

## 0.22.0 (2026-09-28)

A combined run mode, wall tightness weighting, zoom and brightness controls, and a rebuilt link tool.

## 0.21.1 (2026-09-28)

The docs are checked against the code, and overlapping text and buttons are fixed.

## 0.21.0 (2026-09-27)

Align from links matches the points inside the boxes at full resolution.

## 0.20.3 (2026-09-27)

Every kind of job has Cancel and progress, and you can restore from a backup.

## 0.20.2 (2026-09-27)

Autosave, an unsaved-changes indicator and a warning before leaving with unsaved changes.

## 0.20.1 (2026-09-27)

The server no longer hangs when opening a project, because previews build in worker processes. "Run from my alignment"
screens candidates on the GPU, and the CPU confirms the answer.

## 0.20.0 (2026-09-26)

Tilt is solved from floors and ceilings, plans export as DXF, and doors and windows are found. The GPU is on by
default, settings are grouped by stage, and there are themes.

## 0.14.0 (2026-09-26)

Detector voting is on by default for "Run from my alignment".

## 0.13.2 (2026-09-24)

The menus, toolbar, scan list, sidebars and bottom panel are rebuilt in React. The side view is exactly level with
vertical wall lines, run status is clearer, and a QA deadlock is fixed.

## 0.12.1 (2026-09-21)

The links table survives a reload. The view gains a clip cube, a zoom slider and edge clip sliders, and left-drag pans
outside plan view.

## 0.12.0 (2026-09-14)

Alignment declines to move scans without evidence.

- Corners, colour families and edges vote on candidate alignments.
- Plan-cut tools have a two-handle slice bar.
- Settings explanations moved to hover and Help.

## 0.10.0 (2026-09-07)

Pairs are chosen by the surface they share, and seeded runs refine from coarse to fine. Each scan has its own false
colour, the rotation pivot is fixed, and scans are arranged around the origin at import.

## 0.9.0 (2026-09-05)

Work is organised into projects, with folders, a project file and a start screen.

- Regions can be excluded, and there is a right-click menu.
- The as-imported pose can be recorded, labelled, viewed and reverted to.
- An acceptance test runs on synthetic scans.
- Cancel stops the worker pool, and coordinates that are not valid numbers fail loudly.

## 0.8.0 (2026-08-31)

The first tracked version: `.pts` loading, gravity levelling, wall-based and feature-based pairwise alignment, a pose
graph, lossless merge, the browser placement bench and "Run from my alignment".
