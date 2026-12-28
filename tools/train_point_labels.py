"""Train the point classifier (open_point_stitch/point_labels.py) on the labels drawn in review, and say how well it
does on scans it has not seen: each labelled scan in turn is held out, the network trained on the rest, and judged
on the held-out scan's labelled points. Then one network is trained on every scan and written as JSON.

    python tools/train_point_labels.py "/projects/My Apartment" [more projects] [--out open_point_stitch/point_labels.json]

A point inside two labels takes the one drawn last, as the workspace colours it. Openings (doorway, window) are not
learned: their points are whatever is seen through them. Classes with too few labelled points are left out (a fridge, a
bed, clutter or another kind of furniture counts as furniture instead), and so is any label named with --skip. Reading
a scan, it lists labels whose points sit at an unlikely height (a floor at the ceiling, say: drawn from above without
slicing the ceiling off), so they can be fixed or skipped. Needs scikit-learn, which the image has; running the result
needs numpy only."""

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

from open_point_stitch import point_labels as pl  # noqa: E402

OPENINGS = {"doorway", "window"}
MIN_CLASS_POINTS = 2000  # thinned points across all scans: fewer and the class is left out
PER_CLASS_PER_SCAN = 4000  # training sample cap, so walls and floors do not drown the rest


def scan_table(project: str, work: str, skip=frozenset()) -> list[dict]:
    """Per labelled scan: thinned features and the label of each (-1 none), cached in work by content."""
    from open_point_stitch.exclusions import shape_mask
    from open_point_stitch.lib.poses import levelled_points
    from open_point_stitch.pts_file import read_pts

    with open(os.path.join(project, "placement.json"), encoding="utf-8") as fh:
        placement = json.load(fh)
    scans = {s["name"]: s for s in placement["scans"]}
    out = []
    for name in sorted({lab["scan"] for lab in placement.get("labels", [])}):
        mine = [
            lab
            for lab in placement["labels"]
            if lab["scan"] == name
            and lab["cls"] not in OPENINGS
            and lab["id"] not in skip
            and lab.get("source", "label") == "label"
        ]  # suggestions count once kept in review
        s = scans.get(name)
        path = os.path.join(project, "scans-raw", name + ".pts")
        if s is None or not os.path.exists(path):
            print(f"  skipped {name}: not in the project's scans")
            continue
        key = hashlib.sha256(
            json.dumps(
                [
                    mine,
                    s.get("level_rotation"),
                    s.get("floor_z_local_m"),
                    pl.FEATURES,
                    pl.VOXEL_M,
                    os.path.getsize(path),
                ],
                sort_keys=True,
            ).encode()
        ).hexdigest()[:16]
        cache = os.path.join(work, f"{key}.npz")
        if os.path.exists(cache):
            z = np.load(cache, allow_pickle=False)
            out.append(
                {
                    "scan": name,
                    "project": os.path.basename(project),
                    "x": z["x"],
                    "y": z["y"].tolist(),
                    "classes": z["classes"].tolist(),
                }
            )
            continue
        scan = read_pts(path)
        height = levelled_points(scan.points, s["level_rotation"], s.get("floor_z_local_m"))[:, 2]
        names = []
        label = np.full(scan.n_points, -1)
        for lab in mine:  # drawn order: the last label over a point wins
            if lab["cls"] not in names:
                names.append(lab["cls"])
            hit = np.zeros(scan.n_points, bool)
            for shape in lab["shapes"]:
                hit |= shape_mask(scan.points, shape)
            label[hit] = names.index(lab["cls"])
            _check_height(name, lab, height[hit])
        keep, _, x = thinned_features(scan, s)
        y = label[keep]
        np.savez_compressed(cache, x=x, y=y, classes=np.array(names))
        out.append({"scan": name, "project": os.path.basename(project), "x": x, "y": y.tolist(), "classes": names})
        print(f"  {name}: {len(keep):,} thinned points, {100 * (y >= 0).mean():.0f}% labelled", flush=True)
    return out


