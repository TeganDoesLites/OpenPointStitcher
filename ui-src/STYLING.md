# Changing how the workspace looks

Everything visual is in `ui-src/src/`. Edit, then rebuild the page:

```powershell
.\stitch.ps1 ui        # Windows
./stitch.sh ui         # Linux / macOS
```

It builds in a Node container (no Node install needed), then writes the result into `workspace.html`. To see it,
reload a workspace started with `.\stitch.ps1 workspace -Dev`; a normal workspace needs `.\stitch.ps1 workspace-update`.
The command never restarts a running workspace by itself.

## Which file

| To change | Edit |
|---|---|
| A colour, in one theme or all | `src/theme.js`, `LOOKS` (the list at the top says what each colour is used for) |
| Add a colour theme | `src/theme.js`: copy one block in `LOOKS`, give it a new key and label |
| A font | `src/theme.js`, `FONTS` (and `FONT_FILES` plus the file in `fonts/` for a new font) |
| Text size, gaps between panels, padding, corner rounding | `src/theme.js`, `SIZES` |
| Higher contrast strength, colour-blind colours | `src/theme.js`, `CONTRAST` and `COLOUR_BLIND` |
| Panel layout, top bar, sidebars, grab bars | `src/styles/layout.css` |
| Scan list, readouts on the view, review bar, view cube, small windows | `src/styles/workspace.css` |
| Start screen | `src/styles/start.css` |
| Mantine's buttons, menus, windows, Help window | `src/styles/mantine.css` |

The CSS files are plain CSS with a short header on each block. They use the theme's variables (`var(--accent)`,
`var(--gap)` ...), so a colour is defined once, in `theme.js`. Mantine's own styles sit in a CSS layer, so any rule in
these files overrides them without `!important`; Mantine parts have fixed class names such as `.mantine-Button-root`
(each component's "Styles API" section at mantine.dev lists them).

## Examples

- **A colour:** the accent in the Synthwave theme is `LOOKS.synthwave.colors.accent` in `theme.js`. Change it, and
  `accent[5]` in the same block to match (Mantine's buttons use the scale).
- **A font:** set `FONTS.heading` in `theme.js` to another family. For a font file of your own, put it in `fonts/`,
  add a line to `FONT_FILES`, and list it in `THIRD_PARTY_LICENSES.md`.
- **One panel's spacing:** the right sidebar's zone title bars are `.side-zone-head` in `layout.css`; change its
  `padding`. The gap between all panels is `SIZES.gap` in `theme.js`.
