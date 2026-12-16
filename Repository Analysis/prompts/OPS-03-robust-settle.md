# OPS-03 Robust "Settle to measurements" (5 pts, P0)

Findings A3, A4. After OPS-01 (and ideally OPS-02). Branch `fix/OPS-03-robust-settle`.

## Now

`placement_bench.html` `settlePoses` (around 3070) builds a dense least-squares problem over (yaw, x, y) for each free
scan, using:
- face-copy terms: every pair of members of a joined wall, weight 1/(1 cm)²;
- measurement terms: weight 1/(7 mm)²;
- a prior: 5 cm / 0.5° to the start.

No outlier handling. One wrong member in a group (OPS-01 cuts these, but noise and clutter will still make some) drags a
scan by a wall thickness. `measureReading` computes `facesAway` (a tape across the room meets the wall's other face),
but the solve ignores it.

## Do

1. **IRLS with a robust loss** on face-copy terms: run the existing rounds, and each round reweight each pair term with a
   Cauchy or Huber weight on its residual (scale ≈ 2 cm). After the last round, any copy whose residual > 5 cm is
   "dropped". Return the list and say it in the status line ("ignored 2 wall copies that disagree by 9–12 cm: …").
2. **Other face:** if `facesAway` is true for a measurement, the tape ran to the far face. Either (a) add the wall's
   measured thickness (`wall_checks.wall_thicknesses` gives thicknesses the project measured; the payload or wall report
   may carry them, otherwise use 0.12 m and say so) to the target distance, or (b) skip the measurement and say why.
   Do (b) unless a measured thickness for that wall exists, then (a).
3. **Report** after settle, per measurement: site, before, after, and a residual flag. Highlight any measurement whose
   residual got *worse*.
4. Keep it undoable in one step (it already is: `pushUndo`).
5. Code shape: move the settle solve into its own function with no DOM access, so the Node/browser test can call it
   directly. Factor out the 3×3-block normal-equation builder if that helps readability. No new dependencies.

## Tests

Browser/JS test with 3 scans: two good copies of a wall and one copy offset by 12 cm (the wrong face). Assert the bad copy
is dropped, the other scans don't move by more than 5 mm from the truth, and the status mentions the drop. A second case
uses a `facesAway` measurement.

## Acceptance

On a scratch copy of *My Apartment*: median |diff| of the 6 measurements after settle, before vs after this change
(numbers in the PR). Nothing moves more than the prior allows without being reported. `qa-quick` and `qa-medium` pass.
Help text: add a "Settle to measurements" entry (what it moves, what it ignores, undo).
