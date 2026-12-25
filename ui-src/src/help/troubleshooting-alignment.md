# Alignment problems

## A scan landed in the wrong place

1. Undo the run (Ctrl+Z), or right-click the scan and pick **Revert to my placement**.
2. Move it roughly to where it belongs, turned the right way round.
3. Lock the scans around it that are right.
4. Run from my alignment again.

If it keeps going wrong, draw an anchor between it and a neighbour on a clear shared feature, or enter a site measurement that reaches it. See [Fixing and running again](help:alignment-loop).

## A scan did not connect to the others

The messages list it, and a notice offers **Review it**. Scans outside the largest connected group are left where they were.

- Review it: take out what does not belong, mark the floor, then press **Re-check its links**.
- Check it overlaps a neighbour enough. If not, an anchor or a landmark can still join it.
- With **Pairs per scan to try** low, raise it, or set it to 0 to match every pair.

## Every pair, or most, were rejected

The messages group rejected pairs by reason. Common causes:

- Scans placed far from where they belong: place them closer by hand.
- Thinned scan files: re-export at full resolution.
- Too little overlap: add connecting scans next time; join this set with anchors.

## The result looks right but a known dimension is off

Usually repeating structure (seat rows, columns, bays), where a scan one bay off still fits well. Place it in the right bay by hand, and add a site measurement across the bay. See [Tricky venues](help:venue-hazards).

## Two rooms that sit one above the other got lined up

Put each floor's scans in its own layer. See [Layers (floors)](help:layers).

## A scan floats at the wrong height, or leans

- Wrong floor picked: press **floor** beside the right level in the Floor height panel.
- Raked or sloped floor: lower the levelling limit, or tick **keep the iPhone's level** for that scan.
- Try **Suggest tilt and height** in the Run window.

See [Height and tilt](help:height-and-tilt) and [Floor, ceiling and stairs](help:floor-and-ceiling).

## The run was declined

Its answer moved the layout further than the movement limits allow. Check for a badly placed scan, or see whether the whole layout simply slid as one piece; **Movement limits ignore the whole layout moving together** handles that case. See [Aligning settings](help:settings-aligning).

## Walls in the wrong place for measuring

Fix them in review first: measurements use the walls as corrected. See [Fixing walls in review](help:review-walls).
