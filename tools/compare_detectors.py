"""Compare the existing detectors (A) with the slice-stack detectors (B, open_point_stitch/slice_detect.py) on every
scan of a project, side by side. Reads the project only; writes a report and one plan picture per scan to --out.

    python tools/compare_detectors.py "/projects/TEST" --out /out/compare [--scan NAME ...]

A: floors and ceilings (find_floors_ceilings: flat, dropped and sloped pieces), openings (find_openings on the walls
   extract_walls finds).
B: ceiling features (main level, dropped, soffit or duct run, hanging, sloped, vaults), curved walls, and openings
   (door or doorway or window, the door's state, what is beyond) in the walls walls_from_above finds.

Each scan is levelled with the placement's saved level and floor, thinned to one point per THIN_M cube. The picture
shows B: the ceiling height map in grey (lighter is higher), wall cells in blue, ceiling features outlined by kind,
curved walls in magenta, and openings as numbered dots listed in the report."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from open_point_stitch import slice_detect as sd  # noqa: E402
from open_point_stitch import slice_stack  # noqa: E402
from open_point_stitch.lib.poses import levelled_points  # noqa: E402
from open_point_stitch.pts_file import read_pts  # noqa: E402

THIN_M = 0.02
KIND_BGR = {
    "dropped ceiling": (0, 165, 255),
    "soffit or duct run": (0, 0, 255),
    "hanging (duct, pipe or beam)": (0, 255, 255),
    "sloped": (0, 200, 0),
    "vault (pitched)": (200, 0, 200),
    "vault (curved)": (255, 0, 120),
}


def _thin(pts: np.ndarray) -> np.ndarray:
    keys = np.floor(pts / THIN_M).astype(np.int64)
    _, first = np.unique(keys, axis=0, return_index=True)
    return np.sort(first)


def _normals(pts: np.ndarray) -> np.ndarray:
    import open3d as o3d

    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts))
    pc.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.08, max_nn=30))
    return np.asarray(pc.normals)


def run_a(raw: np.ndarray, lev: np.ndarray, level_rotation, floor_z: float) -> dict:
    out: dict = {}
    try:
        from open_point_stitch.find_floors_ceilings import find_floors_and_ceilings

        pieces = find_floors_and_ceilings(lev)
        out["ceilings"] = [
            {
                "label": p.label or p.kind,
                "height_m": round(p.height_m, 2),
                "slope_deg": round(p.slope_deg, 1),
                "area_m2": round(p.area_m2, 1),
            }
            for p in pieces
            if p.kind == "ceiling"
        ]
    except Exception as exc:  # a detector failing on one scan is a result, not a crash
        out["ceilings_error"] = repr(exc)
    try:
        import open3d as o3d
        from open_point_stitch.find_openings import find_openings
        from open_point_stitch.find_walls import extract_walls

        pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(raw))
        pc.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.1, max_nn=30))
        walls = extract_walls(pc, np.asarray(level_rotation))
        ops = find_openings(lev, walls, 0.0)
        out["openings"] = [
            {"kind": o.kind, "width_m": round(o.width, 2), "sill_m": round(o.sill, 2), "height_m": round(o.height, 2)}
            for o in ops
        ]
    except Exception as exc:
        out["openings_error"] = repr(exc)
    return out


def run_b(lev: np.ndarray, normals: np.ndarray) -> tuple[dict, object, list, list, list]:
    from open_point_stitch.find_walls import walls_from_above

    stack = slice_stack.build(lev, normals)
    main, feats = sd.ceiling_features(stack)
    curves = sd.curved_walls(stack, main)
    walls = walls_from_above(lev, normals)
    ops = sd.openings(lev, walls, stack, main, viewpoint=(0.0, 0.0))
    out = {
        "main_ceiling_m": None if not np.isfinite(main) else round(float(main), 2),
        "ceilings": [
            {
                "kind": f.kind,
                "height_m": round(f.height_m, 2),
                "below_main_m": round(f.below_main_m, 2),
                "length_m": round(f.length_m, 1),
                "width_m": round(f.width_m, 1),
                "slope_deg": round(f.slope_deg, 1),
                "area_m2": round(f.area_m2, 1),
            }
            for f in feats
        ],
        "curved_walls": [
            {"radius_m": round(c.radius_m, 2), "length_m": round(c.length_m, 1), "rms_m": round(c.rms_m, 3)}
            for c in curves
        ],
        "walls_from_above": len(walls),
        "openings": [o.summary for o in ops],
    }
    return out, stack, feats, curves, ops


def picture(path: str, stack, feats, curves, ops) -> None:
    import cv2

    cm = stack.ceiling_map()
    scale = 4  # pixels per cell
    finite = np.isfinite(cm)
    lo, hi = (np.nanpercentile(cm, 2), np.nanpercentile(cm, 98)) if finite.any() else (0, 1)
    g = np.zeros(cm.shape, np.uint8)
    g[finite] = (40 + 200 * np.clip((cm[finite] - lo) / max(hi - lo, 1e-3), 0, 1)).astype(np.uint8)
    img = cv2.cvtColor(g.T[::-1], cv2.COLOR_GRAY2BGR)  # x right, y up
    wall = sd.wall_mask(stack).T[::-1]
    img[wall] = (255, 120, 0)
    img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
    ny = cm.shape[1]

    def px(xy):
        i, j = (np.asarray(xy) - stack.origin) / stack.cell
        return int(i * scale), int((ny - j) * scale)

    for f in feats:
        mask = np.zeros(cm.shape, np.uint8)
        mask[f.cells[:, 0], f.cells[:, 1]] = 255
        m = cv2.resize(mask.T[::-1].copy(), None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
        cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(img, cs, -1, KIND_BGR.get(f.kind, (255, 255, 255)), 2)
    for c in curves:
        a0, a1 = np.radians(c.start_deg), np.radians(c.end_deg)
        span = (a1 - a0) % (2 * np.pi)
        t = a0 + np.linspace(0, span, 60)
        poly = np.array([px(c.centre + c.radius_m * np.array([np.cos(v), np.sin(v)])) for v in t], np.int32)
        cv2.polylines(img, [poly], False, (255, 0, 255), 3)
    for k, o in enumerate(ops, 1):
        p = px(o.centre)
        colour = (0, 255, 0) if o.kind != "window" else (255, 255, 0)
        cv2.circle(img, p, 6, colour, -1)
        cv2.putText(img, str(k), (p[0] + 7, p[1] - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, 1)
    cv2.imwrite(path, img)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("project")
    ap.add_argument("--out", required=True)
    ap.add_argument("--scan", action="append", default=None, help="only this scan (repeat for more)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.project, "placement.json"), encoding="utf-8") as fh:
        placement = json.load(fh)
    report = {}
    for s in placement["scans"]:
        name = s["name"]
        if args.scan and name not in args.scan:
            continue
        path = os.path.join(args.project, "scans-raw", name + ".pts")
        if not os.path.exists(path):
            continue
        t0 = time.time()
        scan = read_pts(path)
        keep = _thin(scan.points)
        raw = scan.points[keep]
        lev = levelled_points(raw, s["level_rotation"], s.get("floor_z_local_m"))
        normals = _normals(lev)
        a = run_a(raw, lev, s["level_rotation"], s.get("floor_z_local_m") or 0.0)
        b, stack, feats, curves, ops = run_b(lev, normals)
        stem = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in name)
        picture(os.path.join(args.out, stem + ".png"), stack, feats, curves, ops)
        report[name] = {"A": a, "B": b, "seconds": round(time.time() - t0, 1)}
        print(f"\n== {name}  ({len(raw):,} points, {time.time() - t0:.0f}s)")
        print(
            f"  A ceilings: {[(c['label'], c['height_m'], c['slope_deg']) for c in a.get('ceilings', [])]}"
            f"{'  ERROR ' + a['ceilings_error'] if 'ceilings_error' in a else ''}"
        )
        print(
            f"  B ceiling {b['main_ceiling_m']} m; features: "
            f"{[(c['kind'], c['height_m'], c['length_m'], c['width_m']) for c in b['ceilings']]}"
        )
        print(f"  B curved walls: {b['curved_walls']}")
        print(f"  A openings: {a.get('openings', a.get('openings_error'))}")
        for k, o in enumerate(b["openings"], 1):
            print(f"  B opening {k}: {o}")
        sys.stdout.flush()
    with open(os.path.join(args.out, "compare_detectors.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
