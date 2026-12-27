# Floor, ceiling and stairs

## How a scan is levelled

The phone records which way is down. On top of that, when a scan's preview is built, the tool finds the scan's floor and straightens the scan to it. The **Levelled by** line in the Selected panel (under **Tilt and details**) says how far it was tipped. A scan whose floor was more than 3 degrees off level shows **tilt** in amber in the scan list.

The steepest floor the tool will straighten is the setting **Levelling: largest floor tilt to straighten** (Settings, Preparing scans). Set it to **Off** to keep every scan at the level the phone recorded. See [Preparing scans settings](help:settings-preparing).

## Keep the iPhone's level, for one scan

For a scan standing mostly on a raked or sloped floor, tick **Keep the iPhone's level** in its review panel, on the **Floor and ceiling** step. The scan then keeps the level the phone recorded and is not straightened to its floor. It saves, rebuilds the scan's preview and says how far off level its floor is. Untick it to level the scan to its floor again.

## Picking the floor and ceiling: the Floor height panel

The **Floor height** panel on the right lists the flat levels found in the selected scan, by height, with a bar for how much of the scan lies at each. The tool picks the lowest strong one as the floor. If it guessed wrong (a stage, a balcony, a row of seats), press **Floor** or **Ceiling** beside the right level. The one in use is lit.

## Marking the floor and ceiling in review

The review panel's **Floor and ceiling** step has the same marks, with more control:

- Type the **Floor** or **Ceiling** height, in metres above the scan's detected floor.
- Or drag the floor and ceiling labels on their planes in the Side or Iso view.
- Or select points and press **Selected is floor** or **Selected is ceiling**.
- **As found** goes back to the floor and ceiling the tool found.

A scan with marked heights settles on those heights in a run. See [Height and tilt](help:height-and-tilt).

## Stairs

Select the stairs' points and press **Selected is stairs**. The stairs stay in the scan; once it is re-processed (**When finished > Re-process this scan**) they are not taken for a wall or a floor. **Clear stairs** takes the mark off.
