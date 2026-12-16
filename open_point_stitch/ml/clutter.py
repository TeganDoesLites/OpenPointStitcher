"""Permanent structure versus clutter, so registration can match the building and not the furniture.

Two ways to decide, the learned one used only when it can be:
  - learned: the point classifier (point_labels, through ml.backend) calls each point wall, floor, ceiling,
    furniture and so on. STRUCTURE_CLASSES are structure; everything else is clutter. Only points it is at least
    min_confidence sure of are trusted; the rest take the geometric answer.
  - geometric (always available): a point is structure when it is in the floor band, in the ceiling band, or on an
    upright surface whose plan cell runs from low down to near the ceiling, or at least WALL_MIN_SPAN_M tall. A
    sofa, a table or a chair stops short of both; a full-height wardrobe does not, and counts as structure, which
    for registration is harmless (it is as fixed as a wall for the length of a survey).

Points are levelled with the floor at 0 (lib.poses.levelled_points)."""
from __future__ import annotations

from typing import Optional

import numpy as np

FLOOR_BAND_M = 0.08          # floor-height setting: points this close to the floor are floor
CEILING_BAND_M = 0.15        # points this close below the ceiling are ceiling
WALL_CELL_M = 0.10           # plan cell for the wall test
WALL_MIN_SPAN_M = 1.6        # an upright cell this tall counts as wall even if it stops short of the ceiling
WALL_REACH_M = 0.35          # ... or one reaching within this of the floor and of the ceiling
UPRIGHT_NZ = 0.35            # a point is on an upright surface when |normal z| is below this
STRUCTURE_CLASSES = frozenset({"wall", "floor", "ceiling", "half wall"})


def geometric_structure(levelled: np.ndarray, normals: Optional[np.ndarray] = None,
                        ceiling: Optional[float] = None,
                        floor_band: float = FLOOR_BAND_M, ceiling_band: float = CEILING_BAND_M,
                        cell: float = WALL_CELL_M, wall_min_span: float = WALL_MIN_SPAN_M) -> np.ndarray:
    """(n,) bool: True for floor, ceiling and wall points. normals are estimated when not given."""
    from ..point_labels import ceiling_height

    pts = np.asarray(levelled, dtype=float)
    if len(pts) == 0:
        return np.zeros(0, bool)
    if ceiling is None:
        ceiling = ceiling_height(pts)
    if normals is None:
        from ..find_edges import normals_and_spread
        normals, _ = normals_and_spread(pts)
    h = pts[:, 2]
    floor = h < floor_band
    ceil = h > ceiling - ceiling_band
    upright = np.abs(normals[:, 2]) < UPRIGHT_NZ
    keys = np.floor(pts[:, :2] / cell).astype(np.int64)
    _, inv = np.unique(keys, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    n_cells = inv.max() + 1
    lo = np.full(n_cells, np.inf)
    hi = np.full(n_cells, -np.inf)
    up_h = np.where(upright, h, np.nan)
    ok = ~np.isnan(up_h)
    np.minimum.at(lo, inv[ok], up_h[ok])
    np.maximum.at(hi, inv[ok], up_h[ok])
    span = hi - lo
    tall = (span >= wall_min_span) | ((lo <= WALL_REACH_M) & (hi >= ceiling - WALL_REACH_M))
    wall = upright & tall[inv]
    return floor | ceil | wall


def structure_mask(levelled: np.ndarray, raw: Optional[np.ndarray] = None, colors: Optional[np.ndarray] = None,
                   normals: Optional[np.ndarray] = None, use_learned: bool = True,
                   min_confidence: float = 0.8) -> tuple[np.ndarray, str]:
    """(mask, how): structure points, and "learned+geometric" or "geometric" for which path decided.

    raw (the scan's own frame, for the classifier's range feature) is needed for the learned path; without it, or
    without a model, the geometric answer is returned on its own."""
    geo = geometric_structure(levelled, normals)
    if not use_learned or raw is None:
        return geo, "geometric"
    from .. import point_labels as pl
    from .backend import load

    model = load("point_labels", list(pl.FEATURES))
    if model is None:
        return geo, "geometric"
    keep, owner = pl.thin(np.asarray(levelled))
    feats = pl.features(np.asarray(levelled)[keep], None if colors is None else np.asarray(colors)[keep],
                        np.asarray(raw)[keep])
    prob = model.predict(feats)
    best = prob.argmax(axis=1)
    sure = prob.max(axis=1) >= min_confidence
    is_struct = np.array([c in STRUCTURE_CLASSES for c in model.classes])[best]
    learned = is_struct[owner]
    trusted = sure[owner]
    out = np.where(trusted, learned, geo)
    return out, f"learned+geometric ({model.source})"
