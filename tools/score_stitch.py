"""Score stitch reports against a hand placement: how far each scan and each accepted link lands from where a person
put it. Compare all pairs with the pair screen by running `stitch` with --pairs-per-scan 0 and with the default, then:

    python tools/score_stitch.py SCANS_FOLDER placement.json run-a.report.json [run-b.report.json ...]

Per report it prints a summary and writes <report>.score.json beside it. A scan's error is the median distance of its
points between the run's pose and the placement's, after lining the run's frame up with the placement on whichever
scan makes the median of those errors smallest. A link's error is the same for the source scan under the pair's own
transform. Anything 10 cm or more off is named."""
from __future__ import annotations

import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from open_point_stitch.lib.clouds import as_cloud  # noqa: E402
from open_point_stitch.placement import load_placements, relative_transform  # noqa: E402
from open_point_stitch.pts_file import load_folder  # noqa: E402

OFF_M = 0.10


def _moved(M: np.ndarray, p: np.ndarray) -> np.ndarray:
    return p @ M[:3, :3].T + M[:3, 3]


def _median_gap(A: np.ndarray, B: np.ndarray, p: np.ndarray) -> float:
    return float(np.median(np.linalg.norm(_moved(A, p) - _moved(B, p), axis=1)))


def score(report: dict, placements: dict, points: dict) -> dict:
    pg = report.get("pose_graph") or {}
    main = set(pg.get("components", [[]])[0])
    poses = {e["name"]: np.array(e["matrix"]) for e in pg.get("full_poses", []) if e["index"] in main}
    names = [n for n in poses if n in placements]
    best = None
    for anchor in names:                                       # robust frame: try every scan as the anchor
        A = placements[anchor].matrix() @ np.linalg.inv(poses[anchor])
        errs = {n: _median_gap(A @ poses[n], placements[n].matrix(), points[n]) for n in names}
        med = float(np.median(list(errs.values())))
        if best is None or med < best[0]:
            best = (med, errs)
    errs = best[1] if best else {}
    links = []
    for r in report.get("pairs", []):
        a, b = r["source_name"], r["target_name"]
        if r.get("accepted") and a in placements and b in placements:
            e = _median_gap(np.array(r["transform"]), relative_transform(placements[a], placements[b]), points[a])
            links.append({"a": a, "b": b, "from": r.get("seeded_from"), "error_m": round(e, 3)})
    times = report.get("pair_times") or {}
    return {
        "n_scans": len(report.get("scans", [])) or len(points),
        "n_in_main_group": len(main),
        "n_within_10cm": sum(e < OFF_M for e in errs.values()),
        "median_scan_error_m": round(float(np.median(list(errs.values()))), 3) if errs else None,
        "scans_off": {n: round(e, 3) for n, e in sorted(errs.items()) if e >= OFF_M},
        "n_links_accepted": len(links),
        "links_off": [l for l in links if l["error_m"] >= OFF_M],
        "n_pairs_tried": times.get("n_pairs"),
        "registering_s": times.get("total_s"),
        "run_s": report.get("elapsed_seconds"),
        "pair_screen": {k: v for k, v in (report.get("pair_screen") or {}).items() if k != "pairs"},
    }


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    folder, placement_path, reports = argv[0], argv[1], argv[2:]
    placements = load_placements(placement_path).placements
    points = {s.name: np.asarray(as_cloud(s.points).voxel_down_sample(0.10).points) for s in load_folder(folder)}
    for path in reports:
        with open(path) as fh:
            s = score(json.load(fh), placements, points)
        with open(path.replace(".report.json", "") + ".score.json", "w") as fh:
            json.dump(s, fh, indent=1)
        print(f"{path}: {s['n_pairs_tried']} pairs, {s['run_s']} s; {s['n_within_10cm']} of {s['n_scans']} scans "
              f"within 10 cm, median {s['median_scan_error_m']} m; {len(s['links_off'])} of "
              f"{s['n_links_accepted']} accepted links 10 cm or more off")
        for n, e in s["scans_off"].items():
            print(f"    scan off: {n} {e:.2f} m")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
