"""What goes where in a made-up room: real product models, the free floor, and one filler for each use of a room."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

import numpy as np
from home_furniture import (
    armchair,
    bed,
    bedding,
    coffee_table,
    cupboard,
    curtain,
    desk,
    dining_chair,
    drawers,
    folding_chair,
    fridge,
    high_top,
    island,
    kitchen_run,
    office_chair,
    pew,
    round_seats,
    shelves,
    sofa,
    stool,
    table,
    theatre_row,
    toilet,
    tub,
    vanity,
    washer,
)
from room_shapes import BLACK, WHITE, Piece, any_of, cloth_colour
from venue_furniture import (
    altar,
    bar,
    barrel,
    booth,
    coat_rack,
    cook_line,
    dj_table,
    fireplace,
    floor_clutter,
    island_bar,
    lectern,
    piano,
    pool_table,
    railing,
    round_booth,
    stage,
    stairs,
    stalls,
    steel_bench,
    television,
    wall_bench,
)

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
    lamps: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))
    plan: str = ""  # the name of the floor plan it follows
    joins: dict = field(default_factory=dict)  # (room, room): what is between them, as in floor_plans


class Floor:
    """One room's free floor while it is being filled. sides: what stands along each of its four walls, as (kind,
    from, to) with kind wall, glass (a window), way (a doorway), open (no wall) or half (a low wall)."""

    WALLS = {
        "s": (0, 180.0),
        "n": (0, 0.0),
        "w": (1, 90.0),
        "e": (1, -90.0),
    }  # runs along x or y; turn of what backs on it

    def __init__(self, x, y, sides, out: Piece, boxes: list, rng, catalogue, height, floor):
        self.x, self.y, self.sides = x, y, sides
        self.out, self.boxes, self.rng, self.catalogue = out, boxes, rng, catalogue
        self.height, self.floor = height, floor  # the ceiling's height, the floor's colour
        self.mid, self.wide, self.deep = (sum(x) / 2, sum(y) / 2), x[1] - x[0], y[1] - y[0]
        self.steps: list = []
        self.front = 0.0  # how deep the stage is, if there is one
        self.taken: list = []
        for side, spans in sides.items():  # doorways, and the stools at a counter, stay clear
            for kind, a, b in spans:
                if kind in ("way", "bar"):
                    self.keep_clear(side, a, b, 0.9)

    def keep_clear(self, side, a, b, deep):
        p, q = self.on(side, a, 0.0), self.on(side, b, deep)
        self.taken.append((min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1])))

    def on(self, side, t, off):
        """The place t along a wall (in the room's own x or y) and off out from it."""
        return {"s": (t, self.y[0] + off), "n": (t, self.y[1] - off), "w": (self.x[0] + off, t),
                "e": (self.x[1] - off, t)}[side]  # fmt: skip

    def free(self, side, tall):
        """Stretches of a wall something can back on to: [(from, to)]. Tall things miss the windows and half walls."""
        on = [(a, b) for k, a, b in self.sides[side] if k == "wall"]
        for kind, a, b in self.sides[side]:
            if kind in ("open", "way") or (kind == "glass" and tall):
                pad = 0.0 if kind == "open" else 0.1
                on = [r for p, q in on for r in ((p, min(q, a - pad)), (max(p, b + pad), q)) if r[1] - r[0] > 0.2]
        if not tall:
            on += [(a, b) for k, a, b in self.sides[side] if k == "half"]
        lo, hi = self.x if side in "sn" else self.y
        return [(max(a, lo + 0.1), min(b, hi - 0.1)) for a, b in on]

    def best_wall(self, tall=True, but=()):
        """The side with the longest stretch of plain wall."""
        runs = {s: max([b - a for a, b in self.free(s, tall)], default=0.0) for s in "snwe" if s not in but}
        return max(runs, key=runs.get) if runs else None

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

    def rug(self, x, y, turn, w, d):
        """Flat on the floor and under everything: it takes no room."""
        c, s = abs(math.cos(math.radians(turn))), abs(math.sin(math.radians(turn)))
        ex, ey = (w * c + d * s) / 2, (w * s + d * c) / 2
        x0, x1 = max(x - ex, self.x[0] + 0.15), min(x + ex, self.x[1] - 0.15)
        y0, y1 = max(y - ey, self.y[0] + 0.15), min(y + ey, self.y[1] - 0.15)
        if x1 - x0 > 0.5 and y1 - y0 > 0.5:
            self.out.box(x0, x1, y0, y1, 0, 0.01, cloth_colour(self.rng), "floor")

    def back(self, piece: Piece, sides="snwe", where="any", gap=None, tries=12, tall=None) -> tuple | None:
        """Back to one of these walls, tried in order if it is a list, else in any order. where: any, middle, corner,
        or a place along the wall. Returns (x, y, turn) or None; self.side is then the wall."""
        hw, hd, h = piece.size()
        off = (self.rng.uniform(0.03, 0.08) if gap is None else gap) + 0.075 + hd
        order = list(sides) if isinstance(sides, list) else [str(s) for s in self.rng.permutation(list(sides))]
        for side in order:
            runs = [(a + hw, b - hw) for a, b in self.free(side, h > 1.0 if tall is None else tall) if b - a >= 2 * hw]
            runs.sort(key=lambda r: r[0] - r[1])
            if where == "any":
                self.rng.shuffle(runs)
            for a, b in runs:
                if not isinstance(where, str):
                    spots = [where] if a <= where <= b else []
                elif where == "corner":
                    spots = [a, b] if self.rng.random() < 0.5 else [b, a]
                else:
                    spots = [(a + b) / 2] * (where == "middle") + list(self.rng.uniform(a, b, tries))
                for t in spots:
                    at, turn = self.on(side, t, off), self.WALLS[side][1]
                    if self.drop(piece, *at, turn, pad=0.0):
                        self.side = side
                        return (*at, turn)
        return None

    def anywhere(self, piece: Piece, tries=20, turn=None, pad=0.05) -> tuple | None:
        for _ in range(tries):
            x, y = self.rng.uniform(*self.x), self.rng.uniform(*self.y)
            t = float(self.rng.integers(4)) * 90 + self.rng.normal(0, 5) if turn is None else turn
            if self.drop(piece, x, y, t, pad):
                return x, y, t
        return None

    def grid(self, across, along, edge=1.2, stagger=False, y0=None, y1=None):
        """Evenly spaced places over the room, or from y0 to y1, rows lined up or every other one shifted."""
        y0, y1 = self.y[0] if y0 is None else y0, self.y[1] if y1 is None else y1
        nx, ny = int((self.wide - 2 * edge) / across) + 1, int((y1 - y0 - 2 * edge) / along) + 1
        for j in range(max(ny, 0)):
            for i in range(max(nx, 0)):
                shift = across / 4 * (1 if j % 2 else -1) if stagger and nx > 1 else 0.0
                yield self.mid[0] + (i - (nx - 1) / 2) * across + shift, (y0 + y1) / 2 + (j - (ny - 1) / 2) * along

    def seat_round(self, x, y, turn, w, d, round_, n, maker, leave=0.05, ends=False):
        """n seats round the table at x, y, tucked in, a few left out, pulled out or turned a little."""
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        same = self.make(maker)
        for u, v, face in round_seats(n, w, d, round_, self.rng.uniform(0.02, 0.15), ends):
            if self.rng.random() < leave:
                continue
            u, v = u + self.rng.normal(0, 0.03), v + self.rng.normal(0, 0.03)
            at = (x + c * u - s * v, y + s * u + c * v)
            if self.x[0] + 0.3 < at[0] < self.x[1] - 0.3 and self.y[0] + 0.3 < at[1] < self.y[1] - 0.3:
                self.drop(same, *at, face + turn + self.rng.normal(0, 7), force=True)


def _by(at, u, v):
    """The place u to the right of a piece set down at (x, y, turn) and v behind it, in its own frame."""
    c, s = math.cos(math.radians(at[2])), math.sin(math.radians(at[2]))
    return at[0] + c * u - s * v, at[1] + s * u + c * v


def _nudge(f, piece, turn) -> bool:
    """Set down as near the middle of the room as a doorway or a counter allows; the middle is then there."""
    for r in (0.3, 0.6, 0.9):
        for a in np.arange(0, 2 * np.pi, np.pi / 4):
            at = (f.mid[0] + r * math.cos(a), f.mid[1] + r * math.sin(a))
            if f.drop(piece, *at, turn, pad=0.0):
                f.mid = at
                return True
    return False


def _some(f, rng, *maker_chances):
    """Things that stand against a wall wherever there is room, each with its chance."""
    for maker, chance in maker_chances:
        if rng.random() < chance:
            f.back(f.make(maker), where=any_of(rng, "corner", "any"))


# ---- homes ----


def _bedroom(f, rng):
    """A bed with its head to the middle of a wall, a nightstand either side, a dresser across from it."""
    piece = f.make(bed)
    got = f.back(piece, [f.best_wall(), *rng.permutation(list("snwe"))], "middle", gap=0.02)
    for _ in range(4):  # a smaller bed, under a window or in a corner
        if not got:
            piece = f.make(bed)
            got = f.back(piece, "snwe", any_of(rng, "corner", "any"), gap=0.02, tall=False, tries=30)
    if got:
        hw, hd, _ = piece.size()
        stand = drawers(rng, rng.uniform(0.4, 0.55))
        for s in (-1, 1):
            if rng.random() < 0.85:
                f.drop(stand, *_by(got, s * (hw + 0.32), hd - 0.24), got[2], pad=0)
        if rng.random() < 0.5:
            f.rug(*_by(got, 0, -0.5), got[2], 2 * hw + 1.3, 1.9)
        across = {"s": "n", "n": "s", "w": "e", "e": "w"}[f.side]
        f.back(f.make(drawers), [across, *"snwe"], "middle")
    _some(f, rng, (cupboard, 0.5), (shelves, 0.25), (desk, 0.25), (armchair, 0.25), (floor_clutter, 0.5))


def _living(f, rng):
    """A sofa facing the television or the fire, a low table between them, chairs turned to it, a rug under it all."""
    wall = f.best_wall()
    focus = f.back(f.make(fireplace) if rng.random() < 0.2 else television(rng), [wall], "middle", gap=0.01)
    piece = f.make(sofa)
    hw, hd, _ = piece.size()
    got = None
    if focus:
        room = f.deep if f.side in "sn" else f.wide
        far = min(room - 0.1 - hd - 0.3, rng.uniform(2.5, 3.4) + hd)
        for slide in (0.0, 0.4, -0.4, 0.8, -0.8):
            at = _by(focus, slide, -far)
            if f.drop(piece, *at, focus[2] + 180):
                got = (*at, focus[2] + 180)
                break
    got = got or f.back(piece, "snwe", "middle")
    if got:
        low = f.make(coffee_table)
        lw, ld, _ = low.size()
        v = -(hd + 0.42 + ld)
        f.rug(*_by(got, 0, v + 0.3), got[2], 2 * hw + 0.3, 2.1) if rng.random() < 0.7 else None
        f.drop(low, *_by(got, 0, v), got[2], pad=0)
        chair, side = f.make(armchair), any_of(rng, -1, 1)
        if rng.random() < 0.3:  # a second sofa at a right angle to the first
            second = f.make(sofa)
            f.drop(
                second, *_by(got, side * (max(lw, hw) + 0.25 + second.size()[1]), v - 0.1), got[2] + side * 90, pad=0
            )
        elif rng.random() < 0.85:
            for s in (side, -side) if rng.random() < 0.45 else (side,):
                f.drop(chair, *_by(got, s * (lw + 1.0), v - 0.15), got[2] + s * rng.uniform(95, 130), pad=0)
        end = drawers(rng, 0.45) if rng.random() < 0.5 else stool(rng, 0.5)
        for s in (-1, 1):
            if rng.random() < 0.45:
                f.drop(end, *_by(got, s * (hw + 0.32), hd - 0.3), got[2], pad=0)
    _some(f, rng, (shelves, 0.55), (shelves, 0.25), (floor_clutter, 0.6), (floor_clutter, 0.4), (drawers, 0.2))


def _dining(f, rng):
    """One table in the middle of the room, the chairs tucked in, a sideboard on a wall."""
    long = f.wide >= f.deep
    length, width = (f.wide, f.deep) if long else (f.deep, f.wide)
    round_ = rng.random() < (0.5 if length < 3.6 else 0.15)
    w = min(rng.uniform(1.0, 1.35) if round_ else rng.uniform(1.4, 2.3), length - 1.7)
    d = w if round_ else min(rng.uniform(0.8, 1.0), width - 1.5)
    n = (4 if w < 1.2 else 6) if round_ else 2 * max(1, int(w / 0.62))
    turn = 0.0 if long else 90.0
    top = table(
        rng, w=w, d=d, round_=round_, cloth=rng.random() < 0.12, laid=any_of(rng, "meal", "bits", None), seats=n
    )
    if f.drop(top, *f.mid, turn, pad=0.45) or f.drop(top, *f.mid, turn, pad=0.0) or _nudge(f, top, turn):
        f.rug(*f.mid, turn, w + 1.4, d + 1.4) if rng.random() < 0.4 else None
        f.seat_round(*f.mid, turn, w, d, round_, n, dining_chair, 0.05, ends=not round_ and rng.random() < 0.5)
    _some(f, rng, (drawers, 0.5), (cupboard, 0.35), (floor_clutter, 0.4))


def _kitchen(f, rng):
    """Counters along a wall or round a corner, an island with its stools on the far side, or a counter out from the
    wall; a small table when there is room for neither."""
    wall = f.best_wall(tall=False)
    a, b = max(f.free(wall, False), key=lambda r: r[1] - r[0], default=(0.0, 0.0))
    if b - a < 1.2:
        return
    length = min(b - a - 0.02, rng.uniform(3.0, 4.8))
    t = any_of(rng, a + length / 2, b - length / 2)
    at = (*f.on(wall, t, 0.075 + 0.32), f.WALLS[wall][1])
    look = int(rng.integers(1 << 30))  # the same doors and top all through
    run = kitchen_run(np.random.default_rng(look), length)
    f.drop(run, *at, pad=0.0, force=True)
    room = f.deep if wall in "sn" else f.wide
    if rng.random() < 0.5:  # round the corner
        side = str(any_of(rng, *("we" if wall in "sn" else "sn")))
        lo, hi = f.y if wall in "sn" else f.x
        for p, q in f.free(side, False):
            near = p < lo + 0.3 if wall in "sw" else q > hi - 0.3
            if near and q - p > 1.9:
                more = min(q - p - 0.7, rng.uniform(1.0, 2.2))
                mid = p + 0.66 + more / 2 if wall in "sw" else q - 0.66 - more / 2
                f.back(kitchen_run(np.random.default_rng(look), more, plain=True), [side], mid, gap=0.0)
    if room > 3.0 and rng.random() < 0.75:
        top = island(np.random.default_rng(look), min(rng.uniform(1.3, 2.4), length - 0.3))
        hw, hd, _ = top.size()
        off = 0.72 + rng.uniform(0.95, 1.2) + hd
        mid = f.mid[0] if wall in "sn" else f.mid[1]
        lo, hi = f.x if wall in "sn" else f.y
        peninsula = rng.random() < 0.25  # one end against the wall
        spots = [lo + hw + 0.08, hi - hw - 0.08] if peninsula else [t, mid, (t + mid) / 2]
        for s in spots:
            if peninsula and not any(k == "wall" for k, *_ in f.sides[("w" if s < mid else "e") if wall in "sn" else ("s" if s < mid else "n")]):  # fmt: skip
                continue
            here = (*f.on(wall, s, off), f.WALLS[wall][1] + 180)
            if room - off - hd > 0.55 and f.drop(top, *here, pad=0.0):
                same = stool(rng, 0.65)
                if room - off - hd > 0.9 and rng.random() < 0.85:
                    n = max(2, int(2 * hw / 0.62))
                    for i in range(n):
                        u = (i - (n - 1) / 2) * 2 * hw / n
                        f.drop(same, *_by(here, u + rng.normal(0, 0.03), hd + rng.uniform(0.05, 0.2)), here[2] + rng.normal(0, 12), force=True)  # fmt: skip
                return
    if room > 2.9 and not any(k in ("open", "half") for s in f.sides.values() for k, *_ in s):
        w = rng.uniform(0.75, 1.0)
        got = f.anywhere(table(rng, w=w, d=w, round_=rng.random() < 0.5, laid="bits", cloth=False), 30, 0.0, 0.45)
        if got:
            f.seat_round(*got, w, w, True, int(rng.integers(2, 5)), dining_chair)


def _bathroom(f, rng):
    """A tub across the end, then the basin and the toilet side by side on one wall."""
    across = "we" if f.wide > f.deep else "sn"
    f.back(tub(rng), [*rng.permutation(list(across)), *"snwe"], "corner", gap=0.0)
    first = vanity(rng)
    got = f.back(first, "snwe", "any", gap=0.0, tries=20, tall=False)
    seat = toilet(rng)
    if got:
        side = f.side
        t = got[0] if side in "sn" else got[1]
        step = first.size()[0] + seat.size()[0] + rng.uniform(0.15, 0.35)
        if f.back(seat, [side], t + step, gap=0.0) or f.back(seat, [side], t - step, gap=0.0):
            seat = None
    if seat:
        f.back(seat, "snwe", "any", gap=0.0, tries=30)
    f.rug(*f.mid, 0, 0.9, 0.6) if rng.random() < 0.5 else None
    _some(f, rng, (floor_clutter, 0.3))


def _laundry(f, rng):
    one = washer(rng)
    hw = one.size()[0]
    got = f.back(one, "snwe", "corner", gap=0.05)
    if got:
        for s in (-1, 1):
            if f.drop(one, *_by(got, s * (2 * hw + 0.03), 0), got[2], pad=0.0):
                break
    f.back(vanity(rng), gap=0.0) if rng.random() < 0.5 else None
    _some(f, rng, (cupboard, 0.5), (shelves, 0.5), (floor_clutter, 0.7))


def _hall(f, rng):
    long, width = max(f.wide, f.deep), min(f.wide, f.deep)
    if rng.random() < 0.4 and long > 2:
        f.rug(*f.mid, 0.0 if f.wide > f.deep else 90.0, long - 0.8, min(0.9, width - 0.6))
    if width > 1.7:
        _some(f, rng, (drawers, 0.5), (coat_rack, 0.4), (floor_clutter, 0.4))


def _desk_at(f, rng, piece, at, chair):
    hd = piece.size()[1]
    f.drop(chair, *_by(at, rng.normal(0, 0.08), -(hd + 0.22)), at[2] + 180 + rng.normal(0, 20), force=True)


def _den(f, rng):
    """One desk, at the wall or looking into the room, and books."""
    piece, chair = f.make(desk), f.make(office_chair)
    got = f.back(piece, "snwe", "middle", gap=0.02)
    if got:
        _desk_at(f, rng, piece, got, chair)
    _some(f, rng, (shelves, 0.8), (shelves, 0.4), (armchair, 0.5), (cupboard, 0.3), (floor_clutter, 0.6))


def _stair_hall(f, rng):
    side = [s for s in ("w", "e", "s", "n") if not any(k in ("open", "way") for k, *_ in f.sides[s])]
    long = "we" if f.deep > f.wide else "sn"
    f.back(stairs(rng), sorted(side, key=lambda s: s not in long) or list(long), "corner", gap=0.0)
    _hall(f, rng)


def _store(f, rng):
    for _ in range(int(rng.integers(3, 7))):
        f.back(f.make(any_of(rng, shelves, shelves, cupboard)), where="corner")
    for _ in range(int(rng.integers(2, 7))):
        f.back(floor_clutter(rng))


# ---- work and venues ----


def _office(f, rng):
    """Desks in facing pairs, lined up, a low screen between each pair; cupboards along the walls."""
    piece, chair, screen = f.make(desk), f.make(office_chair), rng.random() < 0.5
    hw, hd, _ = piece.size()
    colour = cloth_colour(rng)
    for x, y in f.grid(2 * hw + rng.uniform(0.02, 0.9), 4 * hd + rng.uniform(1.9, 2.5), 1.7):
        placed = False
        for s, turn in ((-1, 0.0), (1, 180.0)):
            at = (x, y + s * (hd + 0.03), turn)
            set_down = f.drop(piece, *at, pad=0.0)
            placed = placed or set_down
            if set_down and rng.random() < 0.9:
                _desk_at(f, rng, piece, at, chair)
        if screen and placed:
            f.out.box(x - hw, x + hw, y - 0.02, y + 0.02, 0.4, 1.25, colour, "furniture")
    _some(
        f,
        rng,
        (cupboard, 0.8),
        (cupboard, 0.6),
        (shelves, 0.6),
        (drawers, 0.4),
        (floor_clutter, 0.8),
        (floor_clutter, 0.5),
    )


def _meeting(f, rng):
    """One long table, chairs both sides, a screen on the end wall."""
    long = f.wide >= f.deep
    w, d, turn = max(f.wide, f.deep) - rng.uniform(2.0, 2.6), rng.uniform(0.9, 1.25), 0.0 if long else 90.0
    w, d = max(w, 1.2), min(d, min(f.wide, f.deep) - 1.6)
    n = 2 * int(w / 0.68)
    if f.drop(table(rng, w=w, d=d, round_=False, cloth=False, laid="work", seats=n), *f.mid, turn, pad=0.3):
        f.seat_round(
            *f.mid, turn, w, d, False, n, any_of(rng, office_chair, dining_chair), 0.05, ends=rng.random() < 0.4
        )
    f.back(television(rng), list("we" if long else "sn"), "middle")
    _some(f, rng, (cupboard, 0.5), (floor_clutter, 0.4))


def _bar_and_stools(f, rng, sides, w):
    """A bar out from a wall with its shelves of bottles behind it and a row of stools along the front."""
    for side, w in [(s, w * k) for k in (1.0, 0.6, 0.4) for s in sides]:
        long = f.wide if side in "sn" else f.deep
        w = min(w, long - 1.6)
        if w < 1.6:
            continue
        piece = bar(rng, w)
        got = f.back(piece, [side], "middle", gap=rng.uniform(1.15, 1.35), tall=False)
        if not got:
            continue
        shelf = shelves(rng)
        sw = shelf.size()[0]
        for u in np.arange(-w / 2 + sw, w / 2 - sw + 0.01, 2 * sw + 0.02):
            f.drop(shelf, *_by(got, u, piece.size()[1] + 1.25 - shelf.size()[1]), got[2], force=True)
        same = stool(rng, 0.76)
        for u in np.arange(-w / 2 + 0.35, w / 2 - 0.2, rng.uniform(0.58, 0.72)):
            if rng.random() < 0.93:
                f.drop(same, *_by(got, u, -0.33 - rng.uniform(0.1, 0.3)), rng.uniform(0, 360), force=True)
        return f.side
    return None


def _booths(f, rng, side, most=8):
    """A row of booths along one wall, all alike."""
    piece = booth(rng)
    hw, hd, _ = piece.size()
    n = 0
    for a, b in f.free(side, False):
        for t in np.arange(a + hw, b - hw + 0.01, 2 * hw + 0.02):
            if n < most and f.drop(piece, *f.on(side, t, hd + 0.095), f.WALLS[side][1], pad=0.0):
                n += 1
    return n


def _small_tables(f, rng, high=False, edge=1.1, y0=None, y1=None, most=99):
    """Tables all alike in rows over what is left of the floor, square to the room or all set cornerwise."""
    w, round_ = (0.7, True) if high else (rng.uniform(0.75, 1.0), rng.random() < 0.3)
    turn = 45.0 if not high and not round_ and rng.random() < 0.5 else 0.0
    pitch, seat = (
        (1.9 if high else 2.2) + rng.uniform(0, 0.5) + 0.3 * (turn > 0),
        stool(rng, 0.76) if high else f.make(dining_chair),
    )
    looks = rng.integers(1 << 30, size=2)  # of the tables: two sorts at most
    laid = any_of(rng, "meal", "bits", None)
    for x, y in f.grid(pitch, pitch, edge, rng.random() < 0.4, y0, y1):
        one = np.random.default_rng(int(rng.choice(looks)))
        top = high_top(one) if high else table(one, w=w, d=w, round_=round_, cloth=False, laid=laid)
        if most and rng.random() < 0.93 and f.drop(top, x, y, turn, pad=0.3):
            most -= 1
            f.seat_round(x, y, turn, w, w, True, 4, lambda r: seat)


def _banquet(f, rng):
    """An event: a head table or band at the front, an open dance floor before it, guest tables in rows round that, the
    bar and the buffet on the side walls."""
    front, clear = f.y[0], rng.uniform(0.24, 0.34) * f.deep
    k = rng.random()
    if k < 0.4:
        w, deep = f.wide * rng.uniform(0.4, 0.6), rng.uniform(1.8, 2.6)
        up = stage(rng, w, deep)
        f.drop(up, f.mid[0], front + 0.1 + deep / 2, 180.0, force=True)
        f.out.put(dj_table(rng), (f.mid[0], front + 0.9), 180.0, up.size()[2])
    elif k < 0.75:  # a head table: seats on the wall side only
        w = min(rng.uniform(2.4, 5.0), f.wide - 3)
        at = (f.mid[0], front + 1.5, 180.0)
        if f.drop(table(rng, w=w, d=0.76, round_=False, cloth=True, laid="meal"), *at):
            same = f.make(dining_chair)
            for u in np.arange(-w / 2 + 0.35, w / 2 - 0.2, 0.62):
                f.drop(same, *_by(at, u, 0.6), at[2] + rng.normal(0, 5), force=True)
    else:
        f.drop(dj_table(rng), f.mid[0], front + 0.7, 180.0)
    f.taken.append((f.mid[0] - 0.24 * f.wide, f.mid[0] + 0.24 * f.wide, front, front + clear))
    if rng.random() < 0.7:
        _bar_and_stools(f, rng, [str(any_of(rng, "w", "e"))], rng.uniform(2.4, 4.0))
    for _ in range(int(rng.integers(0, 3))):  # buffet, gifts, cake
        f.back(table(rng, w=1.83, d=0.76, round_=False, cloth=True, laid=any_of(rng, "bits", "meal")), "we")
    if f.wide > 9 and rng.random() < 0.35:  # columns, which are the building's
        colour, r = WHITE, rng.uniform(0.12, 0.25)
        for s in (-1, 1):
            for y in np.arange(front + 2.5, f.y[1] - 1.5, 4.0):
                f.drop(Piece().cylinder(0, 0, 0, f.height, r, colour, "wall"), f.mid[0] + s * f.wide * 0.3, y)
    seat = f.make(any_of(rng, folding_chair, folding_chair, dining_chair))
    looks = rng.integers(1 << 30, size=2)  # the cloths: two colours at most
    round_, cloth = rng.random() < 0.65, rng.random() < 0.85
    w = any_of(rng, 1.52, 1.83) if round_ else any_of(rng, 1.83, 2.44)
    d, n = (w, int(rng.integers(8, 11))) if round_ else (0.76, 2 * int(w / 0.6))
    for x, y in f.grid(w + rng.uniform(1.35, 1.7), d + rng.uniform(1.45, 1.8), 0.95 + d / 2, y0=front + clear - 0.6):
        top = table(np.random.default_rng(int(rng.choice(looks))), w=w, d=d, round_=round_, cloth=cloth, laid="meal", seats=n)  # fmt: skip
        if f.drop(top, x, y, 0.0, pad=0.5):
            f.seat_round(x, y, 0.0, w, d, round_, n, lambda r: seat)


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
    radius = any_of(rng, None, rng.uniform(1.0, 2.5) * depth)  # of the front row's curve
    fan = (
        math.radians(rng.uniform(6, 14)) if radius and width > 10 and rng.random() < 0.5 else 0.0
    )  # straight rows, blocks turned
    front, step = f.y[0] + f.front + 1.6 + n * pitch / 2 * math.sin(fan), 0
    for y in np.arange(front, f.y[1] - (1.6 + deep / 2 if rise else 1.5), deep):
        if y > f.y[0] + 0.9 * depth:
            break
        z = rise * step
        step += 1
        if rise and z:
            tier = Piece().box(-width / 2 + 0.08, width / 2 - 0.08, -deep / 2, f.y[1] - y - 1.6, 0, z, f.floor, "floor")
            f.out.put(tier, (centre, y))
            f.steps.append((f.x[0], f.x[1], y - deep / 2, f.y[1] - 1.6, z))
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
    colour, look = cloth_colour(rng), int(rng.integers(1 << 30))  # every row alike
    if rng.random() < 0.6:
        w, d = (f.x[1] - f.x[0]) * rng.uniform(0.6, 0.95), rng.uniform(1.2, 2.5)
        f.drop(stage(rng, w, d), (f.x[0] + f.x[1]) / 2, f.y[0] + 0.1 + d / 2, 180.0, force=True)
        f.front = d
    if rng.random() < 0.6:  # drapes across the front
        w = f.x[1] - f.x[0] - 0.4
        f.drop(curtain(rng, w, 0.02, rng.uniform(2.3, 2.9)), (f.x[0] + f.x[1]) / 2, f.y[0] + 0.3, force=True,
               walk_round=False)  # fmt: skip
    rise = rng.uniform(0.1, 0.35) if rng.random() < 0.4 else 0.0
    _rows(
        f, rng, lambda n: theatre_row(np.random.default_rng(look), n, colour), 0.54, 5.0, rng.uniform(0.85, 1.0), rise
    )


def _chapel(f, rng):
    """Seats facing one end, as for a service, a ceremony or a talk: pews, or loose chairs."""
    look = int(rng.integers(1 << 30))  # every pew alike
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
        colour, thick = any_of(rng, WHITE, cloth_colour(rng)), rng.uniform(0.15, 0.35)
        for y in np.arange(f.y[0] + 3, f.y[1] - 1, rng.uniform(2.5, 4.0)):
            for s in (-1, 1):
                f.drop(Piece().cylinder(0, 0, 0, f.height, thick, colour, "wall"), mid + s * (wide / 2 - 0.9), y)
    if rng.random() < 0.6:
        _rows(
            f,
            rng,
            lambda n: pew(np.random.default_rng(look), n * 0.5),
            0.5,
            rng.uniform(2.0, 4.5),
            rng.uniform(0.85, 1.0),
        )
        return
    same = f.make(any_of(rng, folding_chair, folding_chair, dining_chair))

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
    """Two sofas across a low table, or round booths in the corners."""
    if rng.random() < 0.5:
        for _ in range(3):
            f.back(round_booth(rng), where="corner", gap=0.05)
    pair, low = f.make(sofa), f.make(coffee_table)
    reach = low.size()[1] + 0.45 + pair.size()[1]
    for x, y in f.grid(2 * pair.size()[0] + 1.3, 2 * reach + 2.2, 1.6):
        if f.drop(low, x, y, pad=0.0):
            f.rug(x, y, 0, 2.4, 2.0)
            f.drop(pair, x, y + reach, 0.0, pad=0)
            f.drop(pair, x, y - reach, 180.0, pad=0)
    f.back(wall_bench(rng, rng.uniform(1.8, 3.0)), gap=0.0)


def _bar(f, rng):
    """A pub: the bar with its stools down one wall, booths down another, high tops in rows between them."""
    if f.deep > 7 and f.wide > 6 and rng.random() < 0.3 and not any(k != "wall" for k, *_ in f.sides["n"]):
        _platform(f, rng)
    long = max(f.wide, f.deep)
    walls = [f.best_wall(), *(str(s) for s in rng.permutation(list("snwe")))]
    side = _bar_and_stools(f, rng, walls, long * rng.uniform(0.45, 0.7))
    for s in rng.permutation(list("snwe"))[: int(rng.integers(1, 3))]:
        if s != side:
            _booths(f, rng, str(s), 5)
    if rng.random() < 0.5:
        _small_tables(f, rng, high=True)
    _small_tables(f, rng)


def _island_bar(f, rng):
    """A bar guests sit all round in the middle of the room, a bench or booths along the walls, tables between."""
    for pad in (0.9, 0.5, 0.3, 0.1):  # a smaller one if the first does not fit
        if f.drop(island_bar(rng), *f.mid, any_of(rng, 0.0, 90.0), pad=pad):
            break
    walls = [str(s) for s in rng.permutation(list("snwe"))]
    _booths(f, rng, walls[0], 5)
    f.back(wall_bench(rng, rng.uniform(3.0, 5.5)), walls[1:], "middle", gap=0.0)
    _small_tables(f, rng, high=rng.random() < 0.5)


def _games(f, rng):
    """Pool tables side by side with room to play, high tops round the edge."""
    one = pool_table(rng)
    hw, hd, _ = one.size()
    turn = 90.0 if f.wide > f.deep else 0.0
    ex, ey = (hd, hw) if turn else (hw, hd)
    for x, y in f.grid(2 * ex + 1.7, 2 * ey + 1.9, 1.3 + min(ex, ey)):
        f.drop(one, x, y, turn, pad=0.7)
    _some(f, rng, (barrel, 0.5), (barrel, 0.4), (shelves, 0.2))
    for _ in range(int(rng.integers(1, 4))):
        got = f.anywhere(high_top(rng), pad=0.35)
        if got:
            f.seat_round(*got, 0.7, 0.7, True, 2, lambda r: stool(r, 0.76))


def _club(f, rng):
    """A stage at one end with the DJ or band gear on it, an open dance floor, the bar on one side, seats on the other."""
    w, deep = f.wide * rng.uniform(0.45, 0.8), rng.uniform(2.0, 3.2)
    up = stage(rng, w, deep)
    f.drop(up, f.mid[0], f.y[0] + 0.1 + deep / 2, 180.0, force=True)
    f.out.put(dj_table(rng) if rng.random() < 0.7 else piano(rng), (f.mid[0], f.y[0] + 1.1), 180.0, up.size()[2])
    for s in (-1, 1):  # loudspeakers either side of it
        x = f.mid[0] + s * min(w / 2 + 0.5, f.wide / 2 - 0.5)
        f.drop(Piece().box(-0.3, 0.3, -0.3, 0.3, 0, rng.uniform(1.2, 2.0), BLACK, "furniture"), x, f.y[0] + 0.6, 180.0)
    floor = f.y[0] + deep + rng.uniform(0.3, 0.42) * f.deep
    f.taken.append((f.mid[0] - 0.3 * f.wide, f.mid[0] + 0.3 * f.wide, f.y[0], floor))
    sides = ["w", "e"] if rng.random() < 0.5 else ["e", "w"]
    side = _bar_and_stools(f, rng, sides, f.deep * rng.uniform(0.35, 0.55))
    for s in sides:
        if s != side:
            _booths(f, rng, s, 6)
    _small_tables(f, rng, high=rng.random() < 0.6, y0=floor, edge=1.1)


def _diner(f, rng):
    """Booths down one wall, a bench with tables down another, tables in rows over the rest."""
    walls = [str(s) for s in rng.permutation(list("snwe"))]
    _booths(f, rng, walls[0])
    f.back(wall_bench(rng, rng.uniform(3.0, 5.5)), walls[1:], "middle", gap=0.0) if rng.random() < 0.7 else None
    if rng.random() < 0.3:
        _bar_and_stools(f, rng, walls[1:], rng.uniform(2.2, 4.0))
    _small_tables(f, rng)


def _foyer(f, rng):
    """Mostly open floor: seats and a table along the walls, plants, coats."""
    seat = f.make(any_of(rng, sofa, armchair))
    for _ in range(int(rng.integers(1, 4))):
        f.back(seat)
    f.back(table(rng, w=1.83, d=0.76, round_=False, cloth=rng.random() < 0.5, laid="work"))
    _some(f, rng, (coat_rack, 0.6), (floor_clutter, 0.6), (shelves, 0.3), (drawers, 0.3))
    if min(f.wide, f.deep) > 3.4 and rng.random() < 0.5:
        _small_tables(f, rng, high=True, most=4)


def _restroom(f, rng):
    """Stalls along one wall, basins in a row on another."""
    f.back(stalls(rng, max(1, int(rng.integers(1, 4)))), gap=0.0, where="corner", tries=20)
    one = vanity(rng)
    got = f.back(one, gap=0.0, where="any")
    if got:
        for s in (-1, 1):
            f.drop(one, *_by(got, s * (2 * one.size()[0] + 0.05), 0), got[2], pad=0.0)


def _works_kitchen(f, rng):
    """The cook line on the long wall, a steel bench along the middle, fridges and shelves round the rest."""
    f.back(cook_line(rng), [f.best_wall(tall=False), *"snwe"], "middle", gap=0.0)
    f.drop(steel_bench(rng), *f.mid, 0.0 if f.wide > f.deep else 90.0, pad=0.3)
    for maker in (fridge, fridge, steel_bench, shelves, steel_bench):
        f.back(maker(rng), where="corner", gap=0.02)


# (fills the room, its smallest and largest side when made alone); floor_plans.PLANS says what goes with what
USES = {
    "bedroom": (_bedroom, (2.8, 5.0)), "living": (_living, (3.4, 7.0)), "dining": (_dining, (3.0, 6.0)),
    "kitchen": (_kitchen, (2.6, 5.5)), "bathroom": (_bathroom, (2.1, 3.4)), "laundry": (_laundry, (2.0, 3.6)),
    "hall": (_hall, (1.8, 4.0)), "den": (_den, (2.5, 4.0)), "stairs": (_stair_hall, (2.4, 4.5)),
    "office": (_office, (4.5, 9.0)), "meeting": (_meeting, (3.6, 7.0)), "banquet": (_banquet, (8.0, 13.0)),
    "theatre": (_theatre, (6.0, 13.0)), "chapel": (_chapel, (6.0, 13.0)), "store": (_store, (2.4, 5.0)),
    "bar": (_bar, (6.5, 13.0)), "island bar": (_island_bar, (7.0, 11.0)), "games": (_games, (5.0, 8.0)),
    "club": (_club, (8.0, 13.0)), "lounge": (_lounge, (4.0, 7.0)), "foyer": (_foyer, (3.5, 8.0)),
    "diner": (_diner, (5.0, 11.0)), "restroom": (_restroom, (2.8, 5.0)), "works kitchen": (_works_kitchen, (3.2, 6.5)),
}  # fmt: skip
