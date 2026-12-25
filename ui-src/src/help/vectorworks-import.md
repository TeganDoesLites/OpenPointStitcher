# Bringing exports into Vectorworks

Every export is in metres. The files are in the project's exports folder. Menu names below are from Vectorworks' own help; check your version if one differs.

## Merged points (.pts)

Use **File > Import > Import Point Cloud**.

## Plan view and 3D drawing (DXF)

1. Use **File > Import > Import DXF/DWG or DWF**.
2. Vectorworks' help says DXF layers correspond more closely to Vectorworks classes than to layers, and are normally imported as classes. Each layer in the file (WALLS, CLUTTER_LOW, OPENINGS and so on) then becomes a class you can show or hide.
3. **Units:** the file does not state its units (it is in metres), so check the import dialog uses metres: the setting for files without units, or set the units yourself.
4. If you choose to import visible layers only, OPENINGS_UNSURE is left out, because it is switched off in the file.

For a DWG, import this DXF into Vectorworks and export DWG from there.

## Surfaces (OBJ)

1. Use **File > Import > Import OBJ (3D only)**.
2. An OBJ file does not say its units, so set **Model Space Units** to metres.

Height is up in the file, as in Vectorworks.

## Colour pictures

Use **File > Import > Import Image File(s)**. Each plan picture has a world file (.pgw) beside it that places it in metres. If your Vectorworks places it from the world file, it lands under the plan; otherwise snap it onto the frame on the UNDERLAY layer, which the picture fills exactly, corner to corner.

## Reducing points

Exports are lossless on purpose: every point and colour. Any thinning or cleanup is yours to do in Vectorworks, where you can see what is being thrown away.
