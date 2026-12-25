# Settings: Resources

Open the Settings window from the Settings menu: **Preferences** opens it at Resources, **Units** at Units, **Import defaults** at Preparing scans and **Export defaults** at Exporting. Its tabs are Resources, Preparing scans, Aligning, Exporting, Saved versions, Appearance and Units. Every setting has a **?** beside it that opens its explanation in Help.

Settings on every tab except Appearance and Units are saved into the project as you change them, so each project keeps its own. Resources settings are greyed out while a job runs.

## CPU threads

Caps how many processor threads any one job (a run, an export, a wall check) may use at once. Lower it if the computer needs to stay usable for something else while a job runs.

## Pairs at once

How many scan pairs an automatic run works on at the same time. Higher finishes sooner but uses more memory and processor at once.

## Use GPU where possible

Turns on the graphics card's fast paths when the card is usable: the repeatable screening pass for **Run from my alignment**, and the faster pipeline for **Automatic align**. Off, everything runs on the processor alone. The line under the switch says plainly whether a usable graphics card was actually found, separately from whether this build of the tool can use one at all.

## ... and double-check its answers carefully (slower)

Only applies to **Run from my alignment** with the GPU on. For each pair of scans, the graphics card tries every starting position at once and keeps the one whose walls, floors and corners agree best.

- **Off (the default):** that is the answer.
- **On:** the card's two best answers are repeated at full detail from the same starting positions, every step, exactly as the processor would do it, and that answer is used instead. Runs take longer.

In testing, the quick answer was just as accurate. Turn it on to compare, or if a venue comes out worse without it. Pairs the card cannot take (no card, or another program has filled it) run on the processor either way.
