# Layers (floors)

A layer is a group of scans that are meant to line up with each other. The usual case is the floors of a building: put the basement scans in one layer and the ground floor scans in another, and a run will never try to line the basement up with the ground floor, even where the rooms sit one above the other and look alike.

With no layers at all the scan list looks as it always did and everything is matched together.

## Making layers

1. Press **+ New layer** under the scan list.
2. Put scans in it: drag them onto the layer's heading, or select scans, right-click and pick **Move to layer** (or **Move to a new layer**).

Scans in no layer of their own sit in the layer called **Main**.

## The layer heading

- Click the arrow to open or close the layer in the list.
- **Click the heading** to select all of the layer's scans, so you can move or turn a whole floor as one solid piece. See [Moving and turning scans](help:moving-scans).
- **Double click the name** to rename it.
- **The small colour square** picks its colour. With View > **Colour scans by layer** on (and True colour off) each scan draws in its layer's colour.
- **The eye** hides every scan in the layer, in plan, side and 3D views alike.
- **The lock** holds every scan in it still, so one floor stays put while you place another.
- **The x** deletes the layer. Its scans are kept and move to the layer above it (the first layer's go back to Main).

Layers are saved with the project.

## Joining two floors on purpose

To join two floors at a stairwell or a landing, draw an anchor between a scan on each. That pair is then matched, and the run's report marks it as crossing layers. See [Anchors](help:anchors).

## What else stays within a layer

- Settling heights on shared floors.
- The check for bent scans after a run (and in the wall thickness report): a scan's walls are compared only with scans on the same layer, or joined to it by an anchor, so a floor that does not sit exactly over the one below is not reported as bent.
- The wall thickness report: walls stacked on two floors are measured as two walls, never as one thick one, so the wall thickness it saves for settling is not thrown off by floors that do not line up.
- The 3D drawing, the plan view and the colour pictures of the walls: a wall on one floor is never joined to the wall above it into one face from the lower floor up to the upper ceiling. An anchor between the two floors is the one way across.
- The plan view of every layer: each floor is cut 1.0 to 1.6 m above its own floor, not at one height for the whole building. A Z slice, if it is on, still sets one band for all of them.
- Site measurements: the Measure tool joins the scans' copies of a wall only within one layer, and for the second end it picks a wall on the first end's layer over a nearby one on another layer. A measurement you take across two layers on purpose (a stair landing to the floor below) is kept and marked **across layers** in the Measurements tab. Walls of hidden scans are not offered, so hiding the other floors is the easy way to measure one.

## Exporting one floor

**Exports draw**, shown in the Export window once a project has layers, picks every layer or just one for the merged points (.pts), the plan view and the 3D drawing. One layer's merged points are still every point of those scans, in full colour. See [What you can export](help:exporting-overview).

## Lining floors up with each other

See [Line up floors](help:line-up-floors).
