"""More for the made-up rooms: window dressing, doors, bars, booths, stages, church and commercial kitchen pieces, and
what hangs overhead. Every piece faces -y, its back at +y, its base at z = 0, centred. Metres."""

from __future__ import annotations

import math

import numpy as np
import open3d as o3d
from home_furniture import dining_chair, drawers, odds_and_ends, oven, stool, table, toilet
from room_shapes import BLACK, STEEL, WHITE, Piece, any_of, cloth_colour, wood_colour

# ---- windows, doors, odds and ends ----


def blind(rng, w: float, z0: float, z1: float, upright: bool) -> Piece:
    """Slats, upright (vertical blinds) or level (venetian), at any tilt, with their head rail."""
    p, colour, tilt = (
        Piece(),
        any_of(rng, WHITE, WHITE, wood_colour(rng), cloth_colour(rng)),
        math.radians(rng.uniform(0, 75)),
    )
    wide = 0.089 if upright else any_of(rng, 0.025, 0.05)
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
    colour = any_of(rng, WHITE, WHITE, wood_colour(rng), cloth_colour(rng))
    p = Piece().box(0, w, -0.02, 0.02, 0.01, h, colour, "door")
    if rng.random() < 0.6:  # panels standing proud
        for z0, z1 in ((0.2, 0.9), (1.05, h - 0.15)):
            for x0, x1 in ((0.1, w / 2 - 0.04), (w / 2 + 0.04, w - 0.1)):
                p.box(x0, x1, -0.028, 0.028, z0, z1, colour, "door")
    for s in (-1, 1):
        p.cushion(w - 0.09, w - 0.04, min(s * 0.02, s * 0.08), max(s * 0.02, s * 0.08), 0.95, 1.0, STEEL, "door", 1.0)
    return p


def half_wall(rng, w: float) -> Piece:
    h, colour = rng.uniform(0.9, 1.2), any_of(rng, WHITE, cloth_colour(rng))
    p = Piece().box(-w / 2, w / 2, -0.06, 0.06, 0, h, colour, "half wall")
    return p.box(-w / 2, w / 2, -0.08, 0.08, h, h + 0.03, any_of(rng, WHITE, wood_colour(rng)), "half wall")


def floor_clutter(rng) -> Piece:
    """Boxes, bags, a bin, a basket, a plant."""
    p, colour, k = Piece(), cloth_colour(rng), int(rng.integers(5))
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


def bar(rng, w=None) -> Piece:
    """A bar the guests stand at from -y: front, overhanging top, foot rail, and what is left on it."""
    w, front = w or rng.uniform(1.8, 4.5), any_of(rng, wood_colour(rng), wood_colour(rng), BLACK, WHITE)
    p = Piece().box(-w / 2, w / 2, -0.2, 0.25, 0, 1.03, front, "cabinet")
    p.box(
        -w / 2 - 0.05,
        w / 2 + 0.05,
        -0.33,
        0.3,
        1.03,
        1.08,
        any_of(rng, BLACK, wood_colour(rng), cloth_colour(rng)),
        "counter top",
    )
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
    h, colour = rng.uniform(0.3, 1.1), any_of(rng, BLACK, wood_colour(rng))
    if rng.random() < 0.6:
        return Piece().box(-w / 2, w / 2, -d / 2, d / 2, 0, h, colour, "furniture")
    x = np.linspace(-w / 2, w / 2, 25)  # its front (-y) bowed out
    front = d / 2 - d * np.sqrt(1 - np.linspace(-1, 1, 25) ** 4)
    rows = [(d / 2, h), (front, h), (front, 0.0)]
    return Piece().sheet(
        [np.column_stack([x, np.full(25, 1.0) * y, np.full(25, z)]) for y, z in rows], colour, "furniture"
    )


def lectern(rng) -> Piece:
    c = wood_colour(rng)
    p = Piece().box(-0.2, 0.2, -0.15, 0.15, 0, 1.0, c, "furniture")
    return p.sheet([[(x, 0.25, 1.05), (x, -0.22, 1.22)] for x in (-0.3, 0.3)], c, "furniture")


def booth(rng) -> Piece:
    """A diner booth, end on to the wall behind it (+y): two high-backed benches and the table between them."""
    deep, long, back, colour = rng.uniform(0.52, 0.65), rng.uniform(1.1, 1.4), rng.uniform(0.95, 1.4), cloth_colour(rng)
    gap, p = rng.uniform(0.62, 0.8), Piece()
    for s in (-1, 1):
        x = s * (gap / 2 + deep / 2)
        p.box(x - deep / 2, x + deep / 2, -long / 2, long / 2, 0, 0.32, any_of(rng, BLACK, wood_colour(rng)), "sofa")
        p.cushion(x - deep / 2, x + deep / 2, -long / 2, long / 2, 0.30, 0.47, colour, "sofa", 0.15)
        far = x + s * (deep / 2 - 0.06)
        p.cushion(far - 0.08, far + 0.08, -long / 2, long / 2, 0.3, back, colour, "sofa", 0.12)
    top = table(rng, w=long, d=gap, h=0.75, round_=False, cloth=False, laid=any_of(rng, "meal", "bits", None))
    return p.put(top, (0, 0), 90)


