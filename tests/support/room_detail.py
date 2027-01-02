"""The small things real rooms have that a phone scan picks up, added to a layout_scan layout for the handheld capture:
baseboards and crown moulding, door and window casings, window frames, sashes and sills, the glass itself, outlets and
switches, pictures and panels on the walls, and ceiling lights, vents and detectors. Sizes are ordinary North American
residential and commercial trim; nothing here is measured from the real scans."""

from __future__ import annotations

import numpy as np

from synthetic_venue import _Surface

TRIM = (0.90, 0.89, 0.86)
GLASS = (0.62, 0.72, 0.84)  # what a phone sees in a window: sky, the street, reflections
FRAME = (0.85, 0.85, 0.83)


def _quad(o, e1, e2, colour, label, edgy=True, glass=False) -> _Surface:
    return _Surface(np.asarray(o, float), np.asarray(e1, float), np.asarray(e2, float), tuple(colour), edgy=edgy,
                    label=label, glass=glass)  # fmt: skip


def _slab(face_o, along, out, s0, s1, z0, z1, proud, colour, label, sides=True) -> list[_Surface]:
    """A strip stuck on a wall face: from s0 to s1 along it, z0 to z1 up, standing proud of it: its front, top,
    bottom and (sides) end faces. face_o: the face's start point (3,); along, out: unit vectors (3,)."""
    o = face_o + along * s0 + out * proud
    a = along * (s1 - s0)
    up = np.array([0.0, 0.0, z1 - z0])
    base = o + np.array([0.0, 0.0, z0])
    out_v = -out * proud
    s = [_quad(base, a, up, colour, label)]
    s.append(_quad(base + up, a, out_v, colour, label))
    if z0 > 0.001:
        s.append(_quad(base, a, out_v, colour, label))
    if sides:
        s.append(_quad(base, out_v, up, colour, label))
        s.append(_quad(base + a, out_v, up, colour, label))
    return s


def _spans(length, cuts):
    """Pieces of [0, length] left after removing the (s0, s1) cuts."""
    out, at = [], 0.0
    for s0, s1 in sorted(cuts):
        if s0 > at + 0.05:
            out.append((at, s0))
        at = max(at, s1)
    if length > at + 0.05:
        out.append((at, length))
    return out


