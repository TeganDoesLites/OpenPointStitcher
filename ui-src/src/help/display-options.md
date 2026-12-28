# Display options

Everything here changes only what you see. Nothing about the scans or the exports changes. The switches are in the View menu, where a letter after an item is its keyboard shortcut. The sliders are under **Display**, at the top left of the view; **Point size** is in the View menu too.

Your choices are kept for every project, also after a page refresh or a restart. Compare, Show as imported and the heatmap always start switched off. To go back to how everything first was, use [Reset to defaults](help:settings-appearance).

## Scans

| option | what it does |
|---|---|
| **True colour** (T) | On: each point in the colour the phone recorded. Off: each scan in its own flat colour, so you can tell the scans apart. |
| **Colour scans by layer** | With True colour off, each scan draws in its layer's colour instead of its own, so you can tell the floors apart. Scans in no layer keep their own colour. |
| **Glow where scans agree** (G) | Overlapping points add their light together, so where scans lie on top of each other the view glows brighter. Off by default, because many scans in one place wash out to white. |
| **Depth cue** | Points farther from you fade, so near and far are easier to tell apart in an angled view. With the glow on, heavily overlapped points still add up to white, so turn the glow off to see the fade fully. |

## The Display panel

Press **Display** at the top left of the view to open or fold it. The tool remembers which.

| slider | what it does |
|---|---|
| **Opacity (everything)** | How see-through the points draw, for every scan at once. |
| **Point size** | How big each point draws on screen; the selected scan draws a little bigger. |
| **Brightness outside the clip slice** | With slicing on, points outside the slice are hidden (0%). Raise this to show them dimly, as a ghost of the rest of the building. |

The tool has twelve scan colours and starts again after the twelfth. A scan's own flat colour can be changed with the colour square in the Selected panel. It is for display only; exports always keep the real captured colour.

## Overlays

| option | what it does |
|---|---|
| **Detected walls** (W) | The walls the tool found in the selected scan: the ones you correct in review and that alignment and the drawings use. On by default. |
| **... on every scan** | Every scan's walls, not only the selected scan's. |
| **Floors and ceilings** | Outlines every floor and ceiling piece found in the selected scan, with its height: several floor levels, flat, lowered and sloped ceiling sections. Blue is floor, orange is ceiling, grey is a counter, table or step. Worked out from every point of the scan the first time you turn it on. |
| **... on every scan** | The same, for every scan. |
| **Named landmarks** | The features you named in review, with a dashed line between the same name in different scans. On by default. |
| **Links between scans** (K) | A line between each pair of scans a run matched, coloured by how well they matched. On by default. |
| **Bounding boxes** | A faint box around each scan you can see. |
| **1 m grid** | Lines one metre apart on the floor plane. On by default. **Grid brightness**, in the Display panel, sets how bright it draws. |
| **Origin marker** | Short red, green and blue lines at the layout's zero point, along X, Y and height. On by default. |

Press **I** to cycle the anchor and exclusion markers between every scan's, only the selected scan's, and none.

## Quality and snapping

The rest of the View menu (Compare, Show as imported, Deviation heatmap, Live fit while dragging, Magnetic wall snapping) is about checking and placing. See [Checking a layout by eye](help:checking-by-eye) and [Wall snapping and live fit](help:wall-snapping).

## Colours and text size

The colours of the panels and menus, and the size of the text, are under Appearance in Settings. See [Appearance settings](help:settings-appearance).
