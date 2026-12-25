"""The point classifier (open_point_stitch/point_labels.py): its network runs as trained, every point of a scan gets
an answer, the shipped model tells floor, ceiling, walls and a bed apart in a plain generated room, and the workspace offers
every label once."""

from __future__ import annotations

import os
import re
import sys

import numpy as np


from folders import ROOT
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
    sheet(
        n // 20,
        lambda u: np.column_stack([1.5 + u[:, 0] * 0.8, 2.0 + u[:, 1] * 1.6, np.full(len(u), 0.45)]),
        "furniture",
    )
    pts = np.concatenate(parts) + rng.normal(0, 0.004, (sum(len(p) for p in parts), 3))
    keep = ~((np.array(kinds) == "floor") & (pts[:, 0] > 1.5) & (pts[:, 0] < 2.3) & (pts[:, 1] > 2) & (pts[:, 1] < 3.6))
    colours = np.where(np.array(kinds)[:, None] == "floor", 0.55, 0.85) * np.ones((len(pts), 3))
    return pts[keep], colours[keep], np.array(kinds)[keep]


def test_the_network_runs_as_written():
    rng = np.random.default_rng(1)
    model = {
        "mean": [0.0] * 3,
        "scale": [1.0] * 3,
        "classes": ["a", "b"],
        "layers": [[rng.normal(size=(3, 4)).tolist(), [0.0] * 4], [rng.normal(size=(4, 2)).tolist(), [0.0, 0.0]]],
    }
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


def test_every_kind_of_furniture_counts_as_furniture_when_asked():
    classes = ["wall", "fridge", "furniture", "table"]
    prob = np.array([[0.4, 0.3, 0.1, 0.2], [0.7, 0.1, 0.1, 0.1]])
    got, names = pl.as_furniture(prob, classes)
    assert names == ["wall", "furniture"] and np.allclose(got, [[0.4, 0.6], [0.7, 0.3]])
    got, names = pl.as_furniture(prob[:, :2], ["wall", "fridge"])  # a model that never learned plain furniture
    assert names == ["wall", "furniture"] and np.allclose(got, prob[:, :2])
    assert pl.as_furniture(prob, ["wall", "door", "furniture", "sink"])[0] is prob  # nothing to add up


def test_a_kind_with_too_few_points_is_learned_as_furniture():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import train_point_labels as tpl

    many, few = tpl.MIN_CLASS_POINTS, 5
    y = [0] * many + [1] * few + [2] * many + [3] * few + [-1]
    table = {"y": y, "classes": ["furniture", "fridge", "bed", "toilet"]}
    classes, counts, dropped = tpl.settle_classes([table])
    assert classes == ["furniture", "bed"] and counts["furniture"] == many + few and dropped == {"toilet": few}
    said = [classes[k] if k >= 0 else None for k in table["y_global"]]
    assert said == ["furniture"] * (many + few) + ["bed"] * many + [None] * (few + 1)


def test_the_workspace_offers_every_label_once():
    with open(os.path.join(ROOT, "workspace.html"), encoding="utf-8") as fh:
        page = fh.read()
    listed = re.findall(r"\['([^']+)','[^']+',\[", re.search(r"const LABEL_CLASSES=\[(.*?)\];", page, re.S).group(1))
    groups = re.search(r"const LABEL_GROUPS=\[(.*?)\];", page, re.S).group(1)
    grouped = [k for kinds in re.findall(r"',\[(.*?)\]", groups, re.S) for k in re.findall(r"'([^']+)'", kinds)]
    assert {"person", "animal", "furniture"} | pl.FURNITURE_KINDS <= set(listed)
    assert sorted(grouped) == sorted(listed) and len(set(listed)) == len(listed)
