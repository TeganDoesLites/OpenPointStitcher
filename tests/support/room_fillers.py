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
from room_shapes import WHITE, Piece, any_of, cloth_colour
from venue_furniture import (
    altar,
    bar,
    barrel,
    booth,
    cook_line,
    dj_table,
    floor_clutter,
    island_bar,
    lectern,
    piano,
    pool_table,
    railing,
    round_booth,
    stage,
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


class Floor:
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
        for u, v, face in round_seats(n, w, d, round_, self.rng.uniform(0.05, 0.3), ends):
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
    _tables(f, rng, 1, dining_chair, laid=any_of(rng, "meal", "bits", None))
    for maker in (cupboard, drawers, shelves):
        if rng.random() < 0.4:
            f.against_wall(f.make(maker))


def _kitchen(f, rng):
    long = max(f.x[1] - f.x[0], f.y[1] - f.y[0]) - 0.4
    f.against_wall(kitchen_run(rng, min(long, rng.uniform(2.2, 4.5))), tries=80, gap=0.0, over_windows=True)
    if rng.random() < 0.4:
        f.against_wall(kitchen_run(rng, rng.uniform(1.2, 2.2)), tries=30, gap=0.0)
    if rng.random() < 0.6:
        got = f.anywhere(island(rng), turn=any_of(rng, 0.0, 90.0), pad=0.6)
        if got:
            same = stool(rng, 0.65)
            a = math.radians(got[2])
            for u in np.arange(-0.6, 0.7, 0.6):
                v = 0.75
                at = (got[0] + math.cos(a) * u - math.sin(a) * v, got[1] + math.sin(a) * u + math.cos(a) * v)
                f.drop(same, *at, rng.uniform(0, 90), force=True)
    else:
        _tables(f, rng, 1, dining_chair, laid=any_of(rng, "meal", "bits"))


def _bathroom(f, rng):
    f.against_wall(tub(rng), tries=40, gap=0.0, corner=True)
    f.against_wall(vanity(rng), tries=40, gap=0.0)
    f.against_wall(toilet(rng), tries=40, gap=0.0)


def _laundry(f, rng):
    for _ in range(2):
        f.against_wall(washer(rng), tries=40, gap=0.05)
    f.against_wall(f.make(any_of(rng, cupboard, shelves)))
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
        colour, r = any_of(rng, WHITE, cloth_colour(rng)), rng.uniform(0.1, 0.25)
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
        f.against_wall(table(rng, w=1.83, d=0.76, round_=False, cloth=True, laid=any_of(rng, "bits", "meal")))
    seat, rounds, cloth = any_of(rng, folding_chair, folding_chair, dining_chair), rng.random(), rng.random() < 0.8
    for _ in range(max(1, int(width * depth / 12))):
        round_ = rng.random() < rounds
        w = any_of(rng, 1.52, 1.83) if round_ else any_of(rng, 1.83, 2.44, 3.66)  # the last: two pushed together
        d = w if round_ else 0.76
        n = int(rng.integers(8, 11)) if round_ else 2 * int(w / 0.6)
        got = f.anywhere(table(rng, w=w, d=d, round_=round_, cloth=cloth, laid="meal", seats=n), tries=40,
                         turn=0.0 if round_ else any_of(rng, 0.0, 90.0), pad=0.65)  # fmt: skip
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
    radius = any_of(rng, None, rng.uniform(1.0, 2.5) * depth)  # of the front row's curve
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
    colour = cloth_colour(rng)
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
        colour, thick = any_of(rng, WHITE, cloth_colour(rng)), rng.uniform(0.15, 0.35)
        for y in np.arange(f.y[0] + 3, f.y[1] - 1, rng.uniform(2.5, 4.0)):
            for s in (-1, 1):
                f.drop(Piece().cylinder(0, 0, 0, f.height, thick, colour, "wall"), mid + s * (wide / 2 - 0.9), y)
    if rng.random() < 0.6:
        _rows(f, rng, lambda n: pew(rng, n * 0.5), 0.5, rng.uniform(2.0, 4.5), rng.uniform(0.85, 1.0))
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
        f.anywhere(island_bar(rng), tries=60, turn=any_of(rng, 0.0, 90.0), pad=0.6)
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
            f.anywhere(maker(rng), turn=any_of(rng, 0.0, 90.0), pad=0.6)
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
        top = table(rng, w=w, d=w, round_=round_, laid=any_of(rng, "meal", "bits"))
        got = f.anywhere(top, turn=any_of(rng, 0.0, 45.0), pad=0.55)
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
    f.anywhere(steel_bench(rng), turn=any_of(rng, 0.0, 90.0), pad=0.6)


def _store(f, rng):
    for _ in range(int(rng.integers(2, 6))):
        f.against_wall(f.make(any_of(rng, shelves, cupboard)))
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
