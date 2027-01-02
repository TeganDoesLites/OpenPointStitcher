"""Made-up furnished rooms (floor_plans, room_fillers) scanned by the handheld capture, every point labelled with what was put there: training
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
import surface_finish
from floor_plans import furnish  # noqa: F401  (part of this module's face)
from room_fillers import Room
from room_shapes import LABELS, Piece, any_of

# ---- scanning ----


class MeshScene(handheld._Scene):
    """A room for handheld.capture as one triangle mesh, cast with Open3D: thousands of triangles cost no more than a
    few. Surface numbers are triangle numbers; the shell's triangles come first and remember their _Surface."""

    def __init__(self, surfaces, furniture: Piece, finishes=None, lamps=None):
        """finishes: {(label, colour): name} for the shell, as surface_finish.FINISHES; None leaves every surface
        plain and evenly lit. lamps: where the light comes from (n x 3)."""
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
        self.v, self.f, self.lamps = v, f, lamps
        self.finish = self.seed = None
        if finishes is not None:
            self.finish, self.seed = _finishes(self.label, self.colour, finishes)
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
        if self.finish is not None:
            k = np.maximum(si, 0)
            out *= surface_finish.shade(np, true, self.n[k], self.finish[k], self.seed[k])
            out *= surface_finish.light(np, true, self.n[k], self.lamps)
        return out


def _finishes(label, colour, known):
    """(finish, seed) of each triangle: what is known of the shell's surfaces, else what such a thing is made of."""
    both = np.column_stack([label, np.rint(colour * 255)]).astype(np.int64)
    kinds, of = np.unique(both, axis=0, return_inverse=True)
    known = {(k, *np.rint(np.asarray(c, float) * 255).astype(int).tolist()): v for (k, c), v in known.items()}
    finish, seed = [], []
    for k, *c in kinds.tolist():
        chance, number = surface_finish.hashed(np.array(c) / 255)
        name = known.get((LABELS[k], *c)) or surface_finish.finish_of(LABELS[k], np.array(c) / 255, chance)
        finish.append(surface_finish.FINISHES.index(name))
        seed.append(number)
    return np.array(finish, np.uint8)[of.ravel()], np.array(seed, np.int16)[of.ravel()]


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
    finishes = {}
    for r in room.layout["rooms"]:
        finishes["floor", tuple(r.get("floor", ()))] = r.get("finish", "plain")
        finishes["wall", tuple(r.get("wall", ()))] = r.get("wall_finish", "plain")
    shell = layout_scan.build(room.layout, detail=True, detail_seed=seed)["surfaces"]
    if not len(room.lamps):
        return MeshScene(shell, room.furniture)
    return MeshScene(shell, room.furniture, finishes, room.lamps)


DRIFT = ("angle_walk_deg_per_sqrt_s", "gyro_scale_sd", "tilt_sd_deg", "scale_sd", "position_walk_m_per_sqrt_s",
         "height_walk_m_per_sqrt_s", "jump_per_s", "gyro_bias_deg_s")  # fmt: skip


def scan_room(room: Room, rng, which: int = 0, **settings) -> dict:
    """One handheld scan of the which-th room: raw (points in the phone's own frame), colours (0..1), label (index
    into LABELS), level_rotation and floor_z (as a project's placement keeps them, with the error levelling leaves).
    The phone and the person holding it differ from scan to scan; settings pin any handheld.Handheld field."""
    preset = dict(any_of(rng, {}, {}, *handheld.PRESETS.values()))
    varied = {
        "frame_hz": rng.uniform(6.0, 12.0), "patchy_share": rng.uniform(0.1, 0.5), "texture": rng.uniform(0.01, 0.035),
        "eye_height_m": (rng.uniform(1.0, 1.25), rng.uniform(1.4, 1.65)), "flat_keep": rng.uniform(0.25, 0.6),
    }  # fmt: skip
    # Real phone scans of rooms drift far less than handheld's defaults: with these, walls, floors and ceilings are as
    # fuzzy as in 18 real scans (11, 9 and 7 mm off the local plane in the middle case).
    steady = math.exp(rng.uniform(math.log(0.08), math.log(0.4)))
    for name in DRIFT:
        varied[name] = steady * preset.pop(name, getattr(handheld.Handheld, name))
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
        "colours": np.clip(got["colours"] * surface_finish.warm(rng), 0, 1),
        "label": got["label"],
        "level_rotation": np.eye(3),
        "floor_z": float(-start[2] + rng.normal(0, 0.01)),
    }