def detail(layout: dict, ceiling, rng) -> list[_Surface]:
    """Trim, fittings and wall clutter for every wall face that faces a room, and fittings on every ceiling.
    ceiling: (x, y) -> the ceiling height there."""
    rooms = layout["rooms"]
    t = layout.get("wall_thickness", 0.15)

    def in_room(p):
        return any(r["x"][0] <= p[0] <= r["x"][1] and r["y"][0] <= p[1] <= r["y"][1] for r in rooms)

    out = []
    for wall in layout["walls"]:
        a2, b2 = np.asarray(wall["from"], float), np.asarray(wall["to"], float)
        length = float(np.linalg.norm(b2 - a2))
        d2 = (b2 - a2) / length
        n2 = np.array([-d2[1], d2[0]])
        along = np.array([*d2, 0.0])
        ops = [(o["at"][0], o["at"][1], *o.get("z", (0.0, 2.1))) for o in wall.get("openings", ())]
        doors = [(s0, s1, z1) for s0, s1, z0, z1 in ops if z0 <= 0.0]
        windows = [(s0, s1, z0, z1) for s0, s1, z0, z1 in ops if z0 > 0.0]
        tint = {tuple(o["at"]): o.get("glass") for o in wall.get("openings", ())}  # stained glass: its colour
        for w in windows:  # the window itself, in the middle of the wall's thickness
            s0, s1, z0, z1 = w
            c = np.array([*(a2 + d2 * s0), 0.0])
            fw = 0.05
            glass = tuple(tint.get((s0, s1)) or GLASS)
            out.append(
                _quad(c + [0, 0, z0 + fw], along * (s1 - s0), [0, 0, z1 - z0 - 2 * fw], glass, "window", glass=True)
            )
            for side in (1, -1):  # frame members, both faces of the frame
                off = np.array([*(n2 * side * 0.03), 0.0])
                for lo, hi in ((z0, z0 + fw), (z1 - fw, z1), ((z0 + z1) / 2 - fw / 2, (z0 + z1) / 2 + fw / 2)):
                    out.append(_quad(c + off + [0, 0, lo], along * (s1 - s0), [0, 0, hi - lo], FRAME, "window"))
                for s in (0.0, s1 - s0 - fw):
                    out.append(_quad(c + off + along * s + [0, 0, z0], along * fw, [0, 0, z1 - z0], FRAME, "window"))
        for side in (1, -1):
            nrm = np.array([*(n2 * side), 0.0])
            probe = a2 + d2 * length / 2 + n2 * side * 0.4
            if not in_room(probe):
                continue
            h = float(ceiling(probe[0], probe[1]))
            face = np.array([*(a2 + n2 * side * t / 2), 0.0])
            trim = TRIM if rng.random() < 0.7 else tuple(np.array([0.45, 0.30, 0.19]) * rng.uniform(0.8, 1.2))
            cw = 0.07  # casing width
            cuts = [(s0 - cw, s1 + cw) for s0, s1, _ in doors]
            for s0, s1 in _spans(length, cuts):
                out += _slab(face, along, nrm, s0, s1, 0.0, rng.choice([0.08, 0.10, 0.14]), 0.015, trim, "wall")
                if h < 3.4 and rng.random() < 0.6 and not layout.get("muted"):
                    out += _slab(face, along, nrm, s0, s1, h - 0.09, h, 0.035, trim, "wall", sides=False)
            if (
                layout.get("muted") and h < 2.9 and sum(rooms[0]["wall"]) * 97 % 1 < 0.4
            ):  # crown moulding runs on over the doors
                out += _slab(face, along, nrm, 0.0, length, h - 0.09, h, 0.035, trim, "wall", sides=False)
            for s0, s1, top in doors:
                out += _slab(face, along, nrm, s0 - cw, s0, 0.0, top + cw, 0.018, trim, "wall")
                out += _slab(face, along, nrm, s1, s1 + cw, 0.0, top + cw, 0.018, trim, "wall")
                out += _slab(face, along, nrm, s0 - cw, s1 + cw, top, top + cw, 0.018, trim, "wall")
                sw = s1 + cw + 0.1 if s1 + cw + 0.2 < length else s0 - cw - 0.17
                out += _slab(face, along, nrm, sw, sw + 0.07, 1.15, 1.265, 0.006, (0.95, 0.94, 0.9), "wall")
            for s0, s1, z0, z1 in windows:
                out += _slab(face, along, nrm, s0 - cw, s0, z0 - 0.04, z1 + cw, 0.018, trim, "window")
                out += _slab(face, along, nrm, s1, s1 + cw, z0 - 0.04, z1 + cw, 0.018, trim, "window")
                out += _slab(face, along, nrm, s0 - cw, s1 + cw, z1, z1 + cw, 0.018, trim, "window")
                out += _slab(face, along, nrm, s0 - cw - 0.03, s1 + cw + 0.03, z0 - 0.03, z0, 0.06, trim, "window")
                # the reveal between face and frame
                for s in (s0, s1):
                    c = np.array([*(a2 + d2 * s), 0.0])
                    out.append(
                        _quad(c + nrm * 0.03 + [0, 0, z0], nrm * (t / 2 - 0.03), [0, 0, z1 - z0], trim, "window")
                    )
            busy = [(s0 - cw, s1 + cw) for s0, s1, _ in doors] + [(s0 - cw, s1 + cw) for s0, s1, _, _ in windows]
            s = rng.uniform(0.4, 1.5)
            while s < length - 0.3:  # outlets
                if not any(lo - 0.1 < s < hi + 0.1 for lo, hi in busy):
                    out += _slab(face, along, nrm, s, s + 0.07, 0.30, 0.415, 0.006, (0.95, 0.94, 0.9), "wall")
                s += rng.uniform(2.0, 3.6)
            for _ in range(
                int(rng.integers(0, 3)) if length > 1.8 or not layout.get("muted") else 0
            ):  # pictures, panels, a noticeboard
                w, hh_ = rng.uniform(0.35, 1.1), rng.uniform(0.3, 0.8)
                s = rng.uniform(0.3, max(0.31, length - w - 0.3))
                zc = rng.uniform(1.3, 1.7)
                if any(lo - 0.1 < s + w and s < hi + 0.1 for lo, hi in busy) or zc + hh_ / 2 > h - 0.2:
                    continue
                colour = tuple(rng.uniform(0.1, 0.9, 3))
                if layout.get("muted"):  # believable pictures: most of the strong colour taken out
                    colour = tuple(0.3 * np.array(colour) + 0.7 * np.mean(colour) * np.array([1.06, 1.0, 0.92]))
                out += _slab(face, along, nrm, s, s + w, zc - hh_ / 2, zc + hh_ / 2, rng.uniform(0.015, 0.04), colour,
                             "wall")  # fmt: skip
                busy.append((s, s + w))
    for r in rooms:  # ceiling lights on a rough grid, a vent, a smoke detector
        (x0, x1), (y0, y1) = r["x"], r["y"]
        h = r["ceiling"] if "roof" not in r else r["roof"]["eave"] + 1.5
        nx, ny = max(1, round((x1 - x0) / 2.6)), max(1, round((y1 - y0) / 2.6))
        for i in range(nx):
            for j in range(ny):
                cx, cy = x0 + (i + 0.5) * (x1 - x0) / nx, y0 + (j + 0.5) * (y1 - y0) / ny
                if h > 3.3:  # pendants hang in tall rooms
                    out += _hanging_box(cx, cy, 0.35, 0.35, h - 0.9, h - 0.65, (0.2, 0.2, 0.22), "hanging")
                else:
                    out += _hanging_box(cx, cy, 0.30, 0.30, h - 0.06, h, (0.96, 0.96, 0.94), "ceiling")
        if "roof" in r:  # pendants on long drops; the vent and detector go on the walls' tops instead
            continue
        vx, vy = rng.uniform(x0 + 0.5, x1 - 0.5), rng.uniform(y0 + 0.5, y1 - 0.5)
        out.append(_quad((vx, vy, h - 0.004), (0.3, 0, 0), (0, 0.3, 0), (0.35, 0.36, 0.37), "ceiling"))
        sx, sy = rng.uniform(x0 + 0.5, x1 - 0.5), rng.uniform(y0 + 0.5, y1 - 0.5)
        out += _hanging_box(sx, sy, 0.12, 0.12, h - 0.04, h, (0.95, 0.95, 0.93), "ceiling")
    return out


