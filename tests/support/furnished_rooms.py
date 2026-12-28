"""Made-up furnished rooms scanned by the handheld capture, every point labelled with what was put there: training
data for the point classifier (tools/train_on_made_up_rooms.py), so nobody has to draw those labels by hand.

A room is layout_scan's shell (walls, trim, windows, doorways, lights) plus furniture. Furniture is either built here
from boxes, cylinders, cushions and folded cloth, or, when a catalogue folder is given, a real product's 3D model
prepared by tools/fetch_furniture_models.py. Labels are the review labels (workspace.html LABEL_CLASSES).

    room = furnish(rng)                       # what stands where
    scan = scan_room(room, rng)               # what a phone would record there

Every piece faces -y in its own frame, its back at +y, its base at z = 0, centred on x and y. Metres."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

import numpy as np
import open3d as o3d

import handheld
import layout_scan
import phone_scanner

# handheld.LABELS first, so its numbers (and "stray") mean the same here.
LABELS = handheld.LABELS + (
    "half wall", "curtain", "sink", "tub", "toilet", "fridge", "oven", "dishwasher", "washer", "counter top", "bed",
    "bookshelf", "sofa", "table", "chair", "clutter",
)  # fmt: skip
WHITE, STEEL, BLACK = (0.93, 0.93, 0.91), (0.62, 0.63, 0.65), (0.07, 0.07, 0.08)
WOODS = ((0.62, 0.47, 0.32), (0.33, 0.22, 0.15), (0.78, 0.65, 0.48), (0.45, 0.28, 0.17), (0.20, 0.15, 0.12))


# ---- shapes ----


@dataclass
class Piece:
    """Triangles with a colour and a label each, and the plan boxes a person walks round."""

    v: list = field(default_factory=list)
    f: list = field(default_factory=list)
    colour: list = field(default_factory=list)
    label: list = field(default_factory=list)
    n: int = 0

    def add(self, v, f, colour, label):
        v, f = np.asarray(v, float), np.asarray(f, np.int64)
        c = np.asarray(colour, float)
        self.v.append(v)
        self.f.append(f + self.n)
        self.colour.append(c if c.ndim == 2 else np.tile(c, (len(f), 1)))
        self.label.append(np.full(len(f), LABELS.index(label), np.int8))
        self.n += len(v)
        return self

    def put(self, other: Piece, at=(0.0, 0.0), turn: float = 0.0, z: float = 0.0):
        """Another piece set down in this one, turned turn degrees about its own middle."""
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
        for v, f, col, lab in zip(other.v, other.f, other.colour, other.label):
            self.v.append(v @ rot.T + (at[0], at[1], z))
            self.f.append(f + self.n)
            self.colour.append(col)
            self.label.append(lab)
        self.n += other.n
        return self

    def arrays(self):
        return np.concatenate(self.v), np.concatenate(self.f), np.concatenate(self.colour), np.concatenate(self.label)

    def size(self):
        """(half width, half depth, height) of the box round it, about its own middle."""
        v = np.concatenate(self.v)
        return float(np.abs(v[:, 0]).max()), float(np.abs(v[:, 1]).max()), float(v[:, 2].max())

    # The building blocks. Each adds itself and returns the piece.
    def box(self, x0, x1, y0, y1, z0, z1, colour, label):
        m = o3d.geometry.TriangleMesh.create_box(x1 - x0, y1 - y0, z1 - z0)
        return self.add(np.asarray(m.vertices) + (x0, y0, z0), m.triangles, colour, label)

    def cylinder(self, x, y, z0, z1, r, colour, label, r_top=None, sides=16):
        a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
        ring = np.column_stack([np.cos(a), np.sin(a)])
        top = r if r_top is None else r_top
        v = np.concatenate(
            [
                np.column_stack([ring * r + (x, y), np.full(sides, z0)]),
                np.column_stack([ring * top + (x, y), np.full(sides, z1)]),
                [[x, y, z0], [x, y, z1]],
            ]
        )
        i = np.arange(sides)
        j = (i + 1) % sides
        f = np.concatenate(
            [
                np.column_stack([i, j, j + sides]),
                np.column_stack([i, j + sides, i + sides]),
                np.column_stack([j, i, np.full(sides, 2 * sides)]),
                np.column_stack([i + sides, j + sides, np.full(sides, 2 * sides + 1)]),
            ]
        )
        return self.add(v, f, colour, label)

    def tube(self, a, b, r, colour, label):
        """A thin round bar from a to b."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        length = float(np.linalg.norm(b - a))
        m = o3d.geometry.TriangleMesh.create_cylinder(r, length, 8, 1)
        z = (b - a) / length
        x = np.cross([0, 1.0, 0] if abs(z[1]) < 0.9 else [1.0, 0, 0], z)
        x /= np.linalg.norm(x)
        rot = np.column_stack([x, np.cross(z, x), z])
        return self.add(np.asarray(m.vertices) @ rot.T + (a + b) / 2, m.triangles, colour, label)

    def cushion(self, x0, x1, y0, y1, z0, z1, colour, label, square=0.35):
        """A soft box: a sphere pulled out towards the corners. square: 1 is an ellipsoid, towards 0 a box."""
        m = o3d.geometry.TriangleMesh.create_sphere(1.0, 10)
        v = np.asarray(m.vertices)
        v = np.sign(v) * np.abs(v) ** square
        half = np.array([x1 - x0, y1 - y0, z1 - z0]) / 2
        return self.add(v * half + ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), m.triangles, colour, label)

    def sheet(self, grid, colour, label):
        """A surface through a (rows, columns, 3) grid of points."""
        g = np.asarray(grid, float)
        r, c = g.shape[:2]
        i = (np.arange(r - 1)[:, None] * c + np.arange(c - 1)[None, :]).ravel()
        f = np.concatenate([np.column_stack([i, i + 1, i + c + 1]), np.column_stack([i, i + c + 1, i + c])])
        return self.add(g.reshape(-1, 3), f, colour, label)

    def legs(self, w, d, top, colour, label, t=0.05, round_=False):
        for x in (-w / 2 + t, w / 2 - t):
            for y in (-d / 2 + t, d / 2 - t):
                if round_:
                    self.cylinder(x, y, 0, top, t / 2, colour, label, sides=8)
                else:
                    self.box(x - t / 2, x + t / 2, y - t / 2, y + t / 2, 0, top, colour, label)
        return self


def _any(rng, *options):
    return options[int(rng.integers(len(options)))]


def _wood(rng):
    return tuple(np.clip(np.array(_any(rng, *WOODS)) * rng.uniform(0.8, 1.25), 0, 1))


def _cloth(rng):
    """A fabric colour: mostly muted, now and then strong."""
    grey = rng.uniform(0.08, 0.9)
    strength = rng.uniform(0.0, 0.15) if rng.random() < 0.7 else rng.uniform(0.2, 0.5)
    return tuple(np.clip(grey + rng.uniform(-1, 1, 3) * strength, 0.03, 0.97))


def _body(rng):
    """An appliance's colour."""
    return _any(rng, WHITE, STEEL, BLACK)


# ---- things on tables ----


def place_setting(rng) -> Piece:
    p, china = Piece(), _any(rng, WHITE, WHITE, _cloth(rng))
    r = rng.uniform(0.11, 0.15)
    p.cylinder(0, 0, 0, 0.022, r * 0.6, china, "clutter", r_top=r)
    if rng.random() < 0.6:
        p.cylinder(0.02, 0.17, 0, rng.uniform(0.09, 0.2), 0.035, (0.75, 0.8, 0.82), "clutter", sides=10)
    if rng.random() < 0.6:  # a napkin, flat or folded to stand
        h = _any(rng, 0.01, 0.12)
        p.cushion(-0.25, -0.16, -0.08, 0.08, 0, h, _cloth(rng), "clutter")
    return p


def centrepiece(rng) -> Piece:
    p = Piece()
    if rng.random() < 0.3:  # candles
        for _ in range(int(rng.integers(1, 5))):
            x, y = rng.uniform(-0.12, 0.12, 2)
            p.cylinder(x, y, 0, rng.uniform(0.08, 0.3), 0.03, WHITE, "clutter", sides=10)
        return p
    h, r = rng.uniform(0.1, 0.5), rng.uniform(0.04, 0.09)
    p.cylinder(0, 0, 0, h, r, _any(rng, (0.75, 0.8, 0.82), _cloth(rng)), "clutter", r_top=r * rng.uniform(0.7, 1.5))
    spread, petals = rng.uniform(0.1, 0.25), _cloth(rng)
    for _ in range(int(rng.integers(6, 14))):
        c, s = np.append(rng.normal(0, spread / 2, 2), h + rng.uniform(0, spread)), rng.uniform(0.03, 0.08)
        colour = petals if rng.random() < 0.6 else (0.2, 0.4, 0.15)
        p.cushion(c[0] - s, c[0] + s, c[1] - s, c[1] + s, c[2] - s, c[2] + s, colour, "clutter", square=1.0)
    return p


def paperwork(rng) -> Piece:
    p = Piece()
    for _ in range(int(rng.integers(1, 5))):
        one = Piece().box(-0.105, 0.105, -0.148, 0.148, 0, rng.uniform(0.003, 0.06), WHITE, "clutter")
        p.put(one, rng.uniform(-0.2, 0.2, 2), rng.uniform(-40, 40))
    return p


def computer(rng) -> Piece:
    p = Piece()
    if rng.random() < 0.4:  # a laptop
        p.box(-0.17, 0.17, -0.12, 0.12, 0, 0.02, STEEL, "clutter")
        lean = rng.uniform(0.02, 0.12)
        grid = [[(x, 0.12, 0.02), (x, 0.12 + lean, 0.24)] for x in (-0.17, 0.17)]
        return p.sheet(grid, BLACK, "clutter")
    w = rng.uniform(0.5, 0.8)
    p.box(-w / 2, w / 2, 0.10, 0.13, 0.12, 0.12 + w * 0.57, BLACK, "clutter")
    p.box(-0.03, 0.03, 0.13, 0.16, 0, 0.3, BLACK, "clutter").box(-0.12, 0.12, 0.05, 0.22, 0, 0.015, BLACK, "clutter")
    return p.box(-0.22, 0.22, -0.2, -0.07, 0, 0.025, _any(rng, BLACK, WHITE), "clutter")


def odds_and_ends(rng) -> Piece:
    """A bottle, a box, a bowl or a bag, small enough for a table top or a shelf."""
    p, colour, k = Piece(), _cloth(rng), int(rng.integers(4))
    if k == 0:
        return p.cylinder(0, 0, 0, rng.uniform(0.12, 0.3), 0.035, colour, "clutter", r_top=rng.uniform(0.01, 0.035))
    if k == 1:
        w, d, h = rng.uniform(0.05, 0.18, 3)
        return p.box(-w, w, -d / 2, d / 2, 0, h, colour, "clutter")
    if k == 2:
        return p.cylinder(0, 0, 0, 0.08, 0.06, colour, "clutter", r_top=0.13)
    return p.cushion(-0.15, 0.15, -0.08, 0.08, 0, rng.uniform(0.15, 0.3), colour, "clutter", square=0.6)


# ---- tables ----


def _drape(rng, outline, top, colour, reach_floor=True) -> Piece:
    """A tablecloth: flat over the outline (n x 2, closed), then hanging in folds."""
    p = Piece()
    o = np.asarray(outline)
    n = len(o)
    out = o / np.linalg.norm(o, axis=1, keepdims=True)
    drop = top - (rng.uniform(0.0, 0.03) if reach_floor else rng.uniform(0.35, 0.55))
    folds = int(rng.integers(10, 26))
    wave = np.sin(np.linspace(0, 2 * np.pi * folds, n)) * rng.uniform(0.01, 0.05) + rng.uniform(0.0, 0.05)
    rows = [np.column_stack([o * 1e-3, np.full(n, top)]), np.column_stack([o, np.full(n, top)])]
    for k in np.linspace(0.15, 1, 6):
        rows.append(np.column_stack([o + out * (wave * k)[:, None], np.full(n, top - drop * k)]))
    return p.sheet(rows, colour, "table")


def table(rng, w=None, d=None, h=None, round_=None, cloth=None, laid=None, seats=0) -> Piece:
    """A table of any kind, with what is on it. laid: "meal", "work", "bits" or None for bare."""
    p = Piece()
    round_ = rng.random() < 0.4 if round_ is None else round_
    w = w or (rng.uniform(0.8, 1.85) if round_ else rng.uniform(1.0, 2.4))
    d = w if round_ else d or rng.uniform(0.6, 1.05)
    h = h or rng.uniform(0.71, 0.77)
    colour, th = _any(rng, _wood(rng), _wood(rng), WHITE, _cloth(rng)), rng.uniform(0.02, 0.05)
    if cloth is None:
        cloth = rng.random() < 0.25
    if round_:
        p.cylinder(0, 0, h - th, h, w / 2, colour, "table", sides=32)
        if w < 1.2:  # a pedestal
            p.cylinder(0, 0, 0, h - th, 0.04, _any(rng, BLACK, STEEL, colour), "table")
            p.cylinder(0, 0, 0, 0.03, w * 0.3, _any(rng, BLACK, STEEL, colour), "table")
        else:
            p.legs(w * 0.75, w * 0.75, h - th, colour, "table", t=0.04)
    else:
        p.box(-w / 2, w / 2, -d / 2, d / 2, h - th, h, colour, "table")
        if rng.random() < 0.8:
            p.legs(w, d, h - th, _any(rng, colour, colour, BLACK, STEEL), "table", rng.uniform(0.03, 0.09))
        else:  # two end panels
            for s in (-1, 1):
                p.box(s * w * 0.4 - 0.02, s * w * 0.4 + 0.02, -d * 0.4, d * 0.4, 0, h - th, colour, "table")
    if cloth:
        a = np.linspace(0, 2 * np.pi, 241)
        if round_:
            outline = np.column_stack([np.cos(a), np.sin(a)]) * (w / 2 + 0.005)
        else:  # the same angles, pushed out to a rectangle
            r = np.minimum((w / 2) / np.maximum(np.abs(np.cos(a)), 1e-9), (d / 2) / np.maximum(np.abs(np.sin(a)), 1e-9))
            outline = np.column_stack([np.cos(a), np.sin(a)]) * (r[:, None] + 0.005)
        p.put(_drape(rng, outline, h + 0.004, _any(rng, WHITE, BLACK, _cloth(rng)), rng.random() < 0.7))
    top = h + (0.006 if cloth else 0.001)
    if laid == "meal":
        n = seats or (int(w * np.pi / 0.65) if round_ else 2 * max(1, int(w / 0.65)))
        for x, y, turn in _round_seats(n, w, d, round_, -0.2):
            p.put(place_setting(rng), (x, y), turn, top)
        p.put(centrepiece(rng), (0, 0), 0, top)
    elif laid:
        fill = (paperwork, computer, odds_and_ends) if laid == "work" else (odds_and_ends, centrepiece, paperwork)
        for _ in range(int(rng.integers(1, 6))):
            one = _any(rng, *fill)(rng)
            p.put(one, (rng.uniform(-0.32, 0.32) * w, rng.uniform(-0.25, 0.25) * d), rng.uniform(-20, 20), top)
    return p


