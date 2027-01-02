"""Whole homes and venues for the made-up rooms, laid out as real ones are: rooms that open into each other, with and
without doors, half walls and counters between them, windows on the outside. The plans here follow the arrangements
found in ordinary floor plans; no real place is copied. room_fillers puts the furniture in.

A plan is a list of rooms (name, use, x0, x1, y0, y1) in metres, touching where they share an edge, and what stands
on the edges: {(room, room): "door" | "gap" | "wide" | "arch" | "open" | "half" | "bar"}; a plain wall otherwise.
  gap   a doorway with no door        wide  an opening of 1.5 m or more     arch  a doorway with a round head
  open  nothing at all                half  a half wall to walk round       bar   a half wall with a counter and stools"""

from __future__ import annotations

import math

import numpy as np
from home_furniture import curtain, stool
from room_fillers import USES, Floor, Room
from room_shapes import BLACK, STEEL, WHITE, Piece, any_of, cloth_colour, floor_colour, wall_colour, wood_colour
from venue_furniture import beams, blind, chandelier, door_leaf, truss

THICK = 0.15


# ---- plans ----


def _flat(u):
    """A flat: kitchen, dining and living in one, a hall, bedrooms and a bath."""
    a, k, sitting, h = u(3.4, 4.3), u(3.1, 3.8), u(4.0, 5.4), u(2.5, 3.0)
    x1, x2, x3 = a, a + k, a + k + sitting
    y1, y3 = h + u(3.3, 3.9), h + u(4.6, 5.3)
    y2 = y1 + u(2.7, 3.2)
    bath = h + u(1.2, 1.6)
    return [
        ("living", "living", x2, x3, h, y3), ("kitchen", "kitchen", x1, x2, h, y1), ("dining", "dining", x1, x2, y1, y2),
        ("bedroom", "bedroom", 0, x1, bath, bath + u(3.4, 4.0)), ("bath", "bathroom", 0, x1, h - 1.2, bath),
        ("hall", "hall", x1, x2, 0, h), ("den", "den", x2, x3, 0, h),
    ], {("living", "kitchen"): u("open", "open", "half", "bar"), ("kitchen", "dining"): u("open", "open", "half"),
        ("dining", "living"): u("open", "wide"), ("kitchen", "hall"): u("gap", "wide", "arch"),
        ("hall", "den"): u("door", "gap"), ("bedroom", "dining"): "door", ("bedroom", "bath"): "door",
        ("hall", "bath"): "door"}  # fmt: skip


def _long_home(u):
    """Living and kitchen in the middle, bedrooms at the ends, baths and a laundry along the back."""
    b, liv, k, c, d, back = u(3.3, 4.2), u(4.6, 6.0), u(3.2, 4.0), u(3.2, 3.8), u(4.2, 5.2), u(2.1, 2.7)
    x1, x2, x3, x4 = b, b + liv, b + liv + k, b + liv + k + c
    return [
        ("living", "living", x1, x2, 0, d), ("kitchen", "kitchen", x2, x3, 0, d), ("bedroom", "bedroom", 0, x1, 0, d),
        ("second bedroom", "bedroom", x3, x4, 0, d - 0.6), ("bath", "bathroom", 0, x1 - 0.9, d, d + back),
        ("hall", "hall", x1 - 0.9, x2, d, d + 1.3), ("laundry", "laundry", x2, x2 + k * 0.55, d, d + back),
        ("second bath", "bathroom", x2 + k * 0.55, x3 + 0.8, d, d + back),
    ], {("living", "kitchen"): u("open", "bar", "half", "wide"), ("living", "bedroom"): "door",
        ("living", "hall"): u("gap", "arch", "wide"), ("hall", "bath"): "door", ("kitchen", "laundry"): u("door", "gap"),
        ("kitchen", "second bedroom"): "door", ("kitchen", "second bath"): "door"}  # fmt: skip


