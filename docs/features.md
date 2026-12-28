# Every feature, in detail

[Back to the README](../README.md)

The same information is in the workspace under **Help**, one topic at a time.

[Placing and aligning](#placing-and-aligning) · [Layers and floors](#layers-and-floors) · [Cleaning up and walls](#cleaning-up-and-walls) · [Measuring and checking accuracy](#measuring-and-checking-accuracy) · [Exports](#exports) · [Windows, menus and view](#windows-menus-and-view) · [Settings and speed](#settings-and-speed)

## Placing and aligning

- Browser-based workspace with plan, side and isometric views: drag, spin and lift scans into place
- Automatic alignment from your placement, using walls, floors, ceilings, corners and shared surfaces
- Anchors: box the same feature in two or more scans and align from them
- Unlink: **unlink** on a row of the Links from runs tab, **Unlink selected** (every match involving a selected scan) and
  **Unlink all**, also in the Edit menu. The match is forgotten so the next run tries those scans again from where they
  are; no scan moves, and Undo brings the matches back. The tab lists only links in use (matched, kept placement,
  fine-tuned, stale) unless **Show all pairs** is ticked

## Layers and floors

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

## Cleaning up and walls

- Wall finder and review tools: correct, label and measure walls; tag doorways and fixtures
- Review panel docked above the view (never over the scan): tool, that tool's controls, history, then whole-scan jobs,
  with Reviewed, Next scan and Done always top right
  Furniture the point classifier recognises (a TV, a cabinet) is left out of the walls; a setting turns this off
- Clean any scans at any time: highlight any number of them, already reviewed or not, right-click and pick **Review and
  clean up ... scans**, then go through them with Previous and Next. **show other scans** in the review panel shows the rest of the placed scans
  faintly behind the one being cleaned; they are only for looking at

## Measuring and checking accuracy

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

## Exports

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

## Windows, menus and view

- X, Y and Z slices: a bar on each edge of the view keeps the points between its ends. Drag the middle to move the
  slice, drag an end to move just that end (the other end stays put). Both ends and the middle stay grabbable
  however thin the slice, down to 0.5 cm (Settings > Appearance > Thinnest slice)
- Menus: File, Edit, View, Settings and Help, with each item's keyboard shortcut shown beside it; Run, Cancel run, Save
  placement, Undo and Redo sit at the top right
- Start screen in two panels: the title (one of three neon styles, Title style at the bottom), project buttons, a
  workspace status line, recent projects, and the version with its build date and UTC time on the left, the
  point-cloud picture on the right. Its New project, Open and
  Import dialogs close with Escape or Cancel
- Resizable panels: drag the edge of the scan list, the right panel or the links table, or click it and use the arrow keys
  (Shift for bigger steps). Double-click an edge for the usual size. Each project keeps its own sizes and which panels are shut.
  On a small window the view keeps at least half of it: panels narrow, then shut for now (their arrow tabs open them),
  and come back at their own sizes on a bigger window; the top bar fits in two rows
- Right sidebar in two zones, Selected and Move step: Move step keeps the height its controls need and Selected gets
  the rest, scrolling when it runs out. Drag the bar between them to give Selected a height of your own (kept while
  it fits; double-click the bar for the automatic split), and hide
  either one to its title bar with the button there (the same button brings it back). Each project remembers both
- Progress window while a run or export works: its live log, a progress bar and Cancel. It opens by itself in the middle
  of the window, moves by its title bar and resizes from its corner (remembered, kept on screen, ↺ resets); Hide puts it
  away and clicking the job in the status bar brings it back. The held-back move panel and Help move and resize the same way
- Messages tab at the bottom, beside Links from runs; between jobs the status bar shows the newest message
- Status bar along the bottom: the tool in use and its hint, what the placement is (Mixed, unsaved changes), the
  running job and how long it has run (amber if it looks stuck), the graphics card and whether a job is using it, how
  the layout reads against your site measurements (updated as you move scans), how many scans are selected and locked,
  and the view readout. Nothing floats over the scan: notices with buttons sit above the view, which shrinks for them
- Help window: topics in sections down the side, from getting started to troubleshooting, all built in (works offline).
  Every control has hover text, and the "?" beside a setting, a menu item or the Measurements tab's buttons opens Help at
  its topic. The Help menu also opens windows of their own for Release notes, Licences (this program's licence, the
  open-source software and fonts it uses), Terms and conditions, Software update, which opens the list of versions on
  GitHub and shows the command that updates your copy, and Report a bug, which opens a filled-in report on the project's
  GitHub page. Both open in your browser when you press them (the workspace itself sends nothing and never checks by
  itself)

## Settings and speed

- Colours and adjustments (Settings > Appearance): Synthwave, Dark, Light or Solarized dark, Higher contrast, and a
  Colour-blind mode (Okabe-Ito colours in the panels and on the view, with line styles on match lines and walls; scan
  colours and exports never change). Text size too
- Preferences that stay: colours, text size, units, the View menu's switches, the Display sliders (point size, opacity),
  step sizes, and panel and window sizes are kept in `.openpointstitcher/preferences.json` beside the projects, so a
  page refresh, a restart, an update or another browser keeps them. Settings has Use these settings for new projects
  and Reset to defaults
- Optional NVIDIA GPU acceleration; a setting (Settings > Resources, off by default) repeats the graphics card's
  best answers on the processor as a double check
