# Removing and putting back a scan

There are two different ways to take a scan away. Neither ever deletes a file.

## Remove from view (for this session)

Select scans, right-click and pick **Remove from view** (or **Remove selected from view** in the Edit menu). They leave the scan list and the view for the rest of this session, and Undo brings them back. This does **not** keep them out of a run: every scan in the project is still stitched.

To keep a scan out of the way without removing it, use its eye button to hide it, or **Isolate (hide everything else)** from the right-click menu.

## Remove from project

1. Right-click the scan and pick **Remove from project...**.
2. A message says what goes with it: its placement, anchors, exclusions, landmarks, labels, measurements, and its place as the reference scan if it was one. Confirm.

What happens:

- The placement is saved as a version first, as with any save. Unsaved changes are saved first too.
- The scan's file moves from the project's `scans-raw` folder to `removed-scans`, next to a small note of everything the placement said about it.
- The project reloads without it.
- Removing the last scan closes the project and opens the import window.

## Putting it back

Open **Import scans** (File menu). Scans removed earlier are listed at the bottom, each with a **Put back** button. That brings the file back with its placement, anchors and exclusions.

Removing and putting back both wait until a running job has finished. Removing is not available while Show as imported is on.