def _round_seats(n, w, d, round_, gap, ends=False):
    """(x, y, turn) of n places round a table, gap out from its edge, each facing the middle. ends: one more at each
    end of a long table."""
    if round_:
        a = np.arange(n) * 2 * np.pi / n
        r = w / 2 + gap
        return [(r * math.cos(t), r * math.sin(t), math.degrees(t) - 90) for t in a]
    out, k = [], max(1, n // 2)
    for i in range(k):
        x = (i + 0.5) / k * w - w / 2
        out += [(x, d / 2 + gap, 0.0), (x, -d / 2 - gap, 180.0)]
    if ends:
        out += [(-w / 2 - gap, 0.0, 90.0), (w / 2 + gap, 0.0, -90.0)]
    return out


def high_top(rng) -> Piece:
    return table(rng, w=rng.uniform(0.6, 0.85), h=rng.uniform(1.0, 1.12), round_=rng.random() < 0.75,
                 d=0.7, cloth=rng.random() < 0.5, laid=_any(rng, None, "bits", "bits"))  # fmt: skip


def coffee_table(rng) -> Piece:
    return table(rng, w=rng.uniform(0.7, 1.3), d=rng.uniform(0.45, 0.7), h=rng.uniform(0.35, 0.5), cloth=False,
                 laid=_any(rng, None, "bits"))  # fmt: skip


def desk(rng) -> Piece:
    w, d, h, colour = rng.uniform(1.1, 1.9), rng.uniform(0.6, 0.85), rng.uniform(0.72, 0.76), _wood(rng)
    p = Piece().box(-w / 2, w / 2, -d / 2, d / 2, h - 0.03, h, colour, "table")
    if rng.random() < 0.6:  # drawers one end or both, a panel across the back
        for s in (-1, 1) if rng.random() < 0.5 else (1,):
            x = s * (w / 2 - 0.22)
            p.box(x - 0.2, x + 0.2, -d / 2 + 0.03, d / 2, 0.03, h - 0.03, colour, "table")
        p.box(-w / 2, w / 2, d / 2 - 0.02, d / 2, 0.2, h - 0.03, colour, "table")
        p.box(-w / 2, -w / 2 + 0.03, -d / 2, d / 2, 0, h - 0.03, colour, "table")
    else:
        p.legs(w, d, h - 0.03, _any(rng, BLACK, STEEL, colour), "table")
    p.put(computer(rng), (rng.uniform(-0.15, 0.15), d / 2 - 0.3), 0, h)
    for _ in range(int(rng.integers(1, 5))):
        p.put(_any(rng, paperwork, odds_and_ends)(rng), (rng.uniform(-0.38, 0.38) * w, rng.uniform(-0.2, 0.2)), 0, h)
    return p


# ---- seats ----


def dining_chair(rng) -> Piece:
    w, d, seat, top = rng.uniform(0.40, 0.50), rng.uniform(0.40, 0.50), rng.uniform(0.43, 0.48), rng.uniform(0.78, 1.05)
    frame = _any(rng, _wood(rng), BLACK, STEEL, WHITE)
    p = Piece().legs(w, d, seat - 0.03, frame, "chair", rng.uniform(0.025, 0.045), rng.random() < 0.4)
    if rng.random() < 0.5:
        p.cushion(-w / 2, w / 2, -d / 2, d / 2, seat - 0.04, seat + 0.03, _cloth(rng), "chair")
    else:
        p.box(-w / 2, w / 2, -d / 2, d / 2, seat - 0.03, seat, frame, "chair")
    lean = rng.uniform(0.02, 0.10)
    kind = int(rng.integers(3))
    for x in (-w / 2 + 0.02, w / 2 - 0.02):
        p.tube((x, d / 2 - 0.02, seat), (x, d / 2 - 0.02 + lean, top), 0.015, frame, "chair")
    if kind == 0:  # a solid back
        grid = [
            [(x, d / 2 - 0.02 + lean * k, seat + 0.1 + (top - seat - 0.1) * k) for k in (0, 1)] for x in (-w / 2, w / 2)
        ]
        p.sheet(grid, _cloth(rng), "chair")
    elif kind == 1:  # rails across
        for k in np.linspace(0.4, 1, int(rng.integers(2, 5))):
            z, y = seat + (top - seat) * k, d / 2 - 0.02 + lean * k
            p.box(-w / 2, w / 2, y - 0.01, y + 0.01, z - 0.04, z, frame, "chair")
    else:  # spindles
        for x in np.linspace(-w / 2 + 0.06, w / 2 - 0.06, 5):
            p.tube((x, d / 2 - 0.02, seat), (x, d / 2 - 0.02 + lean, top), 0.008, frame, "chair")
        p.box(-w / 2, w / 2, d / 2 - 0.03 + lean, d / 2 - 0.01 + lean, top - 0.06, top, frame, "chair")
    return p


def folding_chair(rng) -> Piece:
    """Metal or plastic: two crossed leg frames, a thin seat, a short curved back."""
    frame = _any(rng, STEEL, BLACK, WHITE, (0.55, 0.45, 0.33))
    skin = _any(rng, frame, WHITE, _cloth(rng))
    w = rng.uniform(0.42, 0.47)
    p = Piece()
    for x in (-w / 2, w / 2):
        p.tube((x, -0.24, 0), (x, 0.20, 0.80), 0.012, frame, "chair")
        p.tube((x * 0.92, 0.24, 0), (x * 0.92, -0.16, 0.44), 0.012, frame, "chair")
    p.tube((-w / 2, -0.20, 0.08), (w / 2, -0.20, 0.08), 0.01, frame, "chair")
    p.box(-w / 2 + 0.02, w / 2 - 0.02, -0.21, 0.19, 0.43, 0.455, skin, "chair")
    x = np.linspace(-w / 2, w / 2, 9)
    bend = 0.04 * (1 - (2 * x / w) ** 2)
    grid = [np.column_stack([x, 0.16 + 0.055 * k + bend, np.full(9, 0.62 + 0.18 * k)]) for k in (0, 1)]
    return p.sheet(grid, skin, "chair")


def office_chair(rng) -> Piece:
    colour = _any(rng, BLACK, BLACK, (0.3, 0.3, 0.32), _cloth(rng))
    p, seat = Piece(), rng.uniform(0.44, 0.54)
    for a in np.arange(5) * 2 * np.pi / 5 + rng.uniform(0, 1):
        tip = (0.3 * math.cos(a), 0.3 * math.sin(a), 0.07)
        p.tube((0, 0, 0.1), tip, 0.02, BLACK, "chair")
        p.cylinder(tip[0], tip[1], 0, 0.06, 0.025, BLACK, "chair", sides=8)
    p.cylinder(0, 0, 0.1, seat - 0.05, 0.03, STEEL, "chair")
    p.cushion(-0.25, 0.25, -0.24, 0.24, seat - 0.05, seat + 0.05, colour, "chair")
    p.cushion(-0.23, 0.23, 0.20, 0.28, seat + 0.12, seat + rng.uniform(0.5, 0.8), colour, "chair")
    if rng.random() < 0.7:
        for s in (-1, 1):
            p.box(s * 0.28 - 0.03, s * 0.28 + 0.03, -0.12, 0.14, seat + 0.18, seat + 0.21, BLACK, "chair")
            p.box(s * 0.28 - 0.015, s * 0.28 + 0.015, 0, 0.04, seat, seat + 0.18, BLACK, "chair")
    return p


def stool(rng, h=None) -> Piece:
    h, r = h or _any(rng, 0.45, 0.65, 0.76), rng.uniform(0.15, 0.2)
    frame = _any(rng, _wood(rng), BLACK, STEEL)
    p = Piece()
    if rng.random() < 0.4:
        p.cylinder(0, 0, 0, h, 0.03, frame, "chair").cylinder(0, 0, 0, 0.02, 0.2, frame, "chair")
    else:
        for x, y in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            p.tube((x * r, y * r, 0), (x * r * 0.7, y * r * 0.7, h), 0.014, frame, "chair")
        for a, b in (((-1, -1), (1, -1)), ((-1, 1), (1, 1)), ((-1, -1), (-1, 1)), ((1, -1), (1, 1))):
            k = r * 0.9
            p.tube((a[0] * k, a[1] * k, h * 0.33), (b[0] * k, b[1] * k, h * 0.33), 0.01, frame, "chair")
    p.cylinder(0, 0, h - 0.02, h + 0.04, r, _any(rng, frame, _cloth(rng)), "chair")
    if rng.random() < 0.3:
        p.box(-r, r, r - 0.02, r + 0.01, h + 0.08, h + 0.3, frame, "chair")
    return p


def armchair(rng) -> Piece:
    return sofa(rng, w=rng.uniform(0.75, 1.0), label="chair")


def sofa(rng, w=None, label="sofa") -> Piece:
    w, d = w or rng.uniform(1.5, 2.5), rng.uniform(0.8, 1.02)
    seat, back, arm_h = rng.uniform(0.40, 0.48), rng.uniform(0.75, 0.98), rng.uniform(0.55, 0.68)
    arm, thick, colour, foot = rng.uniform(0.1, 0.24), rng.uniform(0.16, 0.25), _cloth(rng), rng.uniform(0.03, 0.14)
    p, sq = Piece(), rng.uniform(0.15, 0.35)
    p.legs(w, d, foot, _wood(rng), label)
    p.box(-w / 2 + 0.02, w / 2 - 0.02, -d / 2 + 0.03, d / 2 - 0.03, foot, seat - 0.12, colour, label)
    p.cushion(-w / 2, w / 2, d / 2 - thick, d / 2, foot, back, colour, label, sq)
    for s in (-1, 1):
        x = s * (w - arm) / 2
        p.cushion(x - arm / 2, x + arm / 2, -d / 2, d / 2, foot, arm_h, colour, label, sq)
    n = max(1, round((w - 2 * arm) / 0.7))
    edge = np.linspace(-w / 2 + arm, w / 2 - arm, n + 1)
    for x0, x1 in zip(edge[:-1], edge[1:]):
        p.cushion(x0, x1, -d / 2, d / 2 - thick, seat - 0.15, seat, colour, label, 0.25)
        p.cushion(x0, x1, d / 2 - thick - 0.14, d / 2 - thick + 0.04, seat - 0.02, back + rng.uniform(-0.08, 0.05),
                  colour, label, 0.35)  # fmt: skip
        if rng.random() < 0.4:  # a loose pillow or a folded blanket: people label it with the sofa
            c, y = (x0 + x1) / 2, d / 2 - thick - 0.22
            p.cushion(c - 0.2, c + 0.2, y - 0.07, y + 0.07, seat, seat + 0.38, _cloth(rng), label, 0.6)
    if w > 1.9 and rng.random() < 0.35:  # an L: a chaise out from one end
        s, long = _any(rng, -1, 1), rng.uniform(0.5, 0.8)
        x = s * (w / 2 - 0.4)
        p.cushion(x - 0.4, x + 0.4, -d / 2 - long, -d / 2 + 0.1, 0.05, seat, colour, label, 0.2)
    return p


def theatre_row(rng, seats: int, colour=None) -> Piece:
    """Fixed theatre seats side by side: seats tipped up or down, shared arms."""
    p, colour, shell = Piece(), colour or _cloth(rng), _any(rng, BLACK, _wood(rng))
    pitch = 0.54
    for i in range(seats + 1):
        x = (i - seats / 2) * pitch
        p.box(x - 0.03, x + 0.03, -0.15, 0.12, 0, 0.6, shell, "chair")
        p.box(x - 0.035, x + 0.035, -0.22, 0.12, 0.6, 0.64, shell, "chair")
    for i in range(seats):
        x = (i + 0.5 - seats / 2) * pitch
        p.cushion(x - 0.23, x + 0.23, 0.08, 0.2, 0.32, rng.uniform(0.88, 0.92), colour, "chair", 0.25)
        if rng.random() < 0.8:  # tipped up
            p.cushion(x - 0.22, x + 0.22, -0.08, 0.04, 0.38, 0.8, colour, "chair", 0.25)
        else:
            p.cushion(x - 0.22, x + 0.22, -0.35, 0.08, 0.36, 0.47, colour, "chair", 0.25)
    return p


def pew(rng, w=None) -> Piece:
    w, h, colour = w or rng.uniform(2.0, 4.5), rng.uniform(0.85, 1.0), _wood(rng)
    p = Piece()
    seat = _cloth(rng) if rng.random() < 0.4 else colour
    p.box(-w / 2, w / 2, -0.24, 0.16, 0.41, 0.45, seat, "furniture")
    p.sheet([[(x, 0.14, 0.40), (x, 0.24, h)] for x in (-w / 2, w / 2)], colour, "furniture")
    p.box(-w / 2, w / 2, 0.23, 0.26, h - 0.05, h, colour, "furniture")
    for s in (-1, 1):
        x = s * w / 2
        p.box(x - 0.03, x + 0.03, -0.27, 0.27, 0, 0.62, colour, "furniture")
        p.box(x - 0.03, x + 0.03, 0.1, 0.27, 0.62, h + 0.03, colour, "furniture")
    p.box(-w / 2, w / 2, 0.24, 0.32, 0.55, 0.57, colour, "furniture")  # the rack for books behind
    for _ in range(int(rng.integers(0, 6))):
        x = rng.uniform(-w / 2 + 0.1, w / 2 - 0.1)
        p.box(x - 0.07, x + 0.07, 0.26, 0.30, 0.57, 0.77, _cloth(rng), "clutter")
    return p


# ---- beds, storage, appliances, bathroom ----


def bedding(rng, w, d, top) -> Piece:
    """Mattress, duvet hanging over the sides, pillows at the +y end; its top about top metres up."""
    p, duvet = Piece(), _cloth(rng)
    p.cushion(-w / 2, w / 2, -d / 2, d / 2, top - 0.25, top, WHITE, "bed", 0.12)
    x, y = np.linspace(-1, 1, 31), np.linspace(-d / 2 - 0.02, d / 2 - rng.uniform(0.35, 0.7), 25)
    over = rng.uniform(0.0, 0.35)
    gx, gy = np.meshgrid(x, y)
    side = np.maximum(np.abs(gx) - 0.85, 0) / 0.15
    lumps = 0.025 * np.sin(gx * rng.uniform(4, 9) + 1) * np.sin(gy * rng.uniform(3, 7)) + 0.03
    grid = np.stack([np.clip(gx / 0.85, -1, 1) * (w / 2 + 0.03), gy, top + lumps - side * (over + 0.05)], axis=-1)
    p.sheet(grid, duvet, "bed")
    n = 1 if w < 1.2 else 2
    for i in range(n):
        c = (i + 0.5) / n * w - w / 2
        p.cushion(c - 0.32, c + 0.32, d / 2 - 0.45, d / 2 - 0.05, top, top + rng.uniform(0.1, 0.18),
                  _any(rng, WHITE, duvet, _cloth(rng)), "bed", 0.6)  # fmt: skip
    return p


def bed(rng) -> Piece:
    w, d, top, colour = _any(rng, 0.97, 1.37, 1.53, 1.93), rng.uniform(1.9, 2.05), rng.uniform(0.45, 0.72), _wood(rng)
    p = bedding(rng, w, d, top)
    p.box(-w / 2, w / 2, -d / 2, d / 2, top - rng.uniform(0.32, 0.42), top - 0.2, colour, "bed")
    p.legs(w, d, top - 0.3, colour, "bed", 0.07)
    if rng.random() < 0.8:
        head = _any(rng, colour, _cloth(rng))
        p.box(-w / 2 - 0.03, w / 2 + 0.03, d / 2, d / 2 + 0.06, 0, rng.uniform(0.9, 1.4), head, "bed")
    if rng.random() < 0.25:
        p.box(-w / 2, w / 2, -d / 2 - 0.05, -d / 2, 0, top + 0.05, colour, "bed")
    return p


def drawers(rng, w=None) -> Piece:
    """A nightstand or a dresser."""
    w, d = w or rng.uniform(0.8, 1.6), rng.uniform(0.4, 0.52)
    h, colour = rng.uniform(0.5, 0.65) if w < 0.7 else rng.uniform(0.75, 1.3), _any(rng, _wood(rng), WHITE)
    p = Piece().box(-w / 2, w / 2, -d / 2, d / 2, 0.06, h, colour, "furniture").legs(w, d, 0.06, colour, "furniture")
    for z in np.linspace(0.08, h, int(h / 0.22) + 1)[:-1]:
        p.box(-w / 2 + 0.02, w / 2 - 0.02, -d / 2 - 0.015, -d / 2, z, z + 0.18, colour, "furniture")
    for _ in range(int(rng.integers(0, 4))):
        p.put(odds_and_ends(rng), (rng.uniform(-0.35, 0.35) * w, 0), 0, h)
    return p


def shelves(rng, full=None) -> Piece:
    """A bookcase: books upright and leaning, a few other things, gaps."""
    w, d, h = rng.uniform(0.6, 1.8), rng.uniform(0.25, 0.42), rng.uniform(1.0, 2.2)
    colour, t = _any(rng, _wood(rng), WHITE, BLACK), 0.022
    full = rng.uniform(0.2, 0.95) if full is None else full
    p = Piece()
    for x in (-w / 2, w / 2 - t):
        p.box(x, x + t, -d / 2, d / 2, 0, h, colour, "bookshelf")
    if rng.random() < 0.75:
        p.box(-w / 2, w / 2, d / 2 - 0.01, d / 2, 0, h, colour, "bookshelf")
    level = np.linspace(0.06, h - t, max(3, int(h / 0.33)))
    for z in level:
        p.box(-w / 2, w / 2, -d / 2, d / 2, z, z + t, colour, "bookshelf")
    gap = level[1] - level[0] - t
    for z in level[:-1]:
        x = -w / 2 + 0.04
        while x < w / 2 - 0.1:
            if rng.random() > full:
                x += rng.uniform(0.1, 0.4)
                continue
            run = min(rng.uniform(0.05, 0.4), w / 2 - 0.04 - x)
            for b in np.arange(x, x + run, 0.035):
                deep, tall = rng.uniform(0.14, min(0.24, d)), gap * rng.uniform(0.6, 0.92)
                y = d / 2 - 0.02
                p.box(b, b + 0.03, y - deep, y, z + t, z + t + tall, _cloth(rng), "bookshelf")
            x += run + 0.02
    return p


def cupboard(rng) -> Piece:
    """A free-standing cabinet or wardrobe."""
    w, d, h = rng.uniform(0.6, 1.6), rng.uniform(0.4, 0.62), _any(rng, rng.uniform(0.8, 1.2), rng.uniform(1.7, 2.2))
    colour = _any(rng, _wood(rng), WHITE, STEEL)
    p = Piece().box(-w / 2, w / 2, -d / 2, d / 2, 0, h, colour, "cabinet")
    _doors(p, -w / 2, w / 2, -d / 2, 0.08, h - 0.02, colour)
    return p


def _doors(p, x0, x1, y, z0, z1, colour):
    n = max(1, round((x1 - x0) / 0.45))
    e = np.linspace(x0, x1, n + 1)
    for a, b in zip(e[:-1], e[1:]):
        p.box(a + 0.004, b - 0.004, y - 0.02, y, z0, z1, colour, "cabinet")
        p.box(b - 0.06, b - 0.045, y - 0.045, y - 0.02, (z0 + z1) / 2 - 0.07, (z0 + z1) / 2 + 0.07, STEEL, "cabinet")


def fridge(rng) -> Piece:
    w, d, h, c = rng.uniform(0.6, 0.92), rng.uniform(0.65, 0.85), rng.uniform(1.6, 1.85), _body(rng)
    p = Piece().box(-w / 2, w / 2, -d / 2 + 0.06, d / 2, 0, h, c, "fridge")
    split = h * _any(rng, 0.35, 0.68)
    p.box(-w / 2, w / 2, -d / 2, -d / 2 + 0.05, 0.05, split - 0.005, c, "fridge")
    p.box(-w / 2, w / 2, -d / 2, -d / 2 + 0.05, split + 0.005, h, c, "fridge")
    for z0, z1 in ((split - 0.4, split - 0.06), (split + 0.06, min(split + 0.5, h - 0.05))):
        p.box(w / 2 - 0.07, w / 2 - 0.04, -d / 2 - 0.05, -d / 2 - 0.02, max(z0, 0.1), z1, c, "fridge")
    return p


def oven(rng) -> Piece:
    w, h, c = 0.76, 0.915, _body(rng)
    p = Piece().box(-w / 2, w / 2, -0.32, 0.32, 0, h, c, "oven")
    p.box(-w / 2 + 0.02, w / 2 - 0.02, -0.345, -0.32, 0.22, 0.76, BLACK, "oven")
    p.tube((-0.3, -0.38, 0.74), (0.3, -0.38, 0.74), 0.012, STEEL, "oven")
    for x in (-0.19, 0.19):
        for y in (-0.15, 0.14):
            p.cylinder(x, y, h, h + _any(rng, 0.004, 0.03), 0.1, BLACK, "oven")
    if rng.random() < 0.6:
        p.box(-w / 2, w / 2, 0.27, 0.33, h, h + 0.18, c, "oven")
    if rng.random() < 0.4:
        p.cylinder(0.19, -0.15, h + 0.03, h + 0.17, 0.11, _any(rng, STEEL, BLACK), "clutter")
    return p


def washer(rng) -> Piece:
    w, h, c = 0.68, rng.uniform(0.86, 1.0), _any(rng, WHITE, WHITE, STEEL)
    p = Piece().box(-w / 2, w / 2, -0.35, 0.35, 0, h, c, "washer")
    if rng.random() < 0.5:  # front loader: a round door
        ring = o3d.geometry.TriangleMesh.create_torus(0.19, 0.03, 20, 8)
        p.add(np.asarray(ring.vertices)[:, [0, 2, 1]] + (0, -0.36, h * 0.52), ring.triangles, STEEL, "washer")
    else:
        p.box(-w / 2, w / 2, 0.2, 0.36, h, h + 0.16, c, "washer")
        p.box(-0.26, 0.26, -0.3, 0.16, h, h + 0.02, c, "washer")
    return p


def kitchen_run(rng, length: float) -> Piece:
    """Along one wall: base cabinets under a counter with a sink, dishwasher and stove let in, cupboards above, a
    fridge at one end, things left on the counter."""
    p, front, top = Piece(), _any(rng, _wood(rng), WHITE, _cloth(rng)), _any(rng, _cloth(rng), BLACK, _wood(rng))
    x, end = -length / 2, length / 2
    if length > 2.4 and rng.random() < 0.85:
        f = fridge(rng)
        hw = f.size()[0]
        p.put(f, (x + hw, 0.32 - f.size()[1]))
        x += 2 * hw + 0.02
    want = [k for k in ("oven", "sink", "dishwasher") if rng.random() < 0.85]
    rng.shuffle(want)
    width = {"oven": 0.78, "sink": 0.85, "dishwasher": 0.61}
    spare = end - x - sum(width[k] for k in want)
    while want and spare < 0:
        spare += width[want.pop()]
    gaps = rng.dirichlet(np.ones(len(want) + 1)) * spare

    def counter(a, b, hole=None):
        for x0, x1, y0, y1 in ([(a, b, -0.34, 0.32)] if hole is None else
                               [(a, hole[0], -0.34, 0.32), (hole[1], b, -0.34, 0.32),
                                (hole[0], hole[1], -0.34, -0.24), (hole[0], hole[1], 0.2, 0.32)]):  # fmt: skip
            p.box(x0, x1, y0, y1, 0.875, 0.915, top, "counter top")

    def base(a, b):
        if b - a > 0.05:
            p.box(a, b, -0.29, 0.32, 0.1, 0.875, front, "cabinet").box(a, b, -0.23, 0.32, 0, 0.1, BLACK, "cabinet")
            _doors(p, a, b, -0.29, 0.12, 0.86, front)
            counter(a, b)

    base(x, x + gaps[0])
    stove = None
    for k, gap in zip(want, gaps[1:]):
        x += gaps[0] if k == want[0] else 0.0
        a, b = x, x + width[k]
        if k == "oven":
            stove = (a, b)
            p.put(oven(rng), ((a + b) / 2, 0))
        elif k == "dishwasher":
            c = _body(rng)
            p.box(a, b, -0.29, 0.32, 0.1, 0.87, c, "dishwasher").box(a, b, -0.32, -0.29, 0.12, 0.86, c, "dishwasher")
            p.tube((a + 0.08, -0.36, 0.8), (b - 0.08, -0.36, 0.8), 0.012, c, "dishwasher")
            counter(a, b)
        else:
            p.box(a, b, -0.29, 0.32, 0.1, 0.70, front, "cabinet")
            _doors(p, a, b, -0.29, 0.12, 0.86, front)
            _basin(p, a + 0.06, b - 0.06, -0.24, 0.2, 0.70, 0.915, _any(rng, STEEL, WHITE))
            counter(a, b, (a + 0.06, b - 0.06))
            _tap(p, (a + b) / 2, 0.26, 0.915)
        x = b
        base(x, x + gap)
        x += gap
    if rng.random() < 0.85:  # cupboards on the wall, a hood or microwave over the stove
        z0, z1 = rng.uniform(1.35, 1.5), rng.uniform(2.05, 2.3)
        for a in np.arange(-length / 2, end - 0.3, 0.6):
            b = min(a + 0.6, end)
            low = 1.85 if stove and a < stove[1] and b > stove[0] else z0
            if low == z0 and rng.random() < 0.15:
                continue
            p.box(a, b, 0.0, 0.32, max(low, 1.85 if a < -length / 2 + 0.9 else low), z1, front, "cabinet")
            _doors(p, a, b, 0.0, max(low, 1.85 if a < -length / 2 + 0.9 else low), z1, front)
    for _ in range(int(rng.integers(1, 7))):
        a = rng.uniform(-length / 2 + 1.0, end - 0.15) if length > 1.4 else 0.0
        if stove is None or not stove[0] - 0.1 < a < stove[1] + 0.1:
            p.put(odds_and_ends(rng), (a, rng.uniform(0.0, 0.2)), rng.uniform(-30, 30), 0.916)
    return p


def _basin(p, x0, x1, y0, y1, z0, z1, colour):
    t = 0.015
    p.box(x0, x1, y0, y1, z0, z0 + t, colour, "sink")
    for a in ((x0, x0 + t, y0, y1), (x1 - t, x1, y0, y1), (x0, x1, y0, y0 + t), (x0, x1, y1 - t, y1)):
        p.box(*a, z0, z1 + 0.004, colour, "sink")


def _tap(p, x, y, z):
    p.tube((x, y, z), (x, y, z + 0.22), 0.014, STEEL, "sink")
    p.tube((x, y, z + 0.22), (x, y - 0.16, z + 0.2), 0.012, STEEL, "sink")


def island(rng) -> Piece:
    w, d = rng.uniform(1.2, 2.4), rng.uniform(0.7, 1.05)
    front = _any(rng, _wood(rng), WHITE, _cloth(rng))
    p = Piece().box(-w / 2 + 0.03, w / 2 - 0.03, -d / 2 + 0.05, d / 2 - 0.2, 0, 0.88, front, "cabinet")
    _doors(p, -w / 2 + 0.03, w / 2 - 0.03, -d / 2 + 0.05, 0.1, 0.86, front)
    p.box(-w / 2, w / 2, -d / 2, d / 2, 0.88, 0.92, _any(rng, _cloth(rng), BLACK, WHITE), "counter top")
    for _ in range(int(rng.integers(0, 4))):
        p.put(odds_and_ends(rng), (rng.uniform(-0.4, 0.4) * w, 0), 0, 0.921)
    return p


def vanity(rng) -> Piece:
    w, front = rng.uniform(0.55, 1.5), _any(rng, _wood(rng), WHITE)
    p = Piece()
    if w < 0.7 and rng.random() < 0.5:  # a pedestal basin
        p.cylinder(0, 0.08, 0, 0.7, 0.1, WHITE, "sink")
        _basin(p, -w / 2, w / 2, -0.24, 0.24, 0.7, 0.85, WHITE)
    else:
        top = _any(rng, WHITE, _cloth(rng))
        p.box(-w / 2, w / 2, -0.24, 0.27, 0.08, 0.68, front, "cabinet")
        _doors(p, -w / 2, w / 2, -0.24, 0.1, 0.8, front)
        for x0, x1, y0, y1 in ((-w / 2, -0.23, -0.27, 0.27), (0.23, w / 2, -0.27, 0.27), (-0.23, 0.23, -0.27, -0.18),
                               (-0.23, 0.23, 0.16, 0.27)):  # fmt: skip
            if x1 > x0:
                p.box(x0, x1, y0, y1, 0.82, 0.85, top, "counter top")
        _basin(p, -0.23, 0.23, -0.18, 0.16, 0.68, 0.85, WHITE)
    _tap(p, 0, 0.22, 0.85)
    return p


def toilet(rng) -> Piece:
    c, p = WHITE, Piece()
    p.cylinder(0, -0.08, 0, 0.36, 0.13, c, "toilet", r_top=0.19)
    a = np.linspace(0, 2 * np.pi, 25)
    ring = np.column_stack([0.19 * np.cos(a), 0.25 * np.sin(a) - 0.12])
    p.sheet([np.column_stack([ring * k + [0, -0.12 * (1 - k)], np.full(25, z)]) for k, z in ((0.05, 0.42), (1, 0.42), (1, 0.36))],
            c, "toilet")  # fmt: skip
    p.box(-0.21, 0.21, 0.14, 0.34, 0.36, rng.uniform(0.72, 0.8), c, "toilet")
    if rng.random() < 0.3:  # the lid up
        p.box(-0.18, 0.18, 0.1, 0.13, 0.42, 0.82, c, "toilet")
    return p


def tub(rng) -> Piece:
    w, d, h = rng.uniform(1.4, 1.7), rng.uniform(0.7, 0.85), rng.uniform(0.38, 0.58)
    p = Piece()
    x, y = w / 2, d / 2
    p.box(-x, x, -y, -y + 0.07, 0, h, WHITE, "tub").box(-x, x, y - 0.07, y, 0, h, WHITE, "tub")
    p.box(-x, -x + 0.1, -y, y, 0, h, WHITE, "tub").box(x - 0.1, x, -y, y, 0, h, WHITE, "tub")
    p.box(-x, x, -y, y, 0, 0.12, WHITE, "tub")
    if rng.random() < 0.5:  # a shower curtain on its rail, part drawn
        p.put(curtain(rng, rng.uniform(0.4, 1.0) * w, 0.15, 1.95), (0, -y - 0.03))
        p.tube((-x, -y - 0.03, 1.98), (x, -y - 0.03, 1.98), 0.012, STEEL, "curtain")
    return p


# ---- windows, doors, odds and ends ----


def curtain(rng, w: float, z0: float, z1: float) -> Piece:
    """Cloth hanging in folds, w wide."""
    x = np.linspace(-w / 2, w / 2, max(24, int(w / 0.02)))
    depth, pitch, phase = rng.uniform(0.015, 0.06), rng.uniform(0.07, 0.18), rng.uniform(0, 6)
    rows = []
    for k in np.linspace(0, 1, 6):
        fold = np.sin(2 * np.pi * x / pitch + phase + 0.4 * np.sin(3 * x + 2 * k)) * depth * (0.7 + 0.5 * k)
        rows.append(np.column_stack([x, fold, np.full(len(x), z1 + (z0 - z1) * k)]))
    return Piece().sheet(rows, _any(rng, WHITE, _cloth(rng), _cloth(rng)), "curtain")


def blind(rng, w: float, z0: float, z1: float, upright: bool) -> Piece:
    """Slats, upright (vertical blinds) or level (venetian), at any tilt, with their head rail."""
    p, colour, tilt = Piece(), _any(rng, WHITE, WHITE, _wood(rng), _cloth(rng)), math.radians(rng.uniform(0, 75))
    wide = 0.089 if upright else _any(rng, 0.025, 0.05)
    a, b = math.cos(tilt) * wide / 2, math.sin(tilt) * wide / 2
    if upright:
        for x in np.arange(-w / 2 + wide / 2, w / 2, wide * 0.9):
            p.sheet([[(x - a, -b, z) for z in (z0, z1)], [(x + a, b, z) for z in (z0, z1)]], colour, "curtain")
    else:
        z0 = z0 if rng.random() < 0.6 else rng.uniform(z0, z1 - 0.2)  # pulled part way up
        for z in np.arange(z0 + wide / 2, z1 - 0.04, wide * 0.9):
            p.sheet([[(x, -b, z - a) for x in (-w / 2, w / 2)], [(x, b, z + a) for x in (-w / 2, w / 2)]], colour,
                    "curtain")  # fmt: skip
    return p.box(-w / 2, w / 2, -0.03, 0.03, z1 - 0.04, z1, colour, "curtain")


def door_leaf(rng, w: float, h: float) -> Piece:
    """One door, hinged at x = 0, reaching to x = w."""
    colour = _any(rng, WHITE, WHITE, _wood(rng), _cloth(rng))
    p = Piece().box(0, w, -0.02, 0.02, 0.01, h, colour, "door")
    if rng.random() < 0.6:  # panels standing proud
        for z0, z1 in ((0.2, 0.9), (1.05, h - 0.15)):
            for x0, x1 in ((0.1, w / 2 - 0.04), (w / 2 + 0.04, w - 0.1)):
                p.box(x0, x1, -0.028, 0.028, z0, z1, colour, "door")
    for s in (-1, 1):
        p.cushion(w - 0.09, w - 0.04, min(s * 0.02, s * 0.08), max(s * 0.02, s * 0.08), 0.95, 1.0, STEEL, "door", 1.0)
    return p


def half_wall(rng, w: float) -> Piece:
    h, colour = rng.uniform(0.9, 1.2), _any(rng, WHITE, _cloth(rng))
    p = Piece().box(-w / 2, w / 2, -0.06, 0.06, 0, h, colour, "half wall")
    return p.box(-w / 2, w / 2, -0.08, 0.08, h, h + 0.03, _any(rng, WHITE, _wood(rng)), "half wall")


def floor_clutter(rng) -> Piece:
    """Boxes, bags, a bin, a basket, a plant."""
    p, colour, k = Piece(), _cloth(rng), int(rng.integers(5))
    if k == 0:  # a stack of cardboard boxes
        z = 0.0
        for _ in range(int(rng.integers(1, 4))):
            w, d, h = rng.uniform(0.25, 0.6), rng.uniform(0.25, 0.45), rng.uniform(0.15, 0.45)
            one = Piece().box(-w / 2, w / 2, -d / 2, d / 2, 0, h, np.array([0.68, 0.52, 0.36]) * rng.uniform(0.8, 1.1),
                              "clutter")  # fmt: skip
            p.put(one, (0, 0), rng.uniform(-15, 15), z)
            z += h
        return p
    if k == 1:
        w, d, h = rng.uniform(0.25, 0.6), rng.uniform(0.18, 0.35), rng.uniform(0.2, 0.5)
        return p.cushion(-w / 2, w / 2, -d / 2, d / 2, 0, h, colour, "clutter", rng.uniform(0.4, 0.8))
    r, h = rng.uniform(0.12, 0.22), rng.uniform(0.25, 0.7)
    p.cylinder(0, 0, 0, h, r * 0.85, colour, "clutter", r_top=r)
    if k == 4:
        for _ in range(12):
            tip = np.append(rng.normal(0, 0.22, 2), h + rng.uniform(0.2, 0.9))
            p.tube((0, 0, h * 0.9), tip, 0.008, (0.25, 0.35, 0.15), "clutter")
            p.cushion(*np.ravel([(t - 0.07, t + 0.07) for t in tip[:2]]), tip[2] - 0.03, tip[2] + 0.05, (0.2, 0.42, 0.16),
                      "clutter", 1.0)  # fmt: skip
    return p


def bar(rng) -> Piece:
    """A bar the guests stand at from -y: front, overhanging top, foot rail, and what is left on it."""
    w, front = rng.uniform(1.8, 4.5), _any(rng, _wood(rng), _wood(rng), BLACK, WHITE)
    p = Piece().box(-w / 2, w / 2, -0.2, 0.25, 0, 1.03, front, "cabinet")
    p.box(-w / 2 - 0.05, w / 2 + 0.05, -0.33, 0.3, 1.03, 1.08, _any(rng, BLACK, _wood(rng), _cloth(rng)), "counter top")
    p.tube((-w / 2, -0.3, 0.2), (w / 2, -0.3, 0.2), 0.02, STEEL, "cabinet")
    for _ in range(int(rng.integers(0, 8))):
        p.put(odds_and_ends(rng), (rng.uniform(-0.45, 0.45) * w, rng.uniform(-0.1, 0.2)), 0, 1.081)
    return p


def dj_table(rng) -> Piece:
    """A table with decks on it, a speaker on a stand either side."""
    p = table(rng, w=rng.uniform(1.2, 1.9), d=0.75, round_=False, cloth=rng.random() < 0.7, laid="work")
    reach = p.size()[0] + 0.5
    for s in (-1, 1):
        x = s * reach
        p.cylinder(x, 0, 0, 1.4, 0.02, BLACK, "furniture", sides=8)
        for a in (0, 2.1, 4.2):
            p.tube((x, 0, 0.4), (x + 0.4 * math.cos(a), 0.4 * math.sin(a), 0), 0.012, BLACK, "furniture")
        p.box(x - 0.19, x + 0.19, -0.18, 0.18, 1.4, 2.05, BLACK, "furniture")
    return p


def television(rng) -> Piece:
    """A screen over a low console."""
    w = rng.uniform(1.1, 1.9)
    p = Piece().put(drawers(rng, w))
    top, tv = p.size()[2], rng.uniform(0.9, 1.45)
    return p.box(-tv / 2, tv / 2, 0.1, 0.15, top + 0.08, top + 0.08 + tv * 0.57, BLACK, "furniture")


def stage(rng, w, d) -> Piece:
    """A riser with its front skirt. Labelled as the older made-up venues label theirs."""
    h, colour = rng.uniform(0.3, 1.1), _any(rng, BLACK, _wood(rng))
    if rng.random() < 0.6:
        return Piece().box(-w / 2, w / 2, -d / 2, d / 2, 0, h, colour, "furniture")
    x = np.linspace(-w / 2, w / 2, 25)  # its front (-y) bowed out
    front = d / 2 - d * np.sqrt(1 - np.linspace(-1, 1, 25) ** 4)
    rows = [(d / 2, h), (front, h), (front, 0.0)]
    return Piece().sheet(
        [np.column_stack([x, np.full(25, 1.0) * y, np.full(25, z)]) for y, z in rows], colour, "furniture"
    )


def lectern(rng) -> Piece:
    c = _wood(rng)
    p = Piece().box(-0.2, 0.2, -0.15, 0.15, 0, 1.0, c, "furniture")
    return p.sheet([[(x, 0.25, 1.05), (x, -0.22, 1.22)] for x in (-0.3, 0.3)], c, "furniture")


def booth(rng) -> Piece:
    """A diner booth, end on to the wall behind it (+y): two high-backed benches and the table between them."""
    deep, long, back, colour = rng.uniform(0.52, 0.65), rng.uniform(1.1, 1.4), rng.uniform(0.95, 1.4), _cloth(rng)
    gap, p = rng.uniform(0.62, 0.8), Piece()
    for s in (-1, 1):
        x = s * (gap / 2 + deep / 2)
        p.box(x - deep / 2, x + deep / 2, -long / 2, long / 2, 0, 0.32, _any(rng, BLACK, _wood(rng)), "sofa")
        p.cushion(x - deep / 2, x + deep / 2, -long / 2, long / 2, 0.30, 0.47, colour, "sofa", 0.15)
        far = x + s * (deep / 2 - 0.06)
        p.cushion(far - 0.08, far + 0.08, -long / 2, long / 2, 0.3, back, colour, "sofa", 0.12)
    top = table(rng, w=long, d=gap, h=0.75, round_=False, cloth=False, laid=_any(rng, "meal", "bits", None))
    return p.put(top, (0, 0), 90)


def round_booth(rng) -> Piece:
    """An upholstered bench round an arc, backing on to +y, with a round table inside it."""
    r, half, back = rng.uniform(1.05, 1.4), rng.uniform(1.2, 2.3), rng.uniform(0.85, 1.35)
    a = np.linspace(math.pi / 2 - half, math.pi / 2 + half, int(half / 0.07))
    ring = np.column_stack([np.cos(a), np.sin(a)])
    profile = [(r - 0.5, 0.0), (r - 0.5, 0.45), (r - 0.12, 0.47), (r - 0.05, back), (r + 0.06, back), (r + 0.06, 0.0)]
    p = Piece().sheet([np.column_stack([ring * q, np.full(len(a), z)]) for q, z in profile], _cloth(rng), "sofa")
    return p.put(table(rng, w=(r - 0.42) * 2, round_=True, laid=_any(rng, "meal", "bits"), cloth=False))


def wall_bench(rng, w: float) -> Piece:
    """A bench along a wall with small tables in front and chairs across from it."""
    colour, back, p = _cloth(rng), rng.uniform(0.85, 1.4), Piece()
    p.cushion(-w / 2, w / 2, 0.35, 0.85, 0.05, 0.47, colour, "sofa", 0.12)
    p.cushion(-w / 2, w / 2, 0.74, 0.9, 0.4, back, colour, "sofa", 0.12)
    seat = dining_chair(rng)
    for x in np.arange(-w / 2 + 0.5, w / 2 - 0.3, rng.uniform(0.95, 1.4)):
        round_ = rng.random() < 0.3
        p.put(
            table(rng, w=0.7, d=0.65, h=0.75, round_=round_, cloth=False, laid=_any(rng, "bits", None)), (x, 0.05), 90
        )
        p.put(seat, (x + rng.normal(0, 0.05), -0.62), 180 + rng.normal(0, 8))
    return p


def _bar_edge(kind: str, w: float, d: float) -> np.ndarray:
    """The guests' edge of a walk-round bar, from above: a loop, or for "u" open at the back (+y)."""
    x, y, c = w / 2, d / 2, min(w, d) * 0.29
    if kind == "u":
        a = np.linspace(math.pi, 2 * math.pi, 13)
        bend = np.column_stack([np.cos(a) * x, np.sin(a) * x - y + x])
        return np.concatenate([[[-x, y]], bend, [[x, y]]])
    if kind == "round":
        a = np.linspace(0, 2 * math.pi, 25)
        return np.column_stack([np.cos(a) * x, np.sin(a) * y])
    loop = [(-x + c, -y), (x - c, -y), (x, -y + c), (x, y - c), (x - c, y), (-x + c, y), (-x, y - c), (-x, -y + c)]
    if kind == "square":
        loop = [(-x, -y), (x, -y), (x, y), (-x, y)]
    return np.array([*loop, loop[0]])


def island_bar(rng) -> Piece:
    """A bar guests sit round, with stools outside it and a rack of bottles in the middle."""
    kind = _any(rng, "eight", "square", "round", "u")
    w, d = rng.uniform(2.6, 4.2), rng.uniform(2.6, 5.0)
    d = max(d, w) if kind == "u" else d
    edge, p = _bar_edge(kind, w, d), Piece()

    def inset(by):
        q = edge * [1 - 2 * by / w, 1 - 2 * by / d]
        if kind == "u":  # its two ends stay flush
            q[[0, -1], 1] = d / 2
        return q

    def ring(q, z):
        return np.column_stack([q, np.full(len(q), z)])

    face, inner = inset(0.12), inset(0.55)
    front, top = _any(rng, _wood(rng), BLACK, _cloth(rng)), _any(rng, _wood(rng), BLACK, WHITE)
    for q in (face, inner):
        p.sheet([ring(q, 0), ring(q, 1.04)], front, "cabinet")
    p.sheet([ring(edge, 1.04), ring(edge, 1.09), ring(inner, 1.09), ring(inner, 1.04)], top, "counter top")
    seat, step = stool(rng, 0.76), np.diff(edge, axis=0)
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(step, axis=1))])
    for s in np.arange(0.35, along[-1] - 0.2, 0.62):
        i = int(np.searchsorted(along, s)) - 1
        run = step[i] / np.linalg.norm(step[i])
        at = edge[i] + run * (s - along[i])
        if rng.random() < 0.9:
            p.put(seat, at + np.array([run[1], -run[0]]) * rng.uniform(0.12, 0.35), rng.uniform(0, 360))
        if rng.random() < 0.2:
            p.put(odds_and_ends(rng), at - np.array([run[1], -run[0]]) * 0.28, 0, 1.091)
    hw, hd = rng.uniform(0.3, w / 2 - 0.95), 0.2
    for z in (0.45, 0.85, 1.25):
        p.box(-hw, hw, -hd, hd, z - 0.03, z, _wood(rng), "bookshelf")
        for x in np.arange(-hw + 0.06, hw - 0.05, 0.11):
            p.cylinder(x, _any(rng, -0.1, 0.1), z, z + rng.uniform(0.2, 0.3), 0.035, _cloth(rng), "clutter", sides=6)
    for x in (-hw, hw):
        p.box(x - 0.02, x + 0.02, -hd, hd, 0, 1.6, BLACK, "bookshelf")
    return p