def _great_room(u):
    """A house round one big room: kitchen behind a counter, a dining room behind half walls, a study."""
    k, g, e = u(3.8, 4.6), u(5.2, 6.4), u(3.4, 4.0)
    f, d = u(3.3, 4.0), u(5.2, 6.4)
    return [
        ("great room", "living", k, k + g, f, f + d), ("kitchen", "kitchen", 0, k, f, f + d * 0.62),
        ("breakfast", "dining", 0, k, f + d * 0.62, f + d + 0.8), ("dining", "dining", k, k + g * 0.62, 0, f),
        ("entry", "hall", k + g * 0.62, k + g, 0, f), ("bedroom", "bedroom", k + g, k + g + e, f + 1.9, f + d),
        ("bath", "bathroom", k + g, k + g + e, f - 0.4, f + 1.9), ("study", "den", 0.6, k, 0, f),
    ], {("great room", "kitchen"): u("bar", "bar", "half"), ("great room", "breakfast"): "open",
        ("kitchen", "breakfast"): "open", ("great room", "dining"): u("half", "half", "wide", "arch"),
        ("great room", "entry"): u("wide", "open"), ("dining", "entry"): u("half", "wide", "open"),
        ("great room", "bedroom"): "door", ("great room", "bath"): "door", ("dining", "study"): u("door", "wide")}  # fmt: skip


def _studio(u):
    a, d, k = u(3.6, 4.6), u(5.0, 6.5), u(2.4, 3.0)
    return [
        ("living", "living", 0, a, 0, d * 0.5), ("sleeping", "bedroom", 0, a, d * 0.5, d), ("kitchen", "kitchen", a, a + k, 0, d * 0.58),
        ("bath", "bathroom", a, a + k, d * 0.58, d),
    ], {("living", "sleeping"): u("half", "half", "open", "wide"), ("living", "kitchen"): u("open", "bar"),
        ("sleeping", "bath"): "door"}  # fmt: skip


def _old_house(u):
    """Separate rooms with wide openings between them, a stair hall in the middle."""
    a, h, b, d, e = u(3.8, 4.8), u(1.9, 2.3), u(3.6, 4.4), u(3.8, 4.8), u(3.4, 4.2)
    return [
        ("parlour", "living", 0, a, 0, d), ("dining", "dining", 0, a, d, d + e), ("stair hall", "stairs", a, a + h, 0, d + e),
        ("kitchen", "kitchen", a + h, a + h + b, d, d + e), ("bedroom", "bedroom", a + h, a + h + b, 0, d),
        ("bath", "bathroom", a, a + h + 0.4, d + e, d + e + 2.2),
    ], {("parlour", "dining"): u("wide", "arch", "half"), ("parlour", "stair hall"): u("wide", "arch", "gap"),
        ("dining", "stair hall"): "gap", ("stair hall", "kitchen"): u("gap", "door", "arch"), ("stair hall", "bedroom"): "door",
        ("stair hall", "bath"): "door"}  # fmt: skip


def _offices(u):
    a, c, d, e = u(6.0, 9.0), u(1.6, 2.1), u(5.0, 7.0), u(3.0, 3.8)
    return [
        ("open office", "office", 0, a, 0, d), ("corridor", "hall", 0, a, d, d + c), ("meeting room", "meeting", 0, a * 0.55, d + c, d + c + e),
        ("office", "den", a * 0.55, a, d + c, d + c + e), ("store", "store", a, a + 2.6, d - 1, d + c + 1), ("break room", "kitchen", a, a + 3.4, 0, d - 1),
    ], {("open office", "corridor"): u("wide", "gap", "half"), ("corridor", "meeting room"): "door", ("corridor", "office"): "door",
        ("corridor", "store"): "door", ("open office", "break room"): u("gap", "wide", "arch")}  # fmt: skip


def _restaurant(u):
    a, b, d, k = u(7.5, 9.5), u(5.5, 8.0), u(7.5, 10.0), u(3.6, 4.6)
    return [
        ("bar room", "island bar", 0, a, 0, d), ("dining room", "diner", a, a + b, 0, d * 0.62), ("kitchen", "works kitchen", a, a + b, d * 0.62, d * 0.62 + k),
        ("restroom", "restroom", 0, 3.6, d, d + 3.0), ("corridor", "hall", 3.6, 5.4, d, d + 3.0),
    ], {("bar room", "dining room"): u("wide", "wide", "half", "open"), ("dining room", "kitchen"): "door", ("bar room", "corridor"): "gap",
        ("corridor", "restroom"): "door"}  # fmt: skip


