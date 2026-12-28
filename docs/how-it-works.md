# How it works

[Back to the README](../README.md)

```mermaid
flowchart TD
    A[".pts scans<br/>(read only)"] --> B["Prepare<br/>level each scan, thin,<br/>normals, FPFH"]
    B --> K["Clean up scans (you)<br/>review view: cut out people,<br/>clutter and noise with box,<br/>lasso or brush; mark exclude<br/>regions; remove or put back a scan"]
    K --> C["Your rough placement<br/>(workspace: drag, spin, lift)"]
    C --> D["Starting poses per pair<br/>walls, gravity sweep, RANSAC;<br/>optional: corner keypoints,<br/>density grid, landmarks"]
    D --> E["Refine and judge<br/>ICP, surface agreement,<br/>tilt and overlap gates"]
    E --> F["Weighted placement<br/>every scan solved together;<br/>well-overlapping, crisp pairs count most;<br/>locked scans stay put;<br/>movement limits"]
    F --> R["Check and fix (you)<br/>drag and spin, lock scans,<br/>anchors, landmarks, tape measurements,<br/>revert a scan to your placement"]
    R -- "Run from my alignment<br/>(starts from your fixes)" --> D
    R -- "happy with it" --> G["Exports<br/>merged cloud, plan DXF,<br/>3D surfaces DXF, report"]
    B -.-> H["Detectors<br/>walls, floors, ceilings,<br/>openings, slice stack"]
    H -.-> D
    H -.-> G
```

Your placement is the backbone: every automatic step starts from it and is bounded by it. Before aligning you can
clean each scan in the review view: points you remove (people, stray furniture, noise) are left out of alignment
and the export but never deleted from the scan, and exclude regions keep flawed but real areas, such as a wall that
scanned as a thick band, out of alignment only.

Alignment is a loop, not a one-shot. After a run, check the result in the workspace and fix anything it got wrong by
hand: move or spin a scan, lock the ones you trust, draw anchors between scans, name landmarks, or enter distances you
measured on site. **Run from my alignment** then starts again from your corrected layout and only refines near it,
and a scan whose best answer is where you put it simply stays there. Repeat until you are happy, then export.

The final placement is weighted. All scans are solved together, and each matched pair counts by how much the two
scans overlap and how closely they fit; with "Trust thin, crisp surfaces" on (the default), pairs matched on thick,
fuzzy surfaces count for less. The reference scan and any locked scans never move, no scan may move further than
the movement limits, and a move that makes a good match with a neighbour worse is kept back as a suggestion instead:
after the run a panel steps through each one, flipping the scan between where it stayed (A) and where the run
wanted it (B). A slider, a 50/50 button and Best blend (which trusts thin, crisp surfaces over thick, fuzzy ones)
put it anywhere in between, with each neighbour's fit shown live; when both sides are crisp and still disagree, the
panel says one scan may be bent instead. Accept the pose shown, keep A, or say No difference (Run > Review
held-back moves brings it back later).

With Learn from my choices on (Settings > Saved versions, the default), every answer in that panel, and a hand move
soon after a run that takes back most of a scan's move, is remembered on this computer. After 20 answers the tool
fits a small adjustment to its trained judge, and uses it only if, tested on answers it was not fitted to, it agrees
with you clearly more often than before; site measurements outrank answers. Answers live in each project's
`choices.jsonl` and in a shared `.openpointstitcher` folder beside the projects. Forget what I taught it deletes them.
Dashed lines are the detectors that feed alignment and drawings.

## Learned models (optional, offline)

Some steps can use a small trained model: the point classifier (wall, floor, ceiling, furniture, door and more),
the door and cabinet judge, and the trust map. The repo ships them as JSON networks trained on labels drawn in the
workspace's review view, run with numpy. Nothing is ever downloaded.

- `python -m open_point_stitch.cli ml-status` says which model each step would use on this machine: a quantized
  TensorFlow Lite file if one is present and a TFLite runtime is installed, otherwise the JSON network, otherwise
  the classical geometric path (plane fits, RANSAC and ICP), which always works.
- `tools/train_point_labels.py` retrains the point classifier from your own review labels and reports how it does
  on scans it was not trained on.
- `tools/train_on_made_up_rooms.py` makes furnished rooms, scans them the way a phone would with every point labelled,
  and compares training on your labels, on those rooms, and on both. `tools/fetch_furniture_models.py` can first download
  real furniture shapes for them from Amazon Berkeley Objects (CC BY 4.0, credit required).
- Self-training (`open_point_stitch/ml/self_train.py`) adds scans nobody labelled: a point is used only where the
  classifier is sure and a geometric test agrees, and a new model is kept only if it does at least as well on your
  hand-drawn labels.

## Comparing detectors

The slice stack reads a scan like a CT scan: horizontal bands 5 cm thick, so each 10 cm plan cell has a height
profile. New detectors built on it find ceiling drops (soffits, duct runs, things hanging below the ceiling), sloped
and vaulted ceilings, curved walls, and doors, doorways and windows, including whether a door stands open or closed
and whether it leads to a closet, outside or another room. They sit beside the existing detectors, so the two can be
compared on the same scans:

```bash
python tools/compare_detectors.py "/projects/My Project" --out /out/compare
```

It reads the project only, and writes a report plus a plan picture of each scan.