def _hanging_box(cx, cy, w, d, z0, z1, colour, label) -> list[_Surface]:
    x0, y0 = cx - w / 2, cy - d / 2
    return [
        _quad((x0, y0, z0), (w, 0, 0), (0, d, 0), colour, label),
        _quad((x0, y0, z0), (w, 0, 0), (0, 0, z1 - z0), colour, label),
        _quad((x0, y0 + d, z0), (w, 0, 0), (0, 0, z1 - z0), colour, label),
        _quad((x0, y0, z0), (0, d, 0), (0, 0, z1 - z0), colour, label),
        _quad((x0 + w, y0, z0), (0, d, 0), (0, 0, z1 - z0), colour, label),
    ]


# ---- sloped and arched ceilings, balconies ----


def roof_profile(room: dict) -> tuple[int, np.ndarray, np.ndarray]:
    """A room's roof across its span: (axis the ridge runs along, 0 x or 1 y; positions across; heights). Gable
    (facets 1) or an arch made of 2 x facets flat strips."""
    roof = room["roof"]
    axis = 0 if roof.get("axis", "x") == "x" else 1
    lo, hi = room["y"] if axis == 0 else room["x"]
    f = int(roof.get("facets", 1))
    u = np.linspace(lo, hi, 2 * f + 1)
    k = np.abs(u - (lo + hi) / 2) / ((hi - lo) / 2)
    shape = 1 - k if f == 1 else np.sqrt(np.clip(1 - k**2, 0, 1)) ** roof.get("round", 0.7)
    return axis, u, roof["eave"] + (roof["ridge"] - roof["eave"]) * shape