def settle_classes(tables: list[dict]) -> tuple[list[str], dict, dict]:
    """(classes to learn, points of each, points of those left out), and each table's "y_global": its labels as indexes
    into the classes. A kind of furniture with too few points to learn on its own counts as furniture, not as nothing."""
    counts: dict = {}
    for t in tables:
        y = np.asarray(t["y"])
        for i, c in enumerate(t["classes"]):
            counts[c] = counts.get(c, 0) + int((y == i).sum())
    few = {c for c, n in counts.items() if c in pl.FURNITURE_KINDS and n < MIN_CLASS_POINTS}
    for c in few:
        counts["furniture"] = counts.get("furniture", 0) + counts.pop(c)
    classes = sorted((c for c, n in counts.items() if n >= MIN_CLASS_POINTS), key=lambda c: -counts[c])
    for t in tables:
        names = ["furniture" if c in few else c for c in t["classes"]]
        local = np.array([classes.index(c) if c in classes else -1 for c in names] + [-1])
        t["y_global"] = local[np.asarray(t["y"])]  # y == -1 indexes the trailing -1
    return classes, counts, {c: n for c, n in counts.items() if c not in classes}


def thinned_features(scan, s: dict):
    """(kept point index, their levelled points, their features) for one scan and its placement entry s."""
    from open_point_stitch.lib.poses import levelled_points

    keep, _ = pl.thin(scan.points)
    lev = levelled_points(scan.points[keep], s["level_rotation"], s.get("floor_z_local_m"))
    return keep, lev, pl.features(lev, None if scan.colors is None else scan.colors[keep], scan.points[keep])


def _check_height(scan: str, lab: dict, h) -> None:
    """Say so when a floor label is mostly up at the ceiling, a ceiling label down at the floor, or a wall or object
    label mostly at one or the other."""
    if not len(h):
        return
    low, high = float((h < 0.3).mean()), float((h > 2.1).mean())
    cls = lab["cls"]
    if (
        (cls == "floor" and high > 0.5)
        or (cls == "ceiling" and low > 0.5)
        or (cls not in ("floor", "ceiling", "hanging") and low + high > 0.8)
    ):
        print(
            f"  CHECK {scan}: label {lab['id']} '{cls}' has {len(h):,} points, {low:.0%} at floor height and "
            f"{high:.0%} at ceiling height (skip it with --skip {lab['id']})"
        )


def _sample(tables, classes, rng):
    xs, ys = [], []
    for t in tables:
        y = t["y_global"]
        for c in range(len(classes)):
            idx = np.flatnonzero(y == c)
            if len(idx) > PER_CLASS_PER_SCAN:
                idx = rng.choice(idx, PER_CLASS_PER_SCAN, replace=False)
            xs.append(t["x"][idx])
            ys.append(y[idx])
    return np.concatenate(xs), np.concatenate(ys)


def _fit(x, y, hidden, seed):
    from sklearn.neural_network import MLPClassifier

    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale < 1e-9] = 1.0
    net = MLPClassifier(
        hidden_layer_sizes=hidden,
        alpha=1e-3,
        batch_size=512,
        learning_rate_init=2e-3,
        max_iter=60,
        early_stopping=True,
        n_iter_no_change=6,
        random_state=seed,
    )
    net.fit((x - mean) / scale, y)
    return {
        "mean": mean.tolist(),
        "scale": scale.tolist(),
        "layers": [[w.tolist(), b.tolist()] for w, b in zip(net.coefs_, net.intercepts_)],
        "fitted_classes": net.classes_.tolist(),
    }


def _predict(model, x, n_classes):
    """Class index per row in the full class list (the net may have seen only some classes)."""
    prob = pl.probabilities(x, model)
    return np.asarray(model["fitted_classes"])[prob.argmax(axis=1)]


