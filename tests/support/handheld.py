"""A handheld phone scan as it happens: a person walks a short route holding the phone, points it around, waves it in
small circles, pauses and spins; each depth frame sees only what is inside the camera's view and range from that pose
at that moment, nearest surface first; and the phone places what it saw with its own dead-reckoned pose, which wanders.

Opt in through layout_scan.write(handheld=...) or a layout's "handheld" entry. Without it nothing here runs and every
older generated scan stays byte for byte the same.

Sensor figures (Handheld defaults) and where they come from are in the field comments. Three scan kinds, as a phone is
used in a room: "corner" (stand off one corner and sweep both walls), "corner_to_corner" (walk along one wall from
corner to corner, facing it) and "room" (spin on the spot, then walk round the room). plan_scans() mixes them."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

SCAN_KINDS = ("corner", "corner_to_corner", "room")
LABELS = ("none", "wall", "floor", "ceiling", "furniture", "cabinet", "hanging", "window", "door", "stray")


@dataclass
class Handheld:
    # Sensor. Range: Apple and Vectorworks both say up to 5 m. Field of view: Apple publishes none for the LiDAR; the
    # depth map is registered to the main camera image (Apple, WWDC 2020 "Explore ARKit 4"), so this is the 24 mm
    # equivalent main camera of an iPhone 16 Pro Max on a 4:3 frame, held upright: an estimate, not an Apple figure.
    range_m: float = 5.0
    max_range_m: float = 12.0  # real Nomad files hold sparse points this far out (measured)
    fov_deg: tuple = (56.8, 71.6)  # across, up (portrait)
    grid: tuple = (20, 26)  # depth pixels kept per frame, across and up: the column pattern of real Nomad files
    frame_hz: float = 12.0  # frames kept per second (ARKit makes 60); sets the point count
    # The operator.
    walk_speed_m_s: float = 0.25
    pause_per_m: float = 0.25  # chance per metre walked of a 1-4 s stop
    eye_height_m: tuple = (1.15, 1.55)
    circle_m: tuple = (0.05, 0.12)  # the small circles Vectorworks asks for: radius of the hand's loop...
    circle_deg: tuple = (4.0, 9.0)  # ...the aim's wobble with it...
    circle_hz: tuple = (0.5, 1.0)  # ...and how fast
    spin_deg_s: tuple = (45.0, 100.0)
    spins: tuple = (1, 2)
    # Dead reckoning: what the phone believes minus the truth, built up frame by frame.
    gyro_bias_deg_s: float = 0.02  # heading bias at the start, sd
    bias_walk_deg_s_per_sqrt_s: float = 0.004
    angle_walk_deg_per_sqrt_s: float = 0.12
    gyro_scale_sd: float = 0.004  # heading error per radian turned: spins add it up, one way
    tilt_sd_deg: float = 0.25  # pitch and roll: gravity keeps them bounded
    tilt_tau_s: float = 6.0
    scale_sd: float = 0.01  # distance walked read a share too long or short
    position_walk_m_per_sqrt_s: float = 0.02
    height_walk_m_per_sqrt_s: float = 0.003
    jump_per_s: float = 0.01  # tracking jumps, steady pace...
    fast_turn_deg_s: float = 90.0  # ...times (1 + (turn rate / this)^2 * jump_fast_gain)
    jump_fast_gain: float = 3.0
    jump_m: tuple = (0.01, 0.08)
    jump_deg: tuple = (0.2, 1.5)
    correction_per_s: float = 0.015  # the tracker recognising somewhere it has been: error partly undone
    correction_share: tuple = (0.3, 0.8)
    # GPS: Apple's world tracking places points from the camera and motion sensors, not GPS. On: the position
    # estimate is pulled toward the scan's GPS fix error, as a GPS-aided tracker would be.
    gps_in_points: bool = False
    gps_pull_s: float = 20.0
    # Depth.
    noise_m: tuple = (0.002, 0.0015)  # sd along the ray: this, plus this times range squared
    flying_share: float = 0.35  # share of pixels whose neighbour is checked for a depth edge...
    flying_chance: float = 0.3  # ...and the chance a pixel on an edge reads between the two depths
    far_drop_m: float = 2.0  # confidence falls beyond this, to far_keep at range_m, then to none at max_range_m
    far_keep: float = 0.06
    grazing_cos: float = 0.25  # surfaces seen more edge-on than this drop out progressively
    dark_lum: float = 0.15
    dark_keep: float = 0.4
    patchy_share: float = 0.45  # share of surface area that rarely returns (gloss, glare, dark patches): same in every
    patchy_keep: float = 0.003  # scan, as the same shiny patch fails each time; sizes plausible, not measured
    glass_return: float = 0.3  # share of window pixels that give a point at all (sparse sky-blue speckle in real files)
    glass_beyond: float = 0.3  # of those, the share that come from outside, past the glass
    blur_deg_s: float = 150.0  # turning faster than this blurs: fewer points kept
    stray_share: float = 0.004
    exposure_walk: float = 0.03  # per-second colour drift of auto exposure
    texture: float = 0.06
    flat_keep: float = 0.5  # floors and ceilings keep at least this share of pixels at any range up to max_range_m
    tall_room_m: float = 3.5  # above this the operator looks up at the ceiling on purpose
    look_up_share: float = 0.6  # how often, in sweeps of a few seconds (real scans keep far more points up high)
    look_round_share: float = 0.3  # corner and wall scans: share of aims turned 60-180 degrees away, across the room
    drift_luck_sigma: float = 0.7  # each scan's drift scaled by a log-normal factor of this spread (median 1)
    seed_salt: int = field(default=0, repr=False)


# Settings matched to real Nomad scans with tools/sim_realism.py: "theatre" is sparser and noisier, with more
# far-off specks and drift; "office" sits between that and a small flat.
PRESETS = {
    "theatre": {
        "noise_m": (0.003, 0.0025),
        "stray_share": 0.01,
        "far_keep": 0.3,
        "far_drop_m": 3.5,
        "position_walk_m_per_sqrt_s": 0.025,
    },
    "office": {"noise_m": (0.0025, 0.002), "stray_share": 0.007, "far_keep": 0.2, "far_drop_m": 3.0},
}


@dataclass
class Motion:
    """True camera poses, one per kept frame: time (s), position (n x 3), yaw, pitch, roll (radians)."""

    t: np.ndarray
    pos: np.ndarray
    yaw: np.ndarray
    pitch: np.ndarray
    roll: np.ndarray
    kind: str = ""


# ---- the operator ----


def _route(points, hh: Handheld, rng, dt: float):
    """Positions (n x 2) along a polyline at walking pace with pauses, one per frame, and how far along each is."""
    pts = np.asarray(points, float)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s_total = float(seg.sum())
    if s_total < 1e-6:
        return np.repeat(pts[:1], 2, axis=0)
    speed = hh.walk_speed_m_s * rng.uniform(0.8, 1.2)
    s, out = 0.0, []
    while s < s_total:
        out.append(s)
        s += speed * dt * rng.uniform(0.7, 1.3)
        if rng.random() < hh.pause_per_m * speed * dt:
            out += [s] * int(rng.uniform(1.0, 4.0) / dt)
    out.append(s_total)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    s = np.asarray(out)
    return np.column_stack([np.interp(s, cum, pts[:, 0]), np.interp(s, cum, pts[:, 1])])


def _smooth(a: np.ndarray, n: int) -> np.ndarray:
    if n < 2 or len(a) < 3:
        return a
    k = np.ones(n) / n
    pad = np.concatenate([np.repeat(a[:1], n), a, np.repeat(a[-1:], n)])
    return np.convolve(pad, k, mode="same")[n:-n]


def _finish(xy, yaw, hh: Handheld, rng, dt: float, kind: str, pitch_mid=-0.05) -> Motion:
    """Adds what every handheld scan has: aim sweeping up and down, the hand's small circles, a wandering hand
    height, a little roll, and smoothed turns."""
    n = len(xy)
    t = np.arange(n) * dt
    yaw = _smooth(np.unwrap(yaw), max(1, int(0.4 / dt)))
    pitch = pitch_mid + _glances(n, dt, rng, math.radians(rng.uniform(8, 18)), (-0.8, 0.6))
    f, a = rng.uniform(*hh.circle_hz), math.radians(rng.uniform(*hh.circle_deg))
    ph = 2 * np.pi * f * t + rng.uniform(0, 6.3)
    yaw = yaw + a * np.cos(ph)
    pitch = pitch + a * np.sin(ph)
    r = rng.uniform(*hh.circle_m)
    right = np.column_stack([np.sin(yaw), -np.cos(yaw)])
    xy = xy + right * (r * np.cos(ph))[:, None]
    lo, hi = hh.eye_height_m
    z = (lo + hi) / 2 + (hi - lo) / 2 * np.sin(2 * np.pi * t / rng.uniform(15, 30) + rng.uniform(0, 6.3))
    z = z + r * np.sin(ph) + 0.12 * np.sin(pitch)  # reaching up to aim high, down to aim low
    roll = math.radians(rng.uniform(2, 6)) * np.sin(2 * np.pi * t / rng.uniform(3, 7) + rng.uniform(0, 6.3))
    return Motion(t, np.column_stack([xy, z]), yaw, pitch, roll, kind)


def corner_motion(corner, into, hh: Handheld, rng, clear=None) -> Motion:
    """Stand 1.3-2.2 m off one corner, shuffle a little and sweep the two walls that meet there, glancing back across
    the room now and then."""
    dt = 1.0 / hh.frame_hz
    into = np.asarray(into, float) / np.linalg.norm(into)
    stand = np.asarray(corner, float) + into * rng.uniform(1.3, 2.2)
    n = int(rng.uniform(70.0, 140.0) / dt)
    shuffle = np.cumsum(rng.normal(0.0, 0.02, (n, 2)), axis=0)
    shuffle -= np.linspace(0, 1, n)[:, None] * shuffle[-1]  # wanders, comes back about where it started
    xy = stand + _smooth_cols(shuffle, int(1.0 / dt))
    if clear is not None:
        xy = clear(xy)
    base = math.atan2(-into[1], -into[0])
    yaw = base + _glances(
        n, dt, rng, math.radians(rng.uniform(25, 40)), away=hh.look_round_share, turn_deg_s=hh.spin_deg_s[1]
    )
    return _finish(xy, yaw, hh, rng, dt, "corner")


def corner_to_corner_motion(a, b, inward, hh: Handheld, rng, clear=None) -> Motion:
    """Walk along one wall from near corner a to near corner b, 1.2-2 m off it, facing it, sweeping either way and
    glancing back across the room now and then."""
    dt = 1.0 / hh.frame_hz
    a, b, inward = (np.asarray(v, float) for v in (a, b, inward))
    d = (b - a) / np.linalg.norm(b - a)
    off = inward * rng.uniform(1.2, 2.0)
    start, end = a + d * rng.uniform(0.5, 1.0) + off, b - d * rng.uniform(0.5, 1.0) + off
    xy = _route([start, end], hh, rng, dt)
    hold = int(rng.uniform(8.0, 15.0) / dt)  # a long look into each corner at either end
    xy = np.concatenate([np.repeat(xy[:1], hold, axis=0), xy, np.repeat(xy[-1:], hold, axis=0)])
    if clear is not None:
        xy = clear(xy)
    n = len(xy)
    face = math.atan2(-inward[1], -inward[0])
    yaw = face + _glances(
        n, dt, rng, math.radians(rng.uniform(20, 30)), away=hh.look_round_share, turn_deg_s=hh.spin_deg_s[1]
    )
    to_a, to_b = math.atan2(a[1] - xy[0, 1], a[0] - xy[0, 0]), math.atan2(b[1] - xy[-1, 1], b[0] - xy[-1, 0])
    yaw[:hold] = face + _wrap(to_a - face) * 0.8
    yaw[-hold:] = face + _wrap(to_b - face) * 0.8
    return _finish(xy, yaw, hh, rng, dt, "corner_to_corner")


def mid_loop(x0, x1, y0, y1, inset):
    return np.array([[x0 + inset, y0 + inset], [x1 - inset, y0 + inset], [x1 - inset, y1 - inset],
                     [x0 + inset, y1 - inset], [x0 + inset, y0 + inset]])  # fmt: skip


def room_motion(x, y, hh: Handheld, rng, clear=None) -> Motion:
    """Spin on the spot near the middle of the room once or twice, then walk round it facing the walls."""
    dt = 1.0 / hh.frame_hz
    (x0, x1), (y0, y1) = x, y
    centre = np.array([(x0 + x1) / 2, (y0 + y1) / 2]) + rng.normal(0, 0.3, 2)
    rate = math.radians(rng.uniform(*hh.spin_deg_s)) * rng.choice([-1, 1])
    turns = int(rng.integers(hh.spins[0], hh.spins[1] + 1))
    n_spin = int(2 * np.pi * turns / abs(rate) / dt)
    yaw0 = rng.uniform(-np.pi, np.pi)
    spin_yaw = yaw0 + rate * np.arange(n_spin) * dt
    spin_xy = np.repeat(centre[None, :], n_spin, axis=0)
    inset = min(rng.uniform(0.8, 1.4), (x1 - x0) / 3, (y1 - y0) / 3)
    loop = np.array([[x0 + inset, y0 + inset], [x1 - inset, y0 + inset], [x1 - inset, y1 - inset],
                     [x0 + inset, y1 - inset]])  # fmt: skip
    k = int(rng.integers(0, 4))
    loop = np.roll(loop, -k, axis=0)
    if rng.random() < 0.5:
        loop = loop[::-1]
    loop = np.concatenate([loop, loop[:1]])
    inner = min(inset + 1.5, (x1 - x0) / 2.5, (y1 - y0) / 2.5)
    if inner > inset + 0.5:  # a big room gets a second, tighter lap for the middle and the far walls
        loop = np.concatenate([loop, mid_loop(x0, x1, y0, y1, inner)[:: 1 if rng.random() < 0.5 else -1]])
    walk_xy = _route(np.concatenate([centre[None, :], loop]), hh, rng, dt)
    if clear is not None:
        walk_xy = clear(walk_xy)
    mid = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
    away = walk_xy - mid  # face the nearest wall: outward from the middle, toward the closer side
    nx = np.where(np.abs(away[:, 0]) / (x1 - x0) > np.abs(away[:, 1]) / (y1 - y0), np.sign(away[:, 0]), 0.0)
    ny = np.where(nx == 0, np.sign(away[:, 1]), 0.0)
    walk_yaw = np.arctan2(ny, nx)
    walk_yaw = walk_yaw + _glances(len(walk_yaw), dt, rng, math.radians(rng.uniform(20, 35)))
    walk_yaw = spin_yaw[-1] + _wrap(walk_yaw - spin_yaw[-1])
    xy = np.concatenate([spin_xy, walk_xy])
    yaw = np.concatenate([spin_yaw, walk_yaw])
    return _finish(xy, yaw, hh, rng, dt, "room", pitch_mid=0.0)


def _glances(n: int, dt: float, rng, spread: float, clip=None, away: float = 0.0, turn_deg_s: float = 100.0):
    """Where the phone is aimed, as an offset (radians) from straight ahead: held on one spot for 1.5-5 s, then
    moved quickly to the next, spots spread about this much (sd), so some parts get a long look and some none.
    away: share of spots turned 60-180 degrees off instead, either side, turning at most turn_deg_s."""
    out = np.zeros(n)
    i = 0
    while i < n:
        k = int(rng.uniform(1.5, 5.0) / dt)
        out[i : i + k] = rng.normal(0.0, spread)
        if away and rng.random() < away:
            out[i : i + k] = math.radians(rng.uniform(60.0, 180.0)) * rng.choice([-1, 1])
        i += k
    if away:
        step = math.radians(turn_deg_s) * dt
        for j in range(1, n):
            out[j] = out[j - 1] + min(max(out[j] - out[j - 1], -step), step)
    if clip is not None:
        out = np.clip(out, *clip)
    return _smooth(out, max(1, int(0.5 / dt)))


def _wrap(a):
    return (np.asarray(a) + np.pi) % (2 * np.pi) - np.pi


def _smooth_cols(a, n):
    return np.column_stack([_smooth(a[:, j], n) for j in range(a.shape[1])])


def clearance(boxes, margin: float = 0.35, max_z: float = 1.9):
    """(n x 2 positions) -> the same, each moved out of any furniture footprint it stands in: people walk round
    furniture. boxes: (cx, cy, hx, hy, turn_deg, z0, z1), as synthetic_apartment._blocker takes them."""
    feet = [b for b in boxes if b[5] < max_z and b[6] > 0.25]

    def clear(xy):
        xy = np.array(xy, float)
        for cx, cy, hx, hy, turn, _, _ in feet:
            c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            u = (xy[:, 0] - cx) * c + (xy[:, 1] - cy) * s
            v = -(xy[:, 0] - cx) * s + (xy[:, 1] - cy) * c
            ex, ey = hx + margin, hy + margin
            inside = (np.abs(u) < ex) & (np.abs(v) < ey)
            if not inside.any():
                continue
            push_u = (ex - np.abs(u)) < (ey - np.abs(v))
            u = np.where(inside & push_u, np.sign(u + 1e-9) * ex, u)
            v = np.where(inside & ~push_u, np.sign(v + 1e-9) * ey, v)
            xy[:, 0], xy[:, 1] = cx + u * c - v * s, cy + u * s + v * c
        return xy

    return clear


# ---- dead reckoning ----


def dead_reckoning(motion: Motion, hh: Handheld, rng, gps_err_xy=None, luck: float = 1.0) -> np.ndarray:
    """Per frame (n x 6): yaw, pitch, roll error (radians) and position error (metres) of the phone's own pose.
    Heading drifts with gyro bias, its random walk and a scale error on every turn; position drifts with a distance
    scale error, the heading error acting on each step, and a random walk; turning fast makes tracking jumps likelier;
    now and then the tracker recognises where it is and undoes part of the error. Zero at the first frame. luck
    scales heading and position error and the jump rate: one scan comes out clean, another badly off (drift_luck)."""
    n = len(motion.t)
    dt = float(motion.t[1] - motion.t[0]) if n > 1 else 1.0 / hh.frame_hz
    rad = math.radians
    yaw_rate = np.gradient(np.unwrap(motion.yaw), dt) if n > 1 else np.zeros(n)
    turn = np.sqrt(yaw_rate**2 + (np.gradient(motion.pitch, dt) if n > 1 else 0) ** 2)
    vel = np.gradient(motion.pos, dt, axis=0) if n > 1 else np.zeros((n, 3))
    bias = rng.normal(0.0, rad(hh.gyro_bias_deg_s))
    gscale = rng.normal(0.0, hh.gyro_scale_sd)
    dscale = rng.normal(0.0, hh.scale_sd)
    k_ou = math.exp(-dt / hh.tilt_tau_s)
    tilt_step = rad(hh.tilt_sd_deg) * math.sqrt(1 - k_ou**2)
    e = np.zeros((n, 6))
    cur = np.zeros(6)
    walk = np.array([hh.position_walk_m_per_sqrt_s] * 2 + [hh.height_walk_m_per_sqrt_s]) * math.sqrt(dt)
    for i in range(1, n):
        bias += rng.normal(0.0, rad(hh.bias_walk_deg_s_per_sqrt_s) * math.sqrt(dt))
        cur[0] += (bias + gscale * yaw_rate[i]) * dt + rng.normal(
            0.0, rad(hh.angle_walk_deg_per_sqrt_s) * math.sqrt(dt)
        )
        cur[1:3] = cur[1:3] * k_ou + rng.normal(0.0, tilt_step, 2)
        c, s = math.cos(cur[0]), math.sin(cur[0])
        v = vel[i]
        est = (1 + dscale) * np.array([c * v[0] - s * v[1], s * v[0] + c * v[1], v[2]])
        cur[3:] += (est - v) * dt + rng.normal(0.0, 1.0, 3) * walk
        if gps_err_xy is not None and hh.gps_in_points:
            cur[3:5] += (np.asarray(gps_err_xy) - cur[3:5]) * dt / hh.gps_pull_s
        rate = hh.jump_per_s * (1 + (math.degrees(turn[i]) / hh.fast_turn_deg_s) ** 2 * hh.jump_fast_gain)
        if rng.random() < rate * luck * dt:
            cur[0] += rad(rng.uniform(*hh.jump_deg)) * rng.choice([-1, 1])
            d = rng.normal(0.0, 1.0, 3)
            d[2] *= 0.3
            cur[3:] += d / np.linalg.norm(d) * rng.uniform(*hh.jump_m)
        if rng.random() < hh.correction_per_s * dt:
            share = rng.uniform(*hh.correction_share)
            cur[0] *= 1 - share
            cur[3:] *= 1 - share
        e[i] = cur
    e[:, [0, 3, 4, 5]] *= luck  # tilt is held by gravity, not luck
    return e


def place(p: np.ndarray, frame: np.ndarray, motion: Motion, err: np.ndarray) -> np.ndarray:
    """Points where the phone puts them: true points p (n x 3) seen at frame index frame (n,), moved by that
    frame's pose error, which turns them about the camera and shifts them with its position error."""
    e = err[frame]
    c = motion.pos[frame]
    rel = p - c
    cy, sy = np.cos(e[:, 0]), np.sin(e[:, 0])
    x = rel[:, 0] * cy - rel[:, 1] * sy
    y = rel[:, 0] * sy + rel[:, 1] * cy
    z = rel[:, 2]
    pitch, roll = e[:, 1], e[:, 2]  # small angles
    x, y, z = x + pitch * z, y - roll * z, z - pitch * x + roll * y
    return np.column_stack([x, y, z]) + c + e[:, 3:]