def roof_height(room: dict, x: float, y: float) -> float:
    axis, u, z = roof_profile(room)
    return float(np.interp(y if axis == 0 else x, u, z))


def roof(room: dict, wall_t: float, finish, rng) -> list[_Surface]:
    """The roof's underside in strips, the gable ends above the eaves (inside faces), and exposed beams across it
    every beam_m along the ridge, with posts down the walls if posts is set."""
    spec = room["roof"]
    axis, u, z = roof_profile(room)
    a0, a1 = room["x"] if axis == 0 else room["y"]

    def p(along, across, h):
        return np.array([along, across, h]) if axis == 0 else np.array([across, along, h])

    out = []
    colour = finish(tuple(spec.get("colour", (0.55, 0.38, 0.22))), spec.get("finish", "planks"))
    for i in range(len(u) - 1):
        o, e1, e2 = (
            p(a0, u[i], z[i]),
            p(a1 - a0, 0, 0) - p(0, 0, 0),
            p(0, u[i + 1] - u[i], z[i + 1] - z[i]) - p(0, 0, 0),
        )
        out.append(
            _Surface(
                o,
                e1,
                e2,
                (0.5, 0.5, 0.5) if callable(colour) else colour,
                pattern=colour if callable(colour) else None,
                label="ceiling",
            )
        )
    wall = tuple(spec.get("gable_colour", room.get("wall", (0.85, 0.84, 0.80))))
    eave = spec["eave"]
    for end in (a0 + wall_t / 2, a1 - wall_t / 2):
        for i in range(len(u) - 1):
            lo_z, hi_z = min(z[i], z[i + 1]), max(z[i], z[i + 1])
            if lo_z > eave + 1e-6:
                out.append(
                    _quad(
                        p(end, u[i], eave),
                        p(0, u[i + 1] - u[i], 0) - p(0, 0, 0),
                        [0, 0, lo_z - eave],
                        wall,
                        "wall",
                        edgy=False,
                    )
                )
            if hi_z > lo_z + 1e-6:  # the sloping part: a triangle with its right angle under the higher end
                hi_i, lo_i = (i, i + 1) if z[i] > z[i + 1] else (i + 1, i)
                out.append(_Surface(p(end, u[hi_i], lo_z), p(0, u[lo_i] - u[hi_i], 0) - p(0, 0, 0),
                                    np.array([0.0, 0.0, hi_z - lo_z]), wall, label="wall", tri=True))  # fmt: skip
    beam_m = spec.get("beam_m")
    if beam_m:
        bw, bd = spec.get("beam_size", (0.16, 0.28))
        bc = tuple(spec.get("beam_colour", (0.32, 0.20, 0.11)))
        for along in np.arange(a0 + beam_m / 2, a1, beam_m):
            for i in range(len(u) - 1):
                run = p(0, u[i + 1] - u[i], z[i + 1] - z[i]) - p(0, 0, 0)
                rl = run / np.linalg.norm(run)
                down = np.cross(p(1, 0, 0) - p(0, 0, 0), rl)
                down = down if down[2] < 0 else -down
                base = p(along - bw / 2, u[i], z[i])
                w = p(bw, 0, 0) - p(0, 0, 0)
                out.append(_quad(base + down * bd, w, run, bc, "ceiling"))
                out.append(_quad(base, down * bd, run, bc, "ceiling"))
                out.append(_quad(base + w, down * bd, run, bc, "ceiling"))
            if spec.get("posts"):  # down the walls to the floor: the three faces that stand out from the wall
                wv, dv = p(bw, 0, 0) - p(0, 0, 0), p(0, bd, 0) - p(0, 0, 0)
                for across, face in ((u[0] + wall_t / 2, dv), (u[-1] - wall_t / 2 - bd, 0 * dv)):
                    o = p(along - bw / 2, across, 0.0)
                    out.append(_quad(o + face, wv, [0, 0, eave], bc, "wall"))
                    out.append(_quad(o, dv, [0, 0, eave], bc, "wall"))
                    out.append(_quad(o + wv, dv, [0, 0, eave], bc, "wall"))
    return out


