# Reading the results

A run that succeeds numerically can still be visually wrong, so always look.

## The placement line on the status bar

The status bar along the bottom of the window says what the layout is right now:

- **As imported**: scans laid out separately, nothing placed or aligned.
- **My placement - not aligned.**
- **After auto align** or **After align from links**: every scan was moved by a run.
- **Mixed: N of M scan(s) moved by align.**

It adds **unsaved changes** when there are any. Hold the mouse over it for the time of the last align; click it for the Messages tab, which starts with what the last automatic align was seeded from and how many pairs it tried.

## The scan list and the Selected panel

A scan a run moved away from your placement shows **▲ and the distance** in the list. The Selected panel gives **Moved by align** with the distance and turn, and a button to **Revert to my placement**.

## The Messages tab

The **Messages** tab at the bottom, beside Links from runs, keeps everything the tool has said this session. The newest line is also on the status bar; click it to open the tab. After a run it lists:

- how far each scan moved, and why
- every pair of scans it tried: **ACCEPTED** or **rejected**, with how well they fit and the reason
- the rejected pairs grouped by reason
- scans that did not connect to the others. They are left where they were, and a notice offers **Review it** for each.
- scans that may be bent, with which walls disagree

## The Links from runs tab

By default the tab lists only the links runs are using: **Matched**, **Kept placement**, **Kept, fine-tuned**, and **Out of date, run again**. Pairs a run rejected, pairs you unlinked and pairs no run has tried are hidden, so the list stays short. Tick **Show all pairs** at the top of the tab to see them too; the number beside it says how many are hidden, and the choice is remembered in this browser. A row you unlink stays in the list until you reopen the project, so Undo and **Link** are still in reach. Scans that did not connect to anything are still named in the run's messages and notices.

Each row is one pair of scans the run looked at:

| column | what it means |
|---|---|
| **State** | **Matched**, **Rejected**, **Kept placement** (the tool looked and kept your placement, which is a success), **Kept, fine-tuned**, **Not run**, or **Out of date, run again** (a scan on this row moved since) |
| **Fit** | how much of one scan landed on matching surfaces in the other. Higher is better. |
| **Typical gap** | how far apart the matched surfaces still sit, in metres. Lower is better. |
| **Tilt** | how far the answer tipped the scan off level |
| **Moved from where you put it** | how far the run moved it |

Under a row, a line says what happened to that pair in plain words.

## Unlinking: let the next run try again

Unlinking a pair means "forget this match and try again". The row's result and its line in the view are cleared, and the next run looks at the pair afresh, from where the two scans sit now. It is neither blocked from matching them nor handed the old answer. **No scan moves**: each stays where the last run put it, so the next run starts from there.

- **Unlink** on a row forgets that one pair.
- **Unlink selected**, above the table, forgets every pair that involves a selected scan (one highlighted in the scan list or the view).
- **Unlink all** forgets every pair in the table.

Both buttons are also in the Run menu, and are greyed out when there is nothing to unlink. Each is one step that **Undo** takes back, and **Link** on an unlinked row brings the run's result back. Saving keeps the table as it is: the run's results, and which pairs you unlinked, are still there after you reopen the project. To stop a run moving a scan, lock it instead; to tie two scans together, draw an anchor.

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
