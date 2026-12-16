"""Self-training for the point classifier: let it learn from scans nobody has labelled.

A point on an unlabelled scan becomes a training example (a pseudo-label) only when two independent views agree:
  - the current classifier is at least min_confidence sure of its class, and
  - the geometric structure test (ml.clutter.geometric_structure) agrees on whether that class is structure
    (wall, floor, ceiling) or clutter.
Everything else stays unlabelled. Each class is capped per scan so walls and floors do not drown the rest.

Whether the result is kept is decided on the hand-drawn labels only, never on pseudo-labels: each labelled scan is
held out in turn, a network trained on the other labelled scans, and the same again with the pseudo-labels added
(pseudo-labels for that fold come from the fold's own network, so the held-out scan never leaks into them). The
new model is written only if it is at least as accurate on the held-out scans, and its mean IoU no worse than
IOU_SLACK below. tools/self_train_point_labels.py runs it."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .clutter import STRUCTURE_CLASSES

PER_CLASS_PER_SCAN = 3000
IOU_SLACK = 0.01


@dataclass
class Pseudo:
    x: np.ndarray       # (m, features)
    y: np.ndarray       # (m,) class index in the model's class list


def pseudo_labels(prob: np.ndarray, classes: list, geometric: np.ndarray, min_confidence: float = 0.9,
                  per_class: int = PER_CLASS_PER_SCAN, rng: np.random.Generator | None = None) -> np.ndarray:
    """(n,) class index for points both views agree on, -1 elsewhere. prob: (n, classes) from the classifier;
    geometric: (n,) bool structure answer for the same points."""
    rng = rng or np.random.default_rng(0)
    best = prob.argmax(axis=1)
    sure = prob.max(axis=1) >= min_confidence
    struct_cls = np.array([c in STRUCTURE_CLASSES for c in classes])
    agree = struct_cls[best] == np.asarray(geometric, bool)
    y = np.where(sure & agree, best, -1)
    for c in range(len(classes)):
        idx = np.flatnonzero(y == c)
        if len(idx) > per_class:
            drop = rng.choice(idx, len(idx) - per_class, replace=False)
            y[drop] = -1
    return y


def keep_new_model(baseline: dict, candidate: dict, iou_slack: float = IOU_SLACK) -> tuple[bool, str]:
    """Whether a self-trained model replaces the current one, judged on held-out hand labels, and why."""
    da = candidate["accuracy"] - baseline["accuracy"]
    di = candidate["mean_iou"] - baseline["mean_iou"]
    msg = (f"held-out accuracy {baseline['accuracy']:.1%} -> {candidate['accuracy']:.1%}, "
           f"mean IoU {baseline['mean_iou']:.2f} -> {candidate['mean_iou']:.2f}")
    if da >= 0 and di >= -iou_slack:
        return True, "kept: " + msg
    return False, "not kept: " + msg
