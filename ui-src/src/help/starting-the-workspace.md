# Starting and stopping the workspace

The workspace is the screen you are looking at. It runs inside Docker on your own computer and opens in your web browser.

## Start it

1. Make sure Docker Desktop is running.
2. Open PowerShell in the OpenPointStitcher folder.
3. Run `.\stitch.ps1 workspace` (on Linux, `./stitch.sh workspace`).
4. Open **http://localhost:8080** in your browser.

The first time, build it first with `.\stitch.ps1 build`.

## Stop it

Run `.\stitch.ps1 workspace-stop`. Your projects stay on disk.

## Good to know

- The workspace only listens on your own computer. Another computer on your network cannot reach it, by design.
- It never connects to the internet. Getting a new version is something you do yourself: see [Updating and uninstalling](help:updating-and-uninstalling).
- Your projects live in the `projects` folder beside the tool, one folder per project. Scans you want to import can go in the `scans` folder; the tool only ever reads from it.
- No NVIDIA graphics card? Set `OPENPOINT_NO_GPU=1` before running the script and everything runs on the processor, with the same results.

If the page does not open, see [Workspace and Docker problems](help:troubleshooting-workspace).