def _pub(u):
    a, b, d = u(6.5, 9.0), u(5.0, 6.5), u(8.0, 11.0)
    return [
        ("pub", "bar", 0, a, 0, d), ("games room", "games", a, a + b, 0, d * 0.55), ("kitchen", "works kitchen", a, a + b * 0.7, d * 0.55, d * 0.55 + 3.6),
        ("restroom", "restroom", 0, 3.4, d, d + 2.9),
    ], {("pub", "games room"): u("half", "wide", "open"), ("pub", "kitchen"): u("door", "gap"), ("pub", "restroom"): "door"}  # fmt: skip


def _club(u):
    a, b, d = u(9.0, 13.0), u(4.0, 5.5), u(10.0, 14.0)
    return [
        ("club", "club", 0, a, 0, d), ("lounge", "lounge", a, a + b, 0, d * 0.5), ("side bar", "bar", a, a + b + 1.5, d * 0.5, d),
        ("entry", "hall", a * 0.35, a * 0.65, d, d + 2.4), ("restroom", "restroom", 0, a * 0.35, d, d + 3.0),
    ], {("club", "lounge"): u("half", "half", "wide"), ("club", "side bar"): u("wide", "open", "half"), ("club", "entry"): "wide",
        ("entry", "restroom"): "door"}  # fmt: skip


def _event_hall(u):
    a, d, b = u(10.0, 14.0), u(9.0, 13.0), u(3.5, 4.5)
    return [
        ("hall", "banquet", 0, a, 0, d), ("foyer", "foyer", a * 0.25, a * 0.75, d, d + b), ("kitchen", "works kitchen", a, a + 3.8, d * 0.5, d),
        ("restroom", "restroom", a * 0.75, a * 0.75 + 3.4, d, d + 3.0),
    ], {("hall", "foyer"): u("wide", "double", "double"), ("hall", "kitchen"): "door", ("foyer", "restroom"): "door"}  # fmt: skip


def _church(u):
    a, d, b, e = u(9.0, 14.0), u(11.0, 15.0), u(3.2, 4.2), u(3.4, 4.2)
    return [
        ("sanctuary", "chapel", 0, a, 0, d), ("narthex", "foyer", 0, a, d, d + b), ("classroom", "meeting", a, a + e, d - 4.2, d),
        ("office", "den", a, a + e, d - 8.0, d - 4.2), ("restroom", "restroom", a, a + e, d, d + 3.0),
    ], {("sanctuary", "narthex"): u("double", "wide"), ("sanctuary", "classroom"): "door", ("narthex", "restroom"): "door",
        ("sanctuary", "office"): "door"}  # fmt: skip


def _theatre(u):
    a, d, b = u(9.0, 14.0), u(10.0, 15.0), u(3.0, 4.5)
    return [
        ("house", "theatre", 0, a, 0, d), ("lobby", "foyer", 0, a * 0.7, d, d + b), ("restroom", "restroom", a * 0.7, a + 0.4, d, d + 3.0),
    ], {("house", "lobby"): u("double", "double", "wide"), ("lobby", "restroom"): "door"}  # fmt: skip


# name: (plan, share of the rooms made, lowest and highest ceiling)
PLANS = {
    "flat": (_flat, 3, (2.35, 2.9)), "long home": (_long_home, 3, (2.35, 2.9)), "great room house": (_great_room, 3, (2.45, 3.3)),
    "studio": (_studio, 2, (2.35, 3.0)), "old house": (_old_house, 2, (2.5, 3.1)), "offices": (_offices, 1.5, (2.5, 3.2)),
    "restaurant": (_restaurant, 2, (2.7, 4.0)), "pub": (_pub, 2, (2.6, 3.8)), "club": (_club, 1.5, (3.0, 5.5)),
    "event hall": (_event_hall, 1.5, (3.0, 5.5)), "church": (_church, 1.5, (3.2, 7.5)), "theatre": (_theatre, 1.5, (3.5, 7.5)),
}  # fmt: skip
VENUES = ("restaurant", "pub", "club", "event hall", "church", "theatre")
NO_WINDOWS = ("store", "restroom", "theatre", "works kitchen", "stairs")


def one_room(use):
    """A plan of a single room, for when one use is asked for."""
    lo, hi = USES[use][1]
    return lambda u: ([(use, use, 0, u(lo, hi), 0, u(lo, hi))], {})


