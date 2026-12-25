# Tricky venues

Situations that make alignment harder, how to notice them, and what to do. Your rough placement is the main defence against most of them: alignment refines it and is never free to overrule it.

## Repeating structure: seat rows, columns, bays, truss

A scan of one bay can look exactly like a scan of the next, so a scan aligned one bay off still scores well. This is worse than an obviously wrong answer, because it looks right.

- **Notice it:** the merged cloud looks clean but a known dimension is out by exactly one seat pitch or column spacing.
- **Avoid it:** place the scan roughly where it belongs (alignment cannot move it a whole bay away), and get something unique in every scan: a door, a distinct piece of equipment, the end of the row.

## Black drape and matte black surfaces

Depth sensors may return fewer points from heavy drape than from hard surfaces.

- **Notice it:** whole wall areas thin or missing from a scan.
- **Avoid it:** include hard, solid surfaces (floor, structure, doors) in every scan.

## Mirrors and glass

Mirrors reflect the scan into a phantom room behind them; glass returns nothing or whatever is beyond it.

- **Notice it:** geometry outside the building, or a room that does not exist.
- **Fix it:** remove those points in review before aligning or exporting. See [Reviewing and cleaning up a scan](help:review-scan).

## Raked seating and sloped floors

Levelling finds the floor, and a raked floor is not level. The levelling tilt limit (Settings, Preparing scans) stops a steep rake from tipping a whole scan; keep it small for raked houses. A gentle rake sits under any limit, so a scan standing mostly on it can be told to keep the level the phone recorded ("keep the iPhone's level" in its review panel), or Levelling can be set to Off for the whole project.

- **Notice it:** a scan's levelling tilt is several degrees, its walls lean, and rooms refuse to join.
- See [Floor, ceiling and stairs](help:floor-and-ceiling) and [Preparing scans settings](help:settings-preparing).

## Balconies, mezzanines and split levels

A scan with two floor levels has two large flat levels, and the wrong one taken as "the floor" puts the scan a storey out.

- **Notice it:** one scan floating at the wrong height.
- **Fix it:** mark the floor and ceiling in review, or click the right level in the Floor height panel; the height settle then uses the marked heights.

## Long corridors and narrow rooms

In a featureless corridor, sliding a scan along the corridor barely changes how well surfaces agree, so alignment has little to pull it into place along that direction.

- **Notice it:** corridors come out too long or too short.
- **Avoid it:** capture the corridor's ends and any doors along it; draw anchors at distinctive features, or enter a tape measurement down its length.

## Capture problems

- **No floor in the scan:** the tool cannot level the scan from its own points and falls back on the phone's levelling, which is usually fine but loses a check.
- **A single flat surface:** wall matching needs two walls that are not parallel. Landmarks and anchors can still join it.
- **One scan of a very large space:** far walls come back with sparse points, which fit poorly. Several smaller scans work better.
- **Things that moved between scans:** cases and chairs. Doors standing open are found and left out for you (see [Aligning settings](help:settings-aligning)). Alignment tolerates a modest share of the scene changing, but the pair scores lower. Remove moved objects in review if they cause trouble.
