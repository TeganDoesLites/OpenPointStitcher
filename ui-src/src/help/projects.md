# Projects

A project is one venue: its own copy of the scans, where every scan is placed, its backups, reports and exports, all in one folder under `projects`.

## The start screen

When no project is open you see the start screen.

- **Continue with "..."** opens the project you used last.
- **Open an existing project** lists every project with a small picture of it. Click one to open it.
- **Start a new project** asks for a name, then opens the import window so you can add scans.
- **Import existing work** appears only when the tool finds a saved placement from before projects existed. It makes a new project from it and every scan in the scans folder; your originals are untouched either way.
- **Recent projects** lists your projects with how many scans each has and when it was last opened. Click a row to open it.
- The version is at the bottom left, with the date and time this copy was built. The time is always UTC, not your local time.
- **Title style**, at the bottom of the panel, changes the colours of the neon title. It is remembered on this computer.

The New project, Open and Import windows close with Escape or Cancel.

## Project names

A name must start with a letter or a digit and can hold letters, digits, spaces, `-` and `_`, up to 64 characters. It becomes the project's folder name.

## Switching projects

Use the File menu to start a new project or open another one. Nothing in the open project is lost; it is all on disk. Save placement first if the status bar says there are unsaved changes.

If a run is still working in another project, opening a project asks first: **Keep waiting**, or **Stop it and open**. Stopping keeps the pairs already finished in the run report and does not change that project's placement.

## What is in a project folder

| folder or file | what it holds |
|---|---|
| `scans-raw` | the project's own copy of each imported scan |
| `placement.json` | where every scan is, plus anchors, exclusions, layers, landmarks, measurements and settings |
| `backups` | a copy of the layout before every save |
| `reports` | the report of each run and check |
| `exports` | everything you export, each file with the date and time in its name |
| `removed-scans` | scans you took out of the project, ready to put back |

See [Importing scans](help:importing-scans) and [Saving, undo and saved versions](help:saving-and-backups).
