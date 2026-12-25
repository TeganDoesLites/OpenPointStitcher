# Reading the results

A run that succeeds numerically can still be visually wrong, so always look.

## The notice at the top of the view

It says what the layout is right now:

- **As imported**: scans laid out separately, nothing placed or aligned.
- **My placement - not aligned.**
- **After auto align** or **After align from links**: every scan was moved by a run.
- **Mixed: N of M scan(s) moved by align.**

It adds the time of the last align, and **unsaved changes** when there are any.

## The scan list and the Selected panel

A scan a run moved away from your placement shows **▲ and the distance** in the list. The Selected panel gives **moved by align** with the distance and turn, and a button to **Revert this scan to my placement**.

## The Messages tab

The **Messages** tab at the bottom, beside Links from runs, keeps everything the tool has said this session. The newest line is also on the status bar; click it to open the tab. After a run it lists:

- how far each scan moved, and why
- every pair of scans it tried: **ACCEPTED** or **rejected**, with how well they fit and the reason
- the rejected pairs grouped by reason
- scans that did not connect to the others. They are left where they were, and a notice offers **Review it** for each.
- scans that may be bent, with which walls disagree

## The Links from runs tab

One row per pair of scans the run looked at:

| column | what it means |
|---|---|
| **state** | **matched**, **rejected**, **kept placement** (the tool looked and kept your placement, which is a success), **kept, fine-tuned**, **not run**, or **stale - rerun** (a scan on this row moved since) |
| **fit** | how much of one scan landed on matching surfaces in the other. Higher is better. |
| **rmse** | how tightly it landed |
| **tilt** | how far the answer tipped the scan off level |
| **moved from where you put it** | how far the run moved it |

Under a row, a line says what happened to that pair in plain words. **unlink** hides that pair's line in the view and clears its numbers; it does not stop the next run from matching the pair.

With **Links between scans** on in the View menu, each matched pair is drawn as a line coloured by how well it matched.

## Looking at it

- **Compare: show my original placement** (C) draws every scan where you last placed it by hand, to see what the run changed.
- **Deviation heatmap** (H) colours every point by how far it sits from the nearest point of another scan.

See [Checking a layout by eye](help:checking-by-eye).

## Held-back moves

If the run kept some moves back because they would have made a good match worse, it offers to show them. See [Reviewing held-back moves](help:held-back-moves).

## Not happy?

- **Ctrl+Z** takes the whole run back.
- **Revert to my placement** (right-click) puts chosen scans back where you placed them.
- **Put everything back where I placed it** (Run window) does it for every scan.
- Or fix what is wrong and run again. See [Fixing and running again](help:alignment-loop).

Each run's full report is saved in the project's reports folder.
