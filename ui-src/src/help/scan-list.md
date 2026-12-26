# The scan list and selecting scans

The list on the left holds every scan in the project.

## What a row shows

- A colour swatch: the scan's own flat colour, used when True colour is off.
- Its name. Double click it to give the scan a name of your own: the box opens with the current name in it, ready to edit. Empty the box to go back to the file name; hovering shows the real file name.
- **▲ and a distance** when a run moved the scan away from where you placed it.
- Under the name: how many points it has, and **building preview...**, **preview failed** (hover for why), or **tilt** in amber when its floor was more than 3 degrees off level. A green **✓** marks a scan you have ticked off in review; you can still clean it again.
- A **lock** button. A locked scan cannot be moved by hand or by a run.
- An **eye** button to hide or show it.

## The reference scan

The scan at the top of the list has a star. Every run keeps it still and aligns the rest to it. Until you choose, it is the first scan by name. To choose your own, drag another scan to the top.

Dragging rows up and down changes only the drawing order and which scan is the reference. No scan moves because its row moved.

## Selecting

| action | result |
|---|---|
| Click a row, or a scan in the view | Selects that scan alone |
| Shift-click | Selects every scan between the last one clicked and this one |
| Ctrl-click | Adds or removes one scan |
| **Select all** button, or Ctrl+A | Selects every scan in view |
| **Deselect all** button, or click empty space in the list | Clears the selection |
| Ctrl+D or Escape | Back to just the one scan in focus |
| A and S | Step to the previous or next scan that is showing, skipping hidden scans and hidden layers |

Moves, locks, hiding and the Edit menu commands act on every selected scan. The status bar shows how many are selected and how many of those are locked.

## Acting on several scans at once

From the Edit menu, or right-click:

- **Hide/show selected** and **Lock/unlock selected** bring the whole selection to the same state.
- **Reset selected to my placement** puts every selected scan back where you last placed it by hand, undoing what a run moved. Locked scans are skipped.
- **Remove selected from view** takes them out of the list and the view for this session. It does not keep them out of a run. See [Removing and putting back a scan](help:removing-scans).

## The right-click menu

Right-click a scan in the list or in the view:

- **Edit name / alias** (one scan only)
- **Review and clean up this scan...**, or **Review and clean up ... scans** when several are highlighted: they open one after another
- **Isolate (hide everything else)**, **Hide / Show**, **Lock / Unlock**
- **Exclude regions...** (switches to the Exclude region tool)
- **Move to layer** and **Move to a new layer**
- **Reset rotation (0°)**, **Revert to my placement**, **Revert to as imported**
- **Remove from view**, and **Remove from project...** (one scan only)

## Layers in the list

Once a project has layers, the list is grouped under a heading per layer. See [Layers (floors)](help:layers).
