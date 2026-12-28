# Fixing walls in review

Each scan's walls are found when its preview is built. They are the walls you see with **Detected walls** on, the ones site measurements are taken between, and the ones the 3D drawing uses. You can correct them by hand.

## Editing walls

1. Open the scan in review. See [Reviewing and cleaning up a scan](help:review-scan).
2. Switch to the **Plan** view: walls are edited from above.
3. Pick the **Walls** tool in the review panel, on the **Clean up** step.
4. Then:
   - **Click a wall** to pick it.
   - **Drag a picked wall** in or out to move it.
   - **Drag its orange end dots** to set where it starts and ends.
   - **Delete** (or **Remove wall**) removes the picked wall. Undo puts it back.
   - **Drag on empty space** to draw a wall the tool missed.

## What a wall contains

With a wall picked, the bar shows **Contains:** with boxes for door, doorway (no door), window, curtain or blind, and mirror or glass. Tick what the wall has in it somewhere along it. These are kept with your corrections and are used to score how well the tool finds such things.

## When walls are found

How hard the tool looks for walls, and whether furniture is left out of them, are set under Preparing scans in Settings. See [Preparing scans settings](help:settings-preparing).

**When finished > Re-process this scan** finds the scan's walls again with the points you removed left out.

## Why it matters

- Site measurements use the walls as corrected, so fix walls before measuring. See [Measuring the venue](help:site-measurements).
- The walls in the 3D drawing are the walls you see and correct here.
