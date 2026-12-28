# Slicing with X, Y and Z

Press **Clip** and three slice bars appear on the edges of the view: **X** along the bottom, **Y** on the left and **Z** (height) on the right. Each keeps only the points between its two ends, so you can cut a thin slice and look through the building one slice at a time, like a CT scan.

## Turning slicing on

- The **Clip** button (or **V**) shows the slice bars, and turns slicing on and off for every direction you have ticked, in any view.
- Tick the **X**, **Y** or **Z** box beside a bar to slice along that direction. The keys **X**, **Y** and **Z** do the same, and turn Clip on if it is off.

## Moving and sizing the slice

- **Drag the middle of the bar** to move the slice. The view cuts as you drag.
- **Drag either end** to move just that end. The other end stays where it is, so you can close in on one wall, floor or ceiling at a time.
- **Click the bar and use the arrow keys** to step the whole slice along, keeping its thickness. **Shift with an arrow** always moves 1 cm.

However thin the slice, both ends and the middle stay separate and easy to grab. The bright part of the bar shows the slice's true thickness, and the ends can never pass each other. The readout beside the bar gives both ends in metres.

How thin a slice can go (down to 0.5 cm) and how far an arrow key moves it are set under Appearance in Settings. See [Appearance settings](help:settings-appearance).

## Points outside the slice

They are hidden by default. To see them dimly, raise **Brightness outside the clip slice** under **Display**, at the top left of the view.

## Slicing also chooses the plan cut

When you export the plan view, the Z slice, if it is on, is the height band the plan is cut at, and the X and Y slices crop it. With no Z slice the cut is 1.0 to 1.6 m above the typical floor (above each layer's own floor, when there are layers). See [Plan view (DXF)](help:export-plan-view).

Slicing only changes what you see and what the plan export cuts. Nothing is saved into the scans.
