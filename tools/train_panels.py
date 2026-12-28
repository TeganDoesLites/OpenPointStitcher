"""Train the door and cabinet model (open_point_stitch/find_panels.py) on review labels, and say how well it does.

    python tools/train_panels.py "/projects/My Apartment" [more projects] [--skip LABEL_ID ...]

Candidates come from each scan on its own and from the scans stitched by their placement into one cloud, which is
denser where they overlap and carries every scan's labels. Every upright rectangle and every step out of a wall is
a candidate; what most of a candidate's
points are labelled says what it is (door, cabinet, wall, curtain, furniture, or other). A random forest learns that from the candidates' size, height, depth, flatness and colour. It is judged by holding out one
patch of the floor plan at a time (2 m squares, five groups), so a door is never judged by a model trained on its
own other half. The model is a small random forest, saved as plain lists. Training needs scikit-learn, which the
image has; running the result needs numpy only."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from open_point_stitch import find_panels as fp  # noqa: E402
from open_point_stitch.point_labels import FURNITURE_KINDS  # noqa: E402

GROUPS = {
    "door": "door",
    "cabinet": "cabinet",
    "wall": "wall",
    "half wall": "wall",
    "hanging": "wall",
    "curtain": "curtain",
    "furniture": "furniture",
    "sink": "furniture",
    "tub": "furniture",
    "toilet": "furniture",
    **dict.fromkeys(FURNITURE_KINDS, "furniture"),
}
CLASSES = ["door", "cabinet", "wall", "curtain", "furniture", "other"]
MAJORITY = 0.4


def what_it_is(labels: np.ndarray) -> str:
    named = [GROUPS.get(x, "other") if x else "other" for x in labels]
    if not named:
        return "other"
    vals, counts = np.unique(named, return_counts=True)
    top = vals[counts.argmax()]
    return str(top) if counts.max() >= MAJORITY * len(named) else "other"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("projects", nargs="+")
    ap.add_argument("--out", default=fp.PANEL_MODEL_PATH)
    ap.add_argument("--skip", action="append", default=[])
    ap.add_argument("--dump", help="also save the candidates' features and classes here (.npz), for tuning")
    args = ap.parse_args()
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import GroupKFold

    t0 = time.time()
    xs, ys, groups = [], [], []
    for gi, project in enumerate(args.projects):
        scans = fp.scan_clouds(project, skip=frozenset(args.skip))
        sets = [
            (
                s["name"],
                s["levelled"],
                s["start_levelled"],
                s["colors"],
                s["label"],
                s["to_levelled"],
                s["to_world"],
                fp.MAX_PLANES,
            )
            for s in scans
        ]
        cloud = fp.project_cloud(scans)
        sets.append(("stitched", cloud["points"], cloud["view"], cloud["colors"], cloud["label"], None, None, 400))
        for name, pts, view, colors, labels, to_lev, to_world, planes in sets:
            found, feats, _ = fp.candidates(pts, view, colors, max_planes=planes)
            truth = [what_it_is(labels[p.point_index]) for p in found]
            print(
                f"  {name[-12:]:>12}: {len(found):3} candidates: "
                + ", ".join(f"{c} {truth.count(c)}" for c in CLASSES if truth.count(c)),
                flush=True,
            )
            xs.append(feats)
            ys += truth
            for p in found:  # floor patch in world, so a door's copies share a group
                c = p.centre
                if to_lev is not None:
                    raw = np.linalg.solve(to_lev[0], c - to_lev[1])
                    c = to_world[0] @ raw + to_world[1]
                groups.append(f"{gi}:{int(c[0] // 2)}:{int(c[1] // 2)}")
    x, y = np.concatenate(xs), np.array([CLASSES.index(c) for c in ys])
    if args.dump:
        np.savez(args.dump, x=x, y=y, groups=np.array(groups))

    def fit(rows):
        return RandomForestClassifier(
            n_estimators=150, max_depth=8, min_samples_leaf=2, class_weight="balanced", random_state=0
        ).fit(x[rows], y[rows])

    _, gid = np.unique(groups, return_inverse=True)
    conf = np.zeros((len(CLASSES), len(CLASSES)), int)
    for train, test in GroupKFold(n_splits=min(5, len(set(gid)))).split(x, y, gid):
        net = fit(train)
        got = net.classes_[net.predict_proba(x[test]).argmax(axis=1)]
        np.add.at(conf, (y[test], got), 1)
    print("\nheld out by floor patch:")
    print(f"  {'is':10} " + " ".join(f"{c[:8]:>8}" for c in CLASSES) + "   (called)")
    for i, c in enumerate(CLASSES):
        print(f"  {c:10} " + " ".join(f"{conf[i, j]:>8}" for j in range(len(CLASSES))))
    report = {}
    for i, c in enumerate(CLASSES):
        tp, truth_n, said = conf[i, i], conf[i].sum(), conf[:, i].sum()
        report[c] = {
            "candidates": int(truth_n),
            "found": float(tp / truth_n) if truth_n else None,
            "right": float(tp / said) if said else None,
        }
        if c in ("door", "cabinet"):
            print(f"  {c}: {tp} of {truth_n} found, {tp} of {said} of those called {c} right")

    net = fit(np.arange(len(y)))
    trees = []
    for est in net.estimators_:
        tr = est.tree_
        share = np.zeros((tr.node_count, len(CLASSES)))
        v = tr.value[:, 0, :]
        share[:, net.classes_] = v / np.maximum(v.sum(axis=1, keepdims=True), 1e-12)
        trees.append(
            {
                "feature": [int(f) if f >= 0 else -1 for f in tr.feature],
                "threshold": [float(h) for h in tr.threshold],
                "left": tr.children_left.tolist(),
                "right": tr.children_right.tolist(),
                "value": np.round(share, 4).tolist(),
            }
        )
    model = {
        "features": list(fp.PANEL_FEATURES),
        "classes": CLASSES,
        "trees": trees,
        "trained": datetime.date.today().isoformat(),
        "trained_on": [os.path.basename(p.rstrip("/")) for p in args.projects],
        "candidates": int(len(y)),
        "skipped_labels": sorted(args.skip),
        "held_out": report,
    }
    want = np.zeros((len(x), len(CLASSES)))
    want[:, net.classes_] = net.predict_proba(x)
    assert np.allclose(fp.judge(x, model), want, atol=1e-3), "the saved forest disagrees with the trained one"
    with open(args.out, "w") as fh:
        json.dump(model, fh, separators=(",", ":"))
    print(f"\nwrote {args.out} in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
