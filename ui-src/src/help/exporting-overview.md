# What you can export

| export | what you get | topic |
|---|---|---|
| **Merged points (.pts)** | Every placed scan in one point file, full resolution and full colour | [Merged points](help:export-merged-points) |
| **Plan view (DXF)** | A plan cut of the building as a 2D drawing in metres, on layers, plus a picture to check it by | [Plan view (DXF)](help:export-plan-view) |
| **Colour pictures** | Soft pictures of the scans to trace over, written with the plan view | [Colour pictures to trace over](help:colour-underlays) |
| **Floors, ceilings and walls in 3D (DXF)** | Every floor, ceiling piece and wall as a 3D plane in metres | [Floors, ceilings and walls in 3D](help:export-3d) |
| **Surfaces (OBJ): low / mid** | Every flat surface the scans saw as flat polygons, in two levels of detail | [Surfaces as flat polygons (OBJ)](help:export-surfaces-obj) |

## How to export

1. Save placement (the export saves it too, first).
2. Press **Run** at the top right and pick the export. The merged points export is also in the File menu.
3. Watch the Progress window (or the Messages tab at the bottom). When it finishes, it gives the path of each file written.

## Where the files go

Every export goes into the project's **exports** folder (the `exports` folder inside the project's folder under `projects` beside the tool), with the date and time in its name, so an earlier export is never overwritten.

## One floor or all of them

Once a project has layers, **Exports draw**, at the top of the Run window, picks **Every layer** or **Only the layer ...** for the merged points, the plan view and the 3D drawing. One layer's merged points are still every point of those scans, in full colour. The surfaces export always takes every scan.

## Lossless by default

The merged points keep every point and every colour exactly as scanned. Points removed in review are always left out; exclude-region points are kept unless you change that. Stray-point removal is off unless you turn it on. See [Exporting settings](help:settings-exporting).

## Opening them

See [Bringing exports into Vectorworks](help:vectorworks-import).
