"""Suggest door and cabinet labels in a project for review: found by the panel finder, judged by the trained model
(tools/train_panels.py), written into placement.json as labels with source "suggestion". The workspace shows them
paler than drawn labels, with keep and drop; training ignores them until kept.

    python tools/suggest_panels.py "/projects/My Apartment"            # say what it would suggest
    python tools/suggest_panels.py "/projects/My Apartment" --write    # back up placement.json, then add them

Candidates come from each scan and from all scans stitched by their placement (denser where they overlap); a
stitched find is suggested in every scan that saw it. Running again replaces the earlier suggestions that were
neither kept nor dropped; nothing drawn or kept is touched, and nothing goes where most points are labelled."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from open_point_stitch import find_panels as fp  # noqa: E402
from open_point_stitch.exclusions import shape_mask  # noqa: E402

SUGGEST = ("door", "cabinet")


def suggestions(project: str, placement: dict, min_conf: float, model: dict) -> list[dict]:
    scans = fp.scan_clouds(project, placement=placement)
    by_name = {s["name"]: s for s in scans}
    stamp = time.strftime("%Y%m%d%H%M%S")
    cloud = fp.project_cloud(scans)
    finds = []  # (class, confidence, panel, [(scan name, map)])
    sets = [
        (s["levelled"], s["start_levelled"], s["colors"], [(s["name"], s["to_levelled"])], fp.MAX_PLANES) for s in scans
    ]
    sets.append((cloud["points"], cloud["view"], cloud["colors"], None, 400))
    for pts, view, colors, owners, planes in sets:
        found, feats, _ = fp.candidates(pts, view, colors, max_planes=planes)
        if not found:
            continue
        prob = fp.judge(feats, model)
        for p, pr in zip(found, prob):
            k = int(pr.argmax())
            cls = model["classes"][k]
            if cls not in SUGGEST or pr[k] < min_conf:
                continue
            who = owners
            if who is None:  # stitched: every scan with points in it
                seen = np.unique(cloud["scan"][p.point_index], return_counts=True)
                who = [(scans[i]["name"], scans[i]["to_world"]) for i, n in zip(*seen) if n >= 30]
            finds.append((cls, float(pr[k]), p, who))
    finds.sort(key=lambda f: -f[1])
    out, taken = [], {s["name"]: np.zeros(len(s["raw"]), bool) for s in scans}
    for _n, (cls, conf, p, who) in enumerate(finds):
        for name, m in who:
            s = by_name[name]
            shape = fp.label_shape(p, m)
            hit = shape_mask(s["raw"], shape)
            if hit.sum() < 30:
                continue
            if (s["label"][hit] != "").mean() > 0.5 or taken[name][hit].mean() > 0.3:
                continue  # labelled already, or an earlier suggestion has it
            taken[name] |= hit
            out.append(
                {
                    "id": f"suggest-{stamp}-{len(out)}",
                    "scan": name,
                    "cls": cls,
                    "source": "suggestion",
                    "confidence": round(conf, 3),
                    "shapes": [shape],
                    "n_points": int(hit.sum()),
                    "note": f"{p.width:.2f} m wide, {p.bottom:.2f}-{p.top:.2f} m",
                }
            )
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("project")
    ap.add_argument("--write", action="store_true", help="back up placement.json and add the suggestions")
    ap.add_argument("--min-confidence", type=float, default=0.6)
    args = ap.parse_args()
    model = fp.load_panel_model()
    with open(os.path.join(args.project, "placement.json"), encoding="utf-8") as fh:
        placement = json.load(fh)
    found = suggestions(args.project, placement, args.min_confidence, model)
    for e in found:
        print(f"  {e['cls']:8} {e['confidence']:.0%}  {e['scan']}: {e['note']}, {e['n_points']} points")
    print(f"{len(found)} suggestions")
    if not args.write:
        print("(nothing written: add --write to put them in the project for review)")
        return 0
    from open_point_stitch import server_placement

    def apply(fresh: dict) -> None:
        fresh["labels"] = [e for e in fresh.get("labels", []) if e.get("source", "label") != "suggestion"] + found

    server_placement._write_placement_merged(args.project, apply)
    print(f"added to {os.path.join(args.project, 'placement.json')} (the previous one is in backups/)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
