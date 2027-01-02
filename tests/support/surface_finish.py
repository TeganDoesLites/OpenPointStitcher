"""What the made-up rooms' surfaces look like up close: wood grain, planks, tile, carpet, weave, prints, brick and stone,
and how the lamps light them. One set of functions for numpy and PyTorch, so a phone's scan (furnished_rooms) and the
training's own crops (tools/train_3d_network.py) show the same room.

A finish multiplies a surface's colour, from where the point is and which way the surface faces."""

from __future__ import annotations

import numpy as np

FINISHES = ("plain", "planks", "tile", "carpet", "grain", "weave", "print", "stone", "brick")


def _hash(m, a, b):
    """0 to 1, the same for the same whole numbers a and b."""
    s = m.sin(a * 12.9898 + b * 78.233) * 437.5453
    return s - m.floor(s)


def _soft(m, u, v):
    """Smooth blotches, about 0 on average, 1 at most, a metre or so across."""
    return (m.sin(u * 5.1 + 1.7 * m.sin(v * 3.3)) + m.sin(v * 6.7 + 1.3 * m.sin(u * 2.9))) / 2


def shade(m, p, n, finish, seed):
    """What to multiply the colour of each point by (n x 1). m: numpy or torch; p, n: places and unit normals (n x 3);
    finish: index into FINISHES; seed: a whole number per surface, so that two tables differ."""
    flat = abs(n[:, 2]) > 0.7
    long = (n[:, 0] ** 2 + n[:, 1] ** 2) ** 0.5 + 1e-9
    u = m.where(flat, p[:, 0], (p[:, 1] * n[:, 0] - p[:, 0] * n[:, 1]) / long)
    v = m.where(flat, p[:, 1], p[:, 2])
    k = seed % 2 > 0  # half of them run the other way
    u, v = m.where(k & flat, v, u), m.where(k & flat, u, v)
    out = 1 + 0.012 * _soft(m, u, v)  # paint: nearly even

    def use(name, value):
        nonlocal out
        out = m.where(finish == FINISHES.index(name), value, out)

    def joints(a, b, wide):
        fa, fb = a - m.floor(a), b - m.floor(b)
        return (fa < wide[0]) | (fb < wide[1])

    grain = 0.06 * m.sin(v * 210 + 4 * m.sin(u * 2.3 + seed)) + 0.05 * m.sin(v * 67 + 3 * m.sin(u * 1.1))
    row = m.floor(v / 0.14)
    along = u / 1.5 + _hash(m, row, row * 0 + seed % 17)
    board = _hash(m, row, m.floor(along))
    use("planks", m.where(joints(along, v / 0.14, (0.003, 0.03)), 0.0 * v + 0.6, 0.84 + 0.3 * board + grain))
    use("grain", 1 + 1.3 * grain + 0.05 * _soft(m, u, v))
    size = 0.2 + 0.1 * (seed % 4)
    a, b = u / size, v / size
    each = _hash(m, m.floor(a), m.floor(b))
    grout = m.where(seed % 3 > 0, 0.0 * v + 0.72, 0.0 * v + 1.15)
    checks = m.where(seed % 5 == 0, 0.22 * ((m.floor(a) + m.floor(b)) % 2), 0.0 * v)
    use(
        "tile", m.where(joints(a, b, (0.025, 0.025)), grout, 0.95 + 0.1 * each + 0.04 * _soft(m, u * 2, v * 2) - checks)
    )
    fine = _hash(m, m.floor(u / 0.012), m.floor(v / 0.012)) - 0.5
    use("carpet", 1 + 0.16 * fine + 0.06 * _soft(m, u, v))
    use("weave", 1 + 0.10 * fine + 0.05 * _soft(m, u * 3, v * 3))
    wide = 0.06 + 0.03 * (seed % 5)
    stripe = m.sin(u / wide * 3.14159) * m.where(seed % 3 == 0, 0.0 * v + 1, m.sin(v / wide * 3.14159))
    use("print", m.where(stripe > 0, 0.0 * v + 1.1, 0.0 * v + 0.86) + 0.08 * fine)
    vein = abs(m.sin(u * 4 + 2.2 * m.sin(v * 5 + seed) + v * 3))
    use(
        "stone",
        m.where(vein < 0.08, 0.0 * v + 0.84, 0.97 + 0.12 * (_hash(m, m.floor(u / 0.02), m.floor(v / 0.02)) - 0.5)),
    )
    course = m.floor(v / 0.075)
    a = u / 0.22 + 0.5 * (course % 2)
    use("brick", m.where(joints(a, v / 0.075, (0.05, 0.14)), 0.0 * v + 1.25, 0.82 + 0.3 * _hash(m, m.floor(a), course)))
    return out[:, None]


def light(m, p, n, lamps):
    """How bright each point is (n x 1, about 1 on average): the nearest lamps straight on and close are brightest,
    and corners and the space under things are darker."""
    out = 0.0 * p[:, :1]
    for lamp in lamps:
        d = lamp - p
        far = (d * d).sum(1) ** 0.5 + 1e-6
        out = out + (abs((d * n).sum(1)) / far / (1 + (far / 2.2) ** 2))[:, None]
    low = m.where(p[:, 2:3] < 0.5, 0.9 + 0.2 * p[:, 2:3], 0.0 * p[:, 2:3] + 1)
    return (0.72 + 0.5 * out / (0.35 + out)) * low


def warm(rng) -> np.ndarray:
    """What lamplight and a phone's white balance do to every colour of one scan: real scans indoors come out warm."""
    k = rng.uniform(0.0, 0.4)
    return np.array([1 + 0.15 * k, 1.0, 1 - k])


def finish_of(label: str, colour, rng_free: float) -> str:
    """The finish of a thing so labelled and coloured. rng_free: 0 to 1, the same for the same thing."""
    r, g, b = (float(x) for x in colour)
    wood = r > g > b and 0.06 < r - b < 0.45 and r < 0.97 and g > 0.55 * r
    if label in ("sofa", "chair", "bed", "curtain"):
        if wood and label == "chair" and r - b > 0.27:  # brown cloth and leather are greyer
            return "grain"
        return "print" if rng_free > 0.9 else "weave"
    if label == "floor":  # a rug, a step, a raised floor
        return "planks" if wood else "print" if rng_free > 0.5 else "carpet"
    if label == "counter top":
        return "grain" if wood else "stone"
    if label in ("cabinet", "table", "bookshelf", "door", "furniture", "half wall", "hanging", "wall") and wood:
        return "grain"
    return "plain"


def hashed(colour) -> tuple[float, int]:
    """(0 to 1, a whole number under 1000) from a colour, for choices that should not use the random stream."""
    k = int(np.dot(np.rint(np.asarray(colour, float) * 255), (7, 131, 1009))) % 99991
    return (k * 7919 % 1000) / 1000, k % 997
