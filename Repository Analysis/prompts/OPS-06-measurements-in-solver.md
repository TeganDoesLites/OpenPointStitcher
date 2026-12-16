# OPS-06 Site measurements as constraints in the server solve (8 pts)

Finding A7. After OPS-01, OPS-03 and OPS-11. Branch `feat/OPS-06-measure-constraints`.

## Now

Measurements live in `placement.json` and only the browser uses them (`settlePoses`). The server Run
(`open_point_stitch/align_graph.py` 4-DOF graph solve, `align_anchors.py`) never sees them, so an automatic run can
undo a settle.

## Do

1. Port `venueWalls` (with OPS-01's face rules) and the measurement residual to Python, in `open_point_stitch/measure.py`.
   Make the JS and Python agree: add a parity test that runs both on one fixture (the browser test harness can dump JS
   results to JSON).
2. In `align_graph.solve_4dof` (read it first; it combines pair links with information matrices), add one residual per
   cross-scan measurement: the signed distance along wall B's normal from the point on wall A, minus the site value.
   Sigma 7 mm, robust loss (Huber, 2 cm). Yaw enters through the wall direction, as in the JS version.
3. Pass measurements from `server.py` into the Run (all align kinds). Add a Settings toggle "Hold site measurements
   during runs" (on by default once measurements exist), with a help entry.
4. The run report lists each measurement's residual after the run, and which ones the robust loss down-weighted.

## Tests

Synthetic: three scans, an injected 3 cm error on one, two measurements. Without constraints the error stays; with them it
drops below 5 mm. OPS-11 LOO metric on the synthetic apartment must not get worse. `qa-medium` passes.

## Acceptance

*My Apartment* scratch copy: run "Run from my alignment" with the toggle on vs off. LOO median from OPS-11 in the PR.
