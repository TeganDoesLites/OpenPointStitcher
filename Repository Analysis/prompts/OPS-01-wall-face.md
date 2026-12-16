# OPS-01 Which face of a wall did a scan see? (5 pts, P0)

Findings A1, A2. Branch `fix/OPS-01-wall-face`.

## The bug

On the sample project *My Apartment*, a scan taken in the adjoining room saw the **far** face of a partition. It was
joined into the near face's group, so the site measurements and Settle to measurements pulled it by a wall thickness and
threw the layout off.

- `placement_bench.html` `wallFacing(s)` (around line 2959) counts **all** of the scan's preview points 5–80 cm either side
  of each wall and returns `back>front?-1:1`. Points seen through a doorway, over a half wall or on furniture in the other
  room outvote the real side, and a tie returns +1 with no "unsure".
- `venueWalls()` (around 2980) uses that face to build the wall normal and joins copies with matching normals within
  `VW_OFFSET_M` (7 cm) of the group median. A wrongly faced copy joins the far face's group.
- The Python side already solved this: `open_point_stitch/wall_checks.py` `_face_from_points` (around line 200) counts only
  points within 12 cm of the scan's own **floor**, 10–80 cm off the wall, needs ≥100 points and a 3:1 ratio, and returns 0
  when unsure. Its docstring says why: through a window a scan sees things behind a wall, but not the floor right
  behind it.

## Do

1. In the bench, make `wallFacing` follow the Python rule: floor band only (scan floor height = the scan's floor `z`; find
   how the bench knows it, e.g. the floors/ceilings payload or `tz`), the same constants, returning +1 / −1 / **0**.
   Keep the per-scan cache. If the preview's xy has no z, use whatever height array the payload carries. Read
   `tools/build_bench.py` / `flatten_xy_for_wire` to see what the client receives, and add a floor-band mask to the payload
   server-side if needed (cheap: one bool per preview point or a separate small array).
2. Fall back for 0 (unsure) in this order: (a) the side the scan's centre (`s.x, s.y`) is on, **only** if the floor test
   is unsure *and* the centre is more than 0.5 m from the wall; (b) otherwise mark the copy `faceSure=false`.
3. In `venueWalls`, an unsure copy may join a group only if no sure copy of the opposite face lies within wall
   thickness + 7 cm. Otherwise it stands alone. Store `faceSure` per member and draw unsure members dashed in Measure mode.
4. In Measure mode, draw a small arrow on each joined wall pointing to the side its scans stood on, so a wrong face is
   visible at a glance.
5. Keep `export_3d._join_walls` and `wall_checks` consistent. If `export_3d._join_walls` has its own face logic, point it
   at `_face_from_points` too (check, don't assume).

## Tests

- Python: extend `tests/synthetic_apartment.py` (or a new fixture) with two rooms sharing a 12 cm partition and a doorway.
  The scan in room B must see room A's floor through the doorway. Assert `_face_from_points` gives the right side for
  both scans.
- Browser: `tests/test_browser_bench.py` has the harness. Add a case with two scans either side of one wall (one with
  clutter points on the far side) and assert `venueWalls()` keeps two groups and `wallFacing` returns the right signs.
- Real data, read only: load *My Apartment* in a scratch copy. List each joined wall that has members from more than one
  scan, with each member's face sign before and after. Scan `Point Cloud 2026-10-26 17-44-10` is in 4 of the 6
  measurements: check its walls first. Put the before/after table in the PR.

## Acceptance

- No joined wall in *My Apartment* mixes copies seen from opposite rooms (table in PR).
- The 6 Apartment measurements' layout readings: report before/after diff in mm (`measureReading`); expect smaller.
- `qa-quick` and `qa-medium` pass. Help text for "Measuring the venue" mentions the face arrows.
