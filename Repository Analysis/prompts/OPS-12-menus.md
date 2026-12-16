# OPS-12 Menus: clear groups, one name per thing, shortcuts shown (5 pts)

Findings C1, C2, C3, C4, C7. Branch `feat/OPS-12-menus`. UI only, but every element id the page script binds to must
keep working (`placement_bench.html` finds menu items by id and clicks some from code; popovers stay mounted).

## Now (`ui-src/src/MenuBar.jsx`)

- File: Rebuild previews, Save, Restore backup, Export merged .pts, Import scans, Switch project, Check wall thickness,
  Export plan DXF, Export 3D DXF.
- Edit: Undo/Redo, Clear all anchors, Review and clean up scan, Select all, Deselect the rest, Hide/show, Lock/unlock,
  Review held-back moves, Reset selected, Remove selected from view.
- View: Plan/Iso/Side, a long Display list, and a dead "Mouse snapping / magnetism (reserved for later)".
- The same thing is called "anchors" and "links".

## Target structure (adjust if the code shows a better fit; explain any change)

- **File:** New/Switch project…, Import scans…, Save placement (Ctrl+S), Restore a backup…, Rebuild previews.
- **Edit:** Undo, Redo, Select all, Deselect the rest, Hide/show selected, Lock/unlock selected, Reset selected to my
  placement, Remove selected from view.
- **Scan:** Review and clean up scan…, Clear all links (one term: pick "link" or "anchor", use it everywhere, including
  Settings and help).
- **Measure:** Measure tool (M), Settle to measurements, Show measurements list, Check wall thickness.
- **Run:** Run… (opens RunModal), Review held-back moves…, Cancel run.
- **Export:** Merged .pts, Plan view DXF, Floors/ceilings/walls 3D DXF.
- **View:** Views, then Display grouped as *Scans* (colour, opacity, point size, depth cue), *Overlays* (walls, floors,
  landmarks, links, boxes, grid, origin), *Quality* (compare, as imported, heatmap, live fit), *Snapping* (magnetic wall
  snapping). Delete `cbMouseAssist` and every reference to it (grep the bench and tests).
- Settings and Help stay as buttons.

## Also

- Show the shortcut at the right of each menu item (find the real bindings in `placement_bench.html` keydown handlers;
  don't invent any).
- Fix the "Rebuild previews" tooltip to say what it does.
- Fix the header comment (Display isn't a modal).
- Modern feel within Mantine: consistent icons (Tabler icons are already in Mantine's ecosystem, so check
  `package.json` before adding anything), section dividers, 13 px text, menu width that fits the longest label without
  wrapping.

## Tests

`tests/test_browser_bench.py` drives menus by id. Update any tests that open a moved item, and add one that every menu
item id the page script references exists in the DOM.

## Acceptance

Screenshots before/after in the PR; `qa-quick` passes; README menu references updated; help updated for moved items.
