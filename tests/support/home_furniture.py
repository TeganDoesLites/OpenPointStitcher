"""Furniture for the made-up rooms, built from simple shapes: tables and what lies on them, seats, beds, storage,
appliances and bathroom fittings. Every piece faces -y, its back at +y, its base at z = 0, centred. Metres."""

from __future__ import annotations

import math

import numpy as np
import open3d as o3d
from room_shapes import BLACK, STEEL, WHITE, Piece, any_of, body_colour, cloth_colour, wood_colour

# ---- things on tables ----


def place_setting(rng) -> Piece:
    p, china = Piece(), any_of(rng, WHITE, WHITE, cloth_colour(rng))
    r = rng.uniform(0.11, 0.15)
    p.cylinder(0, 0, 0, 0.022, r * 0.6, china, "clutter", r_top=r)
    if rng.random() < 0.6:
        p.cylinder(0.02, 0.17, 0, rng.uniform(0.09, 0.2), 0.035, (0.75, 0.8, 0.82), "clutter", sides=10)
    if rng.random() < 0.6:  # a napkin, flat or folded to stand
        h = any_of(rng, 0.01, 0.12)
        p.cushion(-0.25, -0.16, -0.08, 0.08, 0, h, cloth_colour(rng), "clutter")
    return p


def centrepiece(rng) -> Piece:
    p = Piece()
    if rng.random() < 0.3:  # candles
        for _ in range(int(rng.integers(1, 5))):
            x, y = rng.uniform(-0.12, 0.12, 2)
            p.cylinder(x, y, 0, rng.uniform(0.08, 0.3), 0.03, WHITE, "clutter", sides=10)
        return p
    h, r = rng.uniform(0.1, 0.5), rng.uniform(0.04, 0.09)
    p.cylinder(
        0, 0, 0, h, r, any_of(rng, (0.75, 0.8, 0.82), cloth_colour(rng)), "clutter", r_top=r * rng.uniform(0.7, 1.5)
    )
    spread, petals = rng.uniform(0.1, 0.25), cloth_colour(rng)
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
    return p.box(-0.22, 0.22, -0.2, -0.07, 0, 0.025, any_of(rng, BLACK, WHITE), "clutter")


def odds_and_ends(rng) -> Piece:
    """A bottle, a box, a bowl or a bag, small enough for a table top or a shelf."""
    p, colour, k = Piece(), cloth_colour(rng), int(rng.integers(4))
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
    colour, th = any_of(rng, wood_colour(rng), wood_colour(rng), WHITE, cloth_colour(rng)), rng.uniform(0.02, 0.05)
    if cloth is None:
        cloth = rng.random() < 0.25
    if round_:
        p.cylinder(0, 0, h - th, h, w / 2, colour, "table", sides=32)
        if w < 1.2:  # a pedestal
            p.cylinder(0, 0, 0, h - th, 0.04, any_of(rng, BLACK, STEEL, colour), "table")
            p.cylinder(0, 0, 0, 0.03, w * 0.3, any_of(rng, BLACK, STEEL, colour), "table")
        else:
            p.legs(w * 0.75, w * 0.75, h - th, colour, "table", t=0.04)
    else:
        p.box(-w / 2, w / 2, -d / 2, d / 2, h - th, h, colour, "table")
        if rng.random() < 0.8:
            p.legs(w, d, h - th, any_of(rng, colour, colour, BLACK, STEEL), "table", rng.uniform(0.03, 0.09))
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
        p.put(_drape(rng, outline, h + 0.004, any_of(rng, WHITE, BLACK, cloth_colour(rng)), rng.random() < 0.7))
    top = h + (0.006 if cloth else 0.001)
    if laid == "meal":
        n = seats or (int(w * np.pi / 0.65) if round_ else 2 * max(1, int(w / 0.65)))
        for x, y, turn in round_seats(n, w, d, round_, -0.2):
            p.put(place_setting(rng), (x, y), turn, top)
        p.put(centrepiece(rng), (0, 0), 0, top)
    elif laid:
        fill = (paperwork, computer, odds_and_ends) if laid == "work" else (odds_and_ends, centrepiece, paperwork)
        for _ in range(int(rng.integers(1, 6))):
            one = any_of(rng, *fill)(rng)
            p.put(one, (rng.uniform(-0.32, 0.32) * w, rng.uniform(-0.25, 0.25) * d), rng.uniform(-20, 20), top)
    return p


