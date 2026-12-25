# Settings: Exporting

## Remove stray points from the export

**Off by default:** the export keeps every point and every colour exactly as scanned, because reduction is your call and best done in Vectorworks, where you can see what is being thrown away. Turning this on drops isolated points (people caught mid-scan, glints, reflections) that sit far from any neighbour, at export time only. It never touches the saved placement or any preview. Options: Off, Gentle (drops only the most isolated), Normal, Strong (drops more).

## Keep exclude-region points in the export

An exclude region marks points that are mostly right but show a problem. Alignment never uses them, whatever this says. They are still your real scan, so by default (**on**) they stay in the exported file. Untick this to leave them out of the export too, both the merged points and the plan view. Points removed in review are always left out of the export. See [Exclude regions](help:exclude-regions).

## Tighten the export with my anchors

**Off by default:** the export puts every scan exactly where your layout has it. **On:** the export first fine-tunes the scans in your anchors. In each anchor, every other scan is matched against the first scan listed, and the small correction is kept only if it moves that scan's points less than 50 cm; otherwise the scan stays where you placed it. A scan is adjusted at most once, by the first anchor that lists it. The merged file is still every point at full resolution with its colour, your saved layout is never changed, and the export's messages list each anchor it tried and whether it was used.

## Named landmarks in the drawings

**On by default:** every named landmark is drawn in the plan view and the 3D drawing as the outline of its box with its name, on a LANDMARKS layer. Untick it to leave landmarks out of both. It changes nothing about alignment. See [Named landmarks](help:landmarks).

## Furniture and clutter on their own layers in the plan

**On by default:** the plan view sorts what the scans saw onto WALLS, CLUTTER_LOW, CLUTTER_MID and CLUTTER_HIGH layers, plus FLOORS, CEILINGS, ONE_SIDED, OPENINGS and the others. Untick it for one PLAN_CUT layer with everything in the cut. MEASUREMENTS and NOTES are drawn either way. See [Plan view (DXF)](help:export-plan-view).

## Colour pictures to trace over

**Colour pictures of the scans with the plan view** (on by default), **Picture detail**, **Blur**, **Leave out everything higher than** and **Leave unscanned patches see-through** are explained in [Colour pictures to trace over](help:colour-underlays).
