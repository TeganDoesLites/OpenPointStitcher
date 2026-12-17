"""How a phone's LiDAR scan of a room differs from the room, for the generated scans (synthetic_venue,
synthetic_apartment) when they are meant to look like real ones: training data rather than QA.

Opt in by giving a walk a PhoneNoise (synthetic_venue._Walk.phone). Without one a walk scans exactly as before, so the
QA scans and the venue regression test do not change.

What it adds on top of the plain scanner's range noise, density falloff, edge smear and strays:

  pose drift       the phone's idea of where it is wanders as it walks: heading, position, pitch and roll each a
                   random walk over the distance walked, and a small scale error. A surface seen at two moments of
                   the walk lands twice, a little apart, by however far the pose wandered in between.
  relocalisation   now and then the tracker snaps: everything after the snap sits a few centimetres and a fraction of
                   a degree off what came before, so a wall seen before and after it is doubled.
  surfaces         walls bow a few millimetres; returns are noisier at grazing angles; dark surfaces return fewer
                   points; the depth map's smoothing leaves a low ripple that differs from one look to the next.
  height bend      ceilings read lower the farther they are from where the scan started, floors a little.
  GPS              each scan's GeoData fix: metres off, stretched along one direction, wandering one way over a
                   session, and snapped to a coarse grid, so neighbouring scans often share a fix.

The defaults are measured on a real, carefully aligned 11-scan flat (December 2026): leftover gravity tilt median
0.22 deg (largest 0.73), in no preferred direction; overlapping scans still wanting about 0.16 deg of turn and about
1 cm of shift between them, in no preferred direction; scale within about 0.1 %; ceilings 0.32 cm lower per metre
from the start, floors 0.09; GPS 3.2 m off at the median, 1.5:1 elongated, drifting about 0.4 m a scan, five
distinct fixes for eleven scans. Wall bow, ripple, dark dropout and the snaps are not measured: plausible sizes only.
tests/backend/quick/test_phone_scanner.py checks the generated statistics against the measured ones."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

METRES_PER_DEGREE = 111_320.0


@dataclass
class PhoneNoise:
    # Pose drift: random walks whose spread grows with the square root of the distance walked.
    heading_deg_per_sqrt_m: float = 0.05
    tilt_deg_per_sqrt_m: float = 0.012        # pitch and roll, each
    position_m_per_sqrt_m: float = 0.0014     # x and y, each
    height_m_per_sqrt_m: float = 0.0012
    scale_sd: float = 0.0011                  # the whole scan a fraction too big or small
    step_m: float = 0.1                       # random-walk step
    # Relocalisation snaps: chance per scan, and the size range of the jump.
    snap_chance: float = 0.2
    snap_m: tuple = (0.01, 0.04)
    snap_deg: tuple = (0.1, 0.4)
    # Surfaces.
    wall_bow_m: float = 0.004                 # largest bow at a wall's middle; each wall its own share of it
    grazing_noise: bool = True                # range noise grows as 1 / sqrt(cos incidence), up to 2.2 x
    dark_below: float = 0.15                  # surfaces darker than this (mean colour) return fewer points...
    dark_return: float = 0.45                 # ...this share of them
    ripple_m: float = 0.0015                  # depth-smoothing ripple, peak
    ripple_wavelength_m: tuple = (0.4, 1.5)
    # Height bend with horizontal distance from where the scan started.
    ceiling_bend_per_m: float = -0.0032
    floor_bend_per_m: float = -0.0009
    # Gravity: the scan's own frame tilted off level by a Rayleigh-sized angle (median 1.18 x this), any direction.
    level_tilt_deg: float = 0.19
    # GPS.
    gps_sd_m: tuple = (3.2, 2.1)              # along and across the session's long axis
    gps_trend_m: float = 0.4                  # per scan, one direction per session
    gps_grid_m: float = 4.8                   # indoor fixes snap to a coarse grid: few distinct fixes, ~5 m jumps
    gps_anchor: tuple = (10.0, 20.0)          # lat, lon of the venue's origin: made up, nowhere in particular


@dataclass
class Trajectory:
    """One walk's pose error, sampled along the distance walked. err columns: yaw, pitch, roll (radians), dx, dy, dz
    (metres): what the phone believes minus the truth."""
    start: np.ndarray
    waypoint_s: np.ndarray       # distance walked at each waypoint
    s: np.ndarray                # distance walked at each sample
    err: np.ndarray              # (len(s), 6)
    scale: float
    snap_s: float | None = None
    snap: np.ndarray = field(default_factory=lambda: np.zeros(6))

    def error_at(self, u: np.ndarray) -> np.ndarray:
        """Pose error (n x 6) at walk progress u (0 first waypoint, 1 last, linear in waypoint number as the scanner
        counts it)."""
        k = len(self.waypoint_s)
        s = np.interp(np.clip(u, 0, 1) * (k - 1), np.arange(k), self.waypoint_s)
        return np.column_stack([np.interp(s, self.s, self.err[:, j]) for j in range(6)])

    def place(self, p: np.ndarray, u: np.ndarray) -> np.ndarray:
        """Points where the phone puts them: true points p seen at walk progress u."""
        e = self.error_at(u)
        rel = (p - self.start) * self.scale
        c, s = np.cos(e[:, 0]), np.sin(e[:, 0])
        x, y = rel[:, 0] * c - rel[:, 1] * s, rel[:, 0] * s + rel[:, 1] * c
        z = rel[:, 2]
        pitch, roll = e[:, 1], e[:, 2]                       # small: first order is plenty below a degree
        x, y, z = x + pitch * z, y - roll * z, z - pitch * x + roll * y
        return np.column_stack([x, y, z]) + self.start + e[:, 3:]

    def end_error(self) -> np.ndarray:
        return self.err[-1]


def trajectory(walk, noise: PhoneNoise, rng) -> Trajectory:
    path = np.asarray(walk.path, float)
    seg = np.linalg.norm(np.diff(path, axis=0), axis=1)
    waypoint_s = np.concatenate([[0.0], np.cumsum(seg)])
    length = max(float(waypoint_s[-1]), noise.step_m)
    n = int(math.ceil(length / noise.step_m)) + 1
    s = np.linspace(0.0, length, n)
    ds = s[1] - s[0] if n > 1 else noise.step_m
    sd = np.array([math.radians(noise.heading_deg_per_sqrt_m), math.radians(noise.tilt_deg_per_sqrt_m),
                   math.radians(noise.tilt_deg_per_sqrt_m), noise.position_m_per_sqrt_m,
                   noise.position_m_per_sqrt_m, noise.height_m_per_sqrt_m]) * math.sqrt(ds)
    steps = rng.normal(0.0, 1.0, (n, 6)) * sd
    steps[0] = 0.0
    err = np.cumsum(steps, axis=0)     # heading and tilt errors act about the scan's start (place()), as a lever
    snap_s, snap = None, np.zeros(6)
    if rng.random() < noise.snap_chance and length > 2.0:
        snap_s = float(rng.uniform(0.25, 0.85) * length)
        ang = math.radians(rng.uniform(*noise.snap_deg)) * rng.choice([-1, 1])
        d = rng.normal(0.0, 1.0, 3)
        d[2] *= 0.3
        d *= rng.uniform(*noise.snap_m) / np.linalg.norm(d)
        snap = np.array([ang, 0.0, 0.0, *d])
        err[s >= snap_s] += snap
    scale = 1.0 + rng.normal(0.0, noise.scale_sd)
    return Trajectory(path[0].copy(), waypoint_s, s, err, scale, snap_s, snap)


def level_error(noise: PhoneNoise, rng) -> tuple[float, float]:
    """(pitch, roll) in degrees of a scan frame's gravity error: Rayleigh-sized, any direction."""
    tilt = noise.level_tilt_deg * math.sqrt(-2.0 * math.log(1.0 - rng.random()))
    az = rng.uniform(0.0, 2.0 * math.pi)
    return tilt * math.cos(az), tilt * math.sin(az)