def round_booth(rng) -> Piece:
    """An upholstered bench round an arc, backing on to +y, with a round table inside it."""
    r, half, back = rng.uniform(1.05, 1.4), rng.uniform(1.2, 2.3), rng.uniform(0.85, 1.35)
    a = np.linspace(math.pi / 2 - half, math.pi / 2 + half, int(half / 0.07))
    ring = np.column_stack([np.cos(a), np.sin(a)])
    profile = [(r - 0.5, 0.0), (r - 0.5, 0.45), (r - 0.12, 0.47), (r - 0.05, back), (r + 0.06, back), (r + 0.06, 0.0)]
    p = Piece().sheet([np.column_stack([ring * q, np.full(len(a), z)]) for q, z in profile], cloth_colour(rng), "sofa")
    return p.put(table(rng, w=(r - 0.42) * 2, round_=True, laid=any_of(rng, "meal", "bits"), cloth=False))


def wall_bench(rng, w: float) -> Piece:
    """A bench along a wall with small tables in front and chairs across from it."""
    colour, back, p = cloth_colour(rng), rng.uniform(0.85, 1.4), Piece()
    p.cushion(-w / 2, w / 2, 0.35, 0.85, 0.05, 0.47, colour, "sofa", 0.12)
    p.cushion(-w / 2, w / 2, 0.74, 0.9, 0.4, back, colour, "sofa", 0.12)
    seat = dining_chair(rng)
    for x in np.arange(-w / 2 + 0.5, w / 2 - 0.3, rng.uniform(0.95, 1.4)):
        round_ = rng.random() < 0.3
        p.put(
            table(rng, w=0.7, d=0.65, h=0.75, round_=round_, cloth=False, laid=any_of(rng, "bits", None)), (x, 0.05), 90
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
    kind = any_of(rng, "eight", "square", "round", "u")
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
    front, top = any_of(rng, wood_colour(rng), BLACK, cloth_colour(rng)), any_of(rng, wood_colour(rng), BLACK, WHITE)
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
        p.box(-hw, hw, -hd, hd, z - 0.03, z, wood_colour(rng), "bookshelf")
        for x in np.arange(-hw + 0.06, hw - 0.05, 0.11):
            p.cylinder(
                x, any_of(rng, -0.1, 0.1), z, z + rng.uniform(0.2, 0.3), 0.035, cloth_colour(rng), "clutter", sides=6
            )
    for x in (-hw, hw):
        p.box(x - 0.02, x + 0.02, -hd, hd, 0, 1.6, BLACK, "bookshelf")
    return p


def pool_table(rng) -> Piece:
    w, rail = any_of(rng, 2.0, 2.3, 2.6), wood_colour(rng)
    felt = any_of(rng, (0.05, 0.42, 0.2), (0.1, 0.25, 0.5), (0.5, 0.08, 0.1))
    x, y = w / 2, w * 0.28
    p = Piece().box(-x + 0.12, x - 0.12, -y + 0.12, y - 0.12, 0.7, 0.77, felt, "table")
    for s in (-1, 1):
        p.box(-x, x, s * (y - 0.065) - 0.065, s * (y - 0.065) + 0.065, 0.55, 0.81, rail, "table")
        p.box(s * (x - 0.065) - 0.065, s * (x - 0.065) + 0.065, -y, y, 0.55, 0.81, rail, "table")
    p.legs(2 * x - 0.25, 2 * y - 0.2, 0.7, rail, "table", 0.13)
    for _ in range(int(rng.integers(0, 12))):  # balls
        u, v = rng.uniform(-0.75, 0.75) * x, rng.uniform(-0.7, 0.7) * y
        p.cushion(u - 0.028, u + 0.028, v - 0.028, v + 0.028, 0.77, 0.826, cloth_colour(rng), "clutter", 1.0)
    return p


def piano(rng) -> Piece:
    colour, p = any_of(rng, BLACK, BLACK, wood_colour(rng)), Piece()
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
    colour = wood_colour(rng)
    p = Piece().cylinder(0, 0, 0, 0.45, 0.24, colour, "clutter", r_top=0.31)
    return p.cylinder(0, 0, 0.45, 0.9, 0.31, colour, "clutter", r_top=0.24)


def coat_rack(rng) -> Piece:
    w, p = rng.uniform(0.9, 1.8), Piece()
    for x in (-w / 2, w / 2):
        p.tube((x, 0, 0), (x, 0, 1.6), 0.015, STEEL, "furniture")
        p.tube((x, -0.25, 0.03), (x, 0.25, 0.03), 0.015, STEEL, "furniture")
    p.tube((-w / 2, 0, 1.6), (w / 2, 0, 1.6), 0.015, STEEL, "furniture")
    for x in np.arange(-w / 2 + 0.08, w / 2 - 0.05, rng.uniform(0.07, 0.2)):
        p.cushion(x - 0.03, x + 0.03, -0.24, 0.24, rng.uniform(0.5, 0.9), 1.56, cloth_colour(rng), "clutter", 0.4)
    return p


def stalls(rng, n: int) -> Piece:
    """Toilet cubicles along a wall: partitions held off the floor, and a door each, some ajar."""
    p, colour, wide = Piece(), any_of(rng, WHITE, STEEL, cloth_colour(rng)), rng.uniform(0.86, 1.0)
    for i in range(n + 1):
        x = (i - n / 2) * wide
        p.box(x - 0.015, x + 0.015, -0.75, 0.75, 0.25, 2.0, colour, "wall")
        p.box(x - 0.1, x + 0.1, -0.77, -0.74, 0.0, 2.05, colour, "wall")
    for i in range(n):
        x = (i + 0.5 - n / 2) * wide
        p.put(toilet(rng), (x, 0.4))
        leaf = Piece().box(0, wide - 0.22, -0.012, 0.012, 0.25, 2.0, colour, "door")
        p.put(leaf, (x - wide / 2 + 0.11, -0.755), any_of(rng, 0.0, 0.0, rng.uniform(10, 90)))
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
    w, h, colour = (
        rng.uniform(1.3, 1.9),
        rng.uniform(1.35, 2.2),
        any_of(rng, WHITE, (0.5, 0.3, 0.24), cloth_colour(rng)),
    )
    p = Piece().box(-w / 2, -0.42, -0.2, 0.2, 0, h, colour, "wall").box(0.42, w / 2, -0.2, 0.2, 0, h, colour, "wall")
    p.box(-0.42, 0.42, -0.2, 0.2, 0.75, h, colour, "wall").box(-0.42, 0.42, 0.15, 0.2, 0, 0.75, BLACK, "wall")
    return p.box(-w / 2 - 0.05, w / 2 + 0.05, -0.32, 0.2, 1.2, 1.26, any_of(rng, wood_colour(rng), WHITE), "furniture")


def railing(rng, w: float) -> Piece:
    colour = any_of(rng, BLACK, STEEL, wood_colour(rng))
    p = Piece().box(-w / 2, w / 2, -0.025, 0.025, 0.95, 1.0, colour, "half wall")
    for x in np.arange(-w / 2 + 0.02, w / 2, rng.uniform(0.11, 0.3)):
        p.box(x - 0.01, x + 0.01, -0.01, 0.01, 0, 0.95, colour, "half wall")
    return p


def stairs(rng) -> Piece:
    """A flight along a wall climbing towards +x, a rail on its open side. Its treads are floor."""
    n, wide, colour, p = (
        int(rng.integers(5, 11)),
        rng.uniform(0.9, 1.2),
        any_of(rng, wood_colour(rng), cloth_colour(rng)),
        Piece(),
    )
    for i in range(n):
        x, z = (i - n / 2) * 0.27, (i + 1) * 0.18
        p.box(x, x + 0.27, -wide / 2, wide / 2, 0, z, colour, "floor")
        p.tube((x + 0.135, -wide / 2, z), (x + 0.135, -wide / 2, z + 0.95), 0.012, BLACK, "half wall")
    x = n * 0.135
    return p.tube((-x, -wide / 2, 1.04), (x, -wide / 2, 1.04 + n * 0.18), 0.025, BLACK, "half wall")


# ---- overhead ----


def chandelier(rng, ceiling: float) -> Piece:
    """Rings of lamps, one to three tiers, hung from the ceiling."""
    colour, p = any_of(rng, BLACK, (0.6, 0.47, 0.2), STEEL), Piece()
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
    z, colour, p = ceiling - rng.uniform(0.4, 1.0), any_of(rng, BLACK, STEEL), Piece()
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
        any_of(rng, wood_colour(rng), wood_colour(rng), WHITE, BLACK),
        rng.uniform(0.05, 0.12),
        rng.uniform(0.12, 0.35),
    )
    z, p = ceiling - any_of(rng, 0.0, 0.0, rng.uniform(0.1, 0.4)), Piece()
    for y in np.arange(-d / 2 + 0.7, d / 2 - 0.3, rng.uniform(0.8, 2.2)):
        p.box(-w / 2, w / 2, y - half, y + half, z - deep, z, colour, "hanging")
    if rng.random() < 0.5:
        for x in np.arange(-w / 2 + 0.7, w / 2 - 0.3, rng.uniform(0.8, 2.2)):
            p.box(x - half, x + half, -d / 2, d / 2, z - deep, z, colour, "hanging")
    return p
