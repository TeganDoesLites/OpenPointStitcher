"""The point classifier (open_point_stitch/point_labels.py): its network runs as trained, every point of a scan gets
an answer, the shipped model tells floor, ceiling, walls and a bed apart in a plain generated room, and the bench offers
person and animal labels."""
from __future__ import annotations

import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from open_point_stitch import point_labels as pl  # noqa: E402


def _room(rng, n=60000):
    """A 4 x 5 m room 2.5 m high with a 0.8 x 1.6 x 0.45 m bed, in its own levelled frame; (points, colours, kind)."""
    parts, kinds = [], []

    def sheet(m, f, kind):
        u = rng.random((m, 2))
        parts.append(f(u))
        kinds.extend([kind] * m)

    sheet(n // 4, lambda u: np.column_stack([u[:, 0] * 4, u[:, 1] * 5, np.zeros(len(u))]), "floor")
    sheet(n // 5, lambda u: np.column_stack([u[:, 0] * 4, u[:, 1] * 5, np.full(len(u), 2.5)]), "ceiling")
    for x in (0.0, 4.0):
        sheet(n // 10, lambda u, x=x: np.column_stack([np.full(len(u), x), u[:, 0] * 5, u[:, 1] * 2.5]), "wall")
    for y in (0.0, 5.0):
        sheet(n // 12, lambda u, y=y: np.column_stack([u[:, 0] * 4, np.full(len(u), y), u[:, 1] * 2.5]), "wall")
    sheet(n // 20, lambda u: np.column_stack([1.5 + u[:, 0] * 0.8, 2.0 + u[:, 1] * 1.6, np.full(len(u), 0.45)]),
          "furniture")
    pts = np.concatenate(parts) + rng.normal(0, 0.004, (sum(len(p) for p in parts), 3))
    keep = ~((np.array(kinds) == "floor") & (pts[:, 0] > 1.5) & (pts[:, 0] < 2.3) & (pts[:, 1] > 2) & (pts[:, 1] < 3.6))
    colours = np.where(np.array(kinds)[:, None] == "floor", 0.55, 0.85) * np.ones((len(pts), 3))
    return pts[keep], colours[keep], np.array(kinds)[keep]


def test_the_network_runs_as_written():
    rng = np.random.default_rng(1)
    model = {"mean": [0.0] * 3, "scale": [1.0] * 3, "classes": ["a", "b"],
             "layers": [[rng.normal(size=(3, 4)).tolist(), [0.0] * 4], [rng.normal(size=(4, 2)).tolist(), [0.0, 0.0]]]}
    x = rng.normal(size=(50, 3))
    want = np.maximum(x @ np.array(model["layers"][0][0]), 0) @ np.array(model["layers"][1][0])
    want = np.exp(want - want.max(axis=1, keepdims=True))
    want /= want.sum(axis=1, keepdims=True)
    assert np.allclose(pl.probabilities(x, model), want)


def test_every_point_gets_an_answer_and_features_are_finite():
    pts, col, _ = _room(np.random.default_rng(2), 20000)
    keep, owner = pl.thin(pts)
    assert len(owner) == len(pts) and owner.max() == len(keep) - 1
    f = pl.features(pts[keep], col[keep], pts[keep])
    assert f.shape == (len(keep), len(pl.FEATURES)) and np.isfinite(f).all()
    assert abs(pl.ceiling_height(pts) - 2.5) < 0.06


def test_the_shipped_model_knows_a_plain_room():
    model = pl.load_model()
    assert list(model["features"]) == list(pl.FEATURES)
    pts, col, kind = _room(np.random.default_rng(3))
    names, idx, conf = pl.classify(pts, col, np.eye(3), 0.0, model)
    said = np.array(names)[idx]
    assert len(said) == len(pts) and conf.min() > 0
    # Walls lose their bottom and top few centimetres to floor and ceiling (79% found on held-out real scans).
    for k, least in (("floor", 0.9), ("ceiling", 0.9), ("wall", 0.65), ("furniture", 0.8)):
        share = float((said[kind == k] == k).mean())
        assert share > least, f"{k}: only {share:.0%} of its points called {k}"


def test_the_bench_offers_person_and_animal_labels():
    with open(os.path.join(HERE, "..", "placement_bench.html"), encoding="utf-8") as fh:
        page = fh.read()
    listed = re.search(r"const LABEL_CLASSES=\[(.*?)\];", page, re.S).group(1)
    for cls in ("person", "animal"):
        assert f"['{cls}'," in listed, cls


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except AssertionError as exc:
                failed += 1
                print(f"FAIL {name}: {exc}")
    sys.exit(1 if failed else 0)
