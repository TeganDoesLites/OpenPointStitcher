# OPS-08 Room membership: tell adjoining rooms apart (8 pts, research spike + build)

Findings A1, A2 at the root. After OPS-01 and OPS-11. Branch `feat/OPS-08-rooms`.

## Idea

The face-side question ("which side of this wall was the scanner on?") is really "which room is this scan in, and which
room does each wall face bound?". Answer that once per project and the joins, measurements and settle all get easier.

## Do (spike first, timebox 1 day, then build what the spike supports)

1. **Free space per scan.** Voxelise each scan's preview (10 cm). Cast rays from the scan centre (there's no device
   trajectory in `.pts`; check `pts_file.py` and the payload for anything better) to every floor-band point and mark
   the voxels passed through as air. Optional: also carve from points' local neighbourhoods. A wall face's side is the side
   with this scan's air.
2. **Rooms.** In the placed layout, take the 2D floor-band air of all scans, close small gaps (doorways under ~1 m wide
   are cut by morphology), and label connected regions as rooms. Each scan gets a room id (where most of its floor is), and
   each wall copy gets the room id of its air side.
3. **Use it:** in `venueWalls` (and the Python port from OPS-06 if present), copies with different room ids never join.
   In Measure mode, show room tints and the room names (Room 1, 2 … renameable later).
4. **Furniture/clutter:** `open_point_stitch/ml/clutter.py` already separates structure from clutter. Use it to drop clutter
   points before carving, so a sofa doesn't make a wall face.
5. Compare against the existing `wall_checks._face_from_points` on *My Apartment* and *TEST*: a table of agreement and of
   the cases where they disagree, with a picture of each disagreement (save PNGs to the PR).

## Acceptance

Spike report in the PR description, whatever the outcome. If built: no cross-room joins on either project, OPS-11 LOO
not worse, tests on a two-room synthetic with a doorway and furniture. `qa-medium` passes.
