# Floors, ceilings and walls in 3D (DXF)

Every floor, ceiling piece (flat, lowered or sloped) and wall of the placed scans as a 3D plane, in one DXF in metres, plus a picture from above to check it by.

## Running it

Press **Export** and pick **Export floors, ceilings and walls in 3D (DXF)**. It saves the placement first.

When it finishes, the messages say how many floors, ceiling pieces (and how many sloped), counter or table tops and walls it found, from how many scans, how closely overlapping scans agree on shared surfaces, and the paths of the drawing and its picture.

## What it contains

- Where several scans saw the same surface it is drawn once, and its label says how closely they agreed.
- The walls are the walls you see and can correct in review. See [Fixing walls in review](help:review-walls).
- With **Named landmarks in the drawings** on, your landmarks are drawn too, on a LANDMARKS layer.

It is saved in the project's exports folder with the date and time in its name. Once the project has layers, **Exports draw** can limit it to one layer.
