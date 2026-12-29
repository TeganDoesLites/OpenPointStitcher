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

import handheld
import layout_scan
import numpy as np
import open3d as o3d
import phone_scanner
from home_furniture import curtain
from room_fillers import USES, Catalogue, Floor, Room
from room_shapes import BLACK, LABELS, STEEL, WHITE, Piece, any_of, cloth_colour, wood_colour
from venue_furniture import (
    beams,
    blind,
    chandelier,
    coat_rack,
    door_leaf,
    fireplace,
    floor_clutter,
    half_wall,
    stairs,
    truss,
)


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
            "floor": any_of(rng, wood_colour(rng), wood_colour(rng), cloth_colour(rng)),
            "floor_finish": any_of(rng, "planks", "planks", "tiles", "carpet", "concrete", "plain"),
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
            wants = [any_of(rng, "window", "window", "door", "none", "none") for _ in range(3)]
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
                z0 = any_of(rng, rng.uniform(0.5, 1.1), 0.12)
                z1 = min(height - 0.25, rng.uniform(1.9, 2.4))
                wall["openings"].append({"at": [s, s + span], "z": [z0, z1]})
                windows.append(tuple(mid))
                _dress(furniture, rng, mid, turn, span, z0, z1, height)
            s += span + rng.uniform(0.35, 1.5)
    for r, k in zip(rooms, kinds):
        x = (r["x"][0], r["x"][1])
        near = [q for q in windows if x[0] - 0.1 <= q[0] <= x[1] + 0.1]
        floor = Floor(x, (0.0, depth), doors, near, furniture, boxes, rng, catalogue, height, r["floor"])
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
    k = any_of(rng, "curtains", "curtains", "upright", "level", "level", "none")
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
        out.tube((*a, top + 0.02), (*b, top + 0.02), 0.013, any_of(rng, BLACK, STEEL, WHITE), "curtain")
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
        self.v, self.f = v, f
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
    preset = dict(any_of(rng, {}, {}, *handheld.PRESETS.values()))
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
