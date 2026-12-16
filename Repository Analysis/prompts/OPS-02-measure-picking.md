# OPS-02 Measurement ends come from two different scans (3 pts)

Finding A5. Do after OPS-01 is merged (same code). Branch `feat/OPS-02-measure-picking`.

## Rule (from Tegan)

A site measurement checks how the **scans were put together**, so its two ends must be walls of two *different* scans.
Two walls of one scan measure only that scan's own internal error, and moving scans can't fix that.

## Now

`placement_bench.html` `measureClick` / `measureEndAt` / `measureHit` (around lines 3150-3180) refuse only the same
*joined* wall. Each end is pinned to whichever member copy is nearest the mouse, with no way to see or change which scan.
Help (`ui-src/src/helpText.js`, "Measuring the venue") says a one-scan measurement is fine.

## Do

1. When picking the second end, pin it to a member from a scan that is **not** the first end's scan. Prefer the member
   nearest the mouse among those. If the joined wall has no member from another scan, don't accept the click: say "that
   wall is only seen by <scan>, the same scan as the first end; pick a wall another scan saw" in the status line and keep
   waiting.
2. Tab (while picking) cycles which member copy is pinned. Show the pinned scan's display name next to the cursor and in
   the measurement form header (`msBetween`).
3. Prefer members whose face is sure (OPS-01 `faceSure`). Never auto-pick an unsure member when a sure one exists.
4. Existing saved measurements with both ends on one scan: keep them, but flag them in the Measurements list ("one scan:
   doesn't check placement") and leave them out of Settle (already skipped when `sa===sb`; keep that).
5. Rewrite the help paragraph to match, in the existing plain style.

## Tests

Browser test in `tests/test_browser_bench.py`: two scans each with a wall pair. Clicking two walls of scan A is refused.
Clicking A then B is accepted. Tab switches the pinned member.

## Acceptance

Can't create a same-scan measurement; the pinned scan is always visible; help updated; `qa-quick` passes.