# ---- surface effects, called by synthetic_venue._scan for walks with a PhoneNoise ----

def unit_normal(surface) -> np.ndarray:
    n = np.cross(surface.e1, surface.e2)
    return n / np.linalg.norm(n)


def bow(surface, ab: np.ndarray, p: np.ndarray, noise: PhoneNoise) -> np.ndarray:
    """Walls (vertical faces over a metre each way) bow out or in by up to wall_bow_m at the middle; the same wall bows
    the same way in every scan."""
    n = unit_normal(surface)
    if abs(n[2]) > 0.2 or min(np.linalg.norm(surface.e1), np.linalg.norm(surface.e2)) < 1.0 or not noise.wall_bow_m:
        return p
    key = float(np.dot(surface.origin, (12.9898, 78.233, 37.719)) + np.dot(surface.e1, (3.1, 1.7, 0.3)))
    share = 2.0 * (abs(math.sin(key) * 43758.5453) % 1.0) - 1.0
    return p + np.outer(np.sin(np.pi * ab[:, 0]) * np.sin(np.pi * ab[:, 1]) * share * noise.wall_bow_m, n)


def returns(base: np.ndarray, n: int, noise: PhoneNoise, rng) -> np.ndarray:
    """Which of n points on a surface of colour base (3 or n x 3) return at all: dark ones often do not."""
    lum = np.asarray(base, float).reshape(-1, 3).mean(axis=1)
    lum = np.broadcast_to(lum, (n,))
    return ~((lum < noise.dark_below) & (rng.random(n) > noise.dark_return))


