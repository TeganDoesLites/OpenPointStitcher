"""A generated stand-in for the real AMP room / small bar regression (tests/test_regression_real.py), so a hard pair is
checked on every machine. Measured on the real pair: both floors are level, about 40% of the bar's points are shared,
nearly all in one corner of the AMP room below 2.5 m (the bar was scanned by walking a few metres into it), and the
right placement only narrowly outscores a wrong quarter turn. Here a small room's scan likewise walks into the corner of
a tall venue room through a doorway; the big room's scan sees the small room only through the doorway. The pair sits
tens of metres from its own origin and is turned most of the way round, like the real pair. Like the real pair, only
wall matching finds it (gravity alone lands 8 m off); tests/test_regression_synth.py is won by gravity instead, so the
two guard different routes. Built from a fixed seed,
so no scan files are stored. Run with: python tests/test_synthetic_hard_pair.py"""

from __future__ import annotations

import functools
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from open_point_stitch.align_pair import register_pair  # noqa: E402
from open_point_stitch.config import PipelineConfig  # noqa: E402
from open_point_stitch.limits import apply_seed  # noqa: E402
from open_point_stitch.prepare import preprocess_all  # noqa: E402
from open_point_stitch.pts_file import Scan  # noqa: E402
from open_point_stitch.report import transform_error_against  # noqa: E402

# The real test's tolerances: a few centimetres of wobble is fine, metres is not.
MAX_TRANSLATION_ERROR_M = 0.10
MAX_ROTATION_ERROR_DEG = 1.0

SEED = 20261026
NOISE_M = 0.015              # iPhone LiDAR scatter on a flat wall
# The doorway in the big room's x = 12 m wall that joins the two rooms.
DOOR_X, DOOR_Y, DOOR_TOP = 12.0, (1.6, 2.8), 2.1
PEEK_M = 2.5                 # how far past the doorway the big room's scan reaches into the small room
# The corner of the big room the small room's scan walked into: x from WALK_X up to the doorway wall, y from 0 to
# WALK_Y, below WALK_TOP (a phone held at chest height does not reach the top of a tall room).
WALK_X, WALK_Y, WALK_TOP = 6.0, 7.5, 3.0


def _rect(rng, origin, u, v, density):
    """Points spread over the rectangle origin + s*u + t*v, s and t in 0..1, at `density` points per square metre."""
    origin, u, v = (np.asarray(a, dtype=float) for a in (origin, u, v))
    n = max(1, int(np.linalg.norm(np.cross(u, v)) * density))
    s, t = rng.random((2, n, 1))
    return origin + s * u + t * v


