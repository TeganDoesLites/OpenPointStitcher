"""What each point of a scan is - wall, floor, ceiling, door, furniture and the rest - from a small trained network
over each point's shape, height and colour. Learned from the labels drawn in review (tools/train_point_labels.py);
running it needs numpy and scipy only. Suggestions only: nothing in alignment or export reads them yet.

The network sees the scan levelled with its floor at height 0 (levelled_points), thinned to one point per VOXEL_M
cube; every point of the full scan then takes the answer of the point kept from its cube."""

from __future__ import annotations

import os

import numpy as np
from scipy.spatial import cKDTree

from .lib.files import TrainedModel

# The review labels that are a particular kind of furniture, loose clutter included (workspace.html LABEL_CLASSES).
# Whatever asks "is this furniture?" takes them all as furniture, and training does too until a kind has enough points
# of its own.
FURNITURE_KINDS = frozenset(
    {
        "fridge",
        "oven",
        "dishwasher",
        "washer",
        "counter top",
        "bed",
        "bookshelf",
        "sofa",
        "table",
        "chair",
        "clutter",
    }
)
VOXEL_M = 0.04
NEAR_K, WIDE_K = 16, 48  # neighbours for the local shape, close up and wider
COLUMN_M = 0.25  # plan cells for the column features
FEATURES = (
    "height",
    "below_ceiling",
    "height_share",
    "near_linear",
    "near_planar",
    "near_scatter",
    "near_upright",
    "near_log_radius",
    "wide_linear",
    "wide_planar",
    "wide_scatter",
    "wide_upright",
    "wide_log_radius",
    "column_bottom",
    "column_top",
    "column_log_points",
    "above_column_bottom",
    "below_column_top",
    "red",
    "green",
    "blue",
    "brightness",
    "saturation",
    "log_range",
)
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "point_labels.json")
_MODEL = TrainedModel(MODEL_PATH, FEATURES, "the point classifier")
_CHUNK = 20000


def thin(points: np.ndarray, voxel: float = VOXEL_M) -> tuple[np.ndarray, np.ndarray]:
    """(index of one point per voxel, which kept point each input point belongs to)."""
    keys = np.floor(points / voxel).astype(np.int64)
    _, first, inverse = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    return first, inverse.reshape(-1)


def ceiling_height(levelled: np.ndarray) -> float:
    """The scan's ceiling above its floor: the highest well-filled 5 cm height band above 1.8 m, else the 99.5th
    percentile of height."""
    h = levelled[:, 2]
    high = h[(h > 1.8) & (h < 6.0)]
    if len(high) > 200:
        counts, edges = np.histogram(high, bins=np.arange(1.8, 6.05, 0.05))
        full = np.flatnonzero(counts >= 0.25 * counts.max())
        return float(edges[full[-1]] + 0.025)
    return float(max(np.percentile(h, 99.5), 2.0))


def _shape(points: np.ndarray, tree: cKDTree, k: int) -> np.ndarray:
    """(n, 5): linearity, planarity, scattering, |normal z|, log distance to the k-th neighbour."""
    out = np.zeros((len(points), 5))
    k = min(k, len(points))
    for s in range(0, len(points), _CHUNK):
        q = points[s : s + _CHUNK]
        dist, idx = tree.query(q, k=k)
        nb = points[idx] - points[idx].mean(axis=1, keepdims=True)
        cov = np.einsum("nki,nkj->nij", nb, nb) / k
        val, vec = np.linalg.eigh(cov)  # ascending
        l3, l2, l1 = [np.maximum(val[:, i], 1e-12) for i in range(3)]
        out[s : s + _CHUNK] = np.column_stack(
            [(l1 - l2) / l1, (l2 - l3) / l1, l3 / l1, np.abs(vec[:, 2, 0]), np.log(np.maximum(dist[:, -1], 1e-3))]
        )
    return out


