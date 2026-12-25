# Wall snapping and live fit

Two helpers for placing scans by hand, both in the View menu and both off by default. Neither moves anything on its own.

## Magnetic wall snapping

While you drag a scan in the Plan view, a wall of it that comes within 15 cm and 3 degrees of another scan's wall, and runs alongside it for at least 30 cm, is pulled flush to it. A second wall at an angle to the first then locks the other direction too.

While you spin a scan, the turn snaps to line a wall up with a nearby wall of another scan, within 3 degrees.

A dashed line shows what it snapped to. **Hold Alt** to move freely.

## Live fit while dragging

While you drag or spin a scan, dots on it show how far each part sits from the nearest point of the other scans you can see:

- green where they meet
- yellow at about 7 cm
- red at 15 cm or more

A badge says how much of the overlap is within 5 cm, the middle gap, and how much of the scan overlaps at all.

It is worked out in the browser from the preview points while you move; nothing is saved and the scans are not changed.