def _box(rng, lo, hi, density):
    """The top and four sides of a box standing on the floor (its underside is never seen)."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    return np.vstack([
        _rect(rng, (x0, y0, z1), (dx, 0, 0), (0, dy, 0), density),
        _rect(rng, (x0, y0, z0), (dx, 0, 0), (0, 0, dz), density),
        _rect(rng, (x0, y1, z0), (dx, 0, 0), (0, 0, dz), density),
        _rect(rng, (x0, y0, z0), (0, dy, 0), (0, 0, dz), density),
        _rect(rng, (x1, y0, z0), (0, dy, 0), (0, 0, dz), density),
    ])


def _not_in_door(p):
    return ~((np.abs(p[:, 0] - DOOR_X) < 1e-6) & (p[:, 1] > DOOR_Y[0]) & (p[:, 1] < DOOR_Y[1]) & (p[:, 2] < DOOR_TOP))


def _under(p, boxes):
    """Points hidden beneath any of `boxes` (floor under a table or the stage)."""
    hidden = np.zeros(len(p), dtype=bool)
    for (x0, y0, _), (x1, y1, _) in boxes:
        hidden |= (p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1) & (p[:, 2] < 0.01)
    return hidden


def _big_room(rng, density):
    """The "AMP room": a 12 x 10 x 7 m double-height venue room. A stage, a pillar, a bar counter and rows of tables
    over the floor, so no turn of it looks like another. Plain walls, like the real room's: wall matching finds only
    its five real walls there, and pilasters would add false ones. Its x = 12 wall has the doorway cut out."""
    w, d, h = 12.0, 10.0, 7.0
    walls = np.vstack([
        _rect(rng, (0, 0, 0), (w, 0, 0), (0, d, 0), density),          # floor
        _rect(rng, (0, 0, h), (w, 0, 0), (0, d, 0), density),          # ceiling
        _rect(rng, (0, 0, 0), (w, 0, 0), (0, 0, h), density),
        _rect(rng, (0, d, 0), (w, 0, 0), (0, 0, h), density),
        _rect(rng, (0, 0, 0), (0, d, 0), (0, 0, h), density),
        _rect(rng, (w, 0, 0), (0, d, 0), (0, 0, h), density),
    ])
    walls = walls[_not_in_door(walls)]
    boxes = [((0.0, 6.5, 0.0), (4.0, 10.0, 0.45)),                    # stage
             ((7.0, 3.0, 0.0), (7.5, 3.5, h)),                        # pillar
             ((9.0, 8.6, 0.0), (11.5, 9.2, 1.1)),                     # bar counter
             ((10.6, 2.6, 0.0), (11.2, 3.4, 0.75)),                   # side table by the doorway
             ((11.5, 5.6, 0.0), (11.9, 6.0, 1.7))]                    # coat stand by the doorway
    boxes += [((x, y, 0.0), (x + 1.2, y + 0.8, 0.75))                 # guest tables
              for x in (1.0, 3.5, 6.0, 8.5) for y in (0.8, 3.2, 5.0) if not (6.0 <= x <= 7.5 and y == 3.2)]
    walls = walls[~_under(walls, boxes)]
    return np.vstack([walls] + [_box(rng, lo, hi, density) for lo, hi in boxes])


def _small_room(rng, density):
    """The "small bar": about 4.5 x 4.5 x 2.7 m beyond a 15 cm wall, its far wall at a slant, with a counter and a
    shelf. Its y = 0 wall carries straight on from the big room's, as an outside wall runs past neighbouring rooms;
    that shared line is what wall matching finds the real pair by. Its x = 12.15 wall has the same doorway."""
    x0, y0, y1, h = 12.15, 0.0, 4.5, 2.7
    x1a, x1b = 16.2, 17.4                     # the far wall runs from (x1a, y0) to (x1b, y1)
    walls = np.vstack([
        _rect(rng, (x0, y0, 0), (x1b - x0, 0, 0), (0, y1 - y0, 0), density),
        _rect(rng, (x0, y0, h), (x1b - x0, 0, 0), (0, y1 - y0, 0), density),
        _rect(rng, (x0, y0, 0), (x1a - x0, 0, 0), (0, 0, h), density),
        _rect(rng, (x0, y1, 0), (x1b - x0, 0, 0), (0, 0, h), density),
        _rect(rng, (x1a, y0, 0), (x1b - x1a, y1 - y0, 0), (0, 0, h), density),
        _rect(rng, (x0, y0, 0), (0, y1 - y0, 0), (0, 0, h), density),
    ])
    beyond = walls[:, 0] > x1a + (walls[:, 1] - y0) * (x1b - x1a) / (y1 - y0) + 1e-6
    walls = walls[~beyond]                    # floor and ceiling trimmed to the slant
    door_side = np.abs(walls[:, 0] - x0) < 1e-6
    in_door = door_side & (walls[:, 1] > DOOR_Y[0]) & (walls[:, 1] < DOOR_Y[1]) & (walls[:, 2] < DOOR_TOP)
    walls = walls[~in_door]
    stuff = np.vstack([
        _box(rng, (15.6, 0.4, 0.0), (16.4, 3.0, 1.05), density),      # counter
        _box(rng, (13.0, 4.1, 0.0), (14.6, 4.5, 1.9), density),       # shelf
        _box(rng, (12.4, 0.3, 0.0), (13.1, 0.9, 0.9), density),       # stool stack by the doorway
    ])
    return np.vstack([walls, stuff])


def _door_frame(rng, density):
    """The two jambs and the head of the doorway through the 15 cm wall: what both scans see best of each other."""
    (y0, y1), x0, depth = DOOR_Y, DOOR_X, 0.15
    return np.vstack([
        _rect(rng, (x0, y0, 0), (depth, 0, 0), (0, 0, DOOR_TOP), density),
        _rect(rng, (x0, y1, 0), (depth, 0, 0), (0, 0, DOOR_TOP), density),
        _rect(rng, (x0, y0, DOOR_TOP), (depth, 0, 0), (0, y1 - y0, 0), density),
    ])


def _seen_through_door(points, eye, reach_m):
    """Which of another room's points a scanner at `eye` sees through the doorway: the line from the eye to the point
    has to cross the wall plane inside the door opening, and the point be within `reach_m` of the doorway, since a
    phone scan only catches the edge of the next room."""
    t = (DOOR_X - eye[0]) / (points[:, 0] - eye[0])
    hit = eye + t[:, None] * (points - eye)
    through = ((t > 0) & (t < 1) & (hit[:, 1] > DOOR_Y[0]) & (hit[:, 1] < DOOR_Y[1])
               & (hit[:, 2] > 0) & (hit[:, 2] < DOOR_TOP))
    return through & (np.linalg.norm(points - hit, axis=1) < reach_m)


def _yaw_tilt(yaw_deg, tilt_deg, shift):
    """4x4: tilt about x, then yaw about z, then shift."""
    a, b = np.radians(yaw_deg), np.radians(tilt_deg)
    rz = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    rx = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    m = np.eye(4)
    m[:3, :3] = rz @ rx
    m[:3, 3] = shift
    return m


# Where the small room's scan really sits in the big room's frame (source into target), close to the real pair's:
# turned about 157 degrees, a degree and a half off level, and its own origin about 28 m away.
TRUTH = _yaw_tilt(157.0, 1.5, (5.26, -27.35, 0.88))


@functools.lru_cache(maxsize=1)
def make_pair() -> tuple[Scan, Scan]:
    """(small room scan in its own frame, big room scan), each as its scanner saw it, with LiDAR-like scatter. Built
    once per process; treat the scans as read-only."""
    rng = np.random.default_rng(SEED)
    big, small = _big_room(rng, 160), _small_room(rng, 260)
    eye_big, eye_small = np.array([5.5, 4.6, 1.3]), np.array([14.4, 2.4, 1.3])
    seen_by_big = np.vstack([big, _door_frame(rng, 160), small[_seen_through_door(small, eye_big, PEEK_M)]])
    # The walk-in corner is scanned at the small scan's own density, from a fresh sample of the same room.
    big_close = _big_room(rng, 260)
    walked = (big_close[:, 0] >= WALK_X) & (big_close[:, 1] <= WALK_Y) & (big_close[:, 2] <= WALK_TOP)
    seen_by_small = np.vstack([small, _door_frame(rng, 260), big_close[walked]])
    seen_by_big = seen_by_big + rng.normal(0, NOISE_M, seen_by_big.shape)
    seen_by_small = seen_by_small + rng.normal(0, NOISE_M, seen_by_small.shape)
    inv = np.linalg.inv(TRUTH)
    small_local = seen_by_small @ inv[:3, :3].T + inv[:3, 3]
    return (Scan(name="SYNTH SMALL BAR", path="synth_small_bar.pts", points=small_local),
            Scan(name="SYNTH BIG ROOM", path="synth_big_room.pts", points=seen_by_big))


def _shared_fraction(src: Scan, tgt: Scan, within_m: float = 0.05) -> float:
    """Share of the source's points, placed by the true pose, that lie within `within_m` of a target point."""
    from scipy.spatial import cKDTree
    placed = src.points @ TRUTH[:3, :3].T + TRUTH[:3, 3]
    dist, _ = cKDTree(tgt.points).query(placed, distance_upper_bound=within_m)
    return float(np.mean(np.isfinite(dist)))


