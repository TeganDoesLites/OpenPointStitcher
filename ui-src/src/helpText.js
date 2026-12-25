// Help text: one entry per setting, each with an anchor the Settings modal's "?" opens. Static, trusted, injected as
// HTML.
export const HELP = {
 "Keyboard": {
  "attrs": "",
  "html": "Arrow keys move the selected scan(s) in the world X/Y plane, by the Keyboard-step amount on the right. Ctrl+Up/Down moves height (Z), the same Keyboard-step amount. Ctrl+Left/Right turns it (yaw), and Alt+arrows tilt it by hand (pitch on Up/Down, roll on Left/Right) - a correction for the small residual tilt every real scan has, on top of its own automatic levelling - both by the Turn-step amount below. A and S move the selection to the next/previous scan in the sidebar list. Tab cycles the six position boxes (x, y, height, yaw, pitch, roll) when one has focus. In the Measure tool, Tab steps which scan's copy of a wall the end is pinned to. Shift+drag on a scan always means height, in every view. Ctrl+Z undoes, Ctrl+Shift+Z redoes."
 },
 "Tool and view shortcuts": {
  "attrs": "id=\"hotkeyHelp\"",
  "html": ""
 },
 "How this tool works": {
  "attrs": "",
  "html": "Nomad scans are already levelled by the phone, so placing one is really just three numbers: slide it in X, slide it in Y, spin it (yaw). You place every scan roughly where it belongs by eye in Plan, Iso and Side views, then either draw anchors (the same feature boxed in two or more scans) and align from those, or let Automatic align solve the whole arrangement from geometry alone. \"Run from my alignment\" does the same geometry search but only lets it refine near your placement, never overrule it outright. \"Run from my alignment, using my anchors too\" does that, then runs a second pass that applies your anchors on top, so a scan an anchor names can be corrected or rescued even if the geometry search alone left it alone. Align only ever moves poses; nothing is merged into one file until you Export, which is the only step that touches the full-resolution points.<p>The start screen has a Title style list at the bottom of its panel: it changes the colours of the neon title and is remembered in this browser.</p>"
 },
 "Layers (floors)": {
  "attrs": "",
  "html": "A layer is a group of scans that are meant to line up with each other. The usual case is the floors of a building: put the basement scans in one layer and the ground floor scans in another, and a run will never try to line the basement up with the ground floor, even where the rooms sit one above the other and look alike. Press <b>+ New layer</b> under the scan list, then drag scans onto the layer's heading, or select scans, right-click and pick <b>Move to layer</b> (or <b>Move to a new layer</b>). Scans in no layer of their own sit in the layer called <b>Main</b>; with no layers at all the list looks as it always did and everything is matched together, as before. Double click a layer's name to rename it, and pick its colour from the small square: with View &gt; <b>Colour scans by layer</b> on (and True colour off) each scan draws in its layer's colour. A layer's eye hides every scan in it, in plan, side and 3D views alike, and its lock holds every scan in it still, so one floor stays put while you place another. Clicking a heading selects the layer's scans, so you can move or turn a whole floor as one solid piece. The <b>x</b> deletes a layer; its scans are kept and move to the layer above it (the first layer's go back to Main). To join two floors on purpose (a stairwell, a landing), draw an anchor between a scan on each: that pair is then matched, and the run's report marks it as crossing layers. Settling heights on shared floors also stays within each layer, and so does the check for bent scans (a scan's walls are compared only with scans on its own layer, or joined to it by an anchor), and so do site measurements: the Measure tool joins the scans' copies of a wall only within one layer, and for the second end it picks a wall on the first end's layer over a nearby one on another layer. A measurement you take across two layers on purpose (a stair landing to the floor below) is kept and marked <i>across layers</i> in the Measurements tab. Walls of hidden scans are not offered, so hiding the other floors is the easy way to measure one. <b>Exports draw</b>, at the top of the Export menu and in the Run window, picks every layer or just one for the merged points (.pts), the plan view and the 3D drawing. One layer's merged points are still every point of those scans, in full colour. <b>Line up floors</b>, under the scan list, lines the layers up with each other: each layer is turned and shifted as one piece, so its scans never move against each other, until its full-height walls sit over the walls of the layers already placed. The layer holding the reference scan (or a locked scan) stays put, and the others follow one at a time, the one sharing the most wall with those already placed first. Only walls that stand over each other count, so a smaller upper floor, a porch or a balcony still lines up on the walls it shares. The search stays close to where you put each layer (within about a metre and a few degrees, never turned round), and a layer is left where it is, with the reason, when too little wall agrees, when the walls agree in only one direction, when two positions fit about equally well, when only one scan of the layers already placed shares walls with it (so nothing can check it), or when the best fit moves it no more than the walls can tell. Outside walls are often thicker on one floor than another, so the inside faces do not sit exactly over each other: that difference is measured with the move and shown, never assumed to be zero. Links drawn between a scan on each layer, and site measurements taken across two layers, count as well. Heights stay as you set them unless a link across two layers says otherwise; the window shows each layer's floor-to-ceiling height and the floor-to-floor height to the layer below. Nothing moves until you press <b>Apply</b> (Ctrl+Z undoes it); <b>Preview</b> shows the move on the views with a bar to apply it or put it back. Each check is saved as a report in the project's reports folder. Layers are saved with the project."
 },
 "Measuring the venue": {
  "attrs": "",
  "html": "Distances you measured on site with a tape or laser, checked against the layout. Pick the <b>Measure</b> tool and go to the Plan view: the walls of the whole venue are drawn in blue, with several scans' copies of the same wall joined into one, the same way the 3D drawing joins them. Each side of a wall is kept apart: a small arrow on each joined wall points to the side its scans stood on, worked out from the floor each scan saw right in front of the wall. If an arrow points into the wrong room, that wall is joined from the wrong side. A dashed orange copy is one whose side the floor could not show; it is joined only when no copy of the wall's other side is close by. Click a wall, then the wall at the other end of the run, and type what you measured. The two ends must be walls of two different scans: a measurement checks how the scans were put together, and two walls of one scan only check that scan, which moving scans cannot fix. Each end is pinned to one scan's copy of the wall, and the name of that scan shows beside the mouse. It starts on the nearest copy whose side is sure; press <b>Tab</b> to step to another scan's copy. For the second end only other scans' copies are offered, and a wall that only the first end's scan saw is refused. A tape always runs between two walls of one room, so if you click the side of a wall that faces the next room (the arrow points away from the other end), that end moves to the same spot on the wall's other side, the side facing the other end, pinned to a scan that saw that side. The status line says when this happens. When no scan saw that side, the end stays where you clicked and the row says the wall was seen from behind. Type the distance as <code>30' 1 1/4\"</code>, <code>30ft 1.25in</code>, <code>361.25\"</code>, <code>9.176 m</code> or <code>9176 mm</code>. A plain number uses the unit picked beside the box. The <b>Measurements</b> tab under the view lists each one: what you measured, what the layout reads now, the difference, and the two scans its ends are pinned to. A measurement saved before this rule with both ends on one scan is kept but marked <i>one scan: doesn't check placement</i>, and settling leaves it out; measure it again between two scans. The reading is square off the first wall, from the spot you clicked, to the second wall, so measure the same way on site. It is read on the two copies you clicked, the walls the tape ran between, not on the joined walls: when the copies joined into one of those walls sit more than 5 cm apart, the row says the copies disagree, because the joined wall then lies somewhere between them. Each end stays pinned to its scan's wall, so the numbers follow the scans as they move or are aligned again. Fix walls in review first: the measurement uses the walls as corrected. Undo takes a measurement back; Save keeps them in the project."
 },
 "Fix a measurement": {
  "attrs": "",
  "html": "A measurement picked on the wrong spot or the wrong wall can be fixed without starting again. Press <b>edit</b> on its row in the Measurements tab: the Measure tool and the Plan view open, and each end of the measurement shows a round handle. Drag a handle along its wall or onto another wall, or click a wall to move the white end there. The lists in the box say which scan's copy of the wall each end is pinned to, and can switch it to another scan that saw the same wall. Retype the distance there too if it was typed wrong. The same rules as a new measurement apply: the two ends must be on two different walls, seen by two different scans, and a move that breaks a rule is refused with the reason. The reading updates as you go. <b>Enter</b> (or <b>keep</b>) keeps the change as one undo step; <b>Esc</b>, <b>cancel</b> or Ctrl+Z puts it back as it was; <b>drop</b> takes the measurement off. If you had already pressed <b>settle to measurements</b>, the Measurements tab then says the last settle is out of date: press it again to settle to the new figures."
 },
 "Settle to measurements": {
  "attrs": "",
  "anchor": "settle",
    "html": "The <b>settle to measurements</b> button in the Measurements tab (also Measure &gt; Settle to measurements) nudges scans so the measurements read as taped. It only turns and slides scans in plan (x, y); height, tilt, the reference scan and locked scans stay as they are, and each scan is held near where it is now. It also keeps each wall's copies from different scans together. Where one scan saw one side of a wall and another scan saw its other side, it keeps those two sides one wall's thickness apart, never on top of each other. That thickness is this project's own, saved by <b>Check wall thickness</b> from walls seen from both sides whose scans agree; until that has run it is 11 cm (4.3 in), a typical interior wall. Which copies belong to which wall is decided once, from where the scans are when you press the button, and stays fixed while it works, so moving scans cannot change which copies pull on each other. Two scans' copies of a wall are compared along the stretch of wall both saw, at both ends of it, so a scan that is turned a degree or two is turned back rather than slid sideways. A copy that is more than 5 cm from every other scan's copy of its wall, at both ends of the stretch they share, pulls nothing: it is listed as ignored, so you can check it in review (clutter in front of the wall, or the other side of it). It leaves out a measurement with both ends on one scan, and one that reaches a wall seen from the room behind it, since the tape met that wall's other face. Afterwards each measurement it used is listed with its difference before and after; one marked <i>WORSE</i> is fighting the others, so check its two ends. One <b>Undo</b> puts every scan back; the workspace saves the result a few seconds later, as it does after any move."
 },
 "Resizing the panels": {
  "attrs": "",
  "html": "Drag the edge of the scan list, the right panel or the links table to make it bigger or smaller. You can also click an edge and use the arrow keys (hold Shift for bigger steps). Double-click an edge to put that panel back to its usual size. A side panel can take up to 40% of the window, and never gets so small that you lose it. Each project remembers its own sizes, and which panels you had shut, in this browser. In the right panel, Move step keeps the height its controls need and Selected gets the rest, with a scrollbar when it runs out of room. Drag the bar between them to give Selected a height of your own (kept whenever it fits) and double-click it for the automatic split."
 },
 "The status bar": {
  "attrs": "",
  "anchor": "statusBar",
  "html": "The thin bar along the bottom of the window. Each part shows only when it has something to say; nothing floats over the scan. <b>Tool</b>: the tool in use (accent colour for any but Navigate), what to do next with it, and a notice while a run is cancelled. <b>Placement</b>: what the layout is right now (as imported, your placement, after an align, how many scans an align moved) and <i>unsaved changes</i> until the next save; hover for the time of the last align, click for the Messages tab, which starts with what the last automatic align was seeded from. <b>Job</b>: what a running job is doing and how long it has been going; it turns amber and starts with <i>Stuck?</i> when the job has made no progress for a long while (Cancel stops it). Click it to see the job's messages. <b>GPU</b>: whether jobs use the graphics card (on or off, from Settings, Resources), the card's name, and <i>GPU busy</i> while a job that uses it runs. <i>GPU: none</i> means no usable card was found; hover for why. <b>Measurements</b>: how the layout reads against your site measurements between two scans, the same figures as <b>check accuracy</b>: the median difference as placed, the median with each measurement left out of the settle (LOO), and how many are within a quarter inch. Green is within a quarter inch, amber within 15 mm, red more. It updates as you move scans. Inches or millimetres follow the unit picked in the Measure tool. Click it for the Measurements tab. <b>Selection</b>: how many scans are selected, and how many of those are locked. <b>View</b>: the view's scale, angle and slices; hover for the program's version."
 },
 "Check accuracy": {
  "attrs": "",
  "anchor": "checkAccuracy",
  "html": "The <b>check accuracy</b> button in the Measurements tab says how close the layout is to your tape measurements, without letting the settle mark its own work. For every measurement between walls of two different scans it gives two readings: <i>as placed</i>, the layout against the tape right now, and <i>left out of the settle</i>, which settles the scans to every other measurement and then reads this one. The second is the honest figure: it shows how well the layout predicts a distance it was never told. It reports the median, the 90th percentile, and how many are within a quarter inch (6.35 mm). It needs at least two measurements between scans to leave one out. It moves nothing, and the result is as of the moment you pressed it, so press it again after moving scans."
 },
 "Check wall thickness": {
  "attrs": "",
  "anchor": "wallReport",
  "html": "Measure &gt; Check wall thickness (inches) measures, on every point of the saved placement, how thick each wall reads where scans saw it. Each face of a wall is measured on its own: the side a scan saw is read from the floor just behind the wall, so a wall seen from two rooms gives two readings, one per face, plus the distance between its two faces (which includes the wall itself). Furniture and clutter in front of a wall are left out first. Under 2 inches is one sheet you can draw on; a thick band means the scans disagree, and the list says which scan is off and by how much. It saves the placement first, moves nothing, and writes the full list to a file whose name the status line gives."
 },
 "Review held-back moves": {
  "attrs": "",
  "anchor": "heldBack",
  "html": "With <b>Keep back a move that makes a good match worse</b> on (Settings, Aligning), a run leaves a scan where it was when moving it would have made a good match with a neighbour worse, and lists the move it wanted. Run &gt; Review held-back moves steps through those moves, also offered when the run ends. <b>A</b> is where the scan stayed and <b>B</b> where the run wanted it; the slider puts it anywhere in between, <b>50/50</b> halfway, and <b>Best blend</b> finds the point in between that fits the neighbours best. Each neighbour's fit is shown as you go. <b>Accept this</b> moves the scan to the pose shown, as one step Undo takes back, and <b>Keep A</b> leaves it. The workspace saves a few seconds after each change, as it does after any move."
 },
 "Unlinking matches from runs": {
  "attrs": "",
  "anchor": "unlink",
  "html": "Unlinking means <i>forget this match and try again</i>. The pair's result and its line in the view are cleared, and the next run looks at the pair afresh from where the scans sit now: it is neither blocked from matching them nor handed the old answer. No scan moves; each stays where the last run put it. <b>unlink</b> on a row of the Links from runs tab forgets that pair. <b>Unlink selected</b> (above the table, and Edit &gt; Runs) forgets every pair that involves a selected scan, meaning one highlighted in the scan list or the view. <b>Unlink all</b> forgets every pair in the table. They are greyed out when there is nothing to unlink, and Undo takes each one back. Saving keeps the table, unlinked pairs included, for the next time the project opens. The tab lists only links in use (matched, kept placement, fine-tuned, stale) until you tick <b>Show all pairs</b>; a row you unlink stays listed until the project is reopened. Unlink all also covers the hidden rows."
 },
 "Live fit while dragging": {
  "attrs": "",
  "anchor": "cbLiveFit",
  "html": "View &gt; Live fit while dragging (off by default). While you drag or spin a scan, dots on it show how far each part sits from the nearest point of the other scans you can see: green where they meet, yellow at about 7 cm, red at 15 cm or more. A badge says how much of the overlap is within 5 cm, the middle gap, and how much of the scan overlaps at all. It is worked out in the browser from the preview points while you move; nothing is saved and the scans are not changed."
 },
 "Magnetic wall snapping": {
  "attrs": "",
  "anchor": "cbWallSnap",
  "html": "View &gt; Magnetic wall snapping (off by default). While you drag a scan in the Plan view, a wall of it that comes within 15 cm and 3 degrees of another scan's wall, and runs alongside it for at least 30 cm, is pulled flush to it; a second wall at an angle to the first then locks the other direction too. While you spin a scan, the turn snaps to line a wall up with a nearby wall of another scan, within 3 degrees. A dashed line shows what it snapped to. Hold Alt to move freely. It only helps you place scans by hand: nothing moves on its own."
  },
 "Surfaces as flat polygons (OBJ)": {
  "attrs": "",
  "html": "<b>Export &gt; Surfaces (OBJ): low / mid</b> (also in the Run window) finds every flat surface the placed scans saw, walls, floors, ceilings and the faces of furniture, and writes each one as a flat polygon in metres, in the same place as the plan view. Stray points are left out, nothing is sealed shut, and nothing is made up: where the scans have no points (a doorway, a window, the floor under a sofa) the polygon has a gap, and a wall seen from one side is one polygon facing that side. Where two surfaces meet, each stops at the other, so no polygon passes through another. Two files come from the same surfaces: <i>surfaces-..._low.obj</i> keeps the big surfaces with simple outlines, and <i>surfaces-..._mid.obj</i> keeps every surface bigger than about 20 by 20 cm with finer outlines. Each polygon has the average colour of its points (similar colours share one material in the <i>.mtl</i> file), and each level also comes as a DXF of 3D faces on WALLS, FLOORS, CEILINGS and OBJECTS layers and a picture to check it by. <i>surfaces-....json</i> lists every polygon with its layer, area, how flat its points are and which scans saw it. Curved things (a sofa, a plant) come out as a few flat faces or not at all: use the merged point export for those. In Vectorworks use <b>File &gt; Import &gt; Import OBJ (3D only)</b> and set <b>Model Space Units</b> to metres, since an OBJ file does not say its units. Height is up in the file, as in Vectorworks."
 }
};

