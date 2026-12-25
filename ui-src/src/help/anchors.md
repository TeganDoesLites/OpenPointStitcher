# Anchors

An anchor tells the tool that a feature in one scan is the same feature in another: you draw a box over the same thing (a column, a door frame, a corner) in two or more scans.

Anchors are used by **Align from my anchors only** and **Run from my alignment, using my anchors too**, and by the export setting **Tighten the export with my anchors**.

## Drawing anchors

1. Pick the **Anchor region** tool (L).
2. In the scan list, click two or more scans. They are shown on their own ("soloed").
3. Drag a box over the feature on the first scan. The tool moves on to the next scan in the set; drag a box over the same feature there.
4. Carry on round the set. A box on a scan that already has one in this anchor starts the next anchor, so you can draw several in one go.
5. Press **Enter** to keep everything drawn, or **Esc** to throw it away and bring back whatever was visible before.

The box works in any view. If slicing is on, only the points inside the slice are taken, which helps pick out one feature cleanly.

## The Anchors tab

The **Anchors** tab at the bottom lists every anchor and the scans it joins.

- **redraw 1**, **redraw 2** ...: draw that scan's end of the anchor again over the right place; the rest of the anchor is kept.
- **drop**: takes the anchor off.
- **Clear all anchors**: removes every anchor. Undo brings them back.
- While an anchor is being built, a row shows its scans so far, with **finish** and **cancel**.

## How far an anchor may move a scan

An anchor is judged on how well its boxes fit, whether the answer stays level, and how far it moves the scan. One that fits poorly or tips the scan is refused. The distance part is the setting **Largest move an anchor may make** (Aligning).

## Anchors across layers

An anchor between a scan on each of two layers is the one way to join two floors on purpose, for example at a stairwell or landing. See [Layers (floors)](help:layers).

## Anchors or landmarks?

A [named landmark](help:landmarks) does the same job with a name instead of a box: name the same feature the same way in two scans and they are linked on it in every run that uses anchors.

Press **I** to cycle the anchor markers in the view between every scan's, only the selected scan's, and none.