def pool_table(rng) -> Piece:
    w, rail = _any(rng, 2.0, 2.3, 2.6), _wood(rng)
    felt = _any(rng, (0.05, 0.42, 0.2), (0.1, 0.25, 0.5), (0.5, 0.08, 0.1))
    x, y = w / 2, w * 0.28
    p = Piece().box(-x + 0.12, x - 0.12, -y + 0.12, y - 0.12, 0.7, 0.77, felt, "table")
    for s in (-1, 1):
        p.box(-x, x, s * (y - 0.065) - 0.065, s * (y - 0.065) + 0.065, 0.55, 0.81, rail, "table")
        p.box(s * (x - 0.065) - 0.065, s * (x - 0.065) + 0.065, -y, y, 0.55, 0.81, rail, "table")
    p.legs(2 * x - 0.25, 2 * y - 0.2, 0.7, rail, "table", 0.13)
    for _ in range(int(rng.integers(0, 12))):  # balls
        u, v = rng.uniform(-0.75, 0.75) * x, rng.uniform(-0.7, 0.7) * y
        p.cushion(u - 0.028, u + 0.028, v - 0.028, v + 0.028, 0.77, 0.826, _cloth(rng), "clutter", 1.0)
    return p


def piano(rng) -> Piece:
    colour, p = _any(rng, BLACK, BLACK, _wood(rng)), Piece()
    if rng.random() < 0.5:  # upright
        p.box(-0.75, 0.75, 0.0, 0.35, 0, rng.uniform(1.1, 1.3), colour, "furniture")
        p.box(-0.75, 0.75, -0.25, 0.0, 0.6, 0.75, colour, "furniture")
    else:  # a grand, its lid up or down
        plan = np.array(
            [
                (-0.75, -0.8),
                (0.75, -0.8),
                (0.75, 0.0),
                (0.45, 0.45),
                (0.1, 0.9),
                (-0.45, 1.0),
                (-0.75, 0.8),
                (-0.75, -0.8),
            ]
        )
        rows = [np.column_stack([plan * k, np.full(8, z)]) for k, z in ((0.01, 1.0), (1, 1.0), (1, 0.65), (0.01, 0.65))]
        p.sheet(rows, colour, "furniture")
        for x, y in ((-0.6, -0.6), (0.6, -0.6), (-0.2, 0.7)):
            p.cylinder(x, y, 0, 0.65, 0.05, colour, "furniture", sides=8)
        if rng.random() < 0.5:
            lid = [[(-0.75, -0.3, 1.0), (-0.75, 0.8, 1.0)], [(0.35, -0.3, 1.7), (0.1, 0.7, 1.7)]]
            p.sheet([np.array(r) for r in lid], colour, "furniture")
    p.box(-0.35, 0.35, -1.25, -0.92, 0.42, 0.5, BLACK, "chair")
    for x in (-0.3, 0.3):
        p.box(x - 0.025, x + 0.025, -1.2, -0.97, 0, 0.42, BLACK, "chair")
    return p