# ---- the depth camera ----


class _Scene:
    """Surfaces packed for ray casting."""

    def __init__(self, surfaces):
        self.surfaces = surfaces
        self.o = np.array([s.origin for s in surfaces], float)
        e1 = np.array([s.e1 for s in surfaces], float)
        e2 = np.array([s.e2 for s in surfaces], float)
        n = np.cross(e1, e2)
        self.n = n / np.linalg.norm(n, axis=1, keepdims=True)
        self.a1 = e1 / np.sum(e1 * e1, axis=1, keepdims=True)
        self.a2 = e2 / np.sum(e2 * e2, axis=1, keepdims=True)
        corners = np.stack([self.o, self.o + e1, self.o + e2, self.o + e1 + e2], axis=1)
        self.lo, self.hi = corners.min(axis=1), corners.max(axis=1)
        self.cut = np.array([getattr(s, "cut_corner_m", 0.0) for s in surfaces])
        self.holed = [i for i, s in enumerate(surfaces) if s.holes]
        self.glass = np.array([bool(getattr(s, "glass", False)) for s in surfaces])
        self.tri = np.array([bool(getattr(s, "tri", False)) for s in surfaces])
        self.label = np.array([LABELS.index(getattr(s, "label", "") or "none") for s in surfaces], np.int8)
        self.lum = np.array([np.mean(s.colour) for s in surfaces])

    def bow(self, si, ab, true, phone):
        """Bends each wall's points in true (changed in place) the same way in every scan (phone_scanner)."""
        import phone_scanner

        for g in np.unique(si[si >= 0]):
            sel = si == g
            true[sel] = phone_scanner.bow(self.surfaces[g], ab[sel], true[sel], phone)

    def paint(self, si, true):
        """The colour (n x 3) of points true on surfaces si; black where si is -1."""
        colours = np.zeros_like(true)
        for g in np.unique(si[si >= 0]):
            sel = si == g
            s = self.surfaces[g]
            colours[sel] = s.pattern(true[sel]) if s.pattern is not None else np.asarray(s.colour)
        return colours

    def near(self, c, reach):
        gap = np.linalg.norm(np.maximum(0, np.maximum(self.lo - c, c - self.hi)), axis=1)
        return np.flatnonzero(gap < reach)

    def cast(self, c, d, idx):
        """Nearest hit of rays d (r x 3, unit) from c among surfaces idx: (t, surface, a, b); t inf on a miss."""
        r = len(d)
        if len(idx) == 0:
            return np.full(r, np.inf), np.full(r, -1), np.zeros(r), np.zeros(r)
        n, o = self.n[idx], self.o[idx]
        den = d @ n.T
        num = np.sum((o - c) * n, axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            t = num[None, :] / den
        co = c - o
        a = np.sum(co * self.a1[idx], axis=1)[None, :] + t * (d @ self.a1[idx].T)
        b = np.sum(co * self.a2[idx], axis=1)[None, :] + t * (d @ self.a2[idx].T)
        ok = (t > 0.02) & (a >= 0) & (a <= 1) & (b >= 0) & (b <= 1)
        tri = self.tri[idx]
        if tri.any():
            ok &= ~(tri[None, :] & (a + b > 1))
        cut = self.cut[idx]
        if cut.any():
            q = c[None, None, :2] + t[..., None] * d[:, None, :2]
            ok &= ~((cut > 0)[None, :] & (q[..., 0] + q[..., 1] < cut[None, :]))
        if self.holed:
            pos = {g: j for j, g in enumerate(idx)}
            for g in self.holed:
                j = pos.get(g)
                if j is None:
                    continue
                for a0, a1, b0, b1 in self.surfaces[g].holes:
                    ok[:, j] &= ~((a[:, j] >= a0) & (a[:, j] <= a1) & (b[:, j] >= b0) & (b[:, j] <= b1))
        t = np.where(ok, t, np.inf)
        k = np.argmin(t, axis=1)
        rows = np.arange(r)
        tk = t[rows, k]
        hit = np.isfinite(tk)
        return tk, np.where(hit, idx[k], -1), np.where(hit, a[rows, k], 0.0), np.where(hit, b[rows, k], 0.0)


def _lattice(q: np.ndarray, cell: float, salt: int) -> np.ndarray:
    """Smooth value noise in 0..1: hashed random values on a cubic lattice, blended trilinearly."""
    g = q / cell
    i0 = np.floor(g).astype(np.int64)
    f = g - i0
    f = f * f * (3 - 2 * f)
    out = np.zeros(len(q))
    for corner in range(8):
        o = np.array([(corner >> k) & 1 for k in range(3)])
        h = ((i0 + o) * np.array([73856093, 19349663, 83492791])).sum(axis=1) ^ salt
        h = (h * 2654435761) & 0xFFFFFFFF
        w = np.prod(np.where(o, f, 1 - f), axis=1)
        out += w * (h / 2.0**32)
    return out


def _patchy(q: np.ndarray, share: float) -> np.ndarray:
    """Which world points (n x 3) sit in a patch that rarely returns: irregular 0.3-1.5 m blobs from two octaves of
    value noise, the same for every scan of a venue, covering about share of the area."""
    if share <= 0:
        return np.zeros(len(q), bool)
    f = 0.65 * _lattice(q, 1.1, 0x5EED) + 0.35 * _lattice(q, 0.4, 0xC0FFEE)
    return f > np.interp(1 - share, *_PATCHY_CDF)


_PATCHY_CDF = (lambda v: (np.linspace(0, 1, 101), np.quantile(v, np.linspace(0, 1, 101))))(
    0.65 * _lattice(np.random.default_rng(0).uniform(0, 50, (20000, 3)), 1.1, 0x5EED)
    + 0.35 * _lattice(np.random.default_rng(1).uniform(0, 50, (20000, 3)), 0.4, 0xC0FFEE)
)  # the field's own quantiles, so share is an area share


def _rays(yaw, pitch, roll, hh: Handheld, ax=None, au=None):
    """Unit ray directions (m x 3) of the kept pixel grid for one camera pose (pinhole)."""
    if ax is None:
        nx, nu = hh.grid
        fx, fu = (math.radians(v) / 2 for v in hh.fov_deg)
        ax, au = np.meshgrid(np.linspace(-1, 1, nx) * math.tan(fx), np.linspace(1, -1, nu) * math.tan(fu))
        ax, au = ax.T.ravel(), au.T.ravel()  # column by column, as real files store them
    f = np.array([math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), math.sin(pitch)])
    r0 = np.array([math.sin(yaw), -math.cos(yaw), 0.0])
    u0 = np.cross(r0, f)
    cr, sr = math.cos(roll), math.sin(roll)
    r, u = cr * r0 + sr * u0, -sr * r0 + cr * u0
    d = f[None, :] + ax[:, None] * r[None, :] + au[:, None] * u[None, :]
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def capture(surfaces, motion: Motion, hh: Handheld, rng, err=None, phone=None, exposure=1.0, labels=None):
    """Every kept depth pixel of every frame along the motion, as the phone records it. Returns a dict: points (where
    the phone put them), true (where the depth camera measured them, before any pose error: depth noise and edge
    mixing included), colours (0..1), frame, label (index into LABELS). surfaces: a list of _Surface, or a scene that
    answers as _Scene does (furnished_rooms.MeshScene)."""
    scene = surfaces if isinstance(surfaces, _Scene) else _Scene(surfaces)
    if err is None:
        err = np.zeros((len(motion.t), 6))
    n = len(motion.t)
    dt = float(motion.t[1] - motion.t[0]) if n > 1 else 1.0 / hh.frame_hz
    turn = np.degrees(np.abs(np.gradient(np.unwrap(motion.yaw), dt))) if n > 1 else np.zeros(n)
    expo = exposure * np.exp(np.cumsum(rng.normal(0.0, hh.exposure_walk * math.sqrt(dt), n)))
    nx, nu = hh.grid
    fx, fu = (math.radians(v) / 2 for v in hh.fov_deg)
    gx, gu = np.meshgrid(np.linspace(-1, 1, nx) * math.tan(fx), np.linspace(1, -1, nu) * math.tan(fu))
    gx, gu = gx.T.ravel(), gu.T.ravel()
    pix = 2 * math.tan(fu) / 192  # one pixel of the 256 x 192 depth map, along its long side
    lum = scene.lum
    out_p, out_f, out_s, out_ab, out_r, out_stray = [], [], [], [], [], []
    for i in range(n):
        c = motion.pos[i]
        d = _rays(motion.yaw[i], motion.pitch[i], motion.roll[i], hh, gx, gu)
        idx = scene.near(c, hh.max_range_m)
        t, si, a, b = scene.cast(c, d, idx)
        keep = np.isfinite(t) & (t < hh.max_range_m) & (si >= 0)
        on_glass = keep & scene.glass[np.maximum(si, 0)]
        if on_glass.any():  # glass: mostly nothing; some returns on the pane, some from beyond it
            back = on_glass & (rng.random(len(d)) < hh.glass_return)
            beyond = back & (rng.random(len(d)) < hh.glass_beyond)
            t = np.where(back, t + rng.normal(0.0, 0.015, len(d)), t)
            t = np.where(beyond, t + rng.uniform(0.3, 4.0, len(d)), t)
            keep &= ~on_glass | back
        # depth edges: a pixel between two depths reads somewhere between them
        m = keep & (rng.random(len(d)) < hh.flying_share)
        if m.any():
            jit = rng.normal(0.0, 1.0, (m.sum(), 2)) * pix
            d2 = _rays(motion.yaw[i], motion.pitch[i], motion.roll[i], hh, gx[m] + jit[:, 0], gu[m] + jit[:, 1])
            t2, s2, _, _ = scene.cast(c, d2, idx)
            edge = (
                np.isfinite(t2) & (np.abs(t2 - t[m]) > 0.05) & (s2 != si[m]) & (rng.random(m.sum()) < hh.flying_chance)
            )
            tm = t[m]
            tm[edge] = tm[edge] + rng.random(edge.sum()) * (t2[edge] - tm[edge])
            t[m] = tm
            keep &= t < hh.max_range_m
        # confidence: far, edge-on, dark and blurred pixels are dropped
        safe = np.maximum(si, 0)
        cos = np.abs(np.sum(d * scene.n[safe], axis=1))
        p_keep = np.clip(cos / max(hh.grazing_cos, 1e-9), 0.0, 1.0)
        far = np.clip((t - hh.far_drop_m) / max(hh.range_m - hh.far_drop_m, 1e-6), 0.0, 1.0)
        beyond = np.clip((t - hh.range_m) / max(hh.max_range_m - hh.range_m, 1e-6), 0.0, 1.0)
        p_keep *= (1 - far * (1 - hh.far_keep)) * (1 - beyond)
        p_keep *= np.where(lum[safe] < hh.dark_lum, hh.dark_keep, 1.0)
        if turn[i] > hh.blur_deg_s:
            p_keep *= hh.blur_deg_s / turn[i]
        flat = np.abs(scene.n[safe, 2]) > 0.7  # floors and ceilings read as continuous surfaces, without patches
        patch = _patchy(c + d * np.where(np.isfinite(t), t, 0.0)[:, None], hh.patchy_share) & ~flat
        p_keep *= np.where(patch, hh.patchy_keep, 1.0)
        p_keep = np.where(flat, np.maximum(p_keep, np.minimum(1.0, hh.flat_keep * (t < hh.max_range_m))), p_keep)
        keep &= rng.random(len(d)) < p_keep
        t = np.where(np.isfinite(t), t, 0.0)
        sd = hh.noise_m[0] + hh.noise_m[1] * np.minimum(t, hh.range_m) ** 2
        sd = sd * np.minimum(1.0 / np.sqrt(np.maximum(cos, 0.05)), 2.2)
        tn = t + rng.normal(0.0, 1.0, len(d)) * sd
        k = np.flatnonzero(keep)
        out_p.append(c + d[k] * tn[k, None])
        out_f.append(np.full(len(k), i, np.int32))
        out_s.append(si[k])
        out_ab.append(np.column_stack([a[k], b[k]]))
        out_r.append(d[k])
        out_stray.append(np.zeros(len(k), bool))
        ns = rng.binomial(len(d), hh.stray_share)
        if ns:  # specks in mid-air
            j = rng.integers(0, len(d), ns)
            depth = rng.uniform(0.15, 1.0, ns) * np.where(t[j] > 0, np.minimum(t[j], hh.range_m), hh.range_m)
            out_p.append(c + d[j] * depth[:, None])
            out_f.append(np.full(ns, i, np.int32))
            out_s.append(np.full(ns, -1))
            out_ab.append(np.zeros((ns, 2)))
            out_r.append(d[j])
            out_stray.append(np.ones(ns, bool))
    p = np.concatenate(out_p)
    frame = np.concatenate(out_f)
    si = np.concatenate(out_s)
    ab = np.concatenate(out_ab)
    stray = np.concatenate(out_stray)
    true = p.copy()
    if phone is not None:  # walls bow the same way in every scan (phone_scanner)
        scene.bow(si, ab, true, phone)
    colours = scene.paint(si, true)
    colours[stray] = rng.random((stray.sum(), 3)) * 0.5
    light = 0.8 + 0.2 * np.cos(true[:, 0] * 0.9) * np.cos(true[:, 1] * 0.7)
    colours = np.clip(colours * (expo[frame] * light)[:, None] + rng.normal(0.0, hh.texture, p.shape), 0.0, 1.0)
    label = np.where(stray, LABELS.index("stray"), scene.label[np.maximum(si, 0)]).astype(np.int8)
    return {
        "points": place(true, frame, motion, err),
        "true": true,
        "colours": colours,
        "frame": frame,
        "label": label,
    }


