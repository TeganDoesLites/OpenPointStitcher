"""The building blocks of the made-up furnished rooms: labelled, coloured triangles (Piece), the labels and colours."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import handheld
import numpy as np
import open3d as o3d

# handheld.LABELS first, so its numbers (and "stray") mean the same here.
LABELS = handheld.LABELS + (
    "half wall", "curtain", "sink", "tub", "toilet", "fridge", "oven", "dishwasher", "washer", "counter top", "bed",
    "bookshelf", "sofa", "table", "chair", "clutter",
)  # fmt: skip
WHITE, STEEL, BLACK = (0.93, 0.93, 0.91), (0.62, 0.63, 0.65), (0.07, 0.07, 0.08)
WOODS = ((0.62, 0.47, 0.32), (0.33, 0.22, 0.15), (0.78, 0.65, 0.48), (0.45, 0.28, 0.17), (0.20, 0.15, 0.12))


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


def any_of(rng, *options):
    return options[int(rng.integers(len(options)))]


def wood_colour(rng):
    return tuple(np.clip(np.array(any_of(rng, *WOODS)) * rng.uniform(0.8, 1.25), 0, 1))


def cloth_colour(rng):
    """A fabric colour: mostly muted, now and then strong."""
    grey = rng.uniform(0.08, 0.9)
    strength = rng.uniform(0.0, 0.15) if rng.random() < 0.7 else rng.uniform(0.2, 0.5)
    return tuple(np.clip(grey + rng.uniform(-1, 1, 3) * strength, 0.03, 0.97))


def body_colour(rng):
    """An appliance's colour."""
    return any_of(rng, WHITE, STEEL, BLACK)
