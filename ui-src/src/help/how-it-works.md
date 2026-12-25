# How alignment works

Nomad scans are already levelled by the phone, so placing one is really just three numbers: slide it in X, slide it in Y, spin it (yaw). Height is the fourth, and is usually small.

## Your placement is the backbone

You place every scan roughly where it belongs by eye, in the Plan, Iso and Side views. Then:

- **Run from my alignment** searches the geometry the scans share (walls, floors, ceilings, corners) but only lets it refine near your placement, never overrule it outright. A scan whose best answer is where you put it simply stays there.
- **Run from my alignment, using my anchors too** does that, then runs a second pass that applies your anchors on top, so a scan an anchor names can be corrected or rescued even if the geometry search alone left it alone.
- **Align from my anchors only** uses nothing but the anchors you drew (the same feature boxed in two or more scans).
- **Automatic align** ignores your placement and solves the whole arrangement from geometry alone. It is the slowest.

## How the answer is put together

1. For every pair of scans that could overlap, the tool tries many starting positions and fine-tunes each one.
2. Each candidate is judged on whether its walls, floors, ceilings and corners really agree, and whether it stays level. Wrong ones are thrown out.
3. All scans are then solved together. Each matched pair counts by how much the two scans overlap and how closely they fit. The reference scan (top of the scan list) and any locked scans never move.
4. Movement limits stop any scan going further than you allow, and a move that would make a good match with a neighbour worse is kept back as a suggestion for you to look at.
5. Heights are settled so shared floors and ceilings meet, and, if you entered site measurements, the layout is settled to them.

## It is a loop

After a run, check the result and fix anything it got wrong by hand: move or spin a scan, lock the ones you trust, draw anchors, name landmarks, or enter distances you measured on site. Then run again from your corrected layout. See [Fixing and running again](help:alignment-loop).

## Nothing is merged until you export

Align only ever moves scans. Nothing is joined into one file until you Export, which is the only step that reads every full-resolution point.
