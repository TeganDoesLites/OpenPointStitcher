# Choosing a run

Press **Run** at the top right. The large button at the top of the window is the usual choice; the rest are under it. Exports have their own **Export** button. Alignment runs, exports and the wall check save your placement first.

## Aligning

| run | what it does |
|---|---|
| **Run from my alignment** (the large button) | Starts from where you put each scan and fine-tunes from there. **The usual choice.** |
| **Run from my alignment, using my anchors too** | The same, and the anchors you drew must line up as well. A second pass applies your anchors on top, so a scan an anchor names can be corrected even if the geometry search left it alone. |
| **Align from my anchors only** | Moves scans so the anchors you drew line up. Nothing else is used. |
| **Automatic align** | Ignores where you put the scans and solves from their own walls, floors and corners. The slowest. |
| **Suggest tilt and height** | Matches floors and ceilings between scans and suggests small tilt and height fixes for you to accept or not. See [Height and tilt](help:height-and-tilt). |

## Exporting

Press **Export**, beside Run.

| run | what it does |
|---|---|
| **Export merged points (.pts)** | Every placed scan in one point file, full resolution and full colour. |
| **Export plan view (DXF)** | Cuts the placed scans and draws the outlines as a DXF in metres, with doors, windows and walls seen from one side marked. |
| **Export floors, ceilings and walls in 3D (DXF)** | Every floor, ceiling piece (flat, lowered or sloped) and wall as a 3D plane in metres, drawn once where scans overlap. |
| **Export surfaces (OBJ): low / mid** | Every flat surface the scans saw as flat polygons in metres, in two levels of detail. |

See [What you can export](help:exporting-overview). Once the project has layers, **Exports draw** at the top of the Export window picks every layer or just one.

## Checking and undoing

| run | what it does |
|---|---|
| **Check wall thickness (inches)** | Measures how thick each wall reads where several scans saw it. See [Check wall thickness](help:wall-thickness). |
| **Put everything back where I placed it** | Every scan returns to your own placement, undoing what runs moved. |

## Which settings a run uses

Runs read the Resources and Aligning settings when they start. While a run works, the Resources settings are greyed out so they visibly cannot change mid-run. See [Aligning settings](help:settings-aligning).

## One run at a time

Only one job runs at once. While it works, scans cannot be moved. See [While a run works](help:during-a-run).
