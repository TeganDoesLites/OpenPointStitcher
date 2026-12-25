# Measuring the venue

Distances you measured on site with a tape or laser, checked against the layout. A measurement checks how the scans were put together, so its two ends must be walls of two different scans.

Fix walls in review first: measurements use the walls as corrected. See [Fixing walls in review](help:review-walls).

## Taking a measurement

1. Press the **Measure** button along the top and go to the **Plan** view. The walls of the whole venue are drawn in blue, with several scans' copies of the same wall joined into one.
2. **Click a wall** at one end of the run you measured. The end is pinned to one scan's copy of the wall, and that scan's name shows beside the mouse. It starts on the nearest copy whose side is sure; press **Tab** to step to another scan's copy (Shift+Tab steps back).
3. **Click the wall at the other end.** Only other scans' copies are offered, and a wall that only the first end's scan saw is refused.
4. **Type the distance** in the box that appears, then press **add** (or Enter). **cancel** (or Esc) drops it.

The hint at the top of the view and the Messages panel say what to do next at each step.

## Typing the distance

Any of these work: `30' 1 1/4"`, `30ft 1.25in`, `361.25"`, `9.176 m`, `9176 mm`. A plain number uses the unit picked beside the box (ft, in, m or mm), which is remembered in this browser. The optional note is for anything worth remembering, such as "under the bulkhead".

## How the distance is read

The reading is square off the first wall, from the spot you clicked, to the second wall, so measure the same way on site. It is read on the two copies you clicked. When the copies joined into one of those walls sit more than 5 cm apart, the row says the copies disagree, because the joined wall then lies somewhere between them.

Each end stays pinned to its scan's wall, so the numbers follow the scans as they move or are aligned again.

## Which side of a wall

Each side of a wall is kept apart. A small arrow on each joined wall points to the side its scans stood on, worked out from the floor each scan saw right in front of the wall. If an arrow points into the wrong room, that wall is joined from the wrong side. A dashed orange copy is one whose side the floor could not show; it is joined only when no copy of the wall's other side is close by.

A tape always runs between two walls of one room. If you click the side of a wall that faces the next room (the arrow points away from the other end), that end moves to the same spot on the wall's other side, pinned to a scan that saw that side. The messages say when this happens. When no scan saw that side, the end stays where you clicked and the row says the wall was seen from behind.

## The Measurements tab

The **Measurements** tab at the bottom lists each measurement:

| column | what it shows |
|---|---|
| **between** | the scans that saw each wall |
| **on site** | what you typed, in metres and in feet and inches |
| **layout** | what the layout reads now |
| **difference** | in millimetres, inches and percent; amber when the two walls are not parallel, since the distance then depends on where you clicked |
| **pinned to** | the two scans the ends are pinned to, and any warnings |

Above the table, a summary gives how many measurements there are and how far off they typically are. Each row has **edit** and **drop**. See [Fixing a measurement](help:fix-measurement).

Warnings a row can carry:

- **one scan: doesn't check placement**: a measurement saved before the two-scan rule with both ends on one scan. It is kept, but settling leaves it out. Measure it again between two scans.
- **across layers**: the two walls are in different layers. Fine when you meant it, such as a stair landing to the floor below.
- **a wall seen from behind**: see above.
- **copies disagree by ... mm**: see above.
- **a wall it was pinned to is gone**: deleted in review, or its scan was removed.

## What to do with them

- [Settle to measurements](help:settle-measurements): nudge scans until the measurements read as taped.
- [Check accuracy](help:check-accuracy): a fair figure for how close the layout is.
- The status bar shows how the layout reads against them as you move scans. See [The status bar](help:status-bar).
- Exported plan views draw them on a MEASUREMENTS layer.

Undo takes a measurement back. Measurements are saved with the project.
