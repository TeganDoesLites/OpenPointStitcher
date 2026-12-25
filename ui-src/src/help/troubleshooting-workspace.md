# Workspace and Docker problems

## "failed to connect to the docker API ... dockerDesktopLinuxEngine"

Docker Desktop is not running. Start it, wait until it says it is running, and try again.

## The workspace does not open at http://localhost:8080

- Another program may already use port 8080: check `.\stitch.ps1 workspace-logs`. Stop the other program, or stop an older workspace with `.\stitch.ps1 workspace-stop`.
- The workspace only listens on your own computer. Another computer on your network cannot reach it, by design.

## "No scans folder at ..."

The launcher refuses to start rather than let Docker create an empty folder that looks like your scans vanished. Create the folder, or point `SCANS` at the right one in `.env`.

## Runs stop or the computer crawls on big venues

Docker Desktop gives its Linux side half your memory by default. Raise it in the file `%UserProfile%\.wslconfig`: under a line `[wsl2]`, add a line such as `memory=24GB`. Then run `wsl --shutdown` and start Docker Desktop again. Lowering **CPU threads** in Settings, Resources, leaves the processor free for other programs.

## The graphics card is not used, or "could not select device driver"

No NVIDIA card, or no NVIDIA support in Docker. Set `OPENPOINT_NO_GPU=1` and everything runs on the processor, with the same results. `.\stitch.ps1 gpu-info` reports what the tool can see. The status bar shows **GPU: none** with the reason on hover. A GTX 10-series card or older is not supported by the graphics build; the tool runs on the processor instead.

## The container exits at once with "no such file or directory"

A Windows checkout changed a script's line endings. Rebuild with `.\stitch.ps1 build`.

## "The server has been rebuilt since this page loaded"

The workspace was updated while the page was open. Reload the page to pick it up.

## A preview failed

The scan's row says **preview failed**; hover it for why. Fix the file if needed, then use **Rebuild previews** in the File menu.

## A run seems stuck

See [While a run works](help:during-a-run).
