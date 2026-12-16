"""The slice stack (slice_stack.py) and the detectors built on it (slice_detect.py), on synthetic rooms: a soffit, a
hanging duct, a door into a closet, a window, a curved wall and a pitched vault."""
from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from open_point_stitch import slice_stack  # noqa: E402
from open_point_stitch.slice_detect import ceiling_features, curved_walls, openings  # noqa: E402

S = 0.03   # point spacing


def _grid(a0, a1, b0, b1):
    a, b = np.meshgrid(np.arange(a0, a1, S), np.arange(b0, b1, S))
    return a.ravel(), b.ravel()


def _wall_x(x, y0, y1, z0=0.0, z1=3.0, holes=()):
    y, z = _grid(y0, y1, z0, z1)
    keep = np.ones(len(y), bool)
    for (ya, yb, za, zb) in holes:
        keep &= ~((y > ya) & (y < yb) & (z > za) & (z < zb))
    return np.column_stack([np.full(keep.sum(), x), y[keep], z[keep]])


def _wall_y(y, x0, x1, z0=0.0, z1=3.0, holes=()):
    x, z = _grid(x0, x1, z0, z1)
    keep = np.ones(len(x), bool)
    for (xa, xb, za, zb) in holes:
        keep &= ~((x > xa) & (x < xb) & (z > za) & (z < zb))
    return np.column_stack([x[keep], np.full(keep.sum(), y), z[keep]])


def _flat(z, x0, x1, y0, y1, skip=None):
    x, y = _grid(x0, x1, y0, y1)
    keep = np.ones(len(x), bool) if skip is None else ~skip(x, y)
    return np.column_stack([x[keep], y[keep], np.full(keep.sum(), z)])


def _room():
    """8 x 6 m, ceiling 3 m. Soffit at 2.6 m along y 5.4..6; a duct hanging 2.55..2.75 m over x 2..6, y 2.9..3.2;
    a door gap in wall y=0 at x 3..3.9 up to 2.1 m into a 0.7 m deep closet; a window in wall x=8 at y 2..3.2,
    0.9..2.1 m."""
    rng = np.random.default_rng(0)
    parts = [
        _flat(0.0, 0, 8, 0, 6),
        _flat(3.0, 0, 8, 0, 5.4),
        _flat(2.6, 0, 8, 5.4, 6),
        _wall_y(5.4, 0, 8, 2.6, 3.0),                                       # soffit face
        _wall_y(0.0, 0, 8, holes=[(3.0, 3.9, -1, 2.1)]),
        _wall_y(6.0, 0, 8, 0, 2.6),
        _wall_x(0.0, 0, 6),
        _wall_x(8.0, 0, 6, holes=[(2.0, 3.2, 0.9, 2.1)]),
        # duct: underside, two sides, top
        _flat(2.55, 2, 6, 2.9, 3.2), _flat(2.75, 2, 6, 2.9, 3.2),
        _wall_y(2.9, 2, 6, 2.55, 2.75), _wall_y(3.2, 2, 6, 2.55, 2.75),
        # closet behind the door: back wall, sides, floor and its own ceiling
        _wall_y(-0.7, 2.8, 4.1, 0, 2.4), _wall_x(2.8, -0.7, 0, 0, 2.4), _wall_x(4.1, -0.7, 0, 0, 2.4),
        _flat(0.0, 2.8, 4.1, -0.7, 0), _flat(2.4, 2.8, 4.1, -0.7, 0),
    ]
    p = np.vstack(parts)
    return p + rng.normal(0, 0.004, p.shape)


def test_stack_profiles():
    st = slice_stack.build(_room())
    wall = st.profile([-0.05, 3.0]) | st.profile([0.05, 3.0])          # the wall sits on a cell boundary
    assert wall[st.band_index(0.5):st.band_index(2.5)].all()
    middle = st.profile([1.0, 1.0])
    top = st.band_index(3.0)
    assert middle[0] and middle[top - 1:top + 1].any() and not middle[st.band_index(1.5)]


def test_soffit_and_hanging_duct():
    main, feats = ceiling_features(slice_stack.build(_room()))
    assert abs(main - 3.0) < 0.06
    kinds = {f.kind for f in feats}
    assert "soffit or duct run" in kinds, kinds
    soffit = [f for f in feats if f.kind == "soffit or duct run"][0]
    assert abs(soffit.height_m - 2.6) < 0.08 and soffit.length_m > 6
    hanging = [f for f in feats if f.kind.startswith("hanging")]
    assert hanging, kinds
    assert abs(hanging[0].height_m - 2.55) < 0.08 and hanging[0].length_m > 3


def test_door_into_closet_and_window():
    walls = [{"x1": 0, "y1": 0, "x2": 8, "y2": 0}, {"x1": 8, "y1": 0, "x2": 8, "y2": 6}]
    found = openings(_room(), walls, viewpoint=(4.0, 3.0))
    doors = [o for o in found if o.kind in ("door", "doorway")]
    wins = [o for o in found if o.kind == "window"]
    assert len(doors) == 1 and len(wins) == 1, [o.summary for o in found]
    d = doors[0]
    assert abs(d.centre[0] - 3.45) < 0.1 and abs(d.width_m - 0.9) < 0.15
    assert abs(d.head_m - 2.1) < 0.1
    assert d.leads_to == "closet", d.summary
    w = wins[0]
    assert abs(w.sill_m - 0.9) < 0.1 and abs(w.head_m - 2.1) < 0.1 and abs(w.width_m - 1.2) < 0.15


def test_curved_wall():
    rng = np.random.default_rng(1)
    ang = np.arange(0, np.pi / 2, S / 5)
    z = np.arange(0, 3, S)
    a, h = np.meshgrid(ang, z)
    arc = np.column_stack([5 * np.cos(a.ravel()), 5 * np.sin(a.ravel()), h.ravel()])
    pts = np.vstack([arc, _flat(0, 0, 5, 0, 5), _flat(3.0, 0, 5, 0, 5)])
    pts += rng.normal(0, 0.004, pts.shape)
    cw = curved_walls(slice_stack.build(pts))
    assert len(cw) == 1
    assert abs(cw[0].radius_m - 5) < 0.15 and np.linalg.norm(cw[0].centre) < 0.2
    assert 70 < cw[0].length_m / 5 * 180 / np.pi < 100


def test_straight_wall_is_not_curved():
    pts = np.vstack([_wall_x(0, 0, 6), _flat(0, 0, 4, 0, 6), _flat(3, 0, 4, 0, 6)])
    assert curved_walls(slice_stack.build(pts)) == []


def test_pitched_vault():
    x, y = _grid(0, 8, 0, 6)
    z = 3.0 + 0.5 * (4 - np.abs(x - 4))            # ridge along y at x = 4, 3 m at the walls, 5 m at the ridge
    roof = np.column_stack([x, y, z])
    pts = np.vstack([roof, _flat(0, 0, 8, 0, 6)])
    main, feats = ceiling_features(slice_stack.build(pts))
    v = [f for f in feats if f.kind == "vault (pitched)"]
    assert len(v) == 2, [(f.kind, round(f.slope_deg)) for f in feats]
    assert all(abs(f.slope_deg - np.degrees(np.arctan(0.5))) < 3 for f in v)


if __name__ == "__main__":
    from support import run_tests
    raise SystemExit(run_tests(globals()))
