# Settle to measurements

The **settle to measurements** button in the Measurements tab nudges scans so your site measurements read as taped.

## What it moves

- It only turns and slides scans in plan (x, y). Height, tilt, the reference scan and locked scans stay as they are.
- Each scan is held near where it is now.
- One **Undo** puts every scan back.

## What it keeps together

- Each wall's copies from different scans stay together.
- Where one scan saw one side of a wall and another scan saw its other side, it keeps those two sides one wall's thickness apart, never on top of each other. That thickness is this project's own, saved by [Check wall thickness](help:wall-thickness) from walls seen from both sides whose scans agree. Until that has run it is 11 cm (4.3 in), a typical interior wall.
- Which copies belong to which wall is decided once, from where the scans are when you press the button, and stays fixed while it works, so moving scans cannot change which copies pull on each other.
- Two scans' copies of a wall are compared along the stretch of wall both saw, at both ends of it, so a scan that is turned a degree or two is turned back rather than slid sideways.

## What it leaves out

- A copy that is more than 5 cm from every other scan's copy of its wall, at both ends of the stretch they share, pulls nothing. It is listed as ignored, so you can check it in review (clutter in front of the wall, or the other side of it).
- A measurement with both ends on one scan.
- A measurement that reaches a wall seen from the room behind it, since the tape met that wall's other face.

## Reading the result

Afterwards each measurement it used is listed in the messages with its difference before and after. One marked **WORSE** is fighting the others, so check its two ends.

If you change a measurement after settling, the tab says **last settle: stale - rerun**.

## After every run, too

With **Hold site measurements after a run** on (Settings, Aligning, on by default), an automatic run ends by settling to your measurements in the same way, never sliding a scan more than 25 cm. See [Aligning settings](help:settings-aligning).

To judge how good the result really is, use [Check accuracy](help:check-accuracy).