# ---- shell ----


def furnish(rng, use: str | None = None, catalogue=None, plan: str | None = None) -> Room:
    """A made-up home or venue, furnished; or, with use, one room of that use. plan: a name in PLANS."""

    def u(*a):
        return float(rng.uniform(*a)) if not isinstance(a[0], str) else any_of(rng, *a)

    if use:
        make, heights = one_room(use), (2.4, 3.0) if USES[use][1][0] < 5 else (2.8, 5.0)
    else:
        share = np.array([p[1] for p in PLANS.values()], float)
        plan = plan or str(rng.choice(list(PLANS), p=share / share.sum()))
        make, _, heights = PLANS[plan]
    rects, joins = make(u)
    if rng.random() < 0.5:  # its mirror image
        far = max(r[3] for r in rects)
        rects = [(n, k, far - x1, far - x0, y0, y1) for n, k, x0, x1, y0, y1 in rects]
    height = u(*heights)
    venue = (plan or use) in VENUES
    paint, boards = wall_colour(rng), floor_colour(rng)
    rooms, uses = [], [r[1] for r in rects]
    for name, k, x0, x1, y0, y1 in rects:
        wet = k in ("bathroom", "restroom", "works kitchen", "laundry")
        finish = "tile" if wet else any_of(rng, "carpet", "carpet", "planks") if k in ("bedroom", "den") else None
        rooms.append({
            "name": name, "x": [x0, x1], "y": [y0, y1], "ceiling": height, "floor_finish": "plain",
            "wall": paint if rng.random() < 0.7 else wall_colour(rng),
            "ceiling_colour": BLACK if venue and k not in ("restroom", "foyer", "chapel") and rng.random() < 0.3 else WHITE,
            "floor": boards[1] if finish is None else floor_colour(rng, finish)[1],
            "finish": boards[0] if finish is None else finish,
            "wall_finish": "brick" if rng.random() < (0.15 if venue else 0.03) else "tile" if wet and rng.random() < 0.3 else "plain",
        })  # fmt: skip
        if rooms[-1]["wall_finish"] == "brick":
            rooms[-1]["wall"] = (0.55, 0.33, 0.26)
        elif rooms[-1]["wall_finish"] == "tile":  # a colour of its own: scene_of tells finishes apart by it
            rooms[-1]["wall"] = tuple(np.clip(np.array(paint) * rng.uniform(0.9, 0.99), 0, 1))
    boxes, steps, lamps = [], [], []
    out, walls, sides = Piece(), [], [{s: [] for s in "snwe"} for _ in rooms]  # per room and side: (kind, from, to)
    for edge in _edges(rects):
        _stand(edge, rects, joins, rng, out, walls, sides, boxes, height, rooms)
    for x, y in {tuple(np.round(q, 4)) for w in walls for q in (w["from"], w["to"])}:  # where walls meet or end
        t = THICK / 2 - 0.002
        out.box(x - t, x + t, y - t, y + t, 0, height, paint, "wall")
    for i, (r, k) in enumerate(zip(rooms, uses)):
        floor = Floor(r["x"], r["y"], sides[i], out, boxes, rng, catalogue, height, r["floor"])
        USES[k][0](floor, rng)
        steps += floor.steps
        _overhead(r, k, out, rng, height, venue, lamps)
    layout = {"rooms": rooms, "walls": walls, "wall_thickness": THICK, "muted": True}
    return Room(layout, out, boxes, uses, steps, np.array(lamps), plan or use, joins)


def _edges(rects):
    """Every stretch of wall line with the same rooms either side: (axis, at, from, to, room below or left of it, room
    above or right of it), a room None outside."""
    for axis in (0, 1):  # walls along x, then along y
        lo, hi = (4, 5) if axis == 0 else (2, 3)
        a, b = (2, 3) if axis == 0 else (4, 5)
        for at in sorted({round(r[c], 4) for r in rects for c in (lo, hi)}):
            near = [(i, r) for i, r in enumerate(rects) if abs(r[lo] - at) < 1e-3 or abs(r[hi] - at) < 1e-3]
            cuts = sorted({round(r[c], 4) for _, r in near for c in (a, b)})
            last = None
            for s0, s1 in zip(cuts[:-1], cuts[1:]):
                mid = (s0 + s1) / 2
                on = [(i, r) for i, r in near if r[a] < mid < r[b]]
                low = next((i for i, r in on if abs(r[hi] - at) < 1e-3), None)
                up = next((i for i, r in on if abs(r[lo] - at) < 1e-3), None)
                if low is None and up is None:
                    continue
                if last and last[4:] == (low, up) and abs(last[3] - s0) < 1e-3:
                    last = (*last[:3], s1, low, up)
                else:
                    if last:
                        yield last
                    last = (axis, at, s0, s1, low, up)
            if last:
                yield last


