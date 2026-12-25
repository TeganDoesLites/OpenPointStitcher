# Settings: Aligning

These change what a run does. They are read when a run starts.

## Search voxel (automatic align)

A coarser copy of the point clouds used only to find starting positions. Fine alignment afterwards still works at full detail, so this never limits the final answer's precision, only how the tool searches for a starting point. Options: Off (full resolution search, slow and thorough), **0.15 m (default, fast)**, 0.10 m, 0.20 m (fastest, riskier).

## Pairs per scan to try

Matching a pair of scans is slow. A quick scoring pass first ranks the neighbours of each scan, and only the best few per scan (**4 by default**) go on to the slow matching. The pairs kept always connect every scan, and pairs seeded from your own placement are never dropped. Lower is faster; higher is more thorough; **0** matches every pair. With only a handful of scans nothing is dropped either way.

## Detector voting

Only applies to **Run from my alignment** (and its anchors variant). Instead of ranking candidate alignments by raw point closeness alone, this checks whether the matched walls, floors and ceilings, and the corners and edges where they meet, actually agree once a candidate is applied, and, only as a second opinion, whether their colour does too. A candidate whose surfaces, corners or edges disagree is rejected outright; colour alone can never reject one. Corners are the strongest single check: in a symmetric room two walls can look like a match for the wrong wall, but a corner rarely can. **On by default.**

## Wall-corner keypoints (experimental)

Only adds guesses, to Automatic align and Run from my alignment: each pair also gets starting positions from wall corners matched between the two scans. A scan with too few corners uses creases in its surfaces instead. Every guess is fine-tuned and judged like any other, so it can add a right answer but cannot overrule your placement. Meant for pairs that share little surface in rooms with clear corners. **Off by default:** on real scans it rarely found the right answer, and theatre houses have almost no wall corners.

## Density-grid matching (experimental)

Only adds guesses: each scan is cut into 40 cm boxes in four height bands (floor, low, middle, high) and the points in each box are counted. One scan's boxes are slid over the other's at every turn, 2 degrees apart, and the best few lineups are redone with 20, 10 and 5 cm boxes where the scans overlap. The bands keep a doorway lined up with a doorway, not just a wall with any wall. Meant for pairs where the other methods pick the wrong turn. **Off by default.**

## Settle heights on shared floors and ceilings

The last step of every automatic run. For every pair of overlapping scans the tool measures how far apart their floors and ceilings sit, then nudges each scan the run was allowed to move up or down until those gaps close as well as they can all at once. Heights only; locked scans never move. A pair that disagrees with all the rest (raked seating seen from slightly different places, say) counts for less. **On by default.**

## ... using only the floors and ceilings it found

Changes what the height settle matches on. Normally it uses every flat, level surface two overlapping scans share, so a table top or a row of seats seen by both can count as if it were floor. With this on, each scan you have not marked by hand uses only the floor and ceiling pieces the tool found in it (View > Floors and ceilings shows them), not counters, tables or steps. Floors and ceilings you marked by hand still come first. **Off by default.** Try it on a venue full of furniture at floor-like heights.

## Hold site measurements after a run

When you have entered site measurements, an automatic run finishes by settling the new layout to them, the same as pressing **settle to measurements**, so a run cannot undo a layout that reads true. It only turns and slides scans in plan, never slides a scan more than 25 cm, and leaves the run's own answer alone if the measurements do not come closer. The run's report lists each measurement before and after. Does nothing without measurements. **On by default.**

## Trust thin, crisp surfaces more than thick, fuzzy ones

A wall or ceiling that reads as one thin, crisp sheet is good evidence of where it is; the same surface reading thick and spread out is weak evidence. With this on, **Run from my alignment** measures how thick each surface reads in each scan. Points further from their match than the pair's typical surface thickness count for less, and a pair matched only on fuzzy surfaces holds its two scans less firmly. Weights only: no point is ever dropped, and the export is untouched. Runs take about a third longer. **On by default.**

## Leave open doors out, use their frames

A door standing open or ajar can get bumped between one scan and the next, and then it pulls the two scans apart. With this on, every aligning run looks in each scan for doors that stand open, leaves them out of the matching, and uses the door frame and the walls around it instead. Nothing is removed: the door stays in your scan and in every export. The messages after a run list each door it left out. **On by default.**

A shut door counts as part of the wall. It can miss a door that is folded flat against the wall, open only a few degrees, narrower than 55 cm, or that has no wall above it. Use an exclude region for those.

## Movement limits (Run from my alignment)

How far one run may move things:

- **Per scan:** how far a scan may move and turn from where the run started. A scan over it stays where you put it.
- **Layout:** how far all the scans may move on average. Over it, the whole run is declined.

Options: **1.5 m and 15 degrees per scan, 1 m for the layout (default)**; 50 cm and 5 degrees, 20 cm (strict); 3 m and 30 degrees, 2 m (wide). The strict setting throws away many good corrections. With **Keep back a move that makes a good match worse** on, the wider limits do not let a scan wreck its neighbours.

## Movement limits ignore the whole layout moving together

**Off (the default):** every move counts from where the scan started, so a run whose answer is the whole layout sliding over by 30 cm as one piece trips both limits, even though nothing moved against anything else.

**On:** the run first takes out the slide and turn the scans made all together, and the limits only count what is left: scans moving against each other. A scan the limit refuses keeps its place in the layout instead of jumping back. If the reference scan or a locked scan ends up out of step with the rest, the whole run is declined. Every refused correction is listed in the run report.

## Keep back a move that makes a good match worse

After a run, every scan it moved is checked against all its neighbours. If the move made a match that was good before clearly worse, that scan is put back, the check repeats until no moved scan hurts a good match, and each move kept back is listed as a suggestion. **On by default.** See [Reviewing held-back moves](help:held-back-moves).

## Largest move an anchor may make

Applies to **Align from my anchors only** and to anchors used by a run. An anchor is judged on how well its boxes fit, whether the answer stays level, and how far it moves the scan; one that fits poorly or tips the scan is refused whatever the distance. This is the distance part: **1.5 m (default)**, 1 m (strict), 3 m, 8 m (wide). Strict refuses more anchors when scans start well out; wide lets the anchored spots meet but can pull the rest of the layout out of place.