def round_seats(n, w, d, round_, gap, ends=False):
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
                 d=0.7, cloth=rng.random() < 0.5, laid=any_of(rng, None, "bits", "bits"))  # fmt: skip


def coffee_table(rng) -> Piece:
    return table(rng, w=rng.uniform(0.7, 1.3), d=rng.uniform(0.45, 0.7), h=rng.uniform(0.35, 0.5), cloth=False,
                 laid=any_of(rng, None, "bits"))  # fmt: skip


def desk(rng) -> Piece:
    w, d, h, colour = rng.uniform(1.1, 1.9), rng.uniform(0.6, 0.85), rng.uniform(0.72, 0.76), wood_colour(rng)
    p = Piece().box(-w / 2, w / 2, -d / 2, d / 2, h - 0.03, h, colour, "table")
    if rng.random() < 0.6:  # drawers one end or both, a panel across the back
        for s in (-1, 1) if rng.random() < 0.5 else (1,):
            x = s * (w / 2 - 0.22)
            p.box(x - 0.2, x + 0.2, -d / 2 + 0.03, d / 2, 0.03, h - 0.03, colour, "table")
        p.box(-w / 2, w / 2, d / 2 - 0.02, d / 2, 0.2, h - 0.03, colour, "table")
        p.box(-w / 2, -w / 2 + 0.03, -d / 2, d / 2, 0, h - 0.03, colour, "table")
    else:
        p.legs(w, d, h - 0.03, any_of(rng, BLACK, STEEL, colour), "table")
    p.put(computer(rng), (rng.uniform(-0.15, 0.15), d / 2 - 0.3), 0, h)
    for _ in range(int(rng.integers(1, 5))):
        p.put(any_of(rng, paperwork, odds_and_ends)(rng), (rng.uniform(-0.38, 0.38) * w, rng.uniform(-0.2, 0.2)), 0, h)
    return p


# ---- seats ----


def dining_chair(rng) -> Piece:
    w, d, seat, top = rng.uniform(0.40, 0.50), rng.uniform(0.40, 0.50), rng.uniform(0.43, 0.48), rng.uniform(0.78, 1.05)
    frame = any_of(rng, wood_colour(rng), BLACK, STEEL, WHITE)
    p = Piece().legs(w, d, seat - 0.03, frame, "chair", rng.uniform(0.025, 0.045), rng.random() < 0.4)
    if rng.random() < 0.5:
        p.cushion(-w / 2, w / 2, -d / 2, d / 2, seat - 0.04, seat + 0.03, cloth_colour(rng), "chair")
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
        p.sheet(grid, cloth_colour(rng), "chair")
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
    frame = any_of(rng, STEEL, BLACK, WHITE, (0.55, 0.45, 0.33))
    skin = any_of(rng, frame, WHITE, cloth_colour(rng))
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
    colour = any_of(rng, BLACK, BLACK, (0.3, 0.3, 0.32), cloth_colour(rng))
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
    h, r = h or any_of(rng, 0.45, 0.65, 0.76), rng.uniform(0.15, 0.2)
    frame = any_of(rng, wood_colour(rng), BLACK, STEEL)
    p = Piece()
    if rng.random() < 0.4:
        p.cylinder(0, 0, 0, h, 0.03, frame, "chair").cylinder(0, 0, 0, 0.02, 0.2, frame, "chair")
    else:
        for x, y in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            p.tube((x * r, y * r, 0), (x * r * 0.7, y * r * 0.7, h), 0.014, frame, "chair")
        for a, b in (((-1, -1), (1, -1)), ((-1, 1), (1, 1)), ((-1, -1), (-1, 1)), ((1, -1), (1, 1))):
            k = r * 0.9
            p.tube((a[0] * k, a[1] * k, h * 0.33), (b[0] * k, b[1] * k, h * 0.33), 0.01, frame, "chair")
    p.cylinder(0, 0, h - 0.02, h + 0.04, r, any_of(rng, frame, cloth_colour(rng)), "chair")
    if rng.random() < 0.3:
        p.box(-r, r, r - 0.02, r + 0.01, h + 0.08, h + 0.3, frame, "chair")
    return p