def _columns(levelled: np.ndarray) -> np.ndarray:
    """(n, 3): lowest and highest point of the point's COLUMN_M plan cell, and log of its point count."""
    keys = np.floor(levelled[:, :2] / COLUMN_M).astype(np.int64)
    _, inv, cnt = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    lo = np.full(cnt.size, np.inf)
    hi = np.full(cnt.size, -np.inf)
    np.minimum.at(lo, inv, levelled[:, 2])
    np.maximum.at(hi, inv, levelled[:, 2])
    return np.column_stack([lo[inv], hi[inv], np.log(cnt[inv])])


def features(levelled: np.ndarray, colors: np.ndarray | None, raw: np.ndarray) -> np.ndarray:
    """(n, len(FEATURES)) for thinned points: levelled (floor at 0), their colours 0..1 (or None) and raw positions
    (the range is measured from the raw origin, a stand-in for where the phone was)."""
    tree = cKDTree(levelled)
    ceiling = ceiling_height(levelled)
    h = levelled[:, 2]
    col = _columns(levelled)
    if colors is None:
        rgb = np.full((len(levelled), 3), 0.5)
    else:
        rgb = np.asarray(colors, float)  # 0..1, as read_pts gives them
    mx, mn = rgb.max(axis=1), rgb.min(axis=1)
    return np.column_stack(
        [
            h,
            ceiling - h,
            h / ceiling,
            _shape(levelled, tree, NEAR_K),
            _shape(levelled, tree, WIDE_K),
            col[:, 0],
            col[:, 1],
            col[:, 2],
            h - col[:, 0],
            col[:, 1] - h,
            rgb,
            rgb.mean(axis=1),
            (mx - mn) / np.maximum(mx, 1e-3),
            np.log(np.maximum(np.linalg.norm(raw[:, :2], axis=1), 0.1)),
        ]
    )


def load_model(path: str | None = None) -> dict:
    return _MODEL.load(path)


def probabilities(feats: np.ndarray, model: dict) -> np.ndarray:
    """(n, classes): the network's softmax. model: mean, scale, layers [[W, b], ...] (relu between them)."""
    x = (feats - np.asarray(model["mean"])) / np.asarray(model["scale"])
    layers = model["layers"]
    for i, (w, b) in enumerate(layers):
        x = x @ np.asarray(w) + np.asarray(b)
        if i < len(layers) - 1:
            x = np.maximum(x, 0.0)
    x -= x.max(axis=1, keepdims=True)
    e = np.exp(x)
    return e / e.sum(axis=1, keepdims=True)


def as_furniture(prob: np.ndarray, classes: list[str]) -> tuple[np.ndarray, list[str]]:
    """(prob, classes) with every FURNITURE_KINDS column added into "furniture", so a point the network splits between
    a fridge and a table still counts as the furniture it surely is."""
    kinds = [i for i, c in enumerate(classes) if c in FURNITURE_KINDS]
    if not kinds:
        return prob, list(classes)
    kept = [i for i in range(len(classes)) if i not in kinds]
    names, out = [classes[i] for i in kept], prob[:, kept]
    if "furniture" not in names:
        names, out = names + ["furniture"], np.column_stack([out, np.zeros(len(out))])
    out[:, names.index("furniture")] += prob[:, kinds].sum(axis=1)
    return out, names


def classify(
    raw: np.ndarray,
    colors: np.ndarray | None,
    level_rotation,
    floor_z: float | None,
    model: dict | None = None,
    furniture_as_one: bool = False,
) -> tuple[list[str], np.ndarray, np.ndarray]:
    """(class names, class index per point of raw, confidence per point). furniture_as_one: every kind of furniture is
    answered as "furniture"."""
    from .lib.poses import levelled_points

    model = model or load_model()
    keep, owner = thin(raw)
    lev = levelled_points(raw[keep], level_rotation, floor_z)
    prob = probabilities(features(lev, None if colors is None else np.asarray(colors)[keep], raw[keep]), model)
    classes = list(model["classes"])
    if furniture_as_one:
        prob, classes = as_furniture(prob, classes)
    best = prob.argmax(axis=1)
    return classes, best[owner], prob.max(axis=1)[owner]