def test_the_generated_pair_is_as_hard_as_the_real_one():
    """Guards the generator itself: the real pair shares 39% of the bar's points. Much more and the alignment test
    below would pass without proving anything; much less and it would be a different, harder problem."""
    src, tgt = make_pair()
    shared = _shared_fraction(src, tgt)
    assert 0.25 <= shared <= 0.50, f"{shared:.1%} of the small room's points are shared, outside 25..50%"
    assert np.linalg.norm(src.points.mean(axis=0) - tgt.points.mean(axis=0)) > 15, "the scans start close together"


def test_the_small_room_lands_where_it_really_is():
    """From scratch, no seed pose: the alignment must find the small room's true place to within 10 cm and 1 degree.
    Like the real pair this is a close race: across ten generator seeds 8 passed, the misses a wrong quarter turn and
    14.5 cm. So a failure here after a change is worth a look at other seeds before trusting or dismissing it."""
    src, tgt = make_pair()
    cfg = PipelineConfig()
    apply_seed(cfg.random_seed)
    prep = preprocess_all([src, tgt], cfg)
    result = register_pair(prep[0], prep[1], cfg)
    t_err, r_err = transform_error_against(result.transform, result.source_name, result.target_name,
                                           TRUTH, src.name, tgt.name)
    assert t_err <= MAX_TRANSLATION_ERROR_M and r_err <= MAX_ROTATION_ERROR_DEG, (
        f"landed {t_err * 100:.1f} cm and {r_err:.2f} degrees from the true place "
        f"(fitness {result.fitness:.3f}, from {result.seeded_from})")


if __name__ == "__main__":
    from support import run_tests
    raise SystemExit(run_tests(globals()))