# ---- which scans a venue gets ----


def plan_scans(rooms, rng, boxes=(), big_m2: float = 30.0) -> list[dict]:
    """A realistic mix of the three kinds, room by room: every room gets a whole-room scan (spin, then a walk
    round); a big room also gets each wall corner to corner and a few corners on their own; a small one now and
    then a corner. rooms: [{name, x: [x0, x1], y: [y0, y1]}]. Returns [{name, kind, room, ...}] in walking order."""
    out = []
    for r in rooms:
        (x0, x1), (y0, y1) = r["x"], r["y"]
        area = (x1 - x0) * (y1 - y0)
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        jobs = [{"kind": "room"}]
        if area >= big_m2:
            for k in range(4):
                a, b = corners[k], corners[(k + 1) % 4]
                if math.dist(a, b) >= 3.0:
                    jobs.append({"kind": "corner_to_corner", "from": list(a), "to": list(b)})
            for k in rng.choice(4, size=int(rng.integers(2, 5)), replace=False):
                jobs.append({"kind": "corner", "corner": list(corners[k])})
        elif rng.random() < 0.5:
            jobs.append({"kind": "corner", "corner": list(corners[int(rng.integers(0, 4))])})
        order = [jobs[0]] + [jobs[j] for j in rng.permutation(len(jobs) - 1) + 1]
        for job in order:
            job["room"] = r["name"]
            out.append(job)
    for i, job in enumerate(out):
        what = {"room": "whole room", "corner": "corner", "corner_to_corner": "wall"}[job["kind"]]
        job["name"] = f"{i + 1:02d} {job['room']} {what}"
    return out


