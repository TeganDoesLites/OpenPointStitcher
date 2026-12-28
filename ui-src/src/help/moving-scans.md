# Moving and turning scans

Rough is fine. A run refines your placement; it only needs each scan in the right room, turned the right way round, and roughly at the right height.

## With the mouse

Pick a tool with the buttons along the top, or its letter key:

| tool | key | a left drag on a scan... |
|---|---|---|
| **Navigate** | N | never moves anything: it pans, orbits and zooms only |
| **Move** | M | moves the scan |
| **Rotate** | R | spins the scan |

- With Move or Rotate, a ring is drawn around the selected scan. Drag the ring to spin it; the dot at its centre is the point it spins about.
- **Shift+drag** on a scan always changes its height, in every view.
- **Several selected scans act as one solid piece.** Drag any one of them to move or turn them all. A turn goes about the middle of the group, where the ring is then drawn, and the scans keep their places relative to each other. Clicking one without dragging selects just that scan again.
- To turn a whole layer, click its heading in the scan list, then drag the ring. See [Layers](help:layers).
- Locked scans stay put, even when the scans selected with them move or turn.
- Escape always goes back to Navigate.

The Plan view is the place for sliding and spinning; the Side view is the place for height. See [Height and tilt](help:height-and-tilt).

## With the keyboard

| keys | what moves |
|---|---|
| Arrow keys | Slides the selected scans along the world X and Y directions |
| Ctrl+Up / Ctrl+Down | Height |
| Ctrl+Left / Ctrl+Right | Turn (yaw) |
| Alt+arrows | Tilt by hand: pitch on Up/Down, roll on Left/Right |
| Alt+R | Sets yaw, pitch and roll of the selected scans to exactly 0 |

How far one key press goes is set with **Move step** and **Turn step**, in the Selected panel on the right:

- **Move step** sets how far arrow keys and Ctrl+Up/Down move. Its low end is fine millimetre nudges, its high end a metre at a time.
- **Turn step** has seven fixed steps, coarse to fine: 10, 5, 1, 0.5, 0.25, 0.1 and 0.05 degrees. Fixed on purpose, so a turn can be repeated exactly. It sets Ctrl+Left/Right, Alt+arrows and the turn buttons.

Alt+arrows correct the small leftover tilt a real scan can have, on top of its own automatic levelling.

The turn and tilt keys also turn several selected scans as one piece.

## By typing numbers: the Selected panel

The **Selected** panel on the right shows the selected scan:

- **X**, **Y**, **Height offset** and **Yaw**, each with a box and a slider. Type a number and press Enter (or leave the box) to apply it. Tab steps through the boxes.
- **Tilt and details** unfolds **Pitch** and **Roll**, the facts about the scan, and **Revert to as imported**. It stays the way you left it.
- Buttons beside yaw turn by -90, -15, -1, +1, +15 and +90 degrees; beside pitch and roll by 1 and 0.1 degrees.
- With several scans selected, a change here is made to all of them, and an angle turns them as one piece.
- **Reset rotation (0°)** sets yaw, pitch and roll to 0 for every selected scan. Each scan turns about its own centre, so this one does not keep a group together.
- **Levelled by**: how far the scan was tipped to level it to its floor. **Walls found** and **Footprint** in square metres.
- When a run has moved the scan: **Moved by align** with the distance and turn, and **Revert to my placement**.
- **Revert to as imported** goes all the way back to how the scan came in.

The boxes are greyed out for a locked scan, and while Show as imported is on.

## Helpers

- **Magnetic wall snapping** pulls a dragged scan's wall flush to a nearby wall of another scan. **Live fit while dragging** shows how well it sits as you go. See [Wall snapping and live fit](help:wall-snapping).
- **Anchors** tell the tool that a feature in one scan is the same as in another. See [Anchors](help:anchors).

Every move can be undone (Ctrl+Z).
