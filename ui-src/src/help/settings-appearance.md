# Settings: Appearance

Colours, the two switches below them and text size are the same for every project. The slicing settings are saved with the project.

## Colours (theme)

Changes the colours of the panels and menus around the point cloud: Synthwave (the default), Dark (graphite and blue), Light or Solarized dark. The point view itself stays dark in every theme so points read the same regardless. See also [Colours and accessibility](help:colours-and-accessibility).

## Higher contrast

Stronger borders and dividing lines, and brighter small grey text, in any colour theme.

## Colour-blind mode

Good, warning and problem colours that stay apart for red-green and blue-yellow colour blindness, in the panels and on the view, with line styles as well as colours on the view. Scan colours and exports do not change. See [Colours and accessibility](help:colours-and-accessibility).

## Interface text size

Small, Normal, Large or Extra large. Applies to everything around the view: menus, buttons, both side panels, the bottom tabs, the status bar and the windows. The view itself keeps its size.

## Thinnest slice

How close the two ends of an X, Y or Z slice bar may come: 0.5, 1, 2, **5 cm (default)**, 10 or 20 cm. However thin the slice, the bar stays long enough to grab. It only changes what you see. See [Slicing with X, Y and Z](help:slicing).

## Arrow keys move the slice by

With a slice bar clicked, each press of an arrow key moves the whole slice, keeping its thickness. By default it moves by **its own thickness**, so a 5 cm slice steps 5 cm at a time and every step shows fresh points with none missed and none repeated. Or pick a fixed 1, 5 or 10 cm. Shift with an arrow always moves 1 cm.

## Where your preferences are kept

Colours, text size, units, the View menu's switches, the Display sliders, the Move step sizes, and the panel and window sizes are kept in one file, **preferences.json**, in the hidden **.openpointstitcher** folder beside your projects. They stay after a page refresh, a restart or an update, and are the same in every browser on this computer. The first time, the settings your browser already held are carried over.

## The two buttons under every tab

- **Use these settings for new projects:** every project you create from now on starts with this project's settings for resources, preparing scans, aligning, exporting, saved versions and slicing. Projects you already have keep their own.
- **Reset to defaults:** puts everything in the list above back to how it first was, and new projects back to the built-in settings. It asks first. This project's own run and export settings, scans and layout do not change.