def altar(rng) -> Piece:
    w, d, cloth = rng.uniform(1.6, 2.6), rng.uniform(0.7, 1.0), rng.random() < 0.7
    p = table(rng, w=w, d=d, h=1.0, round_=False, cloth=cloth, laid=None)
    for x in (-0.6, 0.6):
        p.cylinder(x, 0, 1.0, rng.uniform(1.3, 1.6), 0.025, WHITE, "clutter", sides=8)
    return p


def barrel(rng) -> Piece:
    colour = _wood(rng)
    p = Piece().cylinder(0, 0, 0, 0.45, 0.24, colour, "clutter", r_top=0.31)
    return p.cylinder(0, 0, 0.45, 0.9, 0.31, colour, "clutter", r_top=0.24)


def coat_rack(rng) -> Piece:
    w, p = rng.uniform(0.9, 1.8), Piece()
    for x in (-w / 2, w / 2):
        p.tube((x, 0, 0), (x, 0, 1.6), 0.015, STEEL, "furniture")
        p.tube((x, -0.25, 0.03), (x, 0.25, 0.03), 0.015, STEEL, "furniture")
    p.tube((-w / 2, 0, 1.6), (w / 2, 0, 1.6), 0.015, STEEL, "furniture")
    for x in np.arange(-w / 2 + 0.08, w / 2 - 0.05, rng.uniform(0.07, 0.2)):
        p.cushion(x - 0.03, x + 0.03, -0.24, 0.24, rng.uniform(0.5, 0.9), 1.56, _cloth(rng), "clutter", 0.4)
    return p


