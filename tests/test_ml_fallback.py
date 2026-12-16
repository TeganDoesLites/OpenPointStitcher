"""open_point_stitch/ml: the model backend falls back cleanly, the clutter filter keeps structure, and self-training
only keeps a model that does at least as well on hand labels."""
from __future__ import annotations

import os
import sys
import contextlib
import json
import tempfile

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from open_point_stitch import point_labels as pl  # noqa: E402
from open_point_stitch.ml import backend  # noqa: E402
from open_point_stitch.ml.clutter import geometric_structure, structure_mask  # noqa: E402
from open_point_stitch.ml.self_train import keep_new_model, pseudo_labels  # noqa: E402


@contextlib.contextmanager
def _models_dir():
    """An empty models folder, set as OPENPOINT_MODELS for the length of the block."""
    old = os.environ.get("OPENPOINT_MODELS")
    with tempfile.TemporaryDirectory() as d:
        os.environ["OPENPOINT_MODELS"] = d
        try:
            yield d
        finally:
            if old is None:
                os.environ.pop("OPENPOINT_MODELS", None)
            else:
                os.environ["OPENPOINT_MODELS"] = old


def test_no_models_means_classical_fallback():
    with _models_dir():
        assert backend.load("point_labels") is None
        st = backend.status()
        assert st["models"]["point_labels"]["used"].startswith("none")


def test_json_model_loads_without_tflite():
    model = {"features": ["a", "b"], "classes": ["wall", "furniture"], "mean": [0, 0], "scale": [1, 1],
             "layers": [[[[1.0, -1.0], [0.0, 0.0]], [0.0, 0.0]]]}
    with _models_dir() as d:
        with open(os.path.join(d, "point_labels.json"), "w") as fh:
            json.dump(model, fh)
        with open(os.path.join(d, "point_labels.tflite"), "wb") as fh:
            fh.write(b"not a real model")                            # ignored or refused, never fatal
        p = backend.load("point_labels", ["a", "b"])
        assert p is not None and p.source == "json"
        prob = p.predict(np.array([[2.0, 0.0], [-2.0, 0.0]]))
        assert prob.argmax(axis=1).tolist() == [0, 1]
        assert backend.load("point_labels", ["other"]) is None         # wrong features: refused


def test_shipped_classifier_is_found():
    p = backend.load("point_labels", list(pl.FEATURES))
    assert p is not None and "wall" in p.classes


def _room_with_sofa(seed=0):
    rng = np.random.default_rng(seed)
    n = 4000
    wall = np.column_stack([rng.uniform(0, 4, n), np.zeros(n), rng.uniform(0, 2.5, n)])
    floor = np.column_stack([rng.uniform(0, 4, n), rng.uniform(0, 3, n), np.zeros(n)])
    ceil = np.column_stack([rng.uniform(0, 4, n), rng.uniform(0, 3, n), np.full(n, 2.5)])
    sofa_back = np.column_stack([rng.uniform(1, 3, 1500), np.full(1500, 1.5), rng.uniform(0.4, 0.9, 1500)])
    sofa_seat = np.column_stack([rng.uniform(1, 3, 1500), rng.uniform(1.0, 1.5, 1500), np.full(1500, 0.45)])
    pts = np.vstack([wall, floor, ceil, sofa_back, sofa_seat]) + 0.0
    pts = pts + rng.normal(0, 0.003, pts.shape)
    truth = np.r_[np.ones(3 * n, bool), np.zeros(3000, bool)]
    return pts, truth


def test_geometric_structure_keeps_room_drops_sofa():
    pts, truth = _room_with_sofa()
    got = geometric_structure(pts, ceiling=2.5)
    assert got[truth].mean() > 0.9
    assert (~got[~truth]).mean() > 0.9


def test_structure_mask_without_raw_is_geometric():
    pts, _ = _room_with_sofa()
    _, how = structure_mask(pts)
    assert how == "geometric"


def test_pseudo_labels_need_both_views_to_agree():
    classes = ["wall", "furniture"]
    prob = np.array([[0.95, 0.05], [0.95, 0.05], [0.6, 0.4], [0.02, 0.98]])
    geo = np.array([True, False, True, False])
    y = pseudo_labels(prob, classes, geo, min_confidence=0.9)
    assert y.tolist() == [0, -1, -1, 1]


def test_new_model_kept_only_if_no_worse_on_hand_labels():
    base = {"accuracy": 0.78, "mean_iou": 0.38}
    assert keep_new_model(base, {"accuracy": 0.80, "mean_iou": 0.379})[0]
    assert not keep_new_model(base, {"accuracy": 0.77, "mean_iou": 0.50})[0]
    assert not keep_new_model(base, {"accuracy": 0.80, "mean_iou": 0.30})[0]


if __name__ == "__main__":
    from support import run_tests
    raise SystemExit(run_tests(globals()))
