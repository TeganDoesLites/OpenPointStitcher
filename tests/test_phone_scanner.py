"""The phone scanner model (tests/phone_scanner.py) against what real scans showed: run it on many generated sessions
of the flat and compare the statistics with the ones measured on a carefully aligned real 11-scan flat. Fast: it
moves sample points, it does not generate scans. Run directly to print the comparison."""
from __future__ import annotations

import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import phone_scanner  # noqa: E402
import synthetic_apartment as flat  # noqa: E402
from synthetic_venue import _capture_weights  # noqa: E402

# Measured on the real flat: (value, lowest and highest the generated median may be).
REAL = {
    "level tilt, median deg": (0.22, 0.17, 0.28),
    "pair turn, median |deg|": (0.16, 0.10, 0.24),
    # The generated flat's overlaps sit at doorways, several metres from where each walk started, so a heading
    # error moves them further than in the real flat: allow more shift.
    "pair shift, median cm": (1.2, 0.8, 2.0),
    "pair scale gap, IQR %": (0.22, 0.12, 0.35),
    "GPS error, median m": (3.2, 2.5, 4.0),
    # Depends on how far apart scans start: the real flat's starts were closer than the generated one's.
    "GPS distinct fixes per 11 scans": (5.0, 3.5, 9.0),
}
SESSIONS = 60


def _shared_samples(per_m2: float = 25.0, seed: int = 7):
    """Sample points on the flat's surfaces and, per walk, the walk progress each is seen at on average (NaN where
    the walk does not see it)."""
    rng = np.random.default_rng(seed)
    pts = []
    for s in flat._surfaces():
        area = float(np.linalg.norm(np.cross(s.e1, s.e2)))
        ab = rng.random((max(1, int(per_m2 * area)), 2))
        pts.append(s.origin + ab[:, :1] * s.e1 + ab[:, 1:] * s.e2)
    p = np.concatenate(pts)
    walks = {name: walk for name, (walk, _) in flat.QA_WALKS.items()}
    u = {}
    for name, walk in walks.items():
        w, _ = _capture_weights(p, walk)
        total = w.sum(axis=1)
        k = len(walk.path)
        with np.errstate(invalid="ignore", divide="ignore"):
            u[name] = np.where(total > 0, w @ (np.arange(k) / max(k - 1, 1)) / total, np.nan)
    return p, walks, u


def _kabsch(a: np.ndarray, b: np.ndarray):
    ca, cb = a.mean(axis=0), b.mean(axis=0)
    u, _, vt = np.linalg.svd((a - ca).T @ (b - cb))
    d = np.sign(np.linalg.det(vt.T @ u.T))
    r = vt.T @ np.diag([1.0, 1.0, d]) @ u.T
    return r, cb - r @ ca, ca


