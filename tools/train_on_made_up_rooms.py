"""Teach the point classifier from made-up rooms, where every point's label is known because the furniture was put
there (tests/support/furnished_rooms.py), then judge it on real, hand-labelled scans. Two steps:

    python tools/train_on_made_up_rooms.py make rooms_folder --rooms 1500 [--catalogue models_folder] [--workers 8]
    python tools/train_on_made_up_rooms.py train rooms_folder "/projects/A" "/projects/B" --out new_model.json

make furnishes and scans the rooms and keeps a sample of each scan's features and labels. train compares three ways of
learning, always judged on real scans the network has not seen: the hand labels alone, the made-up rooms alone, and
both together. Each project in turn is also judged by networks that saw nothing of it, which is the fairest guess at a
new place. Then it trains on everything and writes --out. It never touches the model the tool ships.

Hand labels often say only "furniture". Taken at their word they would teach the network not to say bed or sofa, so in
the "both" network each such point is given the kind the made-up-rooms network finds likeliest there. Judging counts
every kind as furniture. Openings (doorway, window) are not learned, as in tools/train_point_labels.py."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools"), os.path.join(ROOT, "tests", "support")]

from open_point_stitch import point_labels as pl  # noqa: E402
import train_point_labels as tpl  # noqa: E402

PER_CLASS_PER_ROOM = 600  # points kept from one made-up scan
PER_CLASS = 60000  # and used from all of them, so walls do not drown sinks
NOT_LEARNED = tpl.OPENINGS | {"none", "stray"}
_CATALOGUE = None


def _start(folder):
    global _CATALOGUE
    if folder:
        from room_fillers import Catalogue

        _CATALOGUE = Catalogue(folder)


def make_one(job) -> str:
    """Furnish, scan and sample one room into folder/room-<seed>.npz: x (features), y (index into names)."""
    import furnished_rooms as fr
    from room_shapes import LABELS

    folder, seed = job
    path = os.path.join(folder, f"room-{seed:06d}.npz")
    if os.path.exists(path):
        return ""
    rng = np.random.default_rng(seed)
    room = fr.furnish(rng, catalogue=_CATALOGUE)
    scan = fr.scan_room(room, rng)
    keep, _ = pl.thin(scan["raw"])
    raw, label = scan["raw"][keep], scan["label"][keep]
    x = pl.features(raw - [0.0, 0.0, scan["floor_z"]], scan["colours"][keep], raw)
    wanted = [i for i, n in enumerate(LABELS) if n not in NOT_LEARNED]
    pick = []
    for i in wanted:
        idx = np.flatnonzero(label == i)
        pick.append(rng.choice(idx, min(len(idx), PER_CLASS_PER_ROOM), replace=False))
    pick = np.concatenate(pick)
    part = path + ".part.npz"
    np.savez_compressed(part, x=x[pick].astype(np.float32), y=label[pick], names=np.array(LABELS),
                        kinds=np.array(room.kinds))  # fmt: skip
    os.replace(part, path)
    return path


def make(args) -> int:
    os.makedirs(args.folder, exist_ok=True)
    t0 = time.time()
    jobs = [(args.folder, args.first + i) for i in range(args.rooms)]
    with ProcessPoolExecutor(args.workers, initializer=_start, initargs=(args.catalogue,)) as pool:
        for n, _ in enumerate(pool.map(make_one, jobs, chunksize=4), 1):
            if n % 50 == 0 or n == len(jobs):
                print(f"{n} of {len(jobs)} rooms, {time.time() - t0:.0f}s", flush=True)
    return 0


def read_rooms(folder: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """(x, y, room number of each point, class names) of every room made."""
    xs, ys, room, names = [], [], [], None
    for k, name in enumerate(sorted(n for n in os.listdir(folder) if n.startswith("room-") and ".part" not in n)):
        with np.load(os.path.join(folder, name), allow_pickle=False) as z:
            names = names or z["names"].tolist()
            xs.append(z["x"])
            ys.append(z["y"])
            room.append(np.full(len(ys[-1]), k))
    if names is None:
        raise SystemExit(f"no rooms in {folder}: run make first")
    return np.concatenate(xs), np.concatenate(ys).astype(int), np.concatenate(room), names


def merge(y: np.ndarray, names: list[str], classes: list[str]) -> np.ndarray:
    """Labels as indexes into classes; -1 for a name classes does not have."""
    to = np.array([classes.index(n) if n in classes else -1 for n in names] + [-1])
    return to[np.asarray(y)]


def balanced(y, rng, per_class=PER_CLASS) -> np.ndarray:
    """Which points to train on: at most per_class of each class."""
    out = []
    for c in np.unique(y[y >= 0]):
        idx = np.flatnonzero(y == c)
        out.append(rng.choice(idx, min(len(idx), per_class), replace=False))
    return np.concatenate(out)


def finer_furniture(x, y, classes, model) -> np.ndarray:
    """y with each plain "furniture" point given the likeliest kind of furniture according to model."""
    y = y.copy()
    plain = np.flatnonzero(y == classes.index("furniture"))
    if len(plain):
        prob = pl.probabilities(x[plain], model)
        fitted = np.asarray(model["fitted_classes"])
        kinds = [k for k, c in enumerate(fitted) if classes[c] in pl.FURNITURE_KINDS | {"furniture"}]
        y[plain] = fitted[np.asarray(kinds)[prob[:, kinds].argmax(axis=1)]]
    return y


def as_judged(classes: list[str]) -> np.ndarray:
    """Every kind of furniture answered as furniture."""
    f = classes.index("furniture")
    return np.array([f if c in pl.FURNITURE_KINDS else i for i, c in enumerate(classes)])


def score_answers(got, want, classes) -> dict:
    """Shares of points right, overall and per class, over the classes the hand labels have."""
    present = np.unique(want)
    rows = {}
    for c in present:
        tp, n, said = ((got == c) & (want == c)).sum(), (want == c).sum(), (got == c).sum()
        rows[classes[c]] = {"points": int(n), "found": tp / n, "right": tp / said if said else 0.0,
                            "iou": tp / (n + said - tp)}  # fmt: skip
    return {
        "accuracy": float((got == want).mean()),
        "mean_iou": float(np.mean([r["iou"] for r in rows.values()])),
        "classes": {k: {a: float(b) for a, b in r.items()} for k, r in rows.items()},
    }


def show(results: dict) -> None:
    names = list(results)
    print(f"  {'':12} {'points':>9} " + " ".join(f"{n:>12}" for n in names))
    print(f"  {'points right':22} " + " ".join(f"{results[n]['accuracy']:>12.1%}" for n in names))
    print(f"  {'mean IoU':22} " + " ".join(f"{results[n]['mean_iou']:>12.3f}" for n in names))
    first = results[names[0]]["classes"]
    for c in sorted(first, key=lambda c: -first[c]["points"]):
        ious = " ".join(f"{results[n]['classes'][c]['iou']:>12.2f}" for n in names)
        print(f"  {c:12} {first[c]['points']:>9,} {ious}")
    print("  (IoU per class: 1 is perfect, 0 is never right)", flush=True)


def train(args) -> int:
    rng = np.random.default_rng(args.seed)
    hidden = tuple(int(h) for h in args.hidden.split(","))
    x, y, room, names = read_rooms(args.folder)
    classes = [n for n in names if n not in NOT_LEARNED]
    y = merge(y, names, classes)
    print(f"{room.max() + 1:,} made-up rooms, {len(y):,} sampled points")

    def fit(px, py):
        model = tpl._fit(px, py, hidden, args.seed)
        return model

    held = room >= 0.85 * (room.max() + 1)
    pick = np.flatnonzero(~held)[balanced(y[~held], rng)]
    t0 = time.time()
    made_up = fit(x[pick], y[pick])
    print(f"trained on made-up rooms alone in {time.time() - t0:.0f}s ({len(pick):,} points)")
    on_unseen = score_answers(tpl._predict(made_up, x[held], len(classes)), y[held], classes)
    print("made-up rooms it had not seen, every kind told apart:")
    show({"made-up": on_unseen})

    os.makedirs(args.work, exist_ok=True)
    tables = []
    for project in args.projects:
        tables += tpl.scan_table(project, args.work, frozenset(args.skip))
    for t in tables:
        t["y_global"] = merge(t["y"], t["classes"], classes)
        t["fine"] = finer_furniture(t["x"], t["y_global"], classes, made_up)
    judged = as_judged(classes)

    def learn(train_tables, both):
        hx, hy = tpl._sample([{**t, "y_global": t["fine" if both else "y_global"]} for t in train_tables], classes, rng)
        if not both:
            return fit(hx, judged[hy])
        repeat = max(1, round(args.real_share / (1 - args.real_share) * len(pick) / max(len(hy), 1)))
        return fit(np.concatenate([x[pick]] + [hx] * repeat), np.concatenate([y[pick]] + [hy] * repeat))

    def answers(folds):
        """Every labelled point answered three ways, each fold (train tables, test tables) on its own networks."""
        got, want = {"hand labels": [], "made-up": [], "both": []}, []
        for train_tables, test in folds:
            nets = {"hand labels": learn(train_tables, False), "made-up": made_up, "both": learn(train_tables, True)}
            for t in test:
                lab = t["y_global"] >= 0
                want.append(judged[t["y_global"][lab]])
                for k, net in nets.items():
                    got[k].append(judged[tpl._predict(net, t["x"][lab], len(classes))])
        want = np.concatenate(want)
        return {k: score_answers(np.concatenate(v), want, classes) for k, v in got.items()}

    results = {"made_up_unseen": on_unseen}
    places = sorted({t["project"] for t in tables})
    if len(places) > 1:
        for p in places:
            test = [t for t in tables if t["project"] == p]
            results[f"new_place_{places.index(p) + 1}"] = got = answers(
                [([t for t in tables if t["project"] != p], test)]
            )
            print(f"\n{p}, by networks that saw nothing of it:")
            show(got)
    results["each_scan_left_out"] = got = answers([(tables[:i] + tables[i + 1 :], [t]) for i, t in enumerate(tables)])
    print("\neach real scan left out in turn:")
    show(got)

    pick = balanced(y, rng)  # the rooms held back above join in now
    final = learn(tables, True)
    fitted = [classes[c] for c in final.pop("fitted_classes")]
    final.update(
        {
            "features": list(pl.FEATURES),
            "classes": fitted,
            "voxel_m": pl.VOXEL_M,
            "trained": datetime.date.today().isoformat(),
            # Counts only: project and scan names are the user's own, and this file may be published.
            "trained_on": [f"{room.max() + 1} made-up rooms", f"{len(tables)} hand-labelled scans"],
            "held_out_test": results,
        }
    )
    with open(args.out, "w") as fh:
        json.dump(final, fh, separators=(",", ":"))
    print(f"\nwrote {args.out} ({os.path.getsize(args.out) / 1024:.0f} KB)")
    return 0


def make_or_train() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(required=True)
    m = sub.add_parser("make", help="furnish and scan the rooms")
    m.add_argument("folder")
    m.add_argument("--rooms", type=int, default=1500)
    m.add_argument("--first", type=int, default=0, help="number of the first room: the same number is the same room")
    m.add_argument("--catalogue", help="real furniture models from tools/fetch_furniture_models.py")
    m.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    m.set_defaults(run=make)
    t = sub.add_parser("train", help="train, and compare on real labelled scans")
    t.add_argument("folder")
    t.add_argument("projects", nargs="+")
    t.add_argument("--out", required=True)
    t.add_argument("--work", default="/tmp/point-label-features")
    t.add_argument("--hidden", default="64,64")
    t.add_argument("--real-share", type=float, default=0.5, help="how much of the training is hand-labelled points")
    t.add_argument("--seed", type=int, default=1)
    t.add_argument("--skip", action="append", default=[], help="a label id to leave out (repeat for more)")
    t.set_defaults(run=train)
    args = ap.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(make_or_train())
