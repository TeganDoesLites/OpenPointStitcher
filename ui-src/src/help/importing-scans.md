# Importing scans

Each scan is copied into the project's own folder. Your own files are never changed, moved or renamed.

## Into a new project

A new project opens the import window straight away.

## Into the open project

Use **Import scans** in the File menu.

## Adding the files

1. **Drop .pts files** anywhere on the import window, or press **choose files...** and pick them. Each file shows a line with its size and progress, then how many points it holds.
2. **Or tick scans in the list** under "Or pick from the scans folder the tool was started with". For a new project every scan there starts ticked; adding to an open project starts with nothing ticked.
3. Press **Import selected & open** (new project) or **Import selected & reload the project** (open project). While files are still being sent the button says so and waits.

## A scan with the same name

If a file with the same name is already in the project, its line offers **Keep both** (the new one is saved under a suggested new name) or **Skip it** (the one already there is kept). A ticked scan from the folder that is already in the project is skipped and named.

## Previews

After import, each scan gets a preview built: a lighter copy for drawing on screen, levelled to its floor, with its walls and floor levels found. Its row in the scan list says **building preview...** until it is ready, and **preview failed** (hover for why) if it could not be built. Only the preview is lighter: runs and exports always use every point.

**Rebuild previews** in the File menu reloads the workspace and builds again only the previews of scans that were added or changed, or that failed. Previews already built are kept as they are, so a change to a Preparing scans setting does not reach them this way; see [Preparing scans settings](help:settings-preparing).

## Taking a scan out

See [Removing and putting back a scan](help:removing-scans).
