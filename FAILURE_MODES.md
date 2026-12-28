# Known limitations

Situations that make alignment harder, how to notice them, and what to do. Your rough placement is the main
defence against most of them: alignment refines it and is never free to overrule it.

## Venue hazards

### Repeating structure: seat rows, columns, bays, truss

A scan of one bay can look exactly like a scan of the next, so a scan aligned one bay off still scores well
locally. This is worse than an obviously wrong answer, because it looks right.

- **Notice it:** the merged cloud looks clean but a known dimension is out by exactly one seat pitch or column
  spacing.
- **Avoid it:** place the scan roughly where it belongs (alignment cannot move it a whole bay away), and get
  something unique in every scan: a door, a distinct piece of equipment, the end of the row.

### Black drape and matte black surfaces

Depth sensors may return fewer points from heavy drape than from hard surfaces.

- **Notice it:** whole wall areas thin or missing from a scan.
- **Avoid it:** include hard, solid surfaces (floor, structure, doors) in every scan.

### Mirrors and glass

Mirrors reflect the scan into a phantom room behind them; glass returns nothing or whatever is beyond it.

- **Notice it:** geometry outside the building, or a room that does not exist.
- **Fix it:** remove those points in review before aligning or exporting.

### Raked seating and sloped floors

Levelling finds the floor, and a raked floor is not level. The levelling tilt limit (Settings, Preparing scans)
stops a steep rake from tipping a whole scan; keep it small for raked houses. A gentle rake sits under any limit, so
a scan standing mostly on it can be told to keep the level the device recorded ("keep the iPhone's level" in its
review bar), or Levelling can be set to Off for the whole project.

- **Notice it:** a scan's suggested tilt is several degrees, its walls lean, and rooms refuse to join.

### Balconies, mezzanines and split levels

A scan with two floor levels has two large horizontal planes, and the wrong one taken as "the floor" puts the scan
a storey out.

- **Notice it:** one scan floating at the wrong height.
- **Fix it:** mark the floor and ceiling in review; height settle then uses the marked heights.

### Long corridors and narrow rooms

In a featureless corridor, sliding a scan along the corridor barely changes how well surfaces agree, so alignment
has little to pull it into place along that axis.

- **Notice it:** corridors come out too long or too short.
- **Avoid it:** capture the corridor's ends and any doors along it; draw links at distinctive features.

## Capture hazards

### No floor in the scan

The tool cannot level the scan from its own points and falls back on the device's levelling, which is usually fine
but loses a check.

### A single flat surface

Wall matching needs two non-parallel planes. A scan of one sign or one wall gives it one. Landmarks and links can
still join it.

### One scan of a very large space

Far walls come back with sparse points, and sparse points give poorer surface fits. Several smaller scans work
better.

### Things that moved between scans

Doors open and close, cases get pushed, chairs move. Alignment tolerates a modest share of the scene changing, but a
pair will score lower than expected. Remove moved objects in review if they cause trouble.

## The computer

### Another program filling the graphics card

A graphics card that runs out of memory does not refuse more work: the programs sharing it keep swapping each
other's data in and out, and all of them slow to a crawl. While another program is using most of the card, a run
matches its pairs on the processor instead, goes back to the card once it frees up, and says in the log how many
pairs moved. It still finishes, more slowly.

### A run seems stuck

A run can hang in one step (a graphics card call that never returns, a pair that never settles) and keep the card
busy without moving on. The job's process checks in every 5 seconds, so the workspace can tell "alive but stuck in one
step" from "not answering at all".

- **Notice it:** after 10 minutes with no progress, the job status reads "no progress for 10 min in <step>; it may be
  stuck. Cancel to stop it" (or "its process has stopped answering"). The server log says the same. It clears as soon
  as the run moves again.
- **Fix it:** press Cancel; it stops the run and its workers at once and frees the graphics card.
- **Change the limit:** set `OPENPOINT_STALL_S` (seconds; default 600, `0` turns the check off) in the container's
  environment. A run that has not reported anything yet gets at least a minute to start.
- **Stop stuck runs on their own:** set `OPENPOINT_STALL_KILL=1`. A stuck run is then stopped as Cancel would, and
  ends as failed with that message. A run that is already saving its results is never stopped.
- **Slow pairs:** a pair that takes longer than `pair_time_budget_s` (default 300 s; `0` turns it off) is named in
  the log, and in the command-line report under warnings and `pair_times` (with the five slowest pairs). Nothing is
  stopped: a pair is never cut off mid-way.

