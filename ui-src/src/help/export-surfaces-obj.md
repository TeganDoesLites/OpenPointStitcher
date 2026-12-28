# Surfaces as flat polygons (OBJ)

Finds every flat surface the placed scans saw (walls, floors, ceilings and the faces of furniture) and writes each one as a flat polygon in metres, in the same place as the plan view.

## Running it

Press **Export** and pick **Export surfaces (OBJ): low / mid**. It saves the placement first. The messages give how many polygons each level has, how many stray points were left out, and the paths.

## What you get

Two files from the same surfaces:

- **surfaces-..._low.obj** keeps the big surfaces with simple outlines.
- **surfaces-..._mid.obj** keeps every surface bigger than about 20 by 20 cm, with finer outlines.

Each polygon has the average colour of its points (similar colours share one material in the **.mtl** file). Each level also comes as a DXF of 3D faces on WALLS, FLOORS, CEILINGS and OBJECTS layers, and a picture to check it by. **surfaces-....json** lists every polygon with its layer, area, how flat its points are and which scans saw it.

## What it does not do

- Stray points are left out, nothing is sealed shut, and nothing is made up: where the scans have no points (a doorway, a window, the floor under a sofa) the polygon has a gap.
- A wall seen from one side is one polygon facing that side.
- Where two surfaces meet, each stops at the other, so no polygon passes through another.
- Curved things (a sofa, a plant) come out as a few flat faces or not at all: use the merged point export for those.

This export always takes every scan, whatever **Exports draw** says.

To bring it into Vectorworks, see [Bringing exports into Vectorworks](help:vectorworks-import).
