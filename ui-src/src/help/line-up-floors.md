# Line up floors

**Line up floors**, under the scan list once a project has layers, lines the layers up with each other. Each layer is turned and shifted as one piece, so its scans never move against each other, until its full-height walls sit over the walls of the layers already placed.

## How to use it

1. Place each floor roughly over the others: the search only looks within about a metre and a few degrees of where you put it.
2. Press **Line up floors**.
3. A window shows how each layer would turn and shift, and why any layer is left where it is.
4. Press **Preview** to see the move on the views, with a bar to **Apply** it or **Put back**. Or press **Apply** straight away, or **Cancel**.

Nothing moves until you press Apply, and Ctrl+Z undoes it. Each check is saved as a report in the project's reports folder.

## What it does

- The layer holding the reference scan (or a locked scan) stays put. The others follow one at a time, the one sharing the most wall with those already placed first.
- Only walls that stand over each other count, so a smaller upper floor, a porch or a balcony still lines up on the walls it shares.
- The search stays close to where you put each layer: within about a metre and a few degrees, never turned round.
- Links drawn between a scan on each layer, and site measurements taken across two layers, count as well.
- Heights stay as you set them unless a link across two layers says otherwise. The window shows each layer's floor-to-ceiling height and the floor-to-floor height to the layer below.
- Outside walls are often thicker on one floor than another, so the inside faces do not sit exactly over each other. That difference is measured with the move and shown, never assumed to be zero.

## When a layer is left where it is

A layer is left alone, with the reason, when:

- too little wall agrees
- the walls agree in only one direction
- two positions fit about equally well
- only one scan of the layers already placed shares walls with it, so nothing can check it
- the best fit moves it no more than the walls can tell