def _stand(edge, rects, joins, rng, out, walls, sides, boxes, height, rooms):
    """Put up what stands on one edge, and tell the rooms either side what their wall is like there."""
    axis, at, s0, s1, low, up = edge
    both = [i for i in (low, up) if i is not None]
    names = [rects[i][0] for i in both]
    kind = joins.get(tuple(names)) or joins.get(tuple(names[::-1])) if len(both) == 2 else None
    length = s1 - s0
    flip = low is None  # outside is below it: the room is on its left going along +
    wall = {"openings": []}
    wall["from"], wall["to"] = ([s0, at], [s1, at]) if axis == 0 else ([at, s0], [at, s1])
    turn = 0.0 if axis == 0 else 90.0

    def told(what, a, b):
        for i, side in ((low, "n" if axis == 0 else "e"), (up, "s" if axis == 0 else "w")):
            if i is not None:
                sides[i][side].append((what, a, b))

    def place(piece, s, extra=0.0, z=0.0):
        out.put(piece, (s, at) if axis == 0 else (at, s), turn + extra, z)

    def cut(s, span, z0, z1):
        wall["openings"].append({"at": [s - s0, s - s0 + span], "z": [z0, z1]})

    told("wall", s0, s1)
    if kind in ("open", "half", "bar"):
        told("open", s0, s1)
        for s in (s0, s1):  # a short return where the room's own walls end
            if rng.random() < 0.5 and length > 2.4:
                n = rng.uniform(0.15, 0.5)
                a = s if s == s0 else s - n
                walls.append(
                    {
                        "from": [a, at] if axis == 0 else [at, a],
                        "to": [a + n, at] if axis == 0 else [at, a + n],
                        "openings": [],
                    }
                )
        if kind != "open" and length > 1.9:
            gap = rng.uniform(0.95, min(1.7, length - 0.9))
            start = any_of(rng, 0.0, 1.0, 0.5 if length > 4 else 0.0) * (length - gap)
            for a, b in ((s0, s0 + start), (s0 + start + gap, s1)):
                if b - a > 0.35:
                    counter = kind == "bar" and b - a > 1.2
                    stools_up = rects[low][1] == "kitchen"  # the kitchen is on the working side
                    place(divider(rng, b - a, height, counter), (a + b) / 2, 0.0 if stools_up == (axis == 0) else 180.0)
                    told("half", a, b)
                    if counter:
                        i, side = (up, "s" if axis == 0 else "w") if stools_up else (low, "n" if axis == 0 else "e")
                        sides[i][side].append(("bar", a, b))
                    half = ((b - a) / 2, 0.1)
                    boxes.append((*((((a + b) / 2, at)) if axis == 0 else (at, (a + b) / 2)), *half, turn, 0.0, 1.0))
        return
    if kind:  # a doorway of some sort between two rooms
        want = {"wide": rng.uniform(1.5, 3.2), "double": rng.uniform(1.6, 1.9)}.get(kind, rng.uniform(0.76, 0.95))
        span = min(want, length - 0.5)
        if span > 0.6:
            s = s0 + (
                rng.uniform(0.25, length - span - 0.25) if kind not in ("wide", "double") else (length - span) / 2
            )
            if kind in ("door", "gap") and rng.random() < 0.7:  # doors are near a corner more often than not
                s = any_of(rng, s0 + 0.25, s1 - span - 0.25)
            top = rng.uniform(2.0, 2.1) if kind not in ("wide", "arch") else min(height - 0.15, rng.uniform(2.1, 2.6))
            cut(s, span, 0.0, top)
            told("way", s, s + span)
            if kind in ("door", "double"):
                _hang(rng, place, s, span, top, kind == "double", any_of(rng, -1, 1))
            if kind == "arch" and top > 2.0:
                place(_spandrels(span, top, rooms[both[0]]["wall"]), s + span / 2)
    elif len(both) == 1:
        _outside(
            rects[both[0]],
            rng,
            length,
            s0,
            cut,
            told,
            place,
            out,
            axis,
            at,
            flip,
            height,
            alone=len(rects) == 1 and axis == 0 and up is None,
        )
    walls.append(wall)