def armchair(rng) -> Piece:
    return sofa(rng, w=rng.uniform(0.75, 1.0), label="chair")


def sofa(rng, w=None, label="sofa") -> Piece:
    w, d = w or rng.uniform(1.5, 2.5), rng.uniform(0.8, 1.02)
    seat, back, arm_h = rng.uniform(0.40, 0.48), rng.uniform(0.75, 0.98), rng.uniform(0.55, 0.68)
    arm, thick, colour, foot = (
        rng.uniform(0.1, 0.24),
        rng.uniform(0.16, 0.25),
        cloth_colour(rng),
        rng.uniform(0.03, 0.14),
    )
    p, sq = Piece(), rng.uniform(0.15, 0.35)
    p.legs(w, d, foot, wood_colour(rng), label)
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
            p.cushion(c - 0.2, c + 0.2, y - 0.07, y + 0.07, seat, seat + 0.38, cloth_colour(rng), label, 0.6)
    if w > 1.9 and rng.random() < 0.35:  # an L: a chaise out from one end
        s, long = any_of(rng, -1, 1), rng.uniform(0.5, 0.8)
        x = s * (w / 2 - 0.4)
        p.cushion(x - 0.4, x + 0.4, -d / 2 - long, -d / 2 + 0.1, 0.05, seat, colour, label, 0.2)
    return p


def theatre_row(rng, seats: int, colour=None) -> Piece:
    """Fixed theatre seats side by side: seats tipped up or down, shared arms."""
    p, colour, shell = Piece(), colour or cloth_colour(rng), any_of(rng, BLACK, wood_colour(rng))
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
    w, h, colour = w or rng.uniform(2.0, 4.5), rng.uniform(0.85, 1.0), wood_colour(rng)
    p = Piece()
    seat = cloth_colour(rng) if rng.random() < 0.4 else colour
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
        p.box(x - 0.07, x + 0.07, 0.26, 0.30, 0.57, 0.77, cloth_colour(rng), "clutter")
    return p


# ---- beds, storage, appliances, bathroom ----


def bedding(rng, w, d, top) -> Piece:
    """Mattress, duvet hanging over the sides, pillows at the +y end; its top about top metres up."""
    p, duvet = Piece(), cloth_colour(rng)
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
                  any_of(rng, WHITE, duvet, cloth_colour(rng)), "bed", 0.6)  # fmt: skip
    return p


def bed(rng) -> Piece:
    w, d, top, colour = (
        any_of(rng, 0.97, 1.37, 1.53, 1.93),
        rng.uniform(1.9, 2.05),
        rng.uniform(0.45, 0.72),
        wood_colour(rng),
    )
    p = bedding(rng, w, d, top)
    p.box(-w / 2, w / 2, -d / 2, d / 2, top - rng.uniform(0.32, 0.42), top - 0.2, colour, "bed")
    p.legs(w, d, top - 0.3, colour, "bed", 0.07)
    if rng.random() < 0.8:
        head = any_of(rng, colour, cloth_colour(rng))
        p.box(-w / 2 - 0.03, w / 2 + 0.03, d / 2, d / 2 + 0.06, 0, rng.uniform(0.9, 1.4), head, "bed")
    if rng.random() < 0.25:
        p.box(-w / 2, w / 2, -d / 2 - 0.05, -d / 2, 0, top + 0.05, colour, "bed")
    return p


def drawers(rng, w=None) -> Piece:
    """A nightstand or a dresser."""
    w, d = w or rng.uniform(0.8, 1.6), rng.uniform(0.4, 0.52)
    h, colour = rng.uniform(0.5, 0.65) if w < 0.7 else rng.uniform(0.75, 1.3), any_of(rng, wood_colour(rng), WHITE)
    p = Piece().box(-w / 2, w / 2, -d / 2, d / 2, 0.06, h, colour, "furniture").legs(w, d, 0.06, colour, "furniture")
    for z in np.linspace(0.08, h, int(h / 0.22) + 1)[:-1]:
        p.box(-w / 2 + 0.02, w / 2 - 0.02, -d / 2 - 0.015, -d / 2, z, z + 0.18, colour, "furniture")
    for _ in range(int(rng.integers(0, 4))):
        p.put(odds_and_ends(rng), (rng.uniform(-0.35, 0.35) * w, 0), 0, h)
    return p


