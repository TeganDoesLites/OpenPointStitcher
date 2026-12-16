# OPS-04 Wall-thickness report: don't merge both faces (2 pts)

Finding A6. Independent of OPS-01..03 (Python only). Branch `fix/OPS-04-wall-report-faces`.

`open_point_stitch/wall_checks.py`: `measure_walls` (around line 102) groups with `cluster_walls` → `_same_wall`, which
checks angle, offset ≤ 60 cm and gap. There's **no face test**, and `connected_groups` chains through third walls. The two
faces of a partition (and a scan in the next room) become one "wall" and read as a thick, disagreeing band. Lower in the
same file, `group_walls` already does it right: face read from floor points (`_face_from_points`), seed-only growth.

## Do

1. Make `measure_walls` group with `group_walls(_segments(...), placements, world)` (build `world` first; it already
   does). Then a wall seen from both rooms is two groups, and its `body_in` comes from pairing opposite-face groups
   (reuse `wall_thicknesses` logic) instead of `by_side` inside one cluster.
2. Keep the `WallReport` shape (the bench and exports read it): `thickness_in` per face group; `body_in` filled when a
   matching opposite-face group exists.
3. Remove `cluster_walls`/`_same_wall` if nothing else uses them (grep).

## Tests

`tests/test_wall_checks.py`: a 12 cm partition seen by one scan per side. Before: one report with a thickness of
about 5". After: two face reports of about 0.5" each and `body_in ≈ 4.7"`. Run `qa-quick`.

## Acceptance

Wall report on a scratch copy of *My Apartment*: count of walls "over 2 in", before/after, in the PR.