def _hang(rng, place, s, span, top, pair, way):
    inward = any_of(rng, 0.0, rng.uniform(15, 80), rng.uniform(80, 100), rng.uniform(80, 100)) * way
    wide = span / 2 - 0.015 if pair else span - 0.02
    leaf = door_leaf(rng, wide, top - 0.01)
    place(leaf, s + 0.01, inward)
    if pair:
        place(leaf, s + span - 0.01, 180 - inward)


def _outside(rect, rng, length, s0, cut, told, place, out, axis, at, flip, height, alone):
    """An outside wall: windows evenly set, a front door in a hall or a big room."""
    use, s = rect[1], 0.0
    front = axis == 0 and flip and use in ("club", "banquet", "theatre", "chapel")  # where the stage is
    if alone or (
        not front
        and use in ("hall", "foyer", "club", "bar", "island bar", "stairs")
        and length > 1.4
        and rng.random() < 0.5
    ):
        pair = use in ("foyer", "club", "bar", "island bar") and length > 2.6
        span = 1.8 if pair else 0.92
        s = (length - span) / 2
        cut(s0 + s, span, 0.0, 2.08)
        told("way", s0 + s, s0 + s + span)
        _hang(rng, place, s0 + s, span, 2.08, pair, 1 if flip == (axis == 0) else -1)
        return
    if use in NO_WINDOWS or length < 1.5 or rng.random() < 0.3:
        return
    span = min(rng.uniform(0.8, 2.4) if use != "bathroom" else rng.uniform(0.5, 0.9), length - 0.8)
    n = max(1, int(length / (span + rng.uniform(0.9, 1.8))))
    low = (
        any_of(rng, 0.12, rng.uniform(0.75, 1.0))
        if use in ("living", "dining", "bedroom", "chapel", "foyer")
        else rng.uniform(0.95, 1.15)
    )
    high = min(height - 0.2, rng.uniform(2.0, 2.35) if height < 3.6 else height * 0.75)
    look = any_of(rng, "curtains", "curtains", "upright", "level", "level", "none")
    seed = int(rng.integers(1 << 30))
    for k in range(n):
        mid = s0 + length * (k + 0.5) / n
        cut(mid - span / 2, span, low, high)
        told("glass", mid - span / 2, mid + span / 2)
        where = np.array((mid, at) if axis == 0 else (at, mid))
        _dress(out, np.random.default_rng(seed), where, (0.0 if flip else 180.0) + (0.0 if axis == 0 else -90.0 if flip else 90.0 - 180), span, low, high, height, look)  # fmt: skip


def _dress(out: Piece, rng, mid, turn, span, z0, z1, height, look):
    """Curtains or blinds on the room's side of a window; the same rng dresses every window of a wall alike."""
    a = math.radians(turn)
    inward, along = np.array([-math.sin(a), math.cos(a)]), np.array([math.cos(a), math.sin(a)])
    at = mid + inward * rng.uniform(0.13, 0.17)
    if look == "curtains":
        top = min(z1 + rng.uniform(0.08, 0.3), height - 0.05)
        low = 0.02 if rng.random() < 0.6 else z0 - 0.1
        w = rng.uniform(0.2, 0.45) if rng.random() < 0.75 else span / 2 + 0.1
        cloth = curtain(rng, w, low, top)
        for s in (-1, 1):
            out.put(cloth, at + along * s * (span / 2 + 0.12 - w / 4 * (w < 0.5) - w / 2 * (w >= 0.5)), turn)
        ends = at - along * (span / 2 + 0.3), at + along * (span / 2 + 0.3)
        out.tube((*ends[0], top + 0.02), (*ends[1], top + 0.02), 0.013, any_of(rng, BLACK, STEEL, WHITE), "curtain")
    elif look != "none":
        out.put(blind(rng, span + 0.05, z0 - 0.02, z1 + 0.04, look == "upright"), at, turn)