def stalls(rng, n: int) -> Piece:
    """Toilet cubicles along a wall: partitions held off the floor, and a door each, some ajar."""
    p, colour, wide = Piece(), _any(rng, WHITE, STEEL, _cloth(rng)), rng.uniform(0.86, 1.0)
    for i in range(n + 1):
        x = (i - n / 2) * wide
        p.box(x - 0.015, x + 0.015, -0.75, 0.75, 0.25, 2.0, colour, "wall")
        p.box(x - 0.1, x + 0.1, -0.77, -0.74, 0.0, 2.05, colour, "wall")
    for i in range(n):
        x = (i + 0.5 - n / 2) * wide
        p.put(toilet(rng), (x, 0.4))
        leaf = Piece().box(0, wide - 0.22, -0.012, 0.012, 0.25, 2.0, colour, "door")
        p.put(leaf, (x - wide / 2 + 0.11, -0.755), _any(rng, 0.0, 0.0, rng.uniform(10, 90)))
    return p


def steel_bench(rng) -> Piece:
    """A commercial kitchen's work table, a shelf under it, with pans and boxes on both."""
    w, d = rng.uniform(1.2, 2.4), rng.uniform(0.6, 0.8)
    p = Piece().box(-w / 2, w / 2, -d / 2, d / 2, 0.86, 0.9, STEEL, "counter top")
    p.box(-w / 2, w / 2, -d / 2 + 0.05, d / 2 - 0.02, 0.25, 0.28, STEEL, "counter top")
    p.legs(w, d, 0.86, STEEL, "counter top", 0.04)
    for z in (0.281, 0.901):
        for _ in range(int(rng.integers(0, 5))):
            p.put(odds_and_ends(rng), (rng.uniform(-0.42, 0.42) * w, rng.uniform(-0.1, 0.1)), rng.uniform(0, 90), z)
    return p


def cook_line(rng) -> Piece:
    """Ranges side by side under a hood."""
    n, p = int(rng.integers(2, 4)), Piece()
    for i in range(n):
        p.put(oven(rng), ((i + 0.5 - n / 2) * 0.78, 0.0))
    w = n * 0.39 + 0.15
    p.box(-w, w, -0.5, 0.33, 1.95, 2.0, STEEL, "hanging")
    return p.box(-w, w, -0.5, -0.47, 1.95, 2.3, STEEL, "hanging")


def fireplace(rng) -> Piece:
    """A chimney breast, which is wall, with its opening and a mantel shelf."""
    w, h, colour = rng.uniform(1.3, 1.9), rng.uniform(1.35, 2.2), _any(rng, WHITE, (0.5, 0.3, 0.24), _cloth(rng))
    p = Piece().box(-w / 2, -0.42, -0.2, 0.2, 0, h, colour, "wall").box(0.42, w / 2, -0.2, 0.2, 0, h, colour, "wall")
    p.box(-0.42, 0.42, -0.2, 0.2, 0.75, h, colour, "wall").box(-0.42, 0.42, 0.15, 0.2, 0, 0.75, BLACK, "wall")
    return p.box(-w / 2 - 0.05, w / 2 + 0.05, -0.32, 0.2, 1.2, 1.26, _any(rng, _wood(rng), WHITE), "furniture")


def railing(rng, w: float) -> Piece:
    colour = _any(rng, BLACK, STEEL, _wood(rng))
    p = Piece().box(-w / 2, w / 2, -0.025, 0.025, 0.95, 1.0, colour, "half wall")
    for x in np.arange(-w / 2 + 0.02, w / 2, rng.uniform(0.11, 0.3)):
        p.box(x - 0.01, x + 0.01, -0.01, 0.01, 0, 0.95, colour, "half wall")
    return p


def stairs(rng) -> Piece:
    """A flight along a wall climbing towards +x, a rail on its open side. Its treads are floor."""
    n, wide, colour, p = int(rng.integers(5, 11)), rng.uniform(0.9, 1.2), _any(rng, _wood(rng), _cloth(rng)), Piece()
    for i in range(n):
        x, z = (i - n / 2) * 0.27, (i + 1) * 0.18
        p.box(x, x + 0.27, -wide / 2, wide / 2, 0, z, colour, "floor")
        p.tube((x + 0.135, -wide / 2, z), (x + 0.135, -wide / 2, z + 0.95), 0.012, BLACK, "half wall")
    x = n * 0.135
    return p.tube((-x, -wide / 2, 1.04), (x, -wide / 2, 1.04 + n * 0.18), 0.025, BLACK, "half wall")


# ---- overhead ----


def chandelier(rng, ceiling: float) -> Piece:
    """Rings of lamps, one to three tiers, hung from the ceiling."""
    colour, p = _any(rng, BLACK, (0.6, 0.47, 0.2), STEEL), Piece()
    z = max(2.1, ceiling - rng.uniform(0.7, 2.0))
    p.tube((0, 0, z), (0, 0, ceiling), 0.012, colour, "hanging")
    for i in range(int(rng.integers(1, 4))):
        r, up = rng.uniform(0.2, 0.6), z + 0.25 * i
        if up > ceiling - 0.1:
            break
        ring = o3d.geometry.TriangleMesh.create_torus(r, 0.02, 20, 6)
        p.add(np.asarray(ring.vertices) + (0, 0, up), np.asarray(ring.triangles), colour, "hanging")
        for a in np.linspace(0, 2 * np.pi, int(rng.integers(6, 14)))[1:]:
            x, y = r * math.cos(a), r * math.sin(a)
            p.cylinder(x, y, up - 0.15, up, 0.03, (0.95, 0.88, 0.6), "hanging", sides=6)
            p.tube((x, y, up), (0, 0, min(up + 0.25, ceiling)), 0.006, colour, "hanging")
    return p


def truss(rng, w: float, d: float, ceiling: float) -> Piece:
    """Lighting truss across a room, lamps under it."""
    z, colour, p = ceiling - rng.uniform(0.4, 1.0), _any(rng, BLACK, STEEL), Piece()
    for y in np.linspace(-d / 2 + 1, d / 2 - 1, max(1, int(d / 3.5))):
        for u, v in ((-0.15, 0), (0.15, 0), (-0.15, 0.3), (0.15, 0.3)):
            p.tube((-w * 0.4, y + u, z + v), (w * 0.4, y + u, z + v), 0.025, colour, "hanging")
        for x in np.arange(-w * 0.38, w * 0.38, 0.3):
            p.tube((x, y - 0.15, z), (x + 0.3, y - 0.15, z + 0.3), 0.01, colour, "hanging")
            if rng.random() < 0.35:
                p.cylinder(x, y, z - 0.4, z - 0.08, 0.1, BLACK, "hanging", sides=10)
    return p


def beams(rng, w: float, d: float, ceiling: float) -> Piece:
    """Beams across a room, one way or both, against the ceiling or a little under it."""
    colour, half, deep = (
        _any(rng, _wood(rng), _wood(rng), WHITE, BLACK),
        rng.uniform(0.05, 0.12),
        rng.uniform(0.12, 0.35),
    )
    z, p = ceiling - _any(rng, 0.0, 0.0, rng.uniform(0.1, 0.4)), Piece()
    for y in np.arange(-d / 2 + 0.7, d / 2 - 0.3, rng.uniform(0.8, 2.2)):
        p.box(-w / 2, w / 2, y - half, y + half, z - deep, z, colour, "hanging")
    if rng.random() < 0.5:
        for x in np.arange(-w / 2 + 0.7, w / 2 - 0.3, rng.uniform(0.8, 2.2)):
            p.box(x - half, x + half, -d / 2, d / 2, z - deep, z, colour, "hanging")
    return p


# ---- real products ----