// In the order the settings appear (Resources, Preparing scans, Aligning, Exporting, Saved versions, Appearance).
// A setting's "?" opens the modal scrolled to its anchor (id="help-" + anchor in HelpModal.jsx).
export const SETTINGS_HELP = [
 {
  anchor: "resources",
  heading: "CPU threads, pairs at once, and the GPU switch",
  html: "<b>CPU threads</b> caps how many CPU threads any one job (Align, Export, a wall report) is allowed to use at once - lower it if the machine needs to stay usable for something else while a job runs. <b>Pairs at once</b> is how many scan pairs an automatic align works on in parallel; higher finishes sooner but uses more memory and CPU at the same time. <b>Use GPU where possible</b> turns on the CUDA-based fast paths (the page's own repeatable screening pass for \"Run from my alignment\", and the tensor pipeline for an unseeded automatic align) when the card is usable - off, everything runs on the CPU alone. The status line under the checkbox says plainly whether a usable GPU was actually found, separately from whether this build of the tool CAN use one at all."
 },
 {
  anchor: "cbGpuCpuCheck",
  heading: "... and double-check its answers carefully",
  html: "Only applies to \"Run from my alignment\" with the GPU on. For each pair of scans, the graphics card tries every starting position at once and keeps the one whose walls, floors and corners agree best. <b>Off (the default):</b> that is the answer. <b>On:</b> the card's two best answers are repeated at full detail from the same starting positions, every step, exactly as the processor would do it (the card gives the processor's answer to the digit, much faster), and that answer is used instead. When the card is busy or missing the processor does it. Measured on both test venues against hand-measured positions, the quick answer was just as accurate (every check passed), and runs took about three quarters as long: 11.5 minutes against 16, and 3.5 against 4.5. Turn it on to compare, or if a venue comes out worse without it. Pairs the card cannot take (no card, or another program has filled it) run on the processor either way."
 },
 {
  anchor: "levelTilt",
  heading: "Levelling: largest floor tilt to straighten",
  html: "When a scan is levelled to its own floor (a one-time step when its preview is built), this is the steepest floor the tool will accept as 'the floor' at all. Raked seating and sloped floors in real venues measured between about 2 and 8 degrees. Lower this (3 is the strict end) if a ramp, a raked section, or a stage lip is being mistaken for the floor and levelled flat when it should stay sloped; raise it only if a genuinely steep real floor is being rejected outright. Takes effect when a scan's preview is next built: straight away for a scan added or changed from now on, and for every scan once this project is opened after another project, or the workspace is restarted. File &gt; Rebuild previews keeps previews that are already built, so it does not apply this.<br><br><b>Off</b> does not level any scan to its floor: every scan keeps the level the iPhone recorded when it was scanned. Use it for a venue whose floors are raked or sloped everywhere, where straightening each scan to its own patch of floor would tip correctly levelled scans by a different amount each. The floor height is still found, so heights still read from the floor. To do this for one scan only, tick \"keep the iPhone's level\" in that scan's review panel."
 },
 {
  anchor: "rangeLimit",
  heading: "Ignore far points when aligning",
  html: "Alignment only, never the export: leave out points farther than the chosen distance from where each scan started, measured across the floor. A phone's depth sensor is measurably less exact far away, so a distant point pulls an alignment's answer around more than its accuracy deserves. Off by default because a scan captured while walking has plenty of GOOD points far from where it started - this is a blunt tool, worth trying only if a specific scan's far reach is visibly hurting its own alignment."
 },
 {
  anchor: "pairsPerScan",
  heading: "Pairs per scan to try",
  html: "When you press Align, every pair of scans that could overlap would normally be matched, and matching a pair is slow. This setting limits that. A quick scoring pass first ranks the neighbours of each scan, and only the best few per scan (4 by default) go on to the slow matching. The pairs kept always connect every scan, and pairs you seeded from your own placement are never dropped. Lower is faster; higher is more thorough; 0 matches every pair. With only a handful of scans nothing is dropped either way.",
 },
 {
  anchor: "searchVoxel",
  heading: "Search voxel (automatic align)",
  html: "A coarser copy of the point clouds used only for candidate GENERATION (RANSAC, wall, and gravity search) - fine alignment afterward still works at full detail regardless of this setting, so this never limits the final answer's precision, only how the tool searches for a starting point. The command-line pipeline leaves it off; Automatic align defaults to 0.15 m, which makes large scans far faster to search."
 },
 {
  anchor: "cbDetectorVote",
  heading: "Detector voting",
  html: "Only applies to \"Run from my alignment\" (and its \"using my anchors too\" variant). Instead of ranking candidate alignments by raw point closeness alone, this checks whether the matched walls, floors and ceilings - and corners, where three of them meet, and the line where two meet at an edge - actually agree with each other once a candidate is applied, and, only as a second opinion, whether their colour does too. A candidate whose surfaces, corners or edges disagree geometrically is rejected outright; colour alone can never reject one. Corners are the strongest single check: in a symmetric room two walls can look like a match for the wrong wall, but a corner's three angles rarely can. <b>On by default.</b> Untick it to compare against plain point-closeness ranking."
 },
 {
  anchor: "cbKeypoints",
  heading: "Wall-corner keypoints (experimental)",
  html: "Applies to the automatic runs (Automatic align and Run from my alignment), and only adds guesses: each pair of scans also gets starting positions from wall corners (where two walls meet) matched between the two scans and solved for the turn and shift alone, since both scans are already level. A scan with too few corners uses creases in its surfaces instead. Every guess it adds is fine-tuned and judged like any other, so it can add a right answer but cannot overrule your placement. It is meant for pairs that share little surface in rooms with clear corners. <b>Off by default:</b> on real scans it rarely found the right answer, and theatre houses have almost no wall corners, so leave it off unless you are comparing. The command line has the same switch as <code>stitch --keypoints</code>."
 },
 {
  anchor: "cbGridAlign",
  heading: "Density-grid matching (experimental)",
  html: "Applies to the automatic runs (Automatic align and Run from my alignment), and only adds guesses: each scan is cut into 40 cm boxes in four height bands (floor, low, middle, high) and the points in each box are counted. One scan's boxes are slid over the other's at every turn, 2 degrees apart, and the best few lineups are then redone with 20, 10 and 5 cm boxes where the two scans overlap. The bands keep a doorway lined up with a doorway, not just a wall with any wall. Every guess it adds is fine-tuned and judged like any other. It is meant for pairs where the other methods pick the wrong turn. <b>Off by default.</b> The command line has the same switch as <code>stitch --grid-align</code>."
 },
 {
  anchor: "cbPlanClutterLayers",
  heading: "Furniture and clutter on their own layers in the plan",
  html: "The plan view (DXF) sorts what the scans saw into layers you can switch on and off in Vectorworks or AutoCAD. <b>WALLS</b> holds the floor, the ceiling and walls that run floor to ceiling. Everything else goes on <b>CLUTTER_LOW</b> (under 1 m), <b>CLUTTER_MID</b> (1 to 2 m) and <b>CLUTTER_HIGH</b> (over 2 m), so turning the clutter layers off leaves a plan to trace. The tool cannot name objects, so the split is a guess from shape and height: a full-height wardrobe counts as wall, and a patch of wall seen from only one scan may land on a clutter layer. Floor and ceiling pieces are drawn on <b>FLOORS</b> and <b>CEILINGS</b> layers, each labelled with its height. Your site measurements are drawn on a <b>MEASUREMENTS</b> layer, and <b>NOTES</b> carries a 1 m scale bar and the list of scans, whichever way this is set. Untick it to get one PLAN_CUT layer with everything in the cut. Nothing is taken out of the scans or the point export. <br><br><b>Walls seen from one side.</b> A wall face no scan saw the back of is drawn again on <b>ONE_SIDED</b>, with short ticks pointing to the side nobody scanned, so a missing line there reads as \"not scanned\", not \"no wall\". <br><br><b>Doors and windows.</b> Openings found in the walls are drawn as a jamb at each side (a window also gets two glass lines), labelled with the width and how many scans saw it. Widths are read to about 5 cm and can read narrow where an open door stands in the doorway; which way a door swings is not known, so no swing is drawn. An opening goes on <b>OPENINGS</b> only when a scan saw through it into the space beyond. Anything else (nothing seen through it, which is what the shadow behind a wardrobe looks like, or scans that disagree on what it is) goes on <b>OPENINGS_UNSURE</b>, which the file opens switched off: check those on site before you draw them. <br><br><b>In Vectorworks.</b> Vectorworks' own help says DXF layers are normally imported as classes, so each layer here becomes a class you can show or hide. The file does not state its units (it is in metres), so check the import dialog uses metres: the setting for files without units, or set the units yourself. If you choose \"Import visible layers\", OPENINGS_UNSURE is left out because it is switched off. For a DWG, import this DXF into Vectorworks and export DWG from there.",
 },
 {
  anchor: "cbUnderlays",
  heading: "Colour pictures of the scans with the plan view",
  html: "With this on, the plan export also writes soft colour pictures of the scans to trace over, next to the plan DXF in the project's exports folder. Points are spread into each other like a blurry photograph, so colour, doors, windows and furniture are easy to see. They are blurry on purpose: they are a reference to draw from, not a measurement source. Draw from the DXF lines and your site measurements. <b>From above</b>: <i>plan_view-..._underlay_floor.png</i> shows the floor and what stands on it, and <i>..._underlay_all.png</i> shows everything up to the height you choose. Each comes with a world file (<i>.pgw</i>, same name) that places it in metres on the plan; Vectorworks reads one when you import the picture with <b>File &gt; Import &gt; Import Image File</b> (its help lists georeferenced import for its Design Suite products). Either way, the plan DXF has an <b>UNDERLAY</b> layer with a frame the pictures fill exactly, corner to corner, so you can snap an imported picture onto it. <b>Walls</b>: one picture per wall face the scans saw, in the <i>..._walls</i> folder, never one made up for a side nobody scanned. <i>..._walls.obj</i> holds each as a flat picture in its place in 3D (metres, height up) and <i>..._walls.json</i> lists each picture's corners. Patches with no points are see-through unless you turn that off.",
 },
 {
  anchor: "underlayRes",
  heading: "Picture detail",
  html: "Pixels per metre in the colour pictures. 100 (the default) makes one pixel 1 cm. Double it and the files are four times bigger. A very large venue gets a coarser pixel on its own so the picture stays a manageable size; the world file and the UNDERLAY frame always match the size actually used.",
 },
 {
  anchor: "underlayBlur",
  heading: "Blur",
  html: "How far each point is spread into its neighbours in the colour pictures. Where the scan's points are far apart (far from where you stood, or at a glancing angle) the tool spreads them further on its own, up to eight times this, so the gaps between them close up. A patch with no points at all stays open.",
 },
 {
  anchor: "underlayClip",
  heading: "Leave out everything higher than",
  html: "Only for the colour picture from above that shows everything. Points higher than this above each scan's floor are left out, so the ceiling does not cover the room. Where things stack, the highest point below this height shows most, the way you would see it looking down.",
 },
 {
  anchor: "underlayClear",
  heading: "Leave unscanned patches see-through",
  html: "On (the default): where the scans have no points, the colour pictures are see-through, so a gap reads as a gap. Off: those patches are white, for a program that does not show see-through pictures.",
 },
 {
  anchor: "cbHoldMeasurements",
  heading: "Hold site measurements after a run",
  html: "When you have entered distances measured on site (Measurements tab), an automatic run now finishes by settling the new layout to them, the same as pressing <b>settle to measurements</b>, so a run cannot undo a layout that reads true. It only turns and slides scans in plan, never slides a scan more than 25 cm, and leaves the run's own answer alone if the measurements do not come closer. The run's report lists each measurement before and after. Does nothing for a project with no measurements. Untick it to keep the run's answer as it is.",
 },
 {
  anchor: "cbHeightSettle",
  heading: "Settle heights on shared floors and ceilings",
  html: "The last step of every automatic run. Two scans of the same floor should put it at the same height, so for every pair of overlapping scans the tool measures how far apart their floors and ceilings sit, then nudges each scan the run was allowed to move up or down until those gaps close as well as they can all at once. Heights only: turn and position are never touched, and a locked scan never moves, so the others settle around it. A pair that disagrees with all the rest (for example raked seating seen from slightly different places) counts for less. Untick it to compare."
 },
 {
  anchor: "wallSearch",
  heading: "Wall search",
  html: "How hard the tool looks for walls when it builds each scan's preview: the walls you see on the page, correct in review, and get in the 3D drawing. <b>Standard</b> (the default) looks for up to 8 walls in a scan. In a busy room some of those 8 are the same wall found twice, and a real wall can be missed. <b>Thorough</b> looks for up to 24 and keeps a wall only where there is solid wall behind it, standing at least 40 cm tall, wherever that is, so half walls and walls hanging from the ceiling (a beam, a bulkhead face) stay, and a wall behind a curtain is kept whole. It finds walls Standard misses, and it can also take tall cabinets or stacked boxes for walls; you can remove those in review. Alignment does its own wall search and is not changed by this. Takes effect when a scan's preview is next built: straight away for a scan added or changed from now on, and for every scan once this project is opened after another project, or the workspace is restarted. File &gt; Rebuild previews keeps previews that are already built, so it does not apply this."
 },
 {
  anchor: "cbDropFurniture",
  heading: "Leave furniture out of the walls",
  html: "Furniture can look like a wall in a scan: a TV, a speaker cabinet or a hutch is a flat, upright sheet of points. With this on (the default), the tool asks its point classifier what the points under each wall are, and a wall that is nine tenths furniture or more is left out of the walls you see and measure, and is listed as rejected with the reason. A wall that only stands partly behind furniture (a washer and dryer in front of a laundry wall) is mostly wall, so it stays, and a wall standing from the floor to the ceiling is never questioned. Only the wall is left out: the points stay in the scan and in every export. Where the classifier has no idea (a theatre, say) it changes nothing. Takes effect when a scan's preview is next built: straight away for a scan added or changed from now on, and for every scan once this project is opened after another project, or the workspace is restarted. File &gt; Rebuild previews keeps previews that are already built, so it does not apply this. Untick it to see every wall the tool finds."
 },
 {
  anchor: "cbLandmarksInDrawings",
  heading: "Named landmarks in the drawings",
  html: "Landmarks are features you name yourself in the review view: select the points of a window, doorway, half wall, drop ceiling or column (slice the scan with the X, Y and Z sliders to get a clean outline), press \"selected points are a landmark...\", and give it a name. Give the same feature the same name in another scan and the two scans are linked on it in every run that uses anchors. With this setting on (the default), every named landmark is also drawn in the plan-view drawing and in the 3D drawing, as the outline of its box with its name, on a layer of its own called LANDMARKS, so you can switch that layer off in Vectorworks. Untick it to leave landmarks out of both drawings. It changes nothing about alignment."
 },
 {
  anchor: "cbSettlePieces",
  heading: "... using only the floors and ceilings it found",
  html: "Changes what the height settle above matches on. Normally it uses every flat, level surface two overlapping scans share, so a table top or a row of seats seen by both can count as if it were floor. With this on, each scan you have not marked by hand uses only the floor and ceiling pieces the tool found in it (View &gt; Floors and ceilings shows them): every floor level, and flat, lowered and sloped ceiling sections, but not counters, tables or steps. Floors and ceilings you marked by hand in review still come first. <b>Off by default.</b> Try it on a venue full of furniture at floor-like heights."
 },
 {
  anchor: "cbThicknessTrust",
  heading: "Trust thin, crisp surfaces more than thick, fuzzy ones",
  html: "A wall or ceiling that reads as one thin, crisp sheet is good evidence of where it is; the same surface reading thick and spread out is weak evidence, whatever the reason (distance, a glancing view, curtains, raked seating, or scans disagreeing). With this on, \"Run from my alignment\" measures how thick each surface reads in each scan. When fine-tuning a pair, points sitting further from their match than that pair's typical surface thickness count for less, and a pair that could only be matched on fuzzy surfaces holds its two scans less firmly when everything is solved together. Weights only: no point is ever dropped, and the export is untouched. Runs take about a third longer. Untick it to compare."
 },
 {
  anchor: "cbOpenDoors",
  heading: "Leave open doors out, use their frames",
  html: "A door standing open or ajar can get bumped between one scan and the next, and then it pulls the two scans apart. With this on, every aligning run first looks in each scan for doors that stand open: an upright flat panel of door size, hanging from one side of a doorway. Those panels are left out of the matching, and the door frame and the walls around it are used instead. Nothing is removed: the door stays in your scan and in every export. The messages after a run list each door it left out. A shut door counts as part of the wall. It can miss a door that is folded flat against the wall, open only a few degrees, narrower than 55 cm (a folding closet door), or that has no wall above it; use an exclude region in review for those. <b>On by default.</b> Untick it to compare."
 },
 {
  anchor: "cbLimitsRelative",
  heading: "Movement limits ignore the whole layout moving together",
  html: "\"Run from my alignment\" has two brakes (set under Movement limits): no scan may move more than its limit from where the run started, and the scans together may not move more than the layout limit on average, or the whole run is declined. With this off (the default) every move counts from where the scan started, so a run whose answer is the whole layout sliding over by 30 cm as one piece trips both brakes, even though no wall, floor or doorway moved against another. With this on, the run first takes out the slide and turn the scans made all together, and the brakes only count what is left: scans moving against each other. A scan the brake refuses keeps its place in the layout instead of jumping back to its old spot. If the reference scan (top of the list) or a locked scan ends up out of step with the rest, the whole run is declined, since those cannot move. Every refused correction is listed in the run report with which brake refused it, how big it was and how well it fit. The numbers themselves do not change."
 },
 {
  anchor: "moveLimits",
  heading: "Movement limits (Run from my alignment)",
  html: "How far one run may move things. Per scan: how far a scan may move and turn from where the run started; a scan over it stays where you put it. Layout: how far all the scans may move on average; over it, the whole run is declined. The default, 1.5 m and 15 degrees per scan and 1 m for the layout, measured best on both test venues: the strict 50 cm setting threw away most good corrections. With \"Keep back a move that makes a good match worse\" on, the wider limits do not let a scan wreck its neighbours."
 },
 {
  anchor: "cbCollateralGuard",
  heading: "Keep back a move that makes a good match worse",
  html: "On by default. After a run, the tool checks every scan it moved against all its neighbours. If the move made a match that was good before clearly worse, that scan is put back where it was, the check is repeated until no moved scan hurts a good match, and each move kept back is listed as a suggestion with what it would have done. This is what stops one scan lining up with another at the cost of a third. <br><br><b>Review held-back moves</b> (Run menu) shows each one: <b>A</b> is where the scan stayed, <b>B</b> where the run wanted it. The slider slides the scan anywhere in between, and <b>50/50</b> puts it halfway. Under it, each neighbour's fit at that pose: how much of the overlap is within 5 cm, and the median gap, green when better than at A, red when worse. <b>Best blend</b> finds the pose in between that fits the neighbours best, trusting thin, crisp surfaces more than thick, fuzzy ones. If both neighbours' surfaces are crisp and they still disagree, no blend can fix it: one scan may be bent, so the panel says so and offers Review and clean up instead. <b>Accept this</b> moves the scan to the pose shown, as one step Undo takes back. <b>No difference</b> says neither looks better and leaves the scan at A. With Learn from my choices on, every answer here is remembered, and the move the tool is least sure about is shown first."
 },
 {
  anchor: "linksMaxShift",
  heading: "Largest move an anchor may make",
  html: "Applies to Align from my anchors only and to anchors used by a run. An anchor is judged on three things together: how well its boxes fit, whether the answer stays level, and how far it moves the scan. An anchor that fits poorly or tips the scan is refused whatever the distance; this setting is the distance part. The default is 1.5 m. Strict (1 m) refuses more anchors when scans start well out; wide (3 m or more) lets the anchored spots meet but can pull the rest of the layout out of place."
 },
 {
  anchor: "strayRemoval",
  heading: "Remove stray points from the export",
  html: "Off by default: the export keeps every point and every colour exactly as scanned, on the standing rule that reduction is your call and best done in Vectorworks, where you can see what is actually being thrown away before it goes. Turning this on drops isolated points (people caught mid-scan, glints, reflections) that sit far from any neighbour, at export time only - it never touches the saved placement or any preview. Gentle drops only the most isolated points; Strong drops more, more aggressively."
 },
 {
  anchor: "cbExportRefine",
  heading: "Tighten the export with my anchors",
  html: "Off by default, and with it off the export puts every scan exactly where your layout has it. With it on, the export first fine-tunes the scans in your anchors: in each anchor, every other scan is matched against the first scan listed in that anchor (whole scans, at the same working resolution alignment uses), and the small correction is kept only if it moves that scan's points less than 50 cm; otherwise the scan stays where you placed it. A scan is adjusted at most once, by the first anchor that lists it. The merged file is still every point at full resolution with its colour, and your saved layout is never changed by this. The export's report lists each anchor it tried, how well it fit, and whether it was used."
 },
 {
  anchor: "cbExportKeepsExcluded",
  heading: "Keep exclude-region points in the export",
  html: "An exclude region marks points that are mostly right but show a problem, for example a wall that scanned as a thick band of points instead of one thin, dense line. Those points would mislead alignment, so alignment never uses them, whatever this setting says. They are still your real scan, so by default they stay in the exported file, and you decide in Vectorworks what to do with them. Untick this to leave them out of the export too, both the merged point file and the plan-view drawing. Points you removed in the review view (people, obvious drift) are a different thing: they are left out of alignment and the export always. Neither ever touches the original scan files."
 },
 {
  anchor: "clipMinGap",
  heading: "Thinnest slice",
  html: "The X, Y and Z clip sliders along the edges of the view each keep the points between their two ends. This is how close those two ends may come, so you can cut a thin slice and look through the building one slice at a time, like a CT scan. Each slider is one bar. Drag the middle of the bar to move the slice; the view cuts as you drag. Drag either end of the bar to move just that end; the other end stays where it is. However thin the slice, both ends and the middle stay easy to grab, and the bright part of the bar shows the slice's true thickness. Click the slider and use the arrow keys to step through. 5 cm by default, down to 0.5 cm. It only changes what you see; nothing is saved into the scans."
 },
 {
  anchor: "clipStep",
  heading: "Arrow keys move the slice by",
  html: "With a clip slider clicked, each press of an arrow key moves the whole slice, keeping its thickness. By default it moves by its own thickness, so a 5 cm slice steps 5 cm at a time and every step shows fresh points with none missed and none repeated. Pick a fixed distance instead if you prefer. Shift with an arrow always moves 1 cm, for fine positioning."
 },
 {
  anchor: "cbAutoTidy",
  heading: "Tidy saved versions automatically",
  html: "Every save keeps a copy of the layout it replaced, so any earlier state can be brought back from File &gt; Restore a backup. Over a long session that becomes hundreds of copies. With this on, the older ones are thinned out whenever you save or open the project, by the two rules below. Never removed, whatever the rules say: the newest copy, any copy you pinned with its pin button in the restore list, and any copy a report, a run or the golden folder names. Removing is permanent. To see what a tidy would do before anything goes, use Tidy up in the restore list, which shows it first."
 },
 {
  anchor: "backupKeepAll",
  heading: "Keep every saved version from the last",
  html: "Every copy newer than this is kept, however many there are, so the last stretch of work can always be stepped back through save by save. Default 1 hour."
 },
 {
  anchor: "backupHourlyDays",
  heading: "Then keep one per hour for",
  html: "Past the window above, only the newest copy in each hour is kept, for this many days. Older than that, only the newest copy in each day. A day you worked on the layout always keeps at least one copy."
 },
 {
  anchor: "cbHandLog",
  heading: "Keep a log of my hand moves",
  html: "Each time you finish moving a scan by hand (a drag, the arrow keys, a typed number, a nudge button, or putting a scan back), one line is added to <b>hand-moves.jsonl</b> in this project's folder. It records which scan, where it was before and where you left it, how you moved it, which view you were in, and whether the place it started from was your own or the result of an automatic run. Undo and redo are recorded too, marked as such, so an undone move is never read as a correct one. It stays on this computer; nothing is sent anywhere. With Learn from my choices on, a move made within 30 minutes of a run that takes back at least half of what the run did to a scan counts as a small vote (about a third of an answer) for where the scan was before the run. The file is plain text and capped in size (when full, it is renamed hand-moves.old.jsonl and a new one starts); the tidy-up of saved versions never touches it, and you can delete it whenever you like."
 },
 {
  anchor: "cbLearnChoices",
  heading: "Learn from my choices",
  html: "On by default. Each time you answer in the held-back moves panel (A, B, a blend, or No difference), the tool notes what the two poses looked like to its built-in judge (how much surface lines up, how tight it is, which walls, corners and edges agree, how far the scan moved) and your answer. From those answers it learns a small adjustment to the judge, held back so a few answers cannot swing it. <br><br>It only uses the adjustment after 20 answers, and only if, tested on answers it was not trained on, it agrees with you clearly more often than the built-in judge did. Where site measurements touch the scan, the measurements win over your answer. The line under the switch says how many answers it has and how often it agrees with you, before and after. The adjustment goes into the trained judge that Run from my alignment can use to pick between candidate matches, and into the order the held-back moves are shown in.<br><br>Everything stays on this computer: each project keeps its answers in <b>choices.jsonl</b> in its own folder, and a shared copy (so learning carries across projects) sits in the hidden <b>.openpointstitcher</b> folder beside your projects. <b>Forget what I taught it</b> deletes the shared answers, this project's answers and the learned adjustment, and the tool goes back to the built-in judge. Turning the switch off stops both learning and using what was learned."
 },
 {
  anchor: "themeSelect",
  heading: "Colours (theme)",
  html: "Changes the colours of the panels and menus around the point cloud - the point view itself stays dark in every theme so points read the same regardless. Remembered in this browser (not saved into the project), so switching projects or machines does not carry it along."
 },
 {
  anchor: "textSize",
  heading: "Interface text size",
  html: "Small / Normal / Large / Extra large. Applies to sidebars, menus, the HUD and the links table - not the point cloud canvas itself, which is unaffected regardless of this setting. Persists across reloads on this computer."
 },
 {
  anchor: "cbContrast",
  heading: "Higher contrast",
  html: "Makes borders and dividing lines stronger and small grey text brighter, in whichever colour theme you use. Remembered in this browser, like the theme. Changes nothing about the scans or exports."
 },
 {
  anchor: "cbColourBlind",
  heading: "Colour-blind mode",
  html: "Swaps the good, warning and problem colours for ones that stay apart for red-green and blue-yellow colour blindness (the Okabe-Ito palette): in the panels, the status bar and on the view. Match lines between scans also get a line style each (solid good, long dashes weak, short dashes bad), moved walls in review are dotted, and the deviation heatmap and live fit run blue, yellow, orange-red. Scan colours, true colour and every export stay exactly as they are. Remembered in this browser."
 },
];
