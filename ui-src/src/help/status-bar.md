# The status bar

The thin bar along the bottom of the window. Each part shows only when it has something to say. Nothing floats over the scan: these readouts live here, and notices with buttons sit above the view, which shrinks to make room.

| part | what it shows |
|---|---|
| **Tool** | The tool in use. Any tool but Navigate shows in the accent colour; Escape always goes back to Navigate. Hover for the view's scale, angle and slices. Beside it, what to do next with that tool (for example the Measure tool's steps), and a notice when a run is being cancelled. |
| **Placement** | What the layout is right now: as imported, your placement, after an align, or how many scans an align moved, and **unsaved changes** until the next save. Hover for the time of the last align; click it for the Messages tab. See [Reading the results](help:after-a-run). |
| **Job** | What a running job is doing and how long it has been going. It turns amber and starts with **Stuck?** when the job has made no progress for a long while (Cancel run stops it). Click it to see the job's messages. |
| **Newest message** | Between jobs, the last thing the tool said (a save, an export, a run's summary). Click it to open the **Messages** tab at the bottom. |
| **GPU** | Whether jobs use the graphics card (on or off, from Settings, Resources), the card's name, and **GPU busy** while a job that uses it runs. **GPU: none** means no usable card was found; hover for why. |
| **Measurements** | How the layout reads against your site measurements between two scans: the median difference as placed, the median with each measurement left out of the settle (**LOO**), and how many are within a quarter inch. Click it for the Measurements tab. |
| **Selection** | How many scans are selected, and how many of those are locked. |

## The Measurements colours

- **Green**: within a quarter inch.
- **Amber**: within 15 mm.
- **Red**: more.

It updates as you move scans. Inches or millimetres follow the unit picked in the Measure tool's distance box.

These are the same figures as [Check accuracy](help:check-accuracy).

Hover over an empty part of the bar for the program's version and build. The **?** at the right end of the bar opens this page.