# What stands in for which of the pieces above, by the catalogue's own kinds (tools/fetch_furniture_models.py).
STANDS_IN = {
    dining_chair: "chair", office_chair: "chair", armchair: "chair", stool: "stool", sofa: "sofa", desk: "desk",
    coffee_table: "coffee table", bed: "bed", shelves: "bookshelf", cupboard: "cabinet", drawers: "dresser",
    floor_clutter: "clutter",
}  # fmt: skip


class Catalogue:
    """Real furniture models, one .npz each in folder: v (n x 3), f (m x 3), colour (m x 3, 0..255), kind, label."""

    def __init__(self, folder: str, use: float = 0.6):
        self.use, self.of = use, {}
        for name in sorted(os.listdir(folder)):
            if name.endswith(".npz"):
                with np.load(os.path.join(folder, name), allow_pickle=False) as z:
                    item = (z["v"].astype(float), z["f"].astype(np.int64), z["colour"] / 255.0, str(z["label"]))
                    self.of.setdefault(str(z["kind"]), []).append(item)

    def pick(self, make, rng) -> Piece | None:
        """A real one in place of make's, about use of the time; None when there is none or it is not its turn."""
        items = self.of.get(STANDS_IN.get(make, ""))
        if not items or rng.random() > self.use:
            return None
        v, f, colour, label = items[int(rng.integers(len(items)))]
        p = Piece().add(v * rng.uniform(0.94, 1.06), f, np.clip(colour * rng.uniform(0.7, 1.2), 0, 1), label)
        if label == "bed":  # sold without a mattress: make it up
            hw, hd, _ = p.size()
            p.put(bedding(rng, 2 * hw * 0.93, 2 * hd * 0.93, rng.uniform(0.45, 0.65)))
        return p


# ---- rooms ----


@dataclass
class Room:
    layout: dict  # layout_scan's shell: rooms and walls
    furniture: Piece
    boxes: list  # what to walk round: (cx, cy, hx, hy, turn, z0, z1)
    kinds: list  # each room's use
    steps: list = field(default_factory=list)  # raised floor a person walks on: (x0, x1, y0, y1, z)


class _Floor:
    """One room's free floor while it is being filled."""

    def __init__(self, x, y, doors, windows, out: Piece, boxes: list, rng, catalogue, height, floor):
        self.x, self.y, self.doors, self.windows = x, y, doors, windows
        self.out, self.boxes, self.rng, self.catalogue = out, boxes, rng, catalogue
        self.height, self.floor = height, floor  # the ceiling's height, the floor's colour
        self.steps: list = []
        self.front = 0.0  # how deep the stage is, if there is one
        self.taken: list = [(dx - 0.6, dx + 0.6, dy - 0.6, dy + 0.6) for dx, dy in doors]  # doorways stay clear

    def make(self, maker, *a, **kw) -> Piece:
        real = self.catalogue.pick(maker, self.rng) if self.catalogue and not a and not kw else None
        return real or maker(self.rng, *a, **kw)

    def drop(self, piece: Piece, x, y, turn=0.0, pad=0.05, walk_round=True, force=False, z=0.0) -> bool:
        """Set a piece down if its place is free and inside the room."""
        hw, hd, h = piece.size()
        c, s = abs(math.cos(math.radians(turn))), abs(math.sin(math.radians(turn)))
        ex, ey = hw * c + hd * s, hw * s + hd * c
        b = (x - ex - pad, x + ex + pad, y - ey - pad, y + ey + pad)
        inside = b[0] > self.x[0] and b[1] < self.x[1] and b[2] > self.y[0] and b[3] < self.y[1]
        clash = any(b[0] < t[1] and b[1] > t[0] and b[2] < t[3] and b[3] > t[2] for t in self.taken)
        if not force and (clash or not inside):
            return False
        self.taken.append(b)
        self.out.put(piece, (x, y), turn, z)
        if walk_round:
            self.boxes.append((x, y, hw, hd, turn, z, z + h))
        return True

    def against_wall(self, piece: Piece, tries=25, gap=None, corner=False, over_windows=False) -> tuple | None:
        """Back to a wall, somewhere there is room. Returns (x, y, turn) or None."""
        hw, hd, h = piece.size()
        g = (self.rng.uniform(0.06, 0.14) if gap is None else gap) + 0.075 + hd
        for _ in range(tries):
            side = int(self.rng.integers(4))
            u = self.rng.uniform(0, 1) if not corner else float(self.rng.integers(2))
            span = self.x if side < 2 else self.y
            lo, hi = span[0] + hw + 0.14, span[1] - hw - 0.14
            if hi < lo:
                continue
            t = lo + u * (hi - lo)
            x, y, turn = ((t, self.y[1] - g, 0.0), (t, self.y[0] + g, 180.0), (self.x[1] - g, t, -90.0),
                          (self.x[0] + g, t, 90.0))[side]  # fmt: skip
            if (
                h > 1.0
                and not over_windows
                and any(
                    (abs(wx - x) if side < 2 else abs(wy - y)) < hw + 0.4
                    and (abs(wy - y) if side < 2 else abs(wx - x)) < 1.2
                    for wx, wy in self.windows
                )
            ):
                continue
            if self.drop(piece, x, y, turn, pad=0.0):
                return x, y, turn
        return None

    def anywhere(self, piece: Piece, tries=20, turn=None, pad=0.05) -> tuple | None:
        for _ in range(tries):
            x, y = self.rng.uniform(*self.x), self.rng.uniform(*self.y)
            t = float(self.rng.integers(4)) * 90 + self.rng.normal(0, 5) if turn is None else turn
            if self.drop(piece, x, y, t, pad):
                return x, y, t
        return None

    def seat_round(self, x, y, turn, w, d, round_, n, maker, leave=0.12, ends=False):
        """n seats round the table at x, y, some left out, pulled out or turned a little."""
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        same = self.make(maker)
        for u, v, face in _round_seats(n, w, d, round_, self.rng.uniform(0.05, 0.3), ends):
            if self.rng.random() < leave:
                continue
            u, v = u + self.rng.normal(0, 0.04), v + self.rng.normal(0, 0.04)
            at = (x + c * u - s * v, y + s * u + c * v)
            if self.x[0] + 0.3 < at[0] < self.x[1] - 0.3 and self.y[0] + 0.3 < at[1] < self.y[1] - 0.3:
                self.drop(same, *at, face + turn + self.rng.normal(0, 10), force=True)


def _bedroom(f, rng):
    for _ in range(int(rng.integers(1, 3))):
        got = f.against_wall(f.make(bed), tries=40)
        if got:
            for s in (-1, 1):  # nightstands at the head
                piece = drawers(rng, rng.uniform(0.4, 0.6))
                c, si = math.cos(math.radians(got[2])), math.sin(math.radians(got[2]))
                u, v = s * 1.35, 0.8
                if rng.random() < 0.7:
                    f.drop(piece, got[0] + c * u - si * v, got[1] + si * u + c * v, got[2], pad=0)
    for maker in (drawers, cupboard, shelves, armchair, desk):
        if rng.random() < 0.45:
            f.against_wall(f.make(maker))


def _living(f, rng):
    for _ in range(int(rng.integers(1, 3))):
        got = f.against_wall(f.make(sofa), tries=40) if rng.random() < 0.7 else f.anywhere(f.make(sofa))
        if got and rng.random() < 0.8:
            a = math.radians(got[2])
            f.drop(f.make(coffee_table), got[0] + 1.15 * math.sin(a), got[1] - 1.15 * math.cos(a), got[2], pad=0)
    for maker, chance in (
        (armchair, 0.7),
        (armchair, 0.4),
        (shelves, 0.6),
        (drawers, 0.4),
        (stool, 0.3),
        (television, 0.6),
    ):
        if rng.random() < chance:
            piece = f.make(maker)
            f.against_wall(piece) if rng.random() < 0.6 else f.anywhere(piece)


def _tables(f, rng, how_many, seat, **kw):
    """Tables with seats round them, spread over the room. seat: a chair maker, or a choice of them."""
    for _ in range(how_many):
        round_ = kw.get("round_", rng.random() < 0.5)
        w = rng.uniform(1.4, 1.85) if round_ else rng.uniform(1.2, 2.4)
        d = w if round_ else rng.uniform(0.7, 1.0)
        n = int(w * np.pi / 0.62) if round_ else 2 * int(w / 0.6)
        piece = table(rng, w=w, d=d, round_=round_, cloth=kw.get("cloth"), laid=kw.get("laid", "meal"), seats=n)
        got = f.anywhere(piece, tries=40, turn=None if not round_ else 0.0, pad=0.75)
        if got:
            f.seat_round(*got, w, d, round_, n, seat, kw.get("leave", 0.12))


def _dining(f, rng):
    _tables(f, rng, 1, dining_chair, laid=_any(rng, "meal", "bits", None))
    for maker in (cupboard, drawers, shelves):
        if rng.random() < 0.4:
            f.against_wall(f.make(maker))


def _kitchen(f, rng):
    long = max(f.x[1] - f.x[0], f.y[1] - f.y[0]) - 0.4
    f.against_wall(kitchen_run(rng, min(long, rng.uniform(2.2, 4.5))), tries=80, gap=0.0, over_windows=True)
    if rng.random() < 0.4:
        f.against_wall(kitchen_run(rng, rng.uniform(1.2, 2.2)), tries=30, gap=0.0)
    if rng.random() < 0.6:
        got = f.anywhere(island(rng), turn=_any(rng, 0.0, 90.0), pad=0.6)
        if got:
            same = stool(rng, 0.65)
            a = math.radians(got[2])
            for u in np.arange(-0.6, 0.7, 0.6):
                v = 0.75
                at = (got[0] + math.cos(a) * u - math.sin(a) * v, got[1] + math.sin(a) * u + math.cos(a) * v)
                f.drop(same, *at, rng.uniform(0, 90), force=True)
    else:
        _tables(f, rng, 1, dining_chair, laid=_any(rng, "meal", "bits"))


def _bathroom(f, rng):
    f.against_wall(tub(rng), tries=40, gap=0.0, corner=True)
    f.against_wall(vanity(rng), tries=40, gap=0.0)
    f.against_wall(toilet(rng), tries=40, gap=0.0)


def _laundry(f, rng):
    for _ in range(2):
        f.against_wall(washer(rng), tries=40, gap=0.05)
    f.against_wall(f.make(_any(rng, cupboard, shelves)))
    f.against_wall(vanity(rng), gap=0.0)


def _office(f, rng):
    for _ in range(int(rng.integers(1, 6))):
        piece = f.make(desk)
        got = f.against_wall(piece) if rng.random() < 0.5 else f.anywhere(piece, pad=0.5)
        if got:
            a = math.radians(got[2])
            f.drop(f.make(office_chair), got[0] + 0.7 * math.sin(a), got[1] - 0.7 * math.cos(a),
                   got[2] + 180 + rng.normal(0, 25), force=True)  # fmt: skip
    for maker in (shelves, cupboard, cupboard, dining_chair):
        if rng.random() < 0.5:
            f.against_wall(f.make(maker))


def _meeting(f, rng):
    _tables(f, rng, 1, office_chair, round_=False, laid="work", leave=0.2)
    if rng.random() < 0.5:
        f.against_wall(f.make(cupboard))


def _banquet(f, rng):
    """An event: rounds and long tables set about an open dance floor, a head table, bar, buffet, DJ and high tops."""
    width, depth = f.x[1] - f.x[0], f.y[1] - f.y[0]
    mid = ((f.x[0] + f.x[1]) / 2, (f.y[0] + f.y[1]) / 2)
    if rng.random() < 0.4:  # columns, which are the building's
        colour, r = _any(rng, WHITE, _cloth(rng)), rng.uniform(0.1, 0.25)
        for x in np.arange(f.x[0] + 2.5, f.x[1] - 1.5, 4.0):
            f.drop(Piece().cylinder(0, 0, 0, f.height, r, colour, "wall"), x, mid[1])
    if rng.random() < 0.5:  # the dance floor stays empty
        k = rng.uniform(0.15, 0.25)
        f.taken.append((mid[0] - k * width, mid[0] + k * width, mid[1] - k * depth, mid[1] + k * depth))
    for maker, chance in ((bar, 0.5), (dj_table, 0.5)):
        if rng.random() < chance:
            f.against_wall(maker(rng), gap=rng.uniform(0.6, 1.1) if maker is bar else 0.4)
    if rng.random() < 0.5:  # a head table: seats on the wall side only
        w = rng.uniform(1.8, 4.8)
        piece = table(rng, w=w, d=0.76, round_=False, cloth=True, laid="meal")
        got = f.against_wall(piece, gap=0.95)
        if got:
            same, a = f.make(dining_chair), math.radians(got[2])
            for u in np.arange(-w / 2 + 0.35, w / 2 - 0.2, 0.62):
                at = (got[0] + math.cos(a) * u - math.sin(a) * 0.62, got[1] + math.sin(a) * u + math.cos(a) * 0.62)
                f.drop(same, *at, got[2] + rng.normal(0, 6), force=True)
    for _ in range(int(rng.integers(0, 3))):  # buffet, gifts, cake
        f.against_wall(table(rng, w=1.83, d=0.76, round_=False, cloth=True, laid=_any(rng, "bits", "meal")))
    seat, rounds, cloth = _any(rng, folding_chair, folding_chair, dining_chair), rng.random(), rng.random() < 0.8
    for _ in range(max(1, int(width * depth / 12))):
        round_ = rng.random() < rounds
        w = _any(rng, 1.52, 1.83) if round_ else _any(rng, 1.83, 2.44, 3.66)  # the last: two pushed together
        d = w if round_ else 0.76
        n = int(rng.integers(8, 11)) if round_ else 2 * int(w / 0.6)
        got = f.anywhere(table(rng, w=w, d=d, round_=round_, cloth=cloth, laid="meal", seats=n), tries=40,
                         turn=0.0 if round_ else _any(rng, 0.0, 90.0), pad=0.65)  # fmt: skip
        if got:
            f.seat_round(*got, w, d, round_, n, seat, 0.05, ends=rng.random() < 0.5)
    for _ in range(int(rng.integers(0, 5))):
        got = f.anywhere(high_top(rng), pad=0.4)
        if got and rng.random() < 0.5:
            f.seat_round(*got, 0.7, 0.7, True, 3, lambda r: stool(r, 0.76), 0.2)