def grazing_factor(surface, ray: np.ndarray, noise: PhoneNoise) -> np.ndarray:
    if not noise.grazing_noise:
        return np.ones(len(ray))
    cos = np.abs(ray @ unit_normal(surface))
    return np.minimum(1.0 / np.sqrt(np.maximum(cos, 0.05)), 2.2)


def ripple(surface, ab: np.ndarray, pick: np.ndarray, k: int, noise: PhoneNoise, rng) -> np.ndarray:
    """Offsets along the surface normal (n x 3): a low ripple, different from each capture position."""
    if not noise.ripple_m:
        return np.zeros((len(ab), 3))
    lam = rng.uniform(*noise.ripple_wavelength_m)
    phase = rng.uniform(0.0, 2.0 * np.pi, (k, 2))
    a = ab[:, 0] * np.linalg.norm(surface.e1) / lam
    b = ab[:, 1] * np.linalg.norm(surface.e2) / lam
    h = np.sin(2 * np.pi * a + phase[pick, 0]) * np.sin(2 * np.pi * b + phase[pick, 1]) * noise.ripple_m
    return np.outer(h, unit_normal(surface))


def height_bend(surface, p: np.ndarray, eye: np.ndarray, start: np.ndarray, noise: PhoneNoise) -> np.ndarray:
    """Horizontal faces: ceilings (above the phone) read lower with distance from the scan's start, floors a little."""
    if abs(unit_normal(surface)[2]) < 0.9:
        return p
    d = np.linalg.norm(p[:, :2] - start[:2], axis=1)
    slope = np.where(p[:, 2] > eye[:, 2], noise.ceiling_bend_per_m, noise.floor_bend_per_m)
    out = p.copy()
    out[:, 2] += slope * d
    return out


# ---- GPS ----

def gps_fixes(origins_xy: np.ndarray, noise: PhoneNoise, rng) -> tuple[list[tuple[float, float]], np.ndarray]:
    """Each scan's GeoData (lat, lon) from its true start position (venue x east, y north, metres), in walking order,
    and the error of each fix in metres (n x 2)."""
    axis = rng.uniform(0.0, np.pi)
    rot = np.array([[np.cos(axis), -np.sin(axis)], [np.sin(axis), np.cos(axis)]])
    trend_dir = rng.uniform(0.0, 2.0 * np.pi)
    trend = noise.gps_trend_m * np.array([np.cos(trend_dir), np.sin(trend_dir)])
    offset = rng.uniform(0.0, noise.gps_grid_m, 2)
    fixes = []
    for i, o in enumerate(np.asarray(origins_xy, float)):
        guess = rot.T @ (o + trend * i) + rng.normal(0.0, 1.0, 2) * noise.gps_sd_m    # in the long axis' frame
        if noise.gps_grid_m:
            guess = np.round((guess - offset) / noise.gps_grid_m) * noise.gps_grid_m + offset
        fixes.append(rot @ guess)
    fixes = np.array(fixes)
    lat0, lon0 = noise.gps_anchor
    lat = lat0 + fixes[:, 1] / METRES_PER_DEGREE
    lon = lon0 + fixes[:, 0] / (METRES_PER_DEGREE * math.cos(math.radians(lat0)))
    return list(zip(lat.tolist(), lon.tolist())), fixes - np.asarray(origins_xy, float)


def geodata_line(lat: float, lon: float) -> str:
    return f';{{"GeoData":{{"Lat":{lat:.7f},"Lon":{lon:.7f}}}}}\n'
