# Reviewing and cleaning up a scan

Reviewing a scan means looking at it on its own and taking out what does not belong (people, pets, a wall seen in a mirror, glass, stray points), and marking its floor, ceiling and any stairs. It is not needed for a run, but a run gets less to trip over.

Points you remove are left out of alignment and the export, never deleted from the scan file, and can be put back at any time.

## Opening review

Any of these:

- Right-click a scan and pick **Review and clean up this scan...**.
- Select several scans and press **Review selected** above the scan list. **Next scan** then walks through them in list order.
- Press **Review the next one** on the notice that counts how many scans you have reviewed.
- Before a project's first run, the tool asks whether to review first: **Review scans first**, **Run anyway**, or **Don't ask again for this project**.
- After a run, a scan that did not connect to the others gets a **Review it** button.

Review shows the one scan on its own, in true colour, with a review panel docked above the view (the view gets shorter to make room, so the panel never covers the scan). The panel reads in the order you work:

- **Top row:** the scan's name, and the finishing buttons, always in the same place: **I have reviewed this scan**, **Next scan**, **Done**.
- **Second row:** **Tool** (View, Box, Lasso, Brush, Walls), then the controls for that tool only (**Selection** for Box, Lasso and Brush; **Wall** for Walls), then **History** (Undo, Redo, show removed).
- **Third row:** jobs for the whole scan: **Floor**, **Ceiling**, **Mark** (stairs, landmark), **Labels**, and **Scan** (Re-process, keep the iPhone's level, Re-check its links). Opening the labelling tools puts them in place of the other jobs until you close them. On a window narrower than 1280 pixels this row is folded away until you open it with **Floor, ceiling, more** beside the scan's name; **Fewer jobs** folds it again. Once you have chosen, the tool remembers it.
- **Bottom line:** a one-line hint for the tool. Hold the mouse over it to read all of it.

## Selecting points

| tool | how it selects |
|---|---|
| **View** | Selects nothing; move the view freely |
| **Box** | Drag a box over points |
| **Lasso** | Draw round points |
| **Brush** | Paint over points; the slider beside it sets the brush size |

Hold **Shift** to add to the selection. Slicing works here too, and only points inside the slice are selected, so slice first to pick out a layer cleanly. The view still pans, orbits and zooms with the right and middle mouse buttons and the wheel.

## Removing points

- **Remove selected** (or Delete) leaves the selected points out of alignment and export.
- **Clear selection** (or Escape) drops the selection.
- **Undo** and **Redo** in the bar step back and forward.
- **show removed** draws removed points in grey instead of hiding them.

Everything you removed is listed on the **Removed in review** tab at the bottom, with **restore** to put it back. The scan file is never touched.

## The rest of the review panel

- **Walls:** fix the walls the tool found. See [Fixing walls in review](help:review-walls).
- **floor**, **ceiling** and **stairs:** see [Floor, ceiling and stairs](help:floor-and-ceiling).
- **selected points are a landmark...:** see [Named landmarks](help:landmarks).
- **label points...:** see [Labelling points](help:labels).
- **Re-process this scan** saves, then finds this scan's level, floor heights and walls again with the removed points left out, and says what changed.
- **keep the iPhone's level:** see [Floor, ceiling and stairs](help:floor-and-ceiling).
- **Re-check its links** runs Run from my alignment on this scan's links only; every other scan stays where it is.
- **I have reviewed this scan** ticks it off the count.
- **Next scan** goes on to the next scan you picked, or, reviewing one, the next scan you have not reviewed yet.
- **Done** leaves review and brings back the scans you had showing.

## Not the same as an exclude region

Removing points is for things that are wrong: people, reflections, drift. Points that are real but flawed (a wall that scanned as a thick band) are better marked as an exclude region, which keeps them in the export. See [Exclude regions](help:exclude-regions).
