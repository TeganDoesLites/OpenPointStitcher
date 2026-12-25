# The command line

Everything the workspace does is also available without the browser, from PowerShell in the tool's folder. On Linux use `./stitch.sh` with the same commands.

| command | what it does |
|---|---|
| `.\stitch.ps1 build` | Builds the tool |
| `.\stitch.ps1 workspace` | Starts the workspace at http://localhost:8080 |
| `.\stitch.ps1 workspace-stop` | Stops it |
| `.\stitch.ps1 workspace-logs` | Shows its log |
| `.\stitch.ps1 update` | Gets the newest version from GitHub, then rebuilds and restarts the workspace |
| `.\uninstall.ps1` | Removes the tool's container; asks before anything else |
| `.\stitch.ps1 inspect` | Loads every scan in the scans folder and prints its stats; changes nothing |
| `.\stitch.ps1 stitch` | Aligns and merges the scans folder into the out folder, with a report |
| `.\stitch.ps1 place-merge` | Merges using a saved placement, no alignment |
| `.\stitch.ps1 accuracy "My Project"` | Checks a project's layout against its site measurements |
| `.\stitch.ps1 gpu-info` | What this computer's graphics card can do for the tool |

The command line's `stitch` can also write the merged file as .ply, .pcd or .xyz (.xyz carries no colour). Its options `--keypoints` and `--grid-align` match the experimental switches in [Aligning settings](help:settings-aligning).

Command-line output goes to the `out` folder beside the tool.
