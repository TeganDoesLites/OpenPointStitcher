# Saving, undo and saved versions

## Saving

**Save placement** (top right, and in the File menu) saves where every scan is, plus your anchors, exclusions, layers, landmarks and measurements.

The workspace also saves on its own: a few seconds after the layout stops changing, it saves it for you. It never saves in the middle of a drag, while a job runs, or while Show as imported is on. Until a save happens, the placement line on the status bar ends with **unsaved changes**, and closing the browser tab asks first.

Settings save themselves into the project as you change them; see [Settings reference](help:settings-resources).

## Undo and redo

**Undo** (Ctrl+Z) takes back the last change to the layout: a move, a turn, a run's result, an anchor, a measurement. **Redo** (Ctrl+Shift+Z) puts it back. Both are at the top right and in the Edit menu.

A run saves its own result as it finishes; Undo still takes it back, and the layout before the run is kept as a saved version too.

## Saved versions (backups)

Every save keeps a timestamped copy of the layout it replaced, going back to when the project was created.

To bring one back:

1. Open **Restore a backup** from the File menu.
2. Each saved version shows its date and time and size. Press **Restore** on the one you want.

Restoring is itself a save, so if it turns out to be the wrong one, restore the version made just before it.

**Pin** keeps a version for good: tidying never removes a pinned version. **Unpin** lets tidying remove it again.

## Tidying old versions

Over a long session saves add up to hundreds of copies. **Tidy up...** in the restore window shows first what it would remove and how much space it frees; nothing goes until you press **Remove them**. Removing is permanent.

It always keeps the newest copy, every pinned copy, and any copy a report or run names. The rules for the rest, and the switch that tidies automatically, are in [Saved versions settings](help:settings-saved-versions).

## Going further back

Two more ways back, for one scan or all of them:

- **Revert to my placement** (right-click a scan) puts it back where you last placed it by hand, undoing what a run moved.
- **Revert to as imported** puts it back the way it came in, before any placing or align.

See [Reading the results](help:after-a-run).
