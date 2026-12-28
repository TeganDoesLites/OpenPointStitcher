# Height and tilt

Scans of one floor should sit at the same height. Height is easiest to judge in the **Side** view, where you look at the building level from the side.

## Setting height by hand

- **Shift+drag** a scan, in any view.
- **Ctrl+Up / Ctrl+Down**, by the **Move step** in the Selected panel.
- Type it in the **Height offset** box in the Selected panel.

## Tilt by hand

Every scan is levelled automatically (see [Floor, ceiling and stairs](help:floor-and-ceiling)). If one still leans a little, correct it with **Alt+Up/Down** (pitch) and **Alt+Left/Right** (roll), by the Turn step, or type it in the **Pitch** and **Roll** boxes, under **Tilt and details** in the Selected panel. **Reset rotation (0°)** or Alt+R sets yaw, pitch and roll back to 0.

## Suggest tilt and height

Let the tool work out small tilt and height fixes from the floors and ceilings that overlapping scans share:

1. Press **Run** (top right) and pick **Suggest tilt and height**.
2. A window shows how far apart overlapping floors and ceilings sit now and with the suggestion, the share of points that land within 5 cm of another scan before and after (a separate check, not what the suggestion was fitted to), and a table of each scan's tilt and height change. Scans it left alone are listed with the reason.
3. Press **Apply suggestion** to accept it, or **Cancel**. Nothing changes until you press Apply, and Ctrl+Z undoes it.

Your own tilt stays saved as your placement, so **Revert to my placement** brings it back.

## Heights after every run

The last step of every automatic run settles heights: for every pair of overlapping scans, the tool measures how far apart their floors and ceilings sit, then nudges each scan the run was allowed to move up or down until those gaps close as well as they can all at once. Heights only; locked scans never move. A scan with a marked floor or ceiling settles on those marks.

Two settings control this: **Settle heights on shared floors and ceilings** and **... using only the floors and ceilings it found**. See [Aligning settings](help:settings-aligning).

## Several floors

Scans of different floors belong in different layers, so a run never tries to line the basement up with the ground floor. See [Layers (floors)](help:layers).
