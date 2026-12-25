# Exclude regions

An exclude region marks points that are mostly right but show a problem, for example a wall that scanned as a thick band of points instead of one thin, dense line. Those points would mislead alignment, so alignment never uses them. They are still your real scan, so by default they stay in the exported file, and you decide in Vectorworks what to do with them.

## Drawing an exclude region

1. Pick the **Exclude region** tool (E), or right-click a scan and choose **Exclude regions...**.
2. Click one or more scans in the scan list. They are shown on their own.
3. Drag a box over the flawed points on each scan in turn.
4. Press **Enter** to keep the regions, or **Esc** to throw them away.

## The Exclusions tab

The **Exclusions** tab at the bottom lists each region with its scan, how many points it holds and its size. **restore** uses that region for alignment again. Restoring never touches the scan file.

Press **I** to cycle the exclusion markers in the view between every scan's, only the selected scan's, and none.

## In the export

**Keep exclude-region points in the export** (Settings, Exporting, on by default) decides whether these points go into the merged points and the plan view. See [Exporting settings](help:settings-exporting).

## Exclude region or remove in review?

| | alignment | export |
|---|---|---|
| Exclude region | left out | kept, unless the setting says otherwise |
| Removed in review | left out | always left out |

Remove points in review for things that are wrong (people, reflections, drift). Use an exclude region for things that are real but flawed. Neither ever touches the original scan file. See [Reviewing and cleaning up a scan](help:review-scan).