def measure(noise: phone_scanner.PhoneNoise | None = None, sessions: int = SESSIONS) -> dict:
    noise = noise or phone_scanner.PhoneNoise()
    p, walks, u = _shared_samples()
    names = list(walks)
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]
             if (~np.isnan(u[a]) & ~np.isnan(u[b])).sum() >= 150]
    tilts, turns, shifts, shift_dirs, scale_gaps, gps_err, distinct = [], [], [], [], [], [], []
    for seed in range(sessions):
        rng = np.random.default_rng(1000 + seed)
        tracks = {n: phone_scanner.trajectory(walks[n], noise, rng) for n in names}
        tilts += [math.hypot(*phone_scanner.level_error(noise, rng)) for _ in names]
        moves = []
        for a, b in pairs:
            both = ~np.isnan(u[a]) & ~np.isnan(u[b])
            pa = tracks[a].place(p[both], u[a][both])
            pb = tracks[b].place(p[both], u[b][both])
            r, t, c = _kabsch(pa, pb)
            moves.append((names.index(a), names.index(b), math.atan2(r[1, 0], r[0, 0]), r @ c + t - c, c))
            scale_gaps.append((tracks[a].scale - tracks[b].scale) * 100)
        for _, _, turn, move, _ in moves:
            turns.append(math.degrees(turn))
            shifts.append(float(np.linalg.norm(move)) * 100)
            shift_dirs.append(move[:2])
        origins = np.array([walks[n].path[0][:2] for n in names] * 2)[:11]      # an 11-scan session, as measured
        _, err = phone_scanner.gps_fixes(origins, noise, rng)
        fixes = origins + err          # measured as on the real scans: after the best 2-D rigid fit onto the truth
        r, t, _ = _kabsch(np.column_stack([fixes, np.zeros(11)]), np.column_stack([origins, np.zeros(11)]))
        gps_err += np.linalg.norm(fixes @ r[:2, :2].T + t[:2] - origins, axis=1).tolist()
        distinct.append(len({tuple(np.round(e + o, 6)) for e, o in zip(err, origins)}))
    dirs = np.array(shift_dirs)
    unit = dirs / np.maximum(np.linalg.norm(dirs, axis=1, keepdims=True), 1e-12)
    q1, q3 = np.percentile(scale_gaps, [25, 75])
    return {
        "level tilt, median deg": float(np.median(tilts)),
        "pair turn, median |deg|": float(np.median(np.abs(turns))),
        "pair shift, median cm": float(np.median(shifts)),
        "pair scale gap, IQR %": float(q3 - q1),
        "GPS error, median m": float(np.median(gps_err)),
        "GPS distinct fixes per 11 scans": float(np.mean(distinct)),
        # no preferred direction: mean unit vector of the pair shifts and mean signed turn, both near 0
        "_shift direction consistency": float(np.linalg.norm(unit.mean(axis=0))),
        "_mean signed turn deg": float(np.mean(turns)),
        "_pairs": len(pairs),
    }


def test_phone_noise_matches_real_scans():
    got = measure()
    for key, (_, lo, hi) in REAL.items():
        assert lo <= got[key] <= hi, f"{key}: generated {got[key]:.3f}, real scans {REAL[key][0]} ({lo}..{hi})"
    assert got["_shift direction consistency"] < 0.15, "generated drift favours a direction; real drift did not"
    assert abs(got["_mean signed turn deg"]) < 0.05, "generated drift favours a turning direction"


def test_without_phone_scans_are_unchanged():
    """A walk without a PhoneNoise scans exactly as before the model existed: the QA scans do not change."""
    from synthetic_venue import _Walk, _scan, _rect
    surf = [_rect((0, 0, 0), (4, 0, 0), (0, 0, 2.5), (0.6, 0.6, 0.6))]
    walk = _Walk(path=np.array([[1.0, 2.0, 1.4], [3.0, 2.0, 1.4]]), door_open=True, drift_yaw_deg=0.3,
                 drift_tilt_deg=0.3, drift_m=(0.01, 0, 0), exposure=1.0, stage_light=False, stray_share=0.0,
                 range_m=6.0, blocked=lambda eye, p: np.zeros(len(p), bool))
    pts, _ = _scan(surf, walk, np.eye(4), 5000, np.random.default_rng(3))
    # Pinned from the scanner as it was at 0.60.0.
    assert len(pts) == PINNED_COUNT and abs(float(pts.sum()) - PINNED_SUM) < 1e-6


PINNED_COUNT, PINNED_SUM = 8063, 26357.755916421655


if __name__ == "__main__":
    got = measure()
    print(f"{'':34} {'generated':>10} {'real':>8}   allowed")
    for key, (real, lo, hi) in REAL.items():
        flag = "" if lo <= got[key] <= hi else "   <-- outside"
        print(f"{key:34} {got[key]:>10.3f} {real:>8.2f}   {lo}..{hi}{flag}")
    for key in ("_shift direction consistency", "_mean signed turn deg", "_pairs"):
        print(f"{key[1:]:34} {got[key]:>10.3f}")
    failed = 0
    for test in (test_phone_noise_matches_real_scans, test_without_phone_scans_are_unchanged):
        try:
            test()
            print(f"PASS {test.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {test.__name__}: {exc}")
    sys.exit(1 if failed else 0)
