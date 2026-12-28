# OpenPointStitcher

**Version 0.73.2** · [what changed](CHANGELOG.md) · [coming next](#coming-next)

**Turn a pile of room-by-room LiDAR scans into one accurate model of a building, and into drawings.**

![A small theatre in the workspace: 14 phone scans lined up into one model, in full colour](docs/images/hero.webp)

Made for lighting designers who survey venues. Works for any indoor scans from an iPhone, iPad or similar.

- **Works offline.** Your scans never leave your computer.
- **Keeps every point.** Full resolution in, full colour out.
- **You stay in charge.** It fine-tunes where you put each scan, and never moves one into the wrong room.

## How it works

```mermaid
flowchart LR
    A["Import<br/>your scans"] --> B["Clean up<br/>people and clutter"]
    B --> C["Place<br/>roughly, by hand"]
    C --> D["Run<br/>finds the exact fit"]
    D --> E{"Happy<br/>with it?"}
    E -- "no: fix and run again" --> C
    E -- "yes" --> F["Export<br/>points, plan, 3D"]
```

| 1. Scans arrive loose | 2. Lined up into one building |
|---|---|
| ![Fourteen separate scans laid out in a grid, each in its own colour](docs/images/before.webp) | ![The same scans fitted together into one floor plan](docs/images/after.webp) |

| 3. Clean up any scan | 4. Export a drawing |
|---|---|
| ![One scan open in the clean-up view, with box, lasso and brush tools above it](docs/images/clean-up.webp) | ![The exported plan: walls drawn as lines](docs/images/plan.webp) |

## What you can do

| step | what it gives you |
|---|---|
| **Place** | Drag, spin and lift scans in plan, side and angled views |
| **Align** | One button fits walls, floors, ceilings and corners |
| **Check** | Enter tape measurements and see how close the model is |
| **Layers** | Keep each floor of a building separate, then line the floors up |
| **Export** | Merged points (`.pts`, `.ply`, `.pcd`, `.xyz`), plan and 3D drawings (`.dxf`), surfaces (`.obj`) |

[Every feature, in detail](docs/features.md)

## Get started

You need [Docker](https://www.docker.com/products/docker-desktop/) on Windows 11 or Linux, and 16 GB of memory (32 GB
for a full venue). An NVIDIA RTX card makes it faster but is optional.

**Windows**

```powershell
git clone https://github.com/TeganDoesLites/OpenPointStitcher.git
cd OpenPointStitcher
.\stitch.ps1 build
.\stitch.ps1 workspace
```

**Linux**

```bash
git clone https://github.com/TeganDoesLites/OpenPointStitcher.git
cd OpenPointStitcher
./stitch.sh build
./stitch.sh workspace
```

Then open <http://localhost:8080>, create a project and import your scans. It reads `.pts` files, which most LiDAR
apps can export.

<details>
<summary><b>All commands</b></summary>

On Linux, use `./stitch.sh` in place of `.\stitch.ps1`.

| to do this | run |
|---|---|
| stop the workspace | `.\stitch.ps1 workspace-stop` |
| get the newest version | `.\stitch.ps1 update` |
| uninstall | `.\uninstall.ps1` |
| look at the scans in `scans/` | `.\stitch.ps1 inspect` |
| align and merge without the browser | `.\stitch.ps1 stitch` |
| merge a saved placement as it is | `.\stitch.ps1 place-merge` |
| check a project against its tape measurements | `.\stitch.ps1 accuracy "My Project"` |
| check the graphics card | `.\stitch.ps1 gpu-info` |
| see which trained models are used | `.\stitch.ps1 ml-status` |

</details>

## More help

| page | for |
|---|---|
| **Help** menu in the workspace | step by step, on every screen |
| [Scanning tips](FIELD_GUIDE.md) | capturing scans that fit together well |
| [When something goes wrong](FAILURE_MODES.md) | bad fits, Docker and memory problems |
| [Install, folders and commands](docs/install-and-commands.md) | Docker Compose, options, uninstalling |
| [How it works](docs/how-it-works.md) | the full pipeline and the trained models |
| [Developing](docs/development.md) | tests, code layout, contributing |

## License

Copyright (C) 2026 the OpenPointStitcher authors. Free software under the [GNU AGPL v3.0](LICENSE), with no warranty:
if you run a modified version as a service, you must offer its source. Commercial licenses may be available from the
maintainer. Third-party parts are listed in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

## Coming next

Nothing is waiting for a release right now.