def divider(rng, w: float, height: float, counter: bool = False) -> Piece:
    """A half wall standing by itself: a cap, sometimes a post at an end or a counter for stools on its +y side."""
    h, t, colour = rng.uniform(0.85, 1.15), rng.uniform(0.05, 0.08), wall_colour(rng)
    cap = any_of(rng, WHITE, WHITE, wood_colour(rng))
    p = Piece().box(-w / 2, w / 2, -t, t, 0, h, colour, "half wall")
    if counter:
        top = any_of(rng, wood_colour(rng), cloth_colour(rng), WHITE)
        p.box(-w / 2, w / 2, -t - 0.05, t + 0.3, h, h + 0.04, top, "counter top")
        seat = stool(rng, h - 0.28)
        for x in np.arange(-w / 2 + 0.4, w / 2 - 0.25, rng.uniform(0.55, 0.7)):
            p.put(seat, (x + rng.normal(0, 0.03), t + 0.38 + rng.uniform(0, 0.15)), rng.normal(0, 12))
    else:
        p.box(-w / 2 - 0.01, w / 2 + 0.01, -t - 0.02, t + 0.02, h, h + 0.03, cap, "half wall")
        if rng.random() < 0.2:  # spindles or a screen over it, up to head height or the ceiling
            for x in np.arange(-w / 2 + 0.06, w / 2, 0.12):
                p.box(x - 0.015, x + 0.015, -0.015, 0.015, h + 0.03, height, cap, "half wall")
    if rng.random() < 0.45:  # full-height posts at its ends
        for s in (-1, 1) if rng.random() < 0.6 else (any_of(rng, -1, 1),):
            x = s * (w / 2 - 0.08)
            p.box(x - 0.08, x + 0.08, -0.08, 0.08, 0, height, cap, "wall")
    return p


def _spandrels(span, top, colour) -> Piece:
    """What fills the corners of a square opening to make its head round."""
    p, r = Piece(), span / 2
    a = np.linspace(0, np.pi, 17)
    arc = np.column_stack([r * np.cos(a), top - 0.42 * r * (1 - np.sin(a))])
    for y in (-THICK / 2, THICK / 2):
        p.sheet(
            [
                np.column_stack([arc[:, 0], np.full(17, y), arc[:, 1]]),
                np.column_stack([arc[:, 0], np.full(17, y), np.full(17, top)]),
            ],
            colour,
            "wall",
        )
    return p.sheet(
        [np.column_stack([arc[:, 0], np.full(17, y), arc[:, 1]]) for y in (-THICK / 2, THICK / 2)], colour, "wall"
    )


def _overhead(r, use, out, rng, height, venue, lamps):
    """Lamps on an even grid, which light the room, and in big rooms beams, truss, ducts or chandeliers."""
    (x0, x1), (y0, y1) = r["x"], r["y"]
    nx, ny = max(1, round((x1 - x0) / 3.2)), max(1, round((y1 - y0) / 3.2))
    spots = [(x0 + (i + 0.5) * (x1 - x0) / nx, y0 + (j + 0.5) * (y1 - y0) / ny) for i in range(nx) for j in range(ny)]
    lamps += [(x, y, height - 0.25) for x, y in spots]
    middle = ((x0 + x1) / 2, (y0 + y1) / 2)
    if use == "dining" and rng.random() < 0.7:
        out.put(chandelier(rng, height), middle)
    if not venue or use in ("restroom", "works kitchen", "hall"):
        return
    k = rng.random()
    if k < 0.3:
        out.put(
            (truss if height > 3.6 and rng.random() < 0.5 else beams)(rng, x1 - x0 - 0.2, y1 - y0 - 0.2, height), middle
        )
    elif k < 0.55 and height > 2.9:
        one = chandelier(rng, height)
        for x, y in spots:
            out.put(one, (x, y))
    elif k < 0.75 and height > 2.9:
        rad = rng.uniform(0.06, 0.2)
        for y in np.linspace(y0, y1, int(rng.integers(1, 3)) + 2)[1:-1]:
            out.tube((x0 + 0.2, y, height - 0.3), (x1 - 0.2, y, height - 0.3), rad, STEEL, "hanging")