def _rows(f, rng, seat, pitch, wide, deep, rise=0.0):
    """Rows of seats facing the front (-y) in blocks with aisles between, straight or curved round the front, on the
    flat or each row a step up. seat(n): n seats side by side."""
    width, depth = f.x[1] - f.x[0], f.y[1] - f.y[0]
    centre = (f.x[0] + f.x[1]) / 2
    blocks = 3 if width > 9 and rng.random() < 0.5 else 2
    n = int(min(wide, (width - 1.1 * (blocks + 1)) / blocks) / pitch)
    if n < 2:
        return
    span = n * pitch + 1.1
    radius = _any(rng, None, rng.uniform(1.0, 2.5) * depth)  # of the front row's curve
    fan = math.radians(rng.uniform(12, 32)) if radius and rng.random() < 0.5 else 0.0  # straight rows, blocks turned
    front, step = f.y[0] + f.front + 1.6 + n * pitch / 2 * math.sin(fan), 0
    for y in np.arange(front, f.y[1] - 0.9, deep):
        if y > f.y[0] + 0.9 * depth:
            break
        z = rise * step
        step += 1
        if rise and z:
            tier = Piece().box(
                -width / 2 + 0.08, width / 2 - 0.08, -deep / 2, f.y[1] - y - 0.08, 0, z, f.floor, "floor"
            )
            f.out.put(tier, (centre, y))
            f.steps.append((f.x[0], f.x[1], y - deep / 2, f.y[1], z))
        for b in range(blocks):
            u = (b - (blocks - 1) / 2) * span
            if radius is None:
                f.drop(seat(n), centre + u, y, 0.0, pad=0.0, walk_round=False, z=z)
                continue
            if fan:
                a = fan * (b - (blocks - 1) / 2) / ((blocks - 1) / 2)
                at = (centre + u + math.sin(a) * (y - front), front + math.cos(a) * (y - front))
                hw, hd = n * pitch / 2 * math.cos(a) + 0.4, n * pitch / 2 * abs(math.sin(a)) + 0.5
                if f.x[0] + hw < at[0] < f.x[1] - hw and at[1] < f.y[1] - hd:
                    f.drop(seat(n), *at, -math.degrees(a), force=True, walk_round=False, z=z)
                continue
            for k in range(n):  # one by one round the curve, whose middle is out past the front
                r = radius + y - front
                a = (u + (k + 0.5 - n / 2) * pitch) / r
                at = (centre + r * math.sin(a), y - r * (1 - math.cos(a)))
                if f.x[0] + 0.5 < at[0] < f.x[1] - 0.5 and at[1] > front - 0.6:
                    f.drop(seat(1), *at, -math.degrees(a), force=True, walk_round=False, z=z)


def _theatre(f, rng):
    colour = _cloth(rng)
    if rng.random() < 0.6:
        w, d = (f.x[1] - f.x[0]) * rng.uniform(0.6, 0.95), rng.uniform(1.2, 2.5)
        f.drop(stage(rng, w, d), (f.x[0] + f.x[1]) / 2, f.y[0] + 0.1 + d / 2, 180.0, force=True)
        f.front = d
    if rng.random() < 0.6:  # drapes across the front
        w = f.x[1] - f.x[0] - 0.4
        f.drop(curtain(rng, w, 0.02, rng.uniform(2.3, 2.9)), (f.x[0] + f.x[1]) / 2, f.y[0] + 0.3, force=True,
               walk_round=False)  # fmt: skip
    rise = rng.uniform(0.1, 0.35) if rng.random() < 0.4 else 0.0
    _rows(f, rng, lambda n: theatre_row(rng, n, colour), 0.54, 5.0, rng.uniform(0.85, 1.0), rise)


def _chapel(f, rng):
    """Seats facing one end, as for a service, a ceremony or a talk: pews, or loose chairs."""
    mid, wide, z = (f.x[0] + f.x[1]) / 2, f.x[1] - f.x[0], 0.0
    if rng.random() < 0.5:  # the front raised, with a step up to it
        f.front, z, w = rng.uniform(1.8, 2.8), rng.uniform(0.18, 0.6), wide * rng.uniform(0.6, 0.97)
        f.out.put(Piece().box(-w / 2, w / 2, 0.08, f.front, 0, z, f.floor, "floor"), (mid, f.y[0]))
        f.out.put(Piece().box(-w / 3, w / 3, f.front, f.front + 0.3, 0, z / 2, f.floor, "floor"), (mid, f.y[0]))
        f.steps.append((mid - w / 2, mid + w / 2, f.y[0], f.y[0] + f.front, z))
    f.drop(lectern(rng), mid - rng.uniform(1.3, 1.8), f.y[0] + 0.8, 180.0, z=z)
    if rng.random() < 0.6:
        f.drop(altar(rng), mid + rng.uniform(0.4, 0.8), f.y[0] + 0.8, 180.0, z=z)
    if rng.random() < 0.4 and (f.front or wide > 9):
        f.drop(piano(rng), mid + wide * 0.3 - 0.8, f.y[0] + 1.4, 90.0, z=z)
    if wide > 9 and rng.random() < 0.5:  # columns down both sides
        colour, thick = _any(rng, WHITE, _cloth(rng)), rng.uniform(0.15, 0.35)
        for y in np.arange(f.y[0] + 3, f.y[1] - 1, rng.uniform(2.5, 4.0)):
            for s in (-1, 1):
                f.drop(Piece().cylinder(0, 0, 0, f.height, thick, colour, "wall"), mid + s * (wide / 2 - 0.9), y)
    if rng.random() < 0.6:
        _rows(f, rng, lambda n: pew(rng, n * 0.5), 0.5, rng.uniform(2.0, 4.5), rng.uniform(0.85, 1.0))
        return
    same = f.make(_any(rng, folding_chair, folding_chair, dining_chair))

    def row(n):
        p = Piece()
        for i in range(n):
            if rng.random() < 0.95 or n == 1:
                p.put(same, ((i + 0.5 - n / 2) * 0.52, rng.normal(0, 0.03)), rng.normal(0, 4))
        return p if p.n else p.put(same)

    _rows(f, rng, row, 0.52, 5.0, rng.uniform(0.85, 1.05))


def _platform(f, rng):
    """The far end raised, with a step up, a rail along its edge and tables on it."""
    deep, h = rng.uniform(2.0, 3.0), rng.uniform(0.18, 0.5)
    if f.y[1] - f.y[0] < 7:
        return
    edge, wide, mid = f.y[1] - deep, f.x[1] - f.x[0], (f.x[0] + f.x[1]) / 2
    f.out.put(Piece().box(-wide / 2 + 0.08, wide / 2 - 0.08, 0, deep - 0.08, 0, h, f.floor, "floor"), (mid, edge))
    f.out.put(Piece().box(-0.7, 0.7, -0.3, 0, 0, h / 2, f.floor, "floor"), (mid, edge))
    f.steps.append((f.x[0], f.x[1], edge, f.y[1], h))
    run = wide / 2 - 0.9
    for s in (-1, 1):
        f.out.put(railing(rng, run), (mid + s * (run / 2 + 0.75), edge + 0.06), 0, h)
    for x in np.arange(f.x[0] + 1.2, f.x[1] - 1.0, 2.1):
        if f.drop(table(rng, w=0.8, d=0.8, laid="bits"), x, edge + deep / 2, 0.0, force=True, z=h):
            same = dining_chair(rng)
            for s in (-1, 1):
                f.drop(same, x + s * 0.62, edge + deep / 2, -90.0 * s, force=True, z=h, walk_round=False)
    f.taken.append((f.x[0], f.x[1], edge - 0.4, f.y[1]))


def _lounge(f, rng):
    for _ in range(int(rng.integers(1, 5))):
        k = rng.random()
        if k < 0.45:
            for _ in range(int(rng.integers(1, 4))):
                f.against_wall(booth(rng), gap=0.02)
        elif k < 0.65:
            f.against_wall(round_booth(rng), gap=0.05)
        elif k < 0.85:
            f.against_wall(wall_bench(rng, rng.uniform(2.0, 4.5)), gap=0.0)
        else:
            f.against_wall(f.make(sofa))


def _bar(f, rng):
    """A bar or a club: the bar itself, then pool tables, booths, high tops, perhaps a small stage or a platform."""
    if rng.random() < 0.4:
        _platform(f, rng)
    if rng.random() < 0.5:
        f.anywhere(island_bar(rng), tries=60, turn=_any(rng, 0.0, 90.0), pad=0.6)
    else:
        got = f.against_wall(bar(rng), tries=50, gap=rng.uniform(0.9, 1.2))
        if got:
            a, same = math.radians(got[2]), stool(rng, 0.76)
            for u in np.arange(-1.2, 1.3, 0.6):
                at = (got[0] + math.cos(a) * u + math.sin(a) * 0.6, got[1] + math.sin(a) * u - math.cos(a) * 0.6)
                f.drop(same, *at, rng.uniform(0, 360), force=True)
    if rng.random() < 0.35:
        f.against_wall(stage(rng, rng.uniform(2.4, 4.0), rng.uniform(1.5, 2.5)), gap=0.05)
    for maker, chance in ((pool_table, 0.35), (pool_table, 0.3), (dj_table, 0.3), (barrel, 0.3)):
        if rng.random() < chance:
            f.anywhere(maker(rng), turn=_any(rng, 0.0, 90.0), pad=0.6)
    _lounge(f, rng)
    for _ in range(int(rng.integers(1, 7))):
        got = f.anywhere(high_top(rng), pad=0.5)
        if got:
            f.seat_round(*got, 0.75, 0.75, True, int(rng.integers(2, 5)), lambda r: stool(r, 0.76), 0.2)


def _diner(f, rng):
    f.against_wall(wall_bench(rng, rng.uniform(2.5, 5.0)), tries=40, gap=0.0)
    for _ in range(int(rng.integers(2, 7))):
        f.against_wall(booth(rng), tries=30, gap=0.02)
    if rng.random() < 0.5:
        f.against_wall(bar(rng), gap=rng.uniform(0.9, 1.2))
    for _ in range(int(rng.integers(1, 8))):  # small tables, often set cornerwise
        w, round_ = rng.uniform(0.7, 1.05), rng.random() < 0.4
        top = table(rng, w=w, d=w, round_=round_, laid=_any(rng, "meal", "bits"))
        got = f.anywhere(top, turn=_any(rng, 0.0, 45.0), pad=0.55)
        if got:
            f.seat_round(*got, w, w, True, 4, dining_chair, 0.1)


def _restroom(f, rng):
    f.against_wall(stalls(rng, int(rng.integers(1, 4))), tries=60, gap=0.0, over_windows=True)
    for _ in range(2):
        f.against_wall(vanity(rng), gap=0.0)


def _works_kitchen(f, rng):
    f.against_wall(cook_line(rng), tries=60, gap=0.0, over_windows=True)
    for maker in (steel_bench, steel_bench, fridge, fridge, shelves):
        f.against_wall(maker(rng), gap=0.02)
    f.anywhere(steel_bench(rng), turn=_any(rng, 0.0, 90.0), pad=0.6)


def _store(f, rng):
    for _ in range(int(rng.integers(2, 6))):
        f.against_wall(f.make(_any(rng, shelves, cupboard)))
    for _ in range(int(rng.integers(3, 10))):
        f.anywhere(floor_clutter(rng))


# (fills the room, smallest and largest side, share of the rooms made)
USES = {
    "bedroom": (_bedroom, (2.8, 5.0), 3), "living": (_living, (3.4, 7.0), 3), "dining": (_dining, (3.0, 6.0), 1.5),
    "kitchen": (_kitchen, (2.6, 5.5), 3), "bathroom": (_bathroom, (2.1, 3.4), 2), "laundry": (_laundry, (2.0, 3.6), 1),
    "office": (_office, (2.8, 8.0), 2), "meeting": (_meeting, (3.6, 7.0), 1), "banquet": (_banquet, (6.0, 13.0), 2),
    "theatre": (_theatre, (6.0, 13.0), 1.5), "chapel": (_chapel, (6.0, 13.0), 1.5), "store": (_store, (2.4, 5.0), 1),
    "bar": (_bar, (6.5, 13.0), 3), "diner": (_diner, (5.0, 11.0), 2.5), "restroom": (_restroom, (2.8, 5.0), 1),
    "works kitchen": (_works_kitchen, (3.2, 6.5), 1),
}  # fmt: skip