def shelves(rng, full=None) -> Piece:
    """A bookcase: books upright and leaning, a few other things, gaps."""
    w, d, h = rng.uniform(0.6, 1.8), rng.uniform(0.25, 0.42), rng.uniform(1.0, 2.2)
    colour, t = any_of(rng, wood_colour(rng), WHITE, BLACK), 0.022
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
                p.box(b, b + 0.03, y - deep, y, z + t, z + t + tall, cloth_colour(rng), "bookshelf")
            x += run + 0.02
    return p


def cupboard(rng) -> Piece:
    """A free-standing cabinet or wardrobe."""
    w, d, h = rng.uniform(0.6, 1.6), rng.uniform(0.4, 0.62), any_of(rng, rng.uniform(0.8, 1.2), rng.uniform(1.7, 2.2))
    colour = any_of(rng, wood_colour(rng), WHITE, STEEL)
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
    w, d, h, c = rng.uniform(0.6, 0.92), rng.uniform(0.65, 0.85), rng.uniform(1.6, 1.85), body_colour(rng)
    p = Piece().box(-w / 2, w / 2, -d / 2 + 0.06, d / 2, 0, h, c, "fridge")
    split = h * any_of(rng, 0.35, 0.68)
    p.box(-w / 2, w / 2, -d / 2, -d / 2 + 0.05, 0.05, split - 0.005, c, "fridge")
    p.box(-w / 2, w / 2, -d / 2, -d / 2 + 0.05, split + 0.005, h, c, "fridge")
    for z0, z1 in ((split - 0.4, split - 0.06), (split + 0.06, min(split + 0.5, h - 0.05))):
        p.box(w / 2 - 0.07, w / 2 - 0.04, -d / 2 - 0.05, -d / 2 - 0.02, max(z0, 0.1), z1, c, "fridge")
    return p


def oven(rng) -> Piece:
    w, h, c = 0.76, 0.915, body_colour(rng)
    p = Piece().box(-w / 2, w / 2, -0.32, 0.32, 0, h, c, "oven")
    p.box(-w / 2 + 0.02, w / 2 - 0.02, -0.345, -0.32, 0.22, 0.76, BLACK, "oven")
    p.tube((-0.3, -0.38, 0.74), (0.3, -0.38, 0.74), 0.012, STEEL, "oven")
    for x in (-0.19, 0.19):
        for y in (-0.15, 0.14):
            p.cylinder(x, y, h, h + any_of(rng, 0.004, 0.03), 0.1, BLACK, "oven")
    if rng.random() < 0.6:
        p.box(-w / 2, w / 2, 0.27, 0.33, h, h + 0.18, c, "oven")
    if rng.random() < 0.4:
        p.cylinder(0.19, -0.15, h + 0.03, h + 0.17, 0.11, any_of(rng, STEEL, BLACK), "clutter")
    return p


def washer(rng) -> Piece:
    w, h, c = 0.68, rng.uniform(0.86, 1.0), any_of(rng, WHITE, WHITE, STEEL)
    p = Piece().box(-w / 2, w / 2, -0.35, 0.35, 0, h, c, "washer")
    if rng.random() < 0.5:  # front loader: a round door
        ring = o3d.geometry.TriangleMesh.create_torus(0.19, 0.03, 20, 8)
        p.add(np.asarray(ring.vertices)[:, [0, 2, 1]] + (0, -0.36, h * 0.52), ring.triangles, STEEL, "washer")
    else:
        p.box(-w / 2, w / 2, 0.2, 0.36, h, h + 0.16, c, "washer")
        p.box(-0.26, 0.26, -0.3, 0.16, h, h + 0.02, c, "washer")
    return p