def balcony(spec: dict) -> tuple[list[_Surface], list[tuple]]:
    """A loft: deck, underside, front fascia and railing (top rail, balusters), and posts under its front edge.
    spec: {x: [x0, x1], y: [y0, y1], z, front: "x+"|"x-"|"y+"|"y-"}. Returns surfaces and the posts as solid boxes
    (cx, cy, hx, hy, turn, z0, z1)."""
    (x0, x1), (y0, y1), zt = spec["x"], spec["y"], spec["z"]
    deck, under, wood = (
        tuple(spec.get("deck", (0.42, 0.30, 0.22))),
        (0.85, 0.84, 0.80),
        tuple(spec.get("colour", (0.40, 0.26, 0.15))),
    )
    th = 0.3
    out = [
        _quad((x0, y0, zt), (x1 - x0, 0, 0), (0, y1 - y0, 0), deck, "floor", edgy=False),
        _quad((x0, y0, zt - th), (x1 - x0, 0, 0), (0, y1 - y0, 0), under, "ceiling", edgy=False),
    ]
    front = spec.get("front", "x+")
    if front[0] == "x":
        fx = x1 if front == "x+" else x0
        edge_o, edge_e = np.array([fx, y0, 0.0]), np.array([0.0, y1 - y0, 0.0])
        step = np.array([0.0, 1.0, 0.0])
    else:
        fy = y1 if front == "y+" else y0
        edge_o, edge_e = np.array([x0, fy, 0.0]), np.array([x1 - x0, 0.0, 0.0])
        step = np.array([1.0, 0.0, 0.0])
    out.append(_quad(edge_o + [0, 0, zt - th], edge_e, [0, 0, th + 0.15], wood, "wall"))
    rail_h = 1.0
    out.append(_quad(edge_o + [0, 0, zt + rail_h], edge_e, [0, 0, 0.06], wood, "wall"))
    length = float(np.linalg.norm(edge_e))
    for s in np.arange(0.1, length, 0.15):
        out.append(_quad(edge_o + step * s + [0, 0, zt + 0.15], step * 0.035, [0, 0, rail_h - 0.15], wood, "wall"))
    posts = []
    for s in np.linspace(0.3, length - 0.3, max(2, int(length / 3.0) + 1)):
        c = edge_o + step * s
        hw = 0.12
        cx, cy = (
            c[0] - (hw if front == "x+" else -hw if front == "x-" else 0),
            c[1] - (hw if front == "y+" else -hw if front == "y-" else 0),
        )
        for o, e in (
            ((cx - hw, cy - hw), (2 * hw, 0)),
            ((cx - hw, cy + hw), (2 * hw, 0)),
            ((cx - hw, cy - hw), (0, 2 * hw)),
            ((cx + hw, cy - hw), (0, 2 * hw)),
        ):
            out.append(_quad((o[0], o[1], 0.0), (e[0], e[1], 0.0), (0, 0, zt - th), under, "wall"))
        posts.append((cx, cy, hw, hw, 0.0, 0.0, zt - th))
    return out, posts