## Output

### File size

Export is lossless by default. A dozen full-resolution scans can produce a file of several hundred megabytes, which
is correct but worth knowing before opening it in a CAD program.

### Coordinates far from the origin

Scans are arranged around the origin on import, but chains of scans can still grow large coordinates. Check your
CAD program is happy with the range.

## Tuning

Every knob below has a default that suits room-scale phone scans. Change one at a time and compare the report.

| what | where | default | turn it when |
|---|---|---|---|
| Registration voxel | `stitch --voxel-size` | 0.05 m | Smaller (0.03) for small, dense rooms; larger (0.08) for big halls or sparse scans. The log warns when a scan's points are coarser than the voxel. |
| Search voxel | Settings, or `stitch --adaptive-voxel` | same as the voxel | Sparse scans that find no starting pose: search coarser, refine at the voxel. |
| Pair acceptance: fit | `stitch --min-fitness` | 0.08 | Lower only for pairs that genuinely share little; it lets wrong answers through too. |
| Pair acceptance: error | `stitch --max-rmse` | 0.10 m | Lower to refuse loose fits; raise for noisy older devices. |
| Pair acceptance: matches | `stitch --min-correspondences` | 500 | Lower for small or sparse overlaps. |
| Tilt allowed in a result | `stitch --max-tilt` | 6 degrees | Raise only for input that is not gravity-levelled. |
| Levelling tilt limit | Settings, Preparing scans | 15 degrees | Lower for raked floors, so a rake does not tip a whole scan. |
| Which floor is the floor | Review, floor bands (click a bar) | lowest large level | Split levels, stages, balconies: pick the floor the scan stands on. |
| Starting-pose methods | `stitch --coarse ransac/gravity/walls/both` | both | Narrow it down only to compare methods. |
| Wall-corner keypoints | `stitch --keypoints` | off | Pairs with little shared surface in rooms with clear corners. Off by default: it adds candidates, never removes them. On the theatre test set it found nothing (the house has almost no wall corners). |
| Density-grid matching | `stitch --grid-align` | off | Pairs where feature matching picks the wrong turn. Counts points in 40 cm boxes per height band, tries every 2 degree turn with one FFT correlation each, refines the best few at 20, 10 and 5 cm inside the overlap. Off by default: it adds candidates, never removes them. |
| Landmark matching | `stitch --landmarks` | off | Venues with distinctive equipment; right about 1 pair in 10 on the venue measured. |

The slice-stack detectors (`open_point_stitch/slice_detect.py`) list their thresholds at the top of each section:
drop depth, soffit shape, hanging gap, slope angle, curved-wall fit, door and window sizes, closet depth.

## Docker

### "failed to connect to the docker API ... dockerDesktopLinuxEngine"

Docker Desktop is not running. Start it, wait until it says it is running, and try again.

### The workspace does not open at http://localhost:8080

- Another program may already use port 8080: check `.\stitch.ps1 workspace-logs`. Stop the other program, or stop an
  older workspace with `.\stitch.ps1 workspace-stop`.
- The workspace only listens on your own machine (127.0.0.1). Another computer on your network cannot reach it, by
  design.

### Runs stop or the machine crawls on big venues

Docker Desktop's Linux VM gets half your RAM by default. Raise it in `%UserProfile%\.wslconfig` (see `docs/install-and-commands.md`),
then `wsl --shutdown` and start Docker Desktop again. Lower `THREADS` in `.env` to leave cores for other programs.

### "could not select device driver" or the GPU is not used

No NVIDIA card, or no NVIDIA container support. Set `OPENPOINT_NO_GPU=1` and everything runs on the CPU, with the
same results. `.\stitch.ps1 gpu-info` reports what the container can see.

### "No scans folder at ..."

The launchers refuse to start rather than let Docker create an empty folder that looks like your scans vanished.
Create the folder, or point `SCANS` at the right one in `.env`.

### Files written by the container are owned by root (Linux)

The container drops to UID 1000. If your user is not 1000, run with `--user $(id -u):$(id -g)`.

### The container exits at once with "no such file or directory"

A Windows checkout turned a shell script's line endings into CRLF. The image fixes the entrypoint on build;
rebuild with `.\stitch.ps1 build`. `.gitattributes` keeps `*.sh` files LF.
