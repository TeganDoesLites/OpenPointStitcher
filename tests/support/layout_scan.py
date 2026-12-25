"""Phone-style scans of a room described as plain data: a JSON layout of rooms (a ceiling height each), walls with
doors and windows, furniture and venue items dropped in by kind, position and turn, and the walks the phone took.

Built from synthetic_apartment's walls and furniture shapes and scanned by synthetic_venue's scanner with
phone_scanner's real-phone noise, so the scans look real: fuzzy walls, specks in the air, holes behind furniture,
walls doubled where the walk drifted, uneven colour. Same layout and seed, same files.

    python tests/support/layout_scan.py layout.json out_folder [--seed N] [--layout-frame]

Layout keys (metres, degrees; colours are 0..1 RGB):
  rooms      [{name, x: [x0, x1], y: [y0, y1], ceiling, wall, floor, floor_finish, ceiling_colour}]
             floor_finish: plain, planks, tiles, concrete or carpet
  walls      [{from: [x, y], to: [x, y], openings: [{at: [m, m], z: [z0, z1]}]}]  at: metres along from "from";
             an opening from the floor is a doorway, one above it a window (glass: the phone does not see through)
  furniture  [{kind, at: [x, y], turn, size: [w, d, h], z, colour}]  only kind and at are needed; see KINDS
  handheld   {handheld.Handheld field: value}: scan by handheld capture instead (write_handheld); then also
             room "roof": {axis, eave, ridge, facets, beam_m, posts, colour}, "balconies": [{x, y, z, front}],
             and "handheld_scans" [{name, kind, room, ...}] (else planned)
  scans      [{name, path: [[x, y], ...], range, exposure}]  where the phone was carried, at chest height
  wall_thickness, per_m2, noise: {_Walk field: value} (see NOISE), phone: {PhoneNoise field: value}
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import sys

import numpy as np

import phone_scanner
from synthetic_apartment import _blocker, _box, _floor, _planks, _speckle, _tiles, _wall_faces, _walk, _within_reach
from synthetic_venue import _scan, _Surface, _transform

BLACK, STEEL, OAK, WALNUT = (0.07, 0.07, 0.08), (0.55, 0.56, 0.58), (0.62, 0.47, 0.32), (0.33, 0.22, 0.15)

# Each kind: default (width, depth, height), default colour, default base height, and its parts as boxes in the
# piece's own frame (x across the width, y front to back, z up, centred on its plan position): (x0, x1, y0, y1, z0,
# z1, solid). Solid parts hide what is behind them from the phone; legs and tubes do not.
KINDS = {
    "table": ((1.2, 0.75, 0.75), OAK, 0.0),
    "high_top": ((0.7, 0.7, 1.05), WALNUT, 0.0),
    "chair": ((0.45, 0.45, 0.85), BLACK, 0.0),
    "stool": ((0.38, 0.38, 0.75), BLACK, 0.0),
    "sofa": ((2.0, 0.9, 0.85), (0.36, 0.20, 0.16), 0.0),
    "bar": ((3.0, 0.6, 1.1), WALNUT, 0.0),
    "shelving": ((2.0, 0.4, 2.0), (0.30, 0.24, 0.20), 0.0),
    "stage_riser": ((2.4, 1.2, 0.4), (0.12, 0.12, 0.13), 0.0),
    "speaker_stack": ((0.6, 0.6, 1.8), BLACK, 0.0),
    "truss": ((3.0, 0.3, 0.3), STEEL, 3.0),
    "pipe": ((3.0, 0.05, 0.05), BLACK, 3.2),
    "column": ((0.4, 0.4, 3.0), (0.80, 0.79, 0.76), 0.0),
    "box": ((1.0, 1.0, 1.0), (0.5, 0.5, 0.5), 0.0),
    "pew": ((3.0, 0.65, 0.95), OAK, 0.0),
    "piano": ((1.5, 1.6, 1.0), BLACK, 0.0),
    "lectern": ((0.55, 0.45, 1.15), WALNUT, 0.0),
}


# Scanner settings matched to real phone scans of venues (point spacing, wall fuzz, specks, colour spread); a
# layout's "noise" entry overrides any of them by its synthetic_venue._Walk field name.
NOISE = {"full_density_m": 1.0, "stray_share": 0.001, "texture": 0.09, "range_noise_m": (0.010, 0.008)}
FLOOR_DENSITY = 0.35  # a phone is mostly aimed at walls and furniture: floors come out sparse and patchy
PER_M2 = 9000.0  # candidate points per square metre a walk can reach, before distance and line of sight thin them


def _legs(w, d, top, t=0.05):
    x, y = w / 2 - t, d / 2 - t
    return [
        (sx * x - t / 2, sx * x + t / 2, sy * y - t / 2, sy * y + t / 2, 0.0, top, False)
        for sx in (-1, 1)
        for sy in (-1, 1)
    ]


def parts(kind: str, w: float, d: float, h: float) -> list[tuple]:
    """The boxes a piece of furniture is made of, in its own frame: (x0, x1, y0, y1, z0, z1, solid)."""
    hw, hd = w / 2, d / 2
    if kind == "table":
        return [(-hw, hw, -hd, hd, h - 0.04, h, True)] + _legs(w, d, h - 0.04)
    if kind == "high_top":
        return [(-hw, hw, -hd, hd, h - 0.04, h, True), (-0.04, 0.04, -0.04, 0.04, 0.02, h - 0.04, False),
                (-0.23, 0.23, -0.23, 0.23, 0.0, 0.02, False)]  # fmt: skip
    if kind == "chair":
        return [(-hw, hw, -hd, hd, 0.42, 0.46, True), (-hw, hw, hd - 0.04, hd, 0.46, h, True)] + _legs(w, d, 0.42, 0.03)
    if kind == "stool":
        return [(-hw, hw, -hd, hd, h - 0.05, h, True), (-0.03, 0.03, -0.03, 0.03, 0.0, h - 0.05, False)]
    if kind == "sofa":
        arm, back = 0.2, d * 0.25
        return [(-hw + arm, hw - arm, -hd, hd - back, 0.0, 0.42, True), (-hw, hw, hd - back, hd, 0.0, h, True),
                (-hw, -hw + arm, -hd, hd - back, 0.0, 0.6, True), (hw - arm, hw, -hd, hd - back, 0.0, 0.6, True)]  # fmt: skip
    if kind == "bar":  # the customer side is -y: counter top overhangs it, a foot rail runs along it
        return [(-hw, hw, -hd + 0.08, hd, 0.0, h - 0.05, True), (-hw - 0.05, hw + 0.05, -hd, hd, h - 0.05, h, True),
                (-hw, hw, -hd - 0.12, -hd - 0.07, 0.18, 0.23, False)]  # fmt: skip
    if kind == "shelving":
        out = [(-hw, -hw + 0.03, -hd, hd, 0.0, h, True), (hw - 0.03, hw, -hd, hd, 0.0, h, True),
               (-hw, hw, hd - 0.02, hd, 0.0, h, True)]  # fmt: skip
        n = max(2, int(h / 0.4))
        return out + [(-hw, hw, -hd, hd, z, z + 0.03, True) for z in np.linspace(0.08, h - 0.03, n)]
    if kind == "speaker_stack":
        top = (w * 0.75) / 2
        return [(-hw, hw, -hd, hd, 0.0, h * 0.4, True), (-top, top, -hd + 0.05, hd - 0.05, h * 0.4, h, True)]
    if kind == "truss":  # four chords; the lacing between them is too thin for a phone to see much of
        t = 0.05
        return [(-hw, hw, sy * (hd - t / 2) - t / 2, sy * (hd - t / 2) + t / 2, z, z + t, False)
                for sy in (-1, 1) for z in (0.0, h - t)]  # fmt: skip
    if kind == "pipe":
        return [(-hw, hw, -hd, hd, 0.0, h, False)]
    if kind == "pew":  # faces -y: seat, back, solid ends, and a book rack on the back for the row behind
        return [(-hw + 0.05, hw - 0.05, -hd, hd - 0.1, 0.40, 0.45, True), (-hw + 0.05, hw - 0.05, hd - 0.1, hd - 0.05, 0.0, h, True),
                (-hw, -hw + 0.05, -hd, hd, 0.0, h + 0.05, True), (hw - 0.05, hw, -hd, hd, 0.0, h + 0.05, True),
                (-hw + 0.05, hw - 0.05, hd - 0.05, hd + 0.07, 0.55, 0.80, True)]  # fmt: skip
    if kind == "piano":  # a grand: body on three legs, keyboard at the -y end
        return [(-hw, hw, -hd + 0.25, hd, 0.62, h, True), (-hw, hw, -hd, -hd + 0.25, 0.65, 0.75, True)] + [
            (x - 0.04, x + 0.04, y - 0.04, y + 0.04, 0.0, 0.62, False) for x, y in ((-hw + 0.1, -hd + 0.4), (hw - 0.1, -hd + 0.4), (0.0, hd - 0.1))]  # fmt: skip
    if kind == "lectern":
        return [(-hw * 0.6, hw * 0.6, -hd * 0.6, hd * 0.6, 0.0, h - 0.12, True), (-hw, hw, -hd, hd, h - 0.12, h, True)]
    if kind in ("stage_riser", "column", "box"):
        return [(-hw, hw, -hd, hd, 0.0, h, True)]
    raise ValueError(f"unknown furniture kind {kind!r}; known: {', '.join(KINDS)}")


def _turned(s: _Surface, at, turn_deg: float, z: float) -> _Surface:
    c, si = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
    rot = np.array([[c, -si, 0.0], [si, c, 0.0], [0.0, 0.0, 1.0]])
    return dataclasses.replace(s, origin=rot @ s.origin + (at[0], at[1], z), e1=rot @ s.e1, e2=rot @ s.e2)


def place(item: dict) -> tuple[list[_Surface], list[tuple]]:
    """One furniture entry -> (its surfaces in the room, its solid boxes for _blocker: (cx, cy, hx, hy, turn, z0, z1))."""
    kind = item["kind"]
    if kind not in KINDS:
        raise ValueError(f"unknown furniture kind {kind!r}; known: {', '.join(KINDS)}")
    size, colour, base = KINDS[kind]
    w, d, h = item.get("size", size)
    colour, turn, z = tuple(item.get("colour", colour)), float(item.get("turn", 0.0)), float(item.get("z", base))
    at, c, si = item["at"], math.cos(math.radians(turn)), math.sin(math.radians(turn))
    surfaces, solid = [], []
    for x0, x1, y0, y1, z0, z1, is_solid in parts(kind, w, d, h):
        surfaces += [_turned(s, at, turn, z) for s in _box(x0, x1, y0, y1, z0, z1, colour)]
        if is_solid:
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            centre = (at[0] + c * mx - si * my, at[1] + si * mx + c * my)
            solid.append((*centre, (x1 - x0) / 2, (y1 - y0) / 2, turn, z + z0, z + z1))
    return surfaces, solid


def _finish(colour, kind: str):
    if kind == "planks":
        return _planks(colour)
    if kind == "tiles":
        return _tiles(colour, tuple(0.7 * np.asarray(colour)), 0.4)
    if kind == "concrete":
        return _speckle(colour, 0.08, 0.15)
    if kind == "carpet":
        return _speckle(colour, 0.12, 0.03)
    return colour


LABEL_OF_KIND = {"bar": "cabinet", "shelving": "cabinet", "truss": "hanging", "pipe": "hanging", "column": "wall"}


def _label(item: dict) -> str:
    kind = item["kind"]
    if kind == "box" and abs(item.get("size", KINDS["box"][0])[1] - 0.03) < 1e-9:
        return "window"  # a thin pane set in a window
    return LABEL_OF_KIND.get(kind, "furniture")


def build(layout: dict, detail: bool = False, detail_seed: int = 0) -> dict:
    """The layout as scanner input: surfaces (each labelled), solid boxes, walls for the line-of-sight test, and the
    ceiling height. detail: also glass, trim, fittings and wall clutter (room_detail), for the handheld capture."""
    rooms = layout["rooms"]
    table = [(r["name"], *r["x"], *r["y"], tuple(r.get("wall", (0.85, 0.84, 0.80)))) for r in rooms]
    top = max(r["ceiling"] for r in rooms)

    def ceiling(x, y):
        return next((r["ceiling"] for r in rooms if r["x"][0] <= x <= r["x"][1] and r["y"][0] <= y <= r["y"][1]), top)

    faces, sight = [], []
    for wall in layout["walls"]:
        a, b = np.asarray(wall["from"], float), np.asarray(wall["to"], float)
        d = (b - a) / np.linalg.norm(b - a)
        axis = 0 if abs(d[0]) > 0.5 else 1
        ops = [(o["at"][0], o["at"][1], *o.get("z", (0.0, 2.1))) for o in wall.get("openings", ())]
        # _wall_faces reads an opening as a distance along the wall, the line-of-sight test as a plan coordinate
        faces.append((a, b, [(a[axis] + s0, a[axis] + s1, z0, z1) for s0, s1, z0, z1 in ops], {}))
        sight.append((a, b, [(a[axis] + s0 * d[axis], a[axis] + s1 * d[axis], z0, z1) for s0, s1, z0, z1 in ops], {}))
    surfaces = [
        dataclasses.replace(s, label="wall")
        for s in _wall_faces(faces, table, layout.get("wall_thickness", 0.15), ceiling)
    ]
    for r in rooms:
        (x0, x1), (y0, y1) = r["x"], r["y"]
        floor = _finish(tuple(r.get("floor", (0.35, 0.33, 0.31))), r.get("floor_finish", "concrete"))
        surfaces.append(dataclasses.replace(_floor(x0, x1, y0, y1, 0.0, floor), density=FLOOR_DENSITY, label="floor"))
        if "roof" in r and detail:  # sloped or arched; "ceiling" is then the eaves, where the walls stop
            import room_detail

            surfaces += room_detail.roof(r, layout.get("wall_thickness", 0.15), _finish, None)
        else:
            surfaces.append(dataclasses.replace(
                _floor(x0, x1, y0, y1, r["ceiling"], tuple(r.get("ceiling_colour", BLACK))), density=0.5, label="ceiling"
            ))  # fmt: skip
    boxes = []
    if detail:
        import room_detail

        surfaces += room_detail.detail(layout, ceiling, np.random.default_rng(detail_seed))
        for spec in layout.get("balconies", ()):
            s, b = room_detail.balcony(spec)
            surfaces += s
            boxes += b
    for item in layout.get("furniture", ()):
        s, b = place(item)
        surfaces += [dataclasses.replace(x, label=_label(item)) for x in s]
        boxes += b
    return {"surfaces": surfaces, "boxes": boxes, "sight": sight}


def write(layout: dict, folder: str, seed: int = 1, own_frames: bool = True, handheld=None) -> dict:
    """Scans every walk in the layout into folder, one .pts each (opening with a GeoData line, as Nomad exports do),
    and "truth.json": each scan's true frame. own_frames: each scan starts at its own origin and heading, a little
    off level, as a phone's do; False keeps every scan in the layout's frame, which is easier to look at.
    handheld: a dict of handheld.Handheld settings (or the layout's "handheld" entry): see write_handheld."""
    handheld = handheld if handheld is not None else layout.get("handheld")
    if handheld is not None:
        return write_handheld(layout, folder, seed, own_frames, handheld)
    from open_point_stitch.pts_file import write_pts

    rng = np.random.default_rng(seed)
    scene = build(layout)
    phone = phone_scanner.PhoneNoise(**layout.get("phone", {}))
    per_m2 = layout.get("per_m2", PER_M2)
    os.makedirs(folder, exist_ok=True)
    walks = []
    for scan in layout["scans"]:
        reach = scan.get("range", 6.0)
        walk, _ = _walk([tuple(pt) for pt in scan["path"]], None, range_m=reach, exposure=scan.get("exposure", 1.0))
        walk = dataclasses.replace(
            walk,
            phone=phone,
            blocked=_blocker(reach, scene["sight"], scene["boxes"]),
            **{k: tuple(v) if isinstance(v, list) else v for k, v in {**NOISE, **layout.get("noise", {})}.items()},
        )
        walks.append((scan["name"], walk))
    lat_lon, _ = phone_scanner.gps_fixes(np.array([w.path[0][:2] for _, w in walks]), phone, rng)
    truth = {"seed": seed, "scans": {}}
    for (name, walk), (lat, lon) in zip(walks, lat_lon):
        if own_frames:
            pitch, roll = phone_scanner.level_error(phone, rng)
            frame = _transform(rng.uniform(-180, 180), pitch, roll, (*rng.uniform(-15, 15, 2), -walk.path[0][2]))
        else:
            frame = np.eye(4)
        near = _within_reach(scene["surfaces"], walk)
        area = sum(float(np.linalg.norm(np.cross(s.e1, s.e2))) for s in near)
        track = phone_scanner.trajectory(walk, phone, rng)
        pts, cols = _scan(near, walk, frame, int(per_m2 * area / 5.95), rng, track)
        path = os.path.join(folder, f"{name}.pts")
        write_pts(path, pts, cols, precision=4)
        with open(path) as fh:
            body = fh.read()
        with open(path, "w", newline="\n") as fh:
            fh.write(phone_scanner.geodata_line(lat, lon) + body)
        truth["scans"][name] = {"venue_to_raw": frame.tolist(), "points": int(len(pts))}
        print(f"{name}: {len(pts):,} points", flush=True)
    with open(os.path.join(folder, "truth.json"), "w") as fh:
        json.dump(truth, fh, indent=2)
    return truth


def write_handheld(layout: dict, folder: str, seed: int = 1, own_frames: bool = True, settings=None) -> dict:
    """Handheld scans (tests/support/handheld.py) of the layout into folder: one .pts per scan, points in the order
    they were captured; truth/<scan>.npz with the true camera path (t, pos, yaw, pitch, roll), the phone's pose
    error per frame (err: yaw, pitch, roll, dx, dy, dz) and per point its true position (layout frame), frame and
    label (handheld.LABELS); and truth.json. Scans are the layout's "handheld_scans" ([{name, kind, room, ...}], see
    handheld.plan_scans), or planned from its rooms."""
    import handheld as hh_mod
    from open_point_stitch.pts_file import write_pts

    settings = dict(settings or {})
    hh = hh_mod.Handheld(**{k: tuple(v) if isinstance(v, list) else v for k, v in settings.items()})
    rng = np.random.default_rng(seed)
    scene = build(layout, detail=True, detail_seed=seed)
    phone = phone_scanner.PhoneNoise(**layout.get("phone", {}))
    rooms = layout["rooms"] + [
        {"name": f"balcony {i + 1}" if i else "balcony", **b} for i, b in enumerate(layout.get("balconies", ()))
    ]
    jobs = layout.get("handheld_scans") or hh_mod.plan_scans(rooms, rng, scene["boxes"])
    clear = hh_mod.clearance(scene["boxes"])
    motions = [hh_mod.motion_for(job, rooms, hh, rng, clear) for job in jobs]
    lat_lon, gps_err = phone_scanner.gps_fixes(np.array([m.pos[0, :2] for m in motions]), phone, rng)
    os.makedirs(os.path.join(folder, "truth"), exist_ok=True)
    truth = {"seed": seed, "handheld": dataclasses.asdict(hh), "labels": list(hh_mod.LABELS), "scans": {}}
    for job, motion, (lat, lon), gerr in zip(jobs, motions, lat_lon, gps_err):
        name = job["name"]
        if own_frames:
            pitch, roll = phone_scanner.level_error(phone, rng)
            frame = _transform(rng.uniform(-180, 180), pitch, roll, (*rng.uniform(-15, 15, 2), -motion.pos[0, 2]))
        else:
            frame = np.eye(4)
        luck = float(rng.lognormal(0.0, hh.drift_luck_sigma))
        err = hh_mod.dead_reckoning(motion, hh, rng, gerr, luck)
        got = hh_mod.capture(scene["surfaces"], motion, hh, rng, err, phone, layout.get("exposure", 1.0))
        pts = got["points"] @ frame[:3, :3].T + frame[:3, 3]
        path = os.path.join(folder, f"{name}.pts")
        write_pts(path, pts, got["colours"], precision=4)
        with open(path) as fh:
            body = fh.read()
        with open(path, "w", newline="\n") as fh:
            fh.write(phone_scanner.geodata_line(lat, lon) + body)
        np.savez_compressed(
            os.path.join(folder, "truth", f"{name}.npz"),
            t=motion.t, pos=motion.pos, yaw=motion.yaw, pitch=motion.pitch, roll=motion.roll, err=err,
            true=got["true"].astype(np.float32), frame=got["frame"], label=got["label"],
        )  # fmt: skip
        off = np.linalg.norm(got["points"] - got["true"], axis=1)
        truth["scans"][name] = {
            "kind": motion.kind,
            "room": job["room"],
            "seconds": round(float(motion.t[-1]), 1),
            "venue_to_raw": frame.tolist(),
            "points": int(len(pts)),
            "gps_error_m": [round(float(v), 3) for v in gerr],
            "drift_luck": round(luck, 3),
            "drift_end_m": round(float(np.linalg.norm(err[-1, 3:])), 3),
            "drift_end_deg": round(float(np.degrees(err[-1, 0])), 3),
            "point_offset_m": {
                "median": round(float(np.median(off)), 4),
                "p95": round(float(np.percentile(off, 95)), 4),
            },
            "job": job,
        }
        print(f"{name}: {motion.kind}, {motion.t[-1]:.0f} s, {len(pts):,} points, drift {off.max():.2f} m", flush=True)
    with open(os.path.join(folder, "truth.json"), "w") as fh:
        json.dump(truth, fh, indent=2)
    return truth


if __name__ == "__main__":
    import argparse

    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    ap = argparse.ArgumentParser(description="Generate phone-style .pts scans of a JSON room layout.")
    ap.add_argument("layout")
    ap.add_argument("folder")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--layout-frame", action="store_true", help="keep every scan in the layout's own frame")
    ap.add_argument("--handheld", nargs="?", const="", default=None, metavar="PRESET",
                    help="handheld capture (walk, depth frames, drift); optional preset: theatre or office")  # fmt: skip
    args = ap.parse_args()
    with open(args.layout) as fh:
        settings = None
        if args.handheld is not None:
            import handheld

            settings = dict(handheld.PRESETS.get(args.handheld, {}))
        write(json.load(fh), args.folder, args.seed, own_frames=not args.layout_frame, handheld=settings)