def kitchen_run(rng, length: float, plain: bool = False) -> Piece:
    """Along one wall: base cabinets under a counter with a sink, dishwasher and stove let in, cupboards above, a
    fridge at one end, things left on the counter. plain: no sink, stove or fridge."""
    p, front, top = (
        Piece(),
        any_of(rng, wood_colour(rng), WHITE, cloth_colour(rng)),
        any_of(rng, cloth_colour(rng), BLACK, wood_colour(rng)),
    )
    x, end = -length / 2, length / 2
    if not plain and length > 2.4 and rng.random() < 0.85:
        f = fridge(rng)
        hw = f.size()[0]
        p.put(f, (x + hw, 0.32 - f.size()[1]))
        x += 2 * hw + 0.02
    want = [k for k in ("oven", "sink", "dishwasher") if not plain and (k == "sink" or rng.random() < 0.85)]
    rng.shuffle(want)
    width = {"oven": 0.78, "sink": 0.85, "dishwasher": 0.61}
    spare = end - x - sum(width[k] for k in want)
    while want and spare < 0:
        spare += width[want.pop(0 if want[-1] == "sink" else -1)]  # the sink goes last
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
            c = body_colour(rng)
            p.box(a, b, -0.29, 0.32, 0.1, 0.87, c, "dishwasher").box(a, b, -0.32, -0.29, 0.12, 0.86, c, "dishwasher")
            p.tube((a + 0.08, -0.36, 0.8), (b - 0.08, -0.36, 0.8), 0.012, c, "dishwasher")
            counter(a, b)
        else:
            p.box(a, b, -0.29, 0.32, 0.1, 0.70, front, "cabinet")
            _doors(p, a, b, -0.29, 0.12, 0.86, front)
            _basin(p, a + 0.06, b - 0.06, -0.24, 0.2, 0.70, 0.915, any_of(rng, STEEL, WHITE))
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


def island(rng, w=None) -> Piece:
    front = any_of(rng, wood_colour(rng), WHITE, cloth_colour(rng))  # first, as in kitchen_run, to match it
    w, d = w or rng.uniform(1.2, 2.4), rng.uniform(0.7, 1.05)
    p = Piece().box(-w / 2 + 0.03, w / 2 - 0.03, -d / 2 + 0.05, d / 2 - 0.2, 0, 0.88, front, "cabinet")
    _doors(p, -w / 2 + 0.03, w / 2 - 0.03, -d / 2 + 0.05, 0.1, 0.86, front)
    p.box(-w / 2, w / 2, -d / 2, d / 2, 0.88, 0.92, any_of(rng, cloth_colour(rng), BLACK, WHITE), "counter top")
    for _ in range(int(rng.integers(0, 4))):
        p.put(odds_and_ends(rng), (rng.uniform(-0.4, 0.4) * w, 0), 0, 0.921)
    return p


def vanity(rng) -> Piece:
    w, front = rng.uniform(0.55, 1.5), any_of(rng, wood_colour(rng), WHITE)
    p = Piece()
    if w < 0.7 and rng.random() < 0.5:  # a pedestal basin
        p.cylinder(0, 0.08, 0, 0.7, 0.1, WHITE, "sink")
        _basin(p, -w / 2, w / 2, -0.24, 0.24, 0.7, 0.85, WHITE)
    else:
        top = any_of(rng, WHITE, cloth_colour(rng))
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


def curtain(rng, w: float, z0: float, z1: float) -> Piece:
    """Cloth hanging in folds, w wide."""
    x = np.linspace(-w / 2, w / 2, max(24, int(w / 0.02)))
    depth, pitch, phase = rng.uniform(0.015, 0.06), rng.uniform(0.07, 0.18), rng.uniform(0, 6)
    rows = []
    for k in np.linspace(0, 1, 6):
        fold = np.sin(2 * np.pi * x / pitch + phase + 0.4 * np.sin(3 * x + 2 * k)) * depth * (0.7 + 0.5 * k)
        rows.append(np.column_stack([x, fold, np.full(len(x), z1 + (z0 - z1) * k)]))
    return Piece().sheet(rows, any_of(rng, WHITE, cloth_colour(rng), cloth_colour(rng)), "curtain")
