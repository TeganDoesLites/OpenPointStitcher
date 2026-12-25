"""How messy a scan is, measured the same way on real and generated scans, so the generator can be tuned to real ones.

    python tools/sim_realism.py out.json scan.pts [more.pts ...] [--placement placement.json]

Per scan: finds its main walls (vertical planes over 1.5 m long) between knee and head height, and for each wall
reports holes (share of its 10 cm cells, floor to ceiling across the wall's length, with no point within 10 cm of it),
thickness (spread of points across it: within 50 cm patches and over the whole wall), doubling (share of 50 cm
patches above 1.3 m whose points form two layers, and how far apart the layers are), and for the whole scan the spread of point
density (points per occupied 5 cm cube) and the share of points with almost no neighbours. A placement.json gives
each scan's levelling and floor height; without one the scan is taken as level and the floor found from it."""

from __future__ import annotations

import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _level(points, name, placement):
    floor = None
    for s in (placement or {}).get("scans", []):
        if s["name"] == name:
            points = points @ np.asarray(s.get("level_rotation", np.eye(3))).T
            floor = s.get("floor_z_local_m")
    if floor is None:
        z = points[:, 2]
        hist, edges = np.histogram(z[z < np.percentile(z, 30)], bins=200)
        floor = float(edges[np.argmax(hist)])
    out = points.copy()
    out[:, 2] -= floor
    return out


def find_walls(p, max_walls=8, seed=0):
    """Vertical planes in the knee-to-head band: [(unit normal (2,), offset)], biggest first."""
    import open3d as o3d

    o3d.utility.random.seed(seed)
    band = p[(p[:, 2] > 0.4) & (p[:, 2] < 1.9)]
    rest = band
    walls = []
    for _ in range(20):
        if len(rest) < 3000 or len(walls) >= max_walls:
            break
        pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(rest))
        (a, b, c, d), inl = pc.segment_plane(0.03, 3, 400)
        inl = np.asarray(inl)
        if abs(c) < 0.15 and len(inl) > max(2000, 0.02 * len(band)):
            n = np.array([a, b]) / np.hypot(a, b)
            q = rest[inl, :2]
            off = float(np.median(q @ n))
            u = q @ np.array([-n[1], n[0]])
            if np.percentile(u, 98) - np.percentile(u, 2) > 1.5:
                walls.append((n, off))
        rest = np.delete(rest, inl, axis=0)
    return walls


def wall_stats(p, n, off, ceiling):
    w = p[:, :2] @ n - off
    u = p[:, :2] @ np.array([-n[1], n[0]])
    near = np.abs(w) < 0.03
    u_lo, u_hi = np.percentile(u[near], [1, 99])
    z = p[:, 2]
    inside = (u > u_lo) & (u < u_hi) & (z > 0.1) & (z < ceiling - 0.1)
    on = inside & (np.abs(w) < 0.10)
    nu, nz = max(1, int((u_hi - u_lo) / 0.1)), max(1, int((ceiling - 0.2) / 0.1))
    cells = np.zeros((nu, nz), bool)
    iu = np.clip(((u[on] - u_lo) / 0.1).astype(int), 0, nu - 1)
    iz = np.clip(((z[on] - 0.1) / 0.1).astype(int), 0, nz - 1)
    cells[iu, iz] = True
    holes = 1.0 - cells.mean()
    # 50 cm patches
    band = inside & (np.abs(w) < 0.12) & (z > 1.3)  # above most furniture, so a second layer is the wall again
    pu = ((u[band] - u_lo) / 0.5).astype(int)
    pz = ((z[band] - 0.1) / 0.5).astype(int)
    key = pu * 1000 + pz
    wb = w[band]
    order = np.argsort(key)
    key, wb = key[order], wb[order]
    splits = np.flatnonzero(np.diff(key)) + 1
    local, medians, doubled, seps = [], [], [], []
    for g in np.split(wb, splits):
        g15 = g[np.abs(g - np.median(g)) < 0.15]
        if len(g15) >= 30:
            local.append((np.percentile(g15, 84) - np.percentile(g15, 16)) / 2)
            medians.append(np.median(g15))
        if len(g) >= 40:
            c = np.percentile(g, [25, 75])
            for _ in range(10):
                lab = np.abs(g - c[0]) > np.abs(g - c[1])
                if lab.all() or (~lab).all():
                    break
                c = np.array([g[~lab].mean(), g[lab].mean()])
            share = lab.mean()
            if 0.2 <= share <= 0.8:
                sd = np.sqrt((g[~lab].var() * (~lab).sum() + g[lab].var() * lab.sum()) / len(g))
                sep = abs(c[1] - c[0])
                is_double = sep >= 0.03 and sep > 3.0 * sd
            else:
                is_double, sep = False, 0.0
            doubled.append(is_double)
            if is_double:
                seps.append(sep)
    g = w[inside & (np.abs(w) < 0.15)]
    return {
        "length_m": round(float(u_hi - u_lo), 2),
        "holes": round(float(holes), 3),
        "thickness_local_mm": round(float(np.median(local)) * 1000, 1) if local else None,
        "thickness_wall_mm": round(float(np.percentile(g, 90) - np.percentile(g, 10)) * 1000, 1) if len(g) else None,
        "layer_spread_mm": round(float(np.percentile(medians, 90) - np.percentile(medians, 10)) * 1000, 1)
        if len(medians) > 3
        else None,
        "doubled_share": round(float(np.mean(doubled)), 3) if doubled else None,
        "doubled_sep_mm": round(float(np.median(seps)) * 1000, 1) if seps else None,
    }


