# Floor, ceiling and stairs

## How a scan is levelled

The phone records which way is down. On top of that, when a scan's preview is built, the tool finds the scan's floor and straightens the scan to it. The **levelled by** line in the Selected panel says how far it was tipped. A scan whose floor was more than 3 degrees off level shows **tilt** in amber in the scan list.

The steepest floor the tool will straighten is the setting **Levelling: largest floor tilt to straighten** (Settings, Preparing scans). Set it to **Off** to keep every scan at the level the phone recorded. See [Preparing scans settings](help:settings-preparing).

## Keep the iPhone's level, for one scan

For a scan standing mostly on a raked or sloped floor, tick **keep the iPhone's level** in its review panel. The scan then keeps the level the phone recorded and is not straightened to its floor. It saves, rebuilds the scan's preview and says how far off level its floor is. Untick it to level the scan to its floor again.

## Picking the floor and ceiling: the Floor height panel

The **Floor height** panel on the right lists the flat levels found in the selected scan, by height, with a bar for how much of the scan lies at each. The tool picks the lowest strong one as the floor. If it guessed wrong (a stage, a balcony, a row of seats), press **floor** or **ceiling** beside the right level.

## Marking the floor and ceiling in review

The review panel has the same marks, with more control:

- Type the **floor** or **ceiling** height, in metres above the scan's detected floor.
- Or drag the floor and ceiling labels on their planes in the Side or Iso view.
- Or select points and press **selected points are floor** or **selected points are ceiling**.
- **as found** goes back to the floor and ceiling the tool found.

A scan with marked heights settles on those heights in a run. See [Height and tilt](help:height-and-tilt).

## Stairs

Select the stairs' points and press **selected points are stairs**. The stairs stay in the scan; once it is re-processed (**Re-process this scan**) they are not taken for a wall or a floor. **clear stairs** takes the mark off.