def furnish(rng, use: str | None = None, catalogue: Catalogue | None = None) -> Room:
    """A made-up room, sometimes with a second one through a doorway, walls painted, windows dressed, furniture in."""
    share = np.array([u[2] for u in USES.values()], float)
    names = list(USES)

    def any_use():
        return str(rng.choice(names, p=share / share.sum()))

    kinds = [use or any_use()]
    lo, hi = USES[kinds[0]][1]
    w, depth = rng.uniform(lo, hi), rng.uniform(lo, hi)
    if lo < 5 and rng.random() < 0.5:
        kinds.append(any_use())
    big = lo >= 5
    if kinds[0] in ("theatre", "chapel") and rng.random() < 0.4:
        height = rng.uniform(5.0, 9.0)
    else:
        height = rng.uniform(2.8, 5.0) if big else rng.uniform(2.3, 3.0)
    rooms, x = [], 0.0
    for i, k in enumerate(kinds):
        x1 = x + (w if i == 0 else rng.uniform(2.4, 4.5))
        rooms.append({
            "name": f"{k} {i + 1}", "x": [x, x1], "y": [0.0, depth], "ceiling": height,
            "wall": tuple(np.clip(rng.uniform(0.55, 0.95) + rng.normal(0, 0.05, 3), 0, 1)),
            "floor": _any(rng, _wood(rng), _wood(rng), _cloth(rng)),
            "floor_finish": _any(rng, "planks", "planks", "tiles", "carpet", "concrete", "plain"),
            "ceiling_colour": BLACK if big and rng.random() < 0.4 else WHITE,
        })  # fmt: skip
        x = x1
    x1 = x
    # Walls run anticlockwise, so each room is on the left of its walls; openings go in spans along them.
    walls = [{"from": a, "to": b, "openings": []} for a, b in
             (([0, 0], [x1, 0]), ([x1, 0], [x1, depth]), ([x1, depth], [0, depth]), ([0, depth], [0, 0]))]  # fmt: skip
    furniture, boxes, doors, windows, steps = Piece(), [], [], [], []
    if len(rooms) == 2:
        walls.append({"from": [rooms[0]["x"][1], 0], "to": [rooms[0]["x"][1], depth], "openings": []})
    for i, wall in enumerate(walls):
        a, b = np.array(wall["from"], float), np.array(wall["to"], float)
        length = float(np.linalg.norm(b - a))
        d = (b - a) / length
        turn = math.degrees(math.atan2(d[1], d[0]))
        s = rng.uniform(0.4, 1.0)
        if i == 4:
            s, wants = rng.uniform(0.3, max(0.31, length - 1.4)), ["door"]
        else:
            wants = [_any(rng, "window", "window", "door", "none", "none") for _ in range(3)]
        for want in wants:
            pair = want == "door" and i != 4 and (big or rng.random() < 0.1)  # double doors
            span = rng.uniform(0.76, 0.95) * (2 if pair else 1) if want == "door" else rng.uniform(0.6, 2.2)
            split = rooms[0]["x"][1] if len(rooms) == 2 and i in (0, 2) else None
            at0, at1 = (a + d * s)[0], (a + d * (s + span))[0]
            blocked = split is not None and min(at0, at1) - 0.3 < split < max(at0, at1) + 0.3
            if s + span > length - 0.4:
                break
            mid = a + d * (s + span / 2)
            if want == "none" or blocked:
                s += span + 0.3
                continue
            if want == "door":
                top = rng.uniform(2.0, 2.1)
                wall["openings"].append({"at": [s, s + span], "z": [0.0, top]})
                doors.append(tuple(mid))
                hinge, inward = a + d * (s + 0.01), 0.0
                if rng.random() < 0.45 or (i == 4 and rng.random() < 0.6):  # ajar or wide open, or no door at all
                    inward = rng.uniform(20, 110)
                if i != 4 or rng.random() < 0.7:
                    wide = span / 2 - 0.015 if pair else span - 0.02
                    furniture.put(door_leaf(rng, wide, top - 0.01), hinge, turn + inward)
                    if pair:
                        furniture.put(door_leaf(rng, wide, top - 0.01), a + d * (s + span - 0.01), turn + 180 - inward)
            else:
                z0 = _any(rng, rng.uniform(0.5, 1.1), 0.12)
                z1 = min(height - 0.25, rng.uniform(1.9, 2.4))
                wall["openings"].append({"at": [s, s + span], "z": [z0, z1]})
                windows.append(tuple(mid))
                _dress(furniture, rng, mid, turn, span, z0, z1, height)
            s += span + rng.uniform(0.35, 1.5)
    for r, k in zip(rooms, kinds):
        x = (r["x"][0], r["x"][1])
        near = [q for q in windows if x[0] - 0.1 <= q[0] <= x[1] + 0.1]
        floor = _Floor(x, (0.0, depth), doors, near, furniture, boxes, rng, catalogue, height, r["floor"])
        if rng.random() < 0.3:
            _cut_corners(floor, rng, r["wall"], [*doors, *near])
        USES[k][0](floor, rng)
        steps += floor.steps
        for _ in range(int(rng.integers(0, 4))):
            piece = floor.make(floor_clutter)
            floor.against_wall(piece) if rng.random() < 0.6 else floor.anywhere(piece)
        if rng.random() < 0.12:
            floor.against_wall(half_wall(rng, rng.uniform(0.8, 1.8)))
        for maker, chance in ((fireplace, 0.06), (coat_rack, 0.05), (stairs, 0.06)):
            if rng.random() < chance:
                floor.against_wall(maker(rng), gap=0.0)
        middle, wide = ((x[0] + x[1]) / 2, depth / 2), x[1] - x[0]
        if rng.random() < (0.35 if big else 0.1):
            overhead = truss if height > 3.4 and rng.random() < 0.4 else beams
            furniture.put(overhead(rng, wide - 0.16, depth - 0.16, height), middle)
        if height > 2.7 and rng.random() < 0.3:
            for y in np.linspace(0, depth, int(rng.integers(1, 4)) + 2)[1:-1]:
                furniture.put(chandelier(rng, height), (middle[0], y))
        if big and rng.random() < 0.5:  # ducts and pipes under the ceiling
            for y in rng.uniform(0.8, depth - 0.8, int(rng.integers(1, 4))):
                rad = rng.uniform(0.04, 0.2)
                furniture.tube((x[0] + 0.2, y, height - 0.35), (x[1] - 0.2, y, height - 0.35), rad, STEEL, "hanging")
    layout = {"rooms": rooms, "walls": walls, "wall_thickness": 0.15}
    return Room(layout, furniture, boxes, kinds, steps)


def _cut_corners(f, rng, colour, openings):
    """Rooms that are not square: corners cut off at an angle, or rounded, from floor to ceiling."""
    size = rng.uniform(0.15, 0.3) * min(f.x[1] - f.x[0], f.y[1] - f.y[0])
    a = np.linspace(0, np.pi / 2, 9 if rng.random() < 0.35 else 2)
    for sx, x in ((1, f.x[0]), (-1, f.x[1])):
        for sy, y in ((1, f.y[0]), (-1, f.y[1])):
            near = any(abs(q[0] - x) < size + 1.3 and abs(q[1] - y) < size + 1.3 for q in openings)
            if near or rng.random() < 0.35:
                continue
            plan = np.column_stack([x + sx * size * (1 - np.sin(a)), y + sy * size * (1 - np.cos(a))])
            f.out.sheet([np.column_stack([plan, np.full(len(a), z)]) for z in (0.0, f.height)], colour, "wall")
            f.taken.append((min(x, x + sx * size), max(x, x + sx * size), min(y, y + sy * size), max(y, y + sy * size)))


def _dress(out: Piece, rng, mid, turn, span, z0, z1, height):
    """Curtains, vertical or level blinds, or nothing, on the room's side of a window."""
    k = _any(rng, "curtains", "curtains", "upright", "level", "level", "none")
    n = np.array([-math.sin(math.radians(turn)), math.cos(math.radians(turn))])  # into the room
    along = np.array([n[1], -n[0]])
    at = np.asarray(mid) + n * rng.uniform(0.13, 0.18)
    if k == "curtains":
        top = min(z1 + rng.uniform(0.08, 0.3), height - 0.05)
        low = 0.02 if rng.random() < 0.6 else z0 - 0.1
        if rng.random() < 0.3:  # drawn across
            out.put(curtain(rng, span + 0.3, low, top), at, turn)
        else:
            for s in (-1, 1):
                w = rng.uniform(0.2, 0.45)
                out.put(curtain(rng, w, low, top), at + along * s * (span / 2 + 0.1 - w / 4), turn)
        a, b = at - along * (span / 2 + 0.3), at + along * (span / 2 + 0.3)
        out.tube((*a, top + 0.02), (*b, top + 0.02), 0.013, _any(rng, BLACK, STEEL, WHITE), "curtain")
    elif k != "none":
        out.put(blind(rng, span + 0.05, z0 - 0.02, z1 + 0.04, k == "upright"), at, turn)


# ---- scanning ----


class MeshScene(handheld._Scene):
    """A room for handheld.capture as one triangle mesh, cast with Open3D: thousands of triangles cost no more than a
    few. Surface numbers are triangle numbers; the shell's triangles come first and remember their _Surface."""

    def __init__(self, surfaces, furniture: Piece):
        v, f, parent, lab = [], [], [], []
        n = 0
        for g, s in enumerate(surfaces):
            for a0, a1, b0, b1 in _solid_parts(s.holes):
                corners = [s.origin + s.e1 * a + s.e2 * b for a, b in ((a0, b0), (a1, b0), (a0, b1), (a1, b1))]
                tris = [[0, 1, 2]] if s.tri else [[0, 1, 2], [1, 3, 2]]
                v.append(np.array(corners))
                f.append(np.array(tris) + n)
                parent += [g] * len(tris)
                lab += [LABELS.index(s.label or "none")] * len(tris)
                n += 4
        fv, ff, fc, fl = furniture.arrays()
        v, f = np.concatenate([*v, fv]), np.concatenate([*f, ff + n])
        self.surfaces = surfaces
        self.parent = np.concatenate([np.array(parent), np.full(len(ff), -1)])
        self.label = np.concatenate([np.array(lab, np.int8), fl])
        shell = np.array([np.asarray(s.colour, float) for s in surfaces])[np.array(parent)]
        self.colour = np.concatenate([shell, fc])
        self.lum = self.colour.mean(axis=1)
        self.glass = np.concatenate([np.array([bool(surfaces[g].glass) for g in parent]), np.zeros(len(ff), bool)])
        a, b, c = (v[f[:, i]] for i in range(3))
        nrm = np.cross(b - a, c - a)
        size = np.linalg.norm(nrm, axis=1, keepdims=True)
        self.n = np.where(size > 1e-12, nrm / np.maximum(size, 1e-12), [0.0, 0.0, 1.0])
        self.v = v
        self.rays = o3d.t.geometry.RaycastingScene()
        self.rays.add_triangles(o3d.core.Tensor(v.astype(np.float32)), o3d.core.Tensor(f.astype(np.uint32)))

    def near(self, c, reach):
        return None

    def cast(self, c, d, idx):
        rays = np.concatenate([np.broadcast_to(c + 0.0, d.shape) + d * 0.02, d], axis=1).astype(np.float32)
        got = self.rays.cast_rays(o3d.core.Tensor(rays), nthreads=1)
        t = got["t_hit"].numpy().astype(float) + 0.02
        si = got["primitive_ids"].numpy().astype(np.int64)
        hit = np.isfinite(t)
        ab = np.where(hit[:, None], got["primitive_uvs"].numpy(), 0.0).astype(float)
        return t, np.where(hit, si, -1), ab[:, 0], ab[:, 1]

    def bow(self, si, ab, true, phone):
        """Walls only: where a point sits on its wall comes from its position, as the triangles do not know."""
        g = np.where(si >= 0, self.parent[np.maximum(si, 0)], -1)
        for k in np.unique(g[g >= 0]):
            s = self.surfaces[k]
            if s.label != "wall":
                continue
            sel = g == k
            rel = true[sel] - s.origin
            at = np.column_stack([rel @ s.e1 / (s.e1 @ s.e1), rel @ s.e2 / (s.e2 @ s.e2)])
            true[sel] = phone_scanner.bow(s, at, true[sel], phone)

    def paint(self, si, true):
        out = np.where((si >= 0)[:, None], self.colour[np.maximum(si, 0)], 0.0)
        g = np.where(si >= 0, self.parent[np.maximum(si, 0)], -1)
        for k in np.unique(g[g >= 0]):
            if self.surfaces[k].pattern is not None:
                sel = g == k
                out[sel] = self.surfaces[k].pattern(true[sel])
        return out


def _solid_parts(holes):
    """The unit square as rectangles (a0, a1, b0, b1) that miss every hole."""
    if not holes:
        return [(0.0, 1.0, 0.0, 1.0)]
    a = np.unique(np.clip([0, 1] + [h[i] for h in holes for i in (0, 1)], 0, 1))
    out = []
    for a0, a1 in zip(a[:-1], a[1:]):
        m, at = (a0 + a1) / 2, 0.0
        for h in sorted((h for h in holes if h[0] <= m <= h[1]), key=lambda h: h[2]):
            if h[2] > at + 1e-9:
                out.append((a0, a1, at, min(h[2], 1.0)))
            at = max(at, h[3])
        if at < 1 - 1e-9:
            out.append((a0, a1, at, 1.0))
    return out


def scene_of(room: Room, seed: int = 0) -> MeshScene:
    return MeshScene(layout_scan.build(room.layout, detail=True, detail_seed=seed)["surfaces"], room.furniture)


def scan_room(room: Room, rng, which: int = 0, **settings) -> dict:
    """One handheld scan of the which-th room: raw (points in the phone's own frame), colours (0..1), label (index
    into LABELS), level_rotation and floor_z (as a project's placement keeps them, with the error levelling leaves).
    The phone and the person holding it differ from scan to scan; settings pin any handheld.Handheld field."""
    preset = dict(_any(rng, {}, {}, *handheld.PRESETS.values()))
    varied = {
        "frame_hz": rng.uniform(6.0, 12.0), "patchy_share": rng.uniform(0.1, 0.5), "texture": rng.uniform(0.02, 0.09),
        "eye_height_m": (rng.uniform(1.0, 1.25), rng.uniform(1.4, 1.65)), "flat_keep": rng.uniform(0.25, 0.6),
    }  # fmt: skip
    hh = handheld.Handheld(**{**varied, **preset, **settings})
    rooms = room.layout["rooms"]
    r = rooms[which]
    corners = [[x, y] for x in r["x"] for y in r["y"]]
    job = {"room": r["name"], "kind": "room"}
    if rng.random() < 0.3:
        job.update(kind="corner", corner=corners[int(rng.integers(4))])
    motion = handheld.motion_for(job, rooms, hh, rng, handheld.clearance(room.boxes))
    # People after the furniture aim lower than people after the walls, and look back across the room.
    n, dt = len(motion.t), 1.0 / hh.frame_hz
    motion.pitch = motion.pitch - max(0.0, rng.uniform(-0.2, 0.35))
    if rng.random() < 0.7:
        motion.yaw = motion.yaw + handheld._glances(n, dt, rng, 0.2, away=rng.uniform(0.2, 0.7))
    # Walking round one thing can end inside a wall: stay in the room.
    for k, side in enumerate((r["x"], r["y"])):
        motion.pos[:, k] = np.clip(motion.pos[:, k], side[0] + 0.25, side[1] - 0.25)
    ground = np.zeros(n)
    for x0, x1, y0, y1, z in room.steps:
        on = (motion.pos[:, 0] > x0) & (motion.pos[:, 0] < x1) & (motion.pos[:, 1] > y0) & (motion.pos[:, 1] < y1)
        ground[on] = np.maximum(ground[on], z)
    motion.pos[:, 2] += handheld._smooth(ground, max(1, int(0.7 / dt)))
    phone = phone_scanner.PhoneNoise()
    err = handheld.dead_reckoning(motion, hh, rng, None, float(rng.lognormal(0.0, hh.drift_luck_sigma)))
    got = handheld.capture(scene_of(room, int(rng.integers(1 << 30))), motion, hh, rng, err, phone,
                           rng.uniform(0.6, 1.25))  # fmt: skip
    start = motion.pos[0]
    heading = rng.uniform(-np.pi, np.pi)
    c, s = math.cos(heading), math.sin(heading)
    turn = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
    pitch, roll = (math.radians(a) for a in phone_scanner.level_error(phone, rng))
    tilt = np.array([[1, 0, pitch], [0, 1, -roll], [-pitch, roll, 1.0]])
    u, _, vt = np.linalg.svd(tilt)
    return {
        "raw": (got["points"] - start) @ (u @ vt @ turn).T,
        "colours": got["colours"],
        "label": got["label"],
        "level_rotation": np.eye(3),
        "floor_z": float(-start[2] + rng.normal(0, 0.01)),
    }
