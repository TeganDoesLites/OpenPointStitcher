"""Self-train the point classifier on scans nobody has labelled, on this machine, and keep the result only if it does
at least as well on the hand-drawn labels (open_point_stitch/ml/self_train.py has the rules).

    python tools/self_train_point_labels.py --labelled "/projects/My Apartment" --unlabelled "/projects/TEST" \\
        [--out open_point_stitch/point_labels.json] [--min-confidence 0.9]

Labelled projects give the hand labels: the held-out test (each labelled scan left out in turn) is judged on them
only. Unlabelled projects give pseudo-labels: points the fold's own network is sure of and the geometric structure
test agrees with. Each fold makes its own pseudo-labels, so a held-out scan never leaks into its own test. The model
file is written only when the self-trained network is kept (or with --force), and never anywhere but --out. Needs
scikit-learn, which the image has; running the result needs numpy only."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from open_point_stitch import point_labels as pl  # noqa: E402
from open_point_stitch.ml.clutter import geometric_structure  # noqa: E402
from open_point_stitch.ml.self_train import keep_new_model, pseudo_labels  # noqa: E402
import train_point_labels as tpl  # noqa: E402


def unlabelled_tables(project: str, work: str) -> list[dict]:
    """Thinned features and the geometric structure answer for every scan of a project, cached by content."""
    from open_point_stitch.pts_file import read_pts

    with open(os.path.join(project, "placement.json"), encoding="utf-8") as fh:
        placement = json.load(fh)
    out = []
    for s in placement["scans"]:
        path = os.path.join(project, "scans-raw", s["name"] + ".pts")
        if not os.path.exists(path):
            continue
        key = hashlib.sha256(
            json.dumps(
                [
                    s.get("level_rotation"),
                    s.get("floor_z_local_m"),
                    pl.FEATURES,
                    pl.VOXEL_M,
                    os.path.getsize(path),
                    "unlabelled",
                ],
                sort_keys=True,
            ).encode()
        ).hexdigest()[:16]
        cache = os.path.join(work, f"u-{key}.npz")
        if os.path.exists(cache):
            z = np.load(cache)
            out.append({"scan": s["name"], "x": z["x"], "geo": z["geo"]})
            continue
        scan = read_pts(path)
        keep, lev, x = tpl.thinned_features(scan, s)
        geo = geometric_structure(lev)
        np.savez_compressed(cache, x=x, geo=geo)
        out.append({"scan": s["name"], "x": x, "geo": geo})
        print(f"  {s['name']}: {len(keep):,} thinned points, {geo.mean():.0%} structure by geometry", flush=True)
    return out


def _pseudo(model: dict, classes: list, unl: list[dict], min_conf: float, seed: int):
    xs, ys = [], []
    rng = np.random.default_rng(seed)
    for u in unl:
        prob = pl.probabilities(u["x"], model)
        full = np.zeros((len(prob), len(classes)))
        full[:, model["fitted_classes"]] = prob
        y = pseudo_labels(full, classes, u["geo"], min_conf, rng=rng)
        xs.append(u["x"][y >= 0])
        ys.append(y[y >= 0])
    if not xs:
        return np.zeros((0, len(pl.FEATURES))), np.zeros(0, int)
    return np.concatenate(xs), np.concatenate(ys)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--labelled", nargs="+", required=True)
    ap.add_argument("--unlabelled", nargs="+", required=True)
    ap.add_argument("--out", default=pl.MODEL_PATH)
    ap.add_argument("--work", default="/tmp/point-label-features")
    ap.add_argument("--hidden", default="64,64")
    ap.add_argument("--min-confidence", type=float, default=0.9)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--force", action="store_true", help="write the self-trained model even if it is not kept")
    args = ap.parse_args()
    hidden = tuple(int(h) for h in args.hidden.split(","))
    os.makedirs(args.work, exist_ok=True)
    t0 = time.time()

    tables = []
    for project in args.labelled:
        print(f"labelled {project}:")
        tables += tpl.scan_table(project, args.work)
    unl = []
    for project in args.unlabelled:
        print(f"unlabelled {project}:")
        unl += unlabelled_tables(project, args.work)
    counts: dict = {}
    for t in tables:
        y = np.asarray(t["y"])
        for i, c in enumerate(t["classes"]):
            counts[c] = counts.get(c, 0) + int((y == i).sum())
    classes = sorted((c for c, n in counts.items() if n >= tpl.MIN_CLASS_POINTS), key=lambda c: -counts[c])
    for t in tables:
        y = np.asarray(t["y"])
        local = np.array([classes.index(c) if c in classes else -1 for c in t["classes"]] + [-1])
        t["y_global"] = local[y]
    if len(tables) < 2:
        raise SystemExit("need at least two labelled scans for the held-out test")

    k = len(classes)
    conf_base = np.zeros((k, k), np.int64)
    conf_self = np.zeros((k, k), np.int64)
    n_pseudo = []
    print(f"\nheld-out test on {len(tables)} labelled scans, hand labels only, with and without pseudo-labels")
    for i, t in enumerate(tables):
        rng = np.random.default_rng(args.seed)
        x, y = tpl._sample(tables[:i] + tables[i + 1 :], classes, rng)
        base = tpl._fit(x, y, hidden, args.seed)
        px, py = _pseudo(base, classes, unl, args.min_confidence, args.seed)
        n_pseudo.append(len(py))
        selfm = tpl._fit(np.concatenate([x, px]), np.concatenate([y, py]), hidden, args.seed)
        lab = t["y_global"] >= 0
        want = t["y_global"][lab]
        got_b = tpl._predict(base, t["x"][lab], k)
        got_s = tpl._predict(selfm, t["x"][lab], k)
        np.add.at(conf_base, (want, got_b), 1)
        np.add.at(conf_self, (want, got_s), 1)
        print(
            f"  {t['scan']}: {(got_b == want).mean():.1%} -> {(got_s == want).mean():.1%} ({len(py):,} pseudo-labels)",
            flush=True,
        )
    print("\nwithout pseudo-labels:")
    base_rep = tpl.report(conf_base, classes)
    print("\nwith pseudo-labels:")
    self_rep = tpl.report(conf_self, classes)
    kept, why = keep_new_model(base_rep, self_rep)
    print(f"\n{why}")
    if not (kept or args.force):
        print("nothing written")
        return 0

    rng = np.random.default_rng(args.seed)
    x, y = tpl._sample(tables, classes, rng)
    base = tpl._fit(x, y, hidden, args.seed)
    px, py = _pseudo(base, classes, unl, args.min_confidence, args.seed)
    model = tpl._fit(np.concatenate([x, px]), np.concatenate([y, py]), hidden, args.seed)
    if model["fitted_classes"] != list(range(k)):
        raise SystemExit(f"a class had no training points: {model['fitted_classes']}")
    del model["fitted_classes"]
    model.update(
        {
            "features": list(pl.FEATURES),
            "classes": classes,
            "voxel_m": pl.VOXEL_M,
            "trained": datetime.date.today().isoformat(),
            "trained_on": sorted({f"{t['project']}: {t['scan']}" for t in tables}),
            "training_points": int(len(y)),
            "self_training": {
                "unlabelled_scans": [u["scan"] for u in unl],
                "pseudo_labels": int(len(py)),
                "min_confidence": args.min_confidence,
                "kept": kept,
                "why": why,
                "held_out_without": base_rep,
                "held_out_with": self_rep,
            },
            "held_out_test": self_rep,
        }
    )
    with open(args.out, "w") as fh:
        json.dump(model, fh, separators=(",", ":"))
    print(f"wrote {args.out} in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