def motion_for(job: dict, rooms, hh: Handheld, rng, clear=None) -> Motion:
    """The operator's motion for one planned scan."""
    r = next(r for r in rooms if r["name"] == job["room"])
    m = _motion_for(job, r, hh, rng, clear if not r.get("z") else None)
    top = r.get("roof", {}).get("ridge", r.get("ceiling", 2.5))
    if top > hh.tall_room_m:  # under a high ceiling the operator stops now and then to sweep up over it
        n, dt = len(m.t), m.t[1] - m.t[0]
        want = rng.random(n) < hh.look_up_share * dt / 6.0
        bump = np.convolve(want.astype(float), np.hanning(max(3, int(6.0 / dt))), "same").clip(0, 1)
        m.pitch = m.pitch + bump * math.atan2(top - 1.4, 3.0) * rng.uniform(0.6, 1.0)
    m.pos[:, 2] += r.get("z", 0.0)  # a balcony or loft: its deck is the floor
    return m


def _motion_for(job, r, hh, rng, clear):
    (x0, x1), (y0, y1) = r["x"], r["y"]
    mid = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
    if job["kind"] == "room":
        return room_motion(r["x"], r["y"], hh, rng, clear)
    if job["kind"] == "corner":
        c = np.asarray(job["corner"], float)
        into = np.sign(mid - c)
        return corner_motion(c, into, hh, rng, clear)
    if job["kind"] == "corner_to_corner":
        a, b = np.asarray(job["from"], float), np.asarray(job["to"], float)
        d = (b - a) / np.linalg.norm(b - a)
        inward = np.array([-d[1], d[0]])
        if np.dot(mid - a, inward) < 0:
            inward = -inward
        return corner_to_corner_motion(a, b, inward, hh, rng, clear)
    raise ValueError(f"unknown scan kind {job['kind']!r}; known: {', '.join(SCAN_KINDS)}")
