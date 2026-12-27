# Merged points (.pts)

Writes every placed scan (or every scan in the layer chosen in **Exports draw**) into one point file, at full resolution and in full colour, each scan where your layout has it.

## Running it

Press **Export** and pick **Export merged points (.pts)**, or use **Export merged points** in the File menu. It saves the placement first, then reads every point of every scan, which can take a while.

When it finishes, the messages give the number of points and the file's path in the project's exports folder.

## What goes in

- Every point and colour of every placed scan.
- Points removed in review are left out.
- Exclude-region points are kept, unless **Keep exclude-region points in the export** is off.
- Stray points are kept, unless **Remove stray points from the export** is on.
- With **Tighten the export with my anchors** on, scans in your anchors are fine-tuned first; the messages list each one and whether it moved.

These settings are explained in [Exporting settings](help:settings-exporting). A scan with no placement entry is not merged, and the messages name it.

## File size

A dozen full-resolution scans can make a file of several hundred megabytes. That is correct, but worth knowing before opening it in a CAD program.

## Coordinates

Scans are arranged around the origin on import, but chains of scans can still grow large coordinates. Check your CAD program is happy with the range.