def scan_stats(path, placement=None):
    from open_point_stitch.pts_file import read_pts

    s = read_pts(path)
    name = os.path.splitext(os.path.basename(path))[0]
    p = _level(s.points, name, placement)
    ceiling = float(np.percentile(p[:, 2], 99.5))
    vox = np.floor(p / 0.05).astype(np.int64)
    _, inv, counts = np.unique(vox, axis=0, return_inverse=True, return_counts=True)
    per_point = counts[inv.ravel()]
    walls = [wall_stats(p, n, off, ceiling) for n, off in find_walls(p)]
    return {
        "scan": name,
        "points": int(len(p)),
        "ceiling_m": round(ceiling, 2),
        "density_p10_p50_p90": [int(v) for v in np.percentile(counts, [10, 50, 90])],
        "density_cv": round(float(counts.std() / counts.mean()), 2),
        "lonely_share": round(float((per_point <= 1).mean()), 4),
        "walls": walls,
    }


def realism_summary(rows):
    def med(key):
        v = [w[key] for r in rows for w in r["walls"] if w[key] is not None]
        return round(float(np.median(v)), 3) if v else None

    return {
        "scans": len(rows),
        "walls": sum(len(r["walls"]) for r in rows),
        **{
            k: med(k)
            for k in (
                "holes",
                "thickness_local_mm",
                "thickness_wall_mm",
                "layer_spread_mm",
                "doubled_share",
                "doubled_sep_mm",
            )
        },  # fmt: skip
        "density_cv": round(float(np.median([r["density_cv"] for r in rows])), 2),
        "density_p50": float(np.median([r["density_p10_p50_p90"][1] for r in rows])),
        "lonely_share": round(float(np.median([r["lonely_share"] for r in rows])), 4),
        "points": int(np.median([r["points"] for r in rows])),
    }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("scans", nargs="+")
    ap.add_argument("--placement")
    args = ap.parse_args()
    placement = json.load(open(args.placement)) if args.placement else None
    rows = []
    for i, path in enumerate(args.scans):
        rows.append(scan_stats(path, placement))
        print(f"[{i + 1}/{len(args.scans)}] {rows[-1]['scan']}: {len(rows[-1]['walls'])} walls", flush=True)
    result = {"summary": realism_summary(rows), "scans": rows}
    with open(args.out, "w") as fh:
        json.dump(result, fh, indent=1)
    print(json.dumps(result["summary"], indent=1))
