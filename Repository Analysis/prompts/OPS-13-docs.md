# OPS-13 Help that matches the app, checked automatically (3 pts)

Findings C5, C6. After OPS-12 (menu names settle first). Branch `docs/OPS-13-help`.

## Do

1. Add Help entries (`ui-src/src/helpText.js`, same plain style) and `helpAnchor` props for: Wall-corner keypoints
   (experimental), Density-grid matching (experimental), Live fit while dragging, Magnetic wall snapping, Review
   held-back moves, Settle to measurements, and anything OPS-01..05 added that's still missing.
2. Write `tools/check_docs.py` (it's referenced by `stitch.sh qa` but missing). It should check:
   - every `helpAnchor="x"` in `ui-src/src/*.jsx` has an entry in `helpText.js`, and every entry is used;
   - every interactive control in `MenuBar.jsx` / `SettingsModal.jsx` has a `title` or a help anchor;
   - every CLI subcommand in `open_point_stitch/cli.py` appears in `README.md` and in both launchers' help;
   - every `./stitch.sh <cmd>` in README exists in `stitch.sh` and `stitch.ps1`.
   Exit non-zero with a clear list. Add it to `qa-quick`.
3. Read README, FIELD_GUIDE.md and FAILURE_MODES.md against the app after OPS-12 and fix wrong menu paths and names.

## Acceptance

`python tools/check_docs.py` passes; `qa-quick` runs it; PR lists every doc fix.
