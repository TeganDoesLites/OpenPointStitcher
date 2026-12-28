# Install, folders and commands

[Back to the README](../README.md)

## Supported scans

Today: `.pts` text point clouds (`X Y Z [I] [R G B]`, one point per line). Most LiDAR apps and scanner software
can export this, including Vectorworks Nomad. Support for PLY, E57 and LAS/LAZ input is planned.

Scans are expected to be gravity-levelled, which every phone and tablet LiDAR app does. That lets alignment work
with 4 degrees of freedom (position plus turn) instead of 6, which is a big part of why it is reliable.

## Requirements

- Docker: Docker Desktop on Windows 11, or Docker Engine on Linux (macOS is untested)
- 16 GB of RAM or more; 32 GB is comfortable for a full venue
- Optional: an NVIDIA RTX 20-series or newer GPU with a current driver. Older cards (GTX 10-series and earlier)
  are not supported by the GPU build and the tool runs on the CPU instead.

## Quick start

The launchers (`stitch.ps1` on Windows, `stitch.sh` on Linux) build the image, check your folders and mount them.
Docker Compose runs the same image if you prefer it; set your folders in a `.env` file first (copy `.env.example`).

| step | Windows launcher | Linux launcher | Docker Compose |
|---|---|---|---|
| get the code | `git clone https://github.com/TeganDoesLites/OpenPointStitcher.git` | same | same |
| build | `.\stitch.ps1 build` | `./stitch.sh build` | `docker compose build` |
| open the workspace | `.\stitch.ps1 workspace` | `./stitch.sh workspace` | `docker compose up workspace` |
| stop the workspace | `.\stitch.ps1 workspace-stop` | `./stitch.sh workspace-stop` | `docker compose down` |
| stitch from the command line | `.\stitch.ps1 stitch` | `./stitch.sh stitch` | `docker compose run --rm stitcher stitch` |
| GPU check | `.\stitch.ps1 gpu-info` | `./stitch.sh gpu-info` | `docker compose run --rm gpu gpu-info` |
| update to the newest version | `.\stitch.ps1 update` | `./stitch.sh update` | `git pull`, then `docker compose up --build workspace` |
| uninstall | `.\uninstall.ps1` | `./uninstall.sh` | (use the script) |
| rebuild the interface after editing `ui-src/` | `.\stitch.ps1 ui` | `./stitch.sh ui` | (use a launcher) |

The workspace was called the "bench" before 0.70.0. `stitch.ps1 bench`, `bench-stop`, `bench-logs` and `bench-update` still work for one release: they print a warning and run the renamed command.

Then open <http://localhost:8080>, create a project and import your scans. The workspace only listens on your own
machine, never your network.

No NVIDIA card, or no NVIDIA container support? Set `OPENPOINT_NO_GPU=1` before running the script and
everything runs on the CPU.

On Windows, Docker Desktop gives its Linux VM half your RAM by default. For large venues raise it in
`%UserProfile%\.wslconfig`:

```ini
[wsl2]
memory=24GB
```

## Uninstalling

Run `.\uninstall.ps1` on Windows or `./uninstall.sh` on Linux, with Docker running. It asks one question at a time, and
pressing Enter always means no.

- **The container** is what it offers to remove first. Your projects and scans are ordinary folders, so they stay.
- **The images** (the built program, several GB) are a separate question.
- **Your project and scan files** are deleted only if you type `delete my files`. Folders kept somewhere else with
  `SCANS`, `PROJECTS` or `OUT` are never touched.
- **Docker** is kept. On Windows it is uninstalled only if you type `remove docker`; on Linux the script never does it.

## Folders

| folder | what it holds |
|---|---|
| `scans/` | where you drop scans to import (read only to the tool) |
| `projects/` | one folder per project: its copy of the scans, placement, backups and exports |
| `out/` | output of the command-line tools |

None of these are tracked by git. Set `SCANS`, `PROJECTS` or `OUT` to use other locations.

To take a scan out of a project, right-click it in the workspace and choose **Remove from project**. Nothing is
deleted: its file moves from the project's `scans-raw/` folder to `removed-scans/`, next to a small `.json` note of
everything the placement said about it (its position, anchors, exclusions, landmarks, measurements). The placement is
saved as a version first, as with any save. File > Import scans lists removed scans with a **Put back** button that
brings the file and all of that back. Removing the last scan closes the project and opens the import pane. Removing
and putting back both wait until a running job has finished.

## Sample data

A sample project (a wedding venue, 14 scans) will be published as a separate download on the
[Releases](https://github.com/TeganDoesLites/OpenPointStitcher/releases) page, with its SHA-256 checksum. Unzip it into `scans/` and import it from the workspace.
The tool itself never downloads anything.

## Command line

Everything the workspace does is also available without the browser:

```powershell
.\stitch.ps1 inspect                    # load every scan in scans/ and print its stats
.\stitch.ps1 stitch                     # align and merge scans/ into out/merged.pts with a report
.\stitch.ps1 place-merge                # merge using a saved placement, no alignment
.\stitch.ps1 gpu-info                   # what this machine's GPU can do for the tool
```

`stitch.sh` takes the same commands on Linux.

Useful `stitch` options (all off or at their defaults unless given): `--voxel-size`, `--min-fitness`, `--max-rmse`,
`--keypoints` (also try wall-corner keypoints with a robust 4-degree-of-freedom solver, for pairs that share little
surface), `--grid-align` (also compare point-density boxes of the two scans band by band at every turn, then finer
boxes where they agree), `--landmarks`. Both experimental aligners are also checkboxes in the workspace's Settings (Aligning).
`--pairs-per-scan K` (default 4): before the slow pair-by-pair matching, every pair gets a quick density-box score,
and only each scan's K best partners are matched, plus any pair needed to keep every scan joined up. `0` matches
every pair, as before. In the workspace this is the Settings slider "Pairs per scan to try" (Aligning), saved with the
project.
FAILURE_MODES.md has a tuning table and Docker troubleshooting.
