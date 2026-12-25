# Settings: Preparing scans

These decide how each scan's preview is built: how it is levelled and which walls are found.

## When a change takes effect

The levelling, wall search and furniture settings take effect when a scan's preview is next built: straight away for a scan added or changed from now on, and for every scan once this project is opened after another project, or the workspace is restarted. **Rebuild previews** (File menu) keeps previews that are already built, so it does not apply them.

## Levelling: largest floor tilt to straighten

When a scan is levelled to its own floor, this is the steepest floor the tool will accept as "the floor" at all. Options: **Off**, 3 degrees (strict, for raked floors), 5, 8, **15 (default)**, 25 (lenient).

- Raked seating and sloped floors in real venues are typically between about 2 and 8 degrees.
- **Lower it** (3 is the strict end) if a ramp, a raked section or a stage lip is being mistaken for the floor and levelled flat when it should stay sloped.
- **Raise it** only if a genuinely steep real floor is being rejected outright.
- **Off** levels no scan to its floor: every scan keeps the level the iPhone recorded. Use it for a venue whose floors are raked or sloped everywhere. The floor height is still found, so heights still read from the floor.

To do this for one scan only, tick **keep the iPhone's level** in its review panel. See [Floor, ceiling and stairs](help:floor-and-ceiling).

## Wall search

How hard the tool looks for walls when it builds each scan's preview: the walls you see on the page, correct in review, and get in the 3D drawing.

- **Standard (the default)** looks for up to 8 walls in a scan. In a busy room some of those 8 are the same wall found twice, and a real wall can be missed.
- **Thorough** looks for up to 24 and keeps a wall only where there is solid wall behind it, standing at least 40 cm tall, wherever that is. Half walls and walls hanging from the ceiling (a beam, a bulkhead face) stay, and a wall behind a curtain is kept whole. It finds walls Standard misses, and it can also take tall cabinets or stacked boxes for walls; you can remove those in review.

Alignment does its own wall search and is not changed by this.

## Leave furniture out of the walls

Furniture can look like a wall in a scan: a TV, a speaker cabinet or a hutch is a flat, upright sheet of points. With this on (the default), the tool asks its point classifier what the points under each wall are, and a wall that is nine tenths furniture or more is left out of the walls you see and measure, and is listed as rejected with the reason.

A wall that only stands partly behind furniture is mostly wall, so it stays, and a wall standing from the floor to the ceiling is never questioned. Only the wall is left out: the points stay in the scan and in every export. Where the classifier has no idea, it changes nothing. Untick it to see every wall the tool finds.

## Ignore far points when aligning

Alignment only, never the export: leave out points farther than the chosen distance (4, 6, 8, 10 or 15 m) from where each scan started, measured across the floor. **Off by default.**

A phone's depth sensor is less exact far away, so a distant point pulls an alignment's answer around more than its accuracy deserves. But a scan captured while walking has plenty of good points far from where it started, so this is a blunt tool, worth trying only if a specific scan's far reach is visibly hurting its own alignment.
