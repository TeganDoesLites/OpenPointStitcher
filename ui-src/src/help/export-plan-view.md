# Plan view (DXF)

Cuts the placed scans at full resolution and draws the outlines as a DXF in metres, ready to draw a lighting plot over, plus a picture to check it by.

## Choosing the cut

- With the **Z** slice on, the plan is cut through the slice's height band.
- With no Z slice, it is cut 1.0 to 1.6 m above the typical floor. With layers, each layer is cut 1.0 to 1.6 m above its own floor, and the drawing notes each layer's height. See [Layers](help:layers).
- With the **X** or **Y** slice on, the plan is cropped to them.

See [Slicing with X, Y and Z](help:slicing).

## Running it

Press **Export** and pick **Export plan view (DXF)**. It saves the placement first. When it finishes, the messages give how many outlines it drew, the height of the cut, and the paths of the drawing and its picture, plus how many doors and windows it drew and how many wall faces were seen from one side only.

## Layers in the drawing

With **Furniture and clutter on their own layers in the plan** on (Settings, Exporting, the default):

| layer | what is on it |
|---|---|
| **WALLS** | the floor, the ceiling and walls that run floor to ceiling |
| **CLUTTER_LOW**, **CLUTTER_MID**, **CLUTTER_HIGH** | everything else, by height: under 1 m, 1 to 2 m, over 2 m |
| **FLOORS**, **CEILINGS** | floor and ceiling pieces, each labelled with its height |
| **ONE_SIDED** | wall faces no scan saw the back of, with short ticks pointing to the side nobody scanned |
| **OPENINGS** | doors and windows a scan saw through into the space beyond |
| **OPENINGS_UNSURE** | other possible openings; this layer opens switched off |
| **MEASUREMENTS** | your site measurements |
| **NOTES** | a 1 m scale bar and the list of scans |
| **LANDMARKS** | your named landmarks, when that setting is on |
| **UNDERLAY** | a frame the colour pictures fill exactly, when they are written |

Turning the clutter layers off leaves a plan to trace. The tool cannot name objects, so the split is a guess from shape and height: a full-height wardrobe counts as wall, and a patch of wall seen from only one scan may land on a clutter layer.

With the setting off, everything in the cut is on one **PLAN_CUT** layer. Nothing is taken out of the scans or the point export either way.

## Walls seen from one side

A missing line on ONE_SIDED reads as "not scanned", not "no wall".

## Doors and windows

Openings found in the walls are drawn as a jamb at each side (a window also gets two glass lines), labelled with the width and how many scans saw it. Widths are read to about 5 cm and can read narrow where an open door stands in the doorway. Which way a door swings is not known, so no swing is drawn.

An opening goes on OPENINGS only when a scan saw through it. Anything else (nothing seen through it, which is what the shadow behind a wardrobe looks like, or scans that disagree) goes on OPENINGS_UNSURE. Check those on site before you draw them.

## Colour pictures

The plan export can also write soft colour pictures of the scans to trace over. See [Colour pictures to trace over](help:colour-underlays).

To bring the drawing into Vectorworks, see [Bringing exports into Vectorworks](help:vectorworks-import).
