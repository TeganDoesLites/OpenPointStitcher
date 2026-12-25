# Colour pictures to trace over

With **Colour pictures of the scans with the plan view** on (Settings, Exporting, on by default), the plan export also writes soft colour pictures of the scans, next to the plan DXF in the project's exports folder.

Points are spread into each other like a blurry photograph, so colour, doors, windows and furniture are easy to see. They are blurry on purpose: they are a reference to draw from, not a measurement source. Draw from the DXF lines and your site measurements.

## From above

- **..._underlay_floor.png** shows the floor and what stands on it.
- **..._underlay_all.png** shows everything up to the height you choose.

Each comes with a world file (**.pgw**, same name) that places it in metres on the plan. The plan DXF also has an **UNDERLAY** layer with a frame the pictures fill exactly, corner to corner, so you can snap an imported picture onto it.

## Walls

One picture per wall face the scans saw, in the **..._walls** folder, never one made up for a side nobody scanned. **..._walls.obj** holds each as a flat picture in its place in 3D (metres, height up), and **..._walls.json** lists each picture's corners.

## Settings

All under Exporting in Settings:

| setting | what it does |
|---|---|
| **Picture detail** | Pixels per metre: 50, 100 (the default, one pixel is 1 cm) or 200. Double it and the files are four times bigger. A very large venue gets a coarser pixel on its own; the world file and the frame always match. |
| **Blur** | How far each point is spread: 1, 2 (default), 4 or 8 cm. Where points are far apart the tool spreads them further on its own, up to eight times this. A patch with no points stays open. |
| **Leave out everything higher than** | For the picture from above that shows everything: 1.5, 2 (default), 2.5 or 3 m above each scan's floor, or nothing (keep the ceiling), so the ceiling does not cover the room. |
| **Leave unscanned patches see-through** | On (default): gaps are see-through. Off: they are white, for a program that does not show see-through pictures. |

To bring the pictures into Vectorworks, see [Bringing exports into Vectorworks](help:vectorworks-import).