def report(conf: np.ndarray, classes: list[str]) -> dict:
    tp = np.diag(conf).astype(float)
    truth, said = conf.sum(axis=1), conf.sum(axis=0)
    rows = {}
    print(f"  {'class':12} {'points':>9} {'found':>7} {'right':>7} {'IoU':>6}")
    for i, c in enumerate(classes):
        recall = tp[i] / truth[i] if truth[i] else float("nan")
        precision = tp[i] / said[i] if said[i] else float("nan")
        iou = tp[i] / (truth[i] + said[i] - tp[i]) if truth[i] + said[i] - tp[i] else float("nan")
        rows[c] = {"points": int(truth[i]), "recall": recall, "precision": precision, "iou": iou}
        print(f"  {c:12} {int(truth[i]):>9,} {recall:>7.0%} {precision:>7.0%} {iou:>6.2f}")
    acc = tp.sum() / conf.sum()
    miou = float(np.nanmean([r["iou"] for r in rows.values()]))
    print(f"  overall: {acc:.1%} of labelled points right, mean IoU {miou:.2f}")
    print(
        "  (found: share of the class's points the network called that class; right: share of the points it "
        "called that class that are)"
    )
    worst = np.argsort(-(conf - np.diag(np.diag(conf))).ravel())[:6]
    print(
        "  commonest mix-ups: "
        + ", ".join(
            f"{classes[k // len(classes)]} called {classes[k % len(classes)]} {conf.ravel()[k]:,}"
            for k in worst
            if conf.ravel()[k]
        )
    )
    return {"accuracy": float(acc), "mean_iou": miou, "classes": rows}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("projects", nargs="+")
    ap.add_argument("--out", default=pl.MODEL_PATH)
    ap.add_argument("--work", default="/tmp/point-label-features")
    ap.add_argument("--hidden", default="64,64")
    ap.add_argument("--no-holdout", action="store_true", help="skip the held-out-scan test, just train")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--skip", action="append", default=[], help="a label id to leave out (repeat for more)")
    args = ap.parse_args()
    hidden = tuple(int(h) for h in args.hidden.split(","))
    os.makedirs(args.work, exist_ok=True)
    t0 = time.time()

    tables = []
    for project in args.projects:
        print(f"{project}:")
        tables += scan_table(project, args.work, frozenset(args.skip))
    classes, counts, dropped = settle_classes(tables)
    print(f"\nclasses: {', '.join(f'{c} {counts[c]:,}' for c in classes)}")
    if dropped:
        print(f"left out, too few points (under {MIN_CLASS_POINTS:,}): {dropped}")

    holdout = None
    if not args.no_holdout and len(tables) > 1:
        print(f"\nheld-out test: each of {len(tables)} scans judged by a network trained on the others")
        conf = np.zeros((len(classes), len(classes)), dtype=np.int64)
        per_scan = {}
        for i, t in enumerate(tables):
            rng = np.random.default_rng(args.seed)
            x, y = _sample(tables[:i] + tables[i + 1 :], classes, rng)
            model = _fit(x, y, hidden, args.seed)
            lab = t["y_global"] >= 0
            got = _predict(model, t["x"][lab], len(classes))
            want = t["y_global"][lab]
            np.add.at(conf, (want, got), 1)
            per_scan[t["scan"]] = float((got == want).mean())
            print(f"  {t['scan']}: {per_scan[t['scan']]:.1%} right ({lab.sum():,} points)", flush=True)
        print()
        holdout = report(conf, classes)
        holdout["per_scan"] = per_scan
        holdout["confusion"] = conf.tolist()

    rng = np.random.default_rng(args.seed)
    x, y = _sample(tables, classes, rng)
    model = _fit(x, y, hidden, args.seed)
    model.update(
        {
            "features": list(pl.FEATURES),
            "classes": classes,
            "voxel_m": pl.VOXEL_M,
            "trained": datetime.date.today().isoformat(),
            "trained_on": sorted({f"{t['project']}: {t['scan']}" for t in tables}),
            "training_points": int(len(y)),
            "left_out": dropped,
            "skipped_labels": sorted(args.skip),
            "held_out_test": holdout,
        }
    )
    # Every class keeps its own output: fitted_classes maps the net's outputs onto classes.
    if model["fitted_classes"] != list(range(len(classes))):
        raise SystemExit(f"a class had no training points: {model['fitted_classes']}")
    del model["fitted_classes"]
    with open(args.out, "w") as fh:
        json.dump(model, fh, separators=(",", ":"))
    print(f"\nwrote {args.out} ({os.path.getsize(args.out) / 1024:.0f} KB) in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
