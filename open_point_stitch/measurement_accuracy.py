"""How well a layout agrees with the distances measured on site, and the settle that moves scans toward them.

Each measurement pins one end to a wall as one scan saw it and the other end to a wall as another scan saw it. Same-face
copies of one wall from different scans are joined into a venue wall, and the settle moves scans in plan (turn, x, y)
so the measurements read as taped while the copies of one wall stay together. This follows the workspace's settle."""

from __future__ import annotations

import math
from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np

from .layers import scan_layers
from .wall_checks import FACE_FLOOR_M, FACE_MIN_POINTS, FACE_NEAR_M, FACE_FAR_M, FACE_RATIO, apply_wall_edits, find_wall

ACCURACY_TARGET_M = 0.00635  # a quarter inch
MIN_WALL_M = 0.05


@dataclass
class Scan:
    name: str
    x: float
    y: float
    yaw: float  # radians
    walls: list[dict]  # the scan's walls with hand corrections applied, in its own plan frame
    faces: list[int | None]  # per wall: +1/-1 from the scan's floor points, None when they do not say
    locked: bool = False
    layer: str = ""  # copies of a wall are joined only within one layer

    def place(self, p) -> tuple[float, float]:
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        return (c * p[0] - s * p[1] + self.x, s * p[0] + c * p[1] + self.y)


@dataclass
class Layout:
    scans: dict[str, Scan]
    measurements: list[dict]
    reference: str | None = None


def floor_faces(walls: list[dict], xy, h) -> list[int | None]:
    """Per wall: which side (+1 left of x1,y1 -> x2,y2, -1 right) the scan's own floor points sit on, or None."""
    if xy is None or h is None or not len(h):
        return [None] * len(walls)
    xy, h = np.asarray(xy, float).reshape(-1, 2), np.asarray(h, float)
    near = np.abs(h) < FACE_FLOOR_M
    px, py = xy[near, 0], xy[near, 1]
    out: list[int | None] = []
    for w in walls:
        dx, dy = w["x2"] - w["x1"], w["y2"] - w["y1"]
        length = math.hypot(dx, dy)
        if length < MIN_WALL_M:
            out.append(None)
            continue
        tx, ty = dx / length, dy / length
        qx, qy = px - w["x1"], py - w["y1"]
        u = qx * tx + qy * ty
        d = -qx * ty + qy * tx
        along = (u > 0) & (u < length)
        plus = int((along & (d > FACE_NEAR_M) & (d < FACE_FAR_M)).sum())
        minus = int((along & (d < -FACE_NEAR_M) & (d > -FACE_FAR_M)).sum())
        hi = max(plus, minus)
        sure = hi >= FACE_MIN_POINTS and hi >= FACE_RATIO * max(min(plus, minus), 1)
        out.append((1 if plus > minus else -1) if sure else None)
    return out


def layout_from_project(placement: dict, payloads: dict[str, dict]) -> Layout:
    """A project's saved placement plus each scan's preview payload (its walls, floor points and heights)."""
    scans = {}
    layer_of = scan_layers(placement)
    for s in placement.get("scans", []):
        payload = payloads.get(s["name"])
        if payload is None or s.get("deleted"):
            continue
        walls = apply_wall_edits(payload.get("walls", []), s.get("wall_edits") or [])[0]
        scans[s["name"]] = Scan(
            name=s["name"],
            x=float(s.get("x_m", 0.0)),
            y=float(s.get("y_m", 0.0)),
            yaw=math.radians(float(s.get("yaw_deg", 0.0))),
            walls=walls,
            faces=floor_faces(walls, payload.get("xy"), payload.get("h")),
            locked=bool(s.get("locked", False)),
            layer=layer_of[s["name"]],
        )
    reference = placement.get("reference_scan")
    return Layout(scans, list(placement.get("measurements") or []), reference if reference in scans else None)


FACE_CENTRE_M = 0.5  # a scan's centre this far from a wall says which face it saw, when its floor points do not


def face_side(scan: Scan, k: int) -> tuple[int, bool]:
    """(side, sure): the floor's answer when it gives one, else the side the scan's centre is on when that is far enough
    from the wall, else unsure."""
    if scan.faces[k]:
        return scan.faces[k], True
    w = scan.walls[k]
    c = (w["x1"] * (w["y2"] - w["y1"]) - w["y1"] * (w["x2"] - w["x1"])) / (
        math.hypot(w["x2"] - w["x1"], w["y2"] - w["y1"]) or 1e-9
    )
    if abs(c) > FACE_CENTRE_M:
        return (1 if c > 0 else -1), True
    return (-1 if c < 0 else 1), False


# Plain records for the grouping: a copy is (scan, k, a, b, n, off, kind, sure, alone) and a venue wall is (n, off, a, b,
# members as (scan name, wall index, a, b, face sure), scans, spread), read by name.
_Copy = SimpleNamespace
VenueWall = SimpleNamespace


def _mid(c) -> tuple[float, float]:
    return ((c.a[0] + c.b[0]) / 2, (c.a[1] + c.b[1]) / 2)


def _along(n, c) -> float:
    m = _mid(c)
    return n[0] * m[0] + n[1] * m[1]


def _at(n, a, b, t) -> tuple[float, float]:
    """The point on the line a-b at t along the wall of normal n (extrapolated past the ends)."""
    ta, tb = -n[1] * a[0] + n[0] * a[1], -n[1] * b[0] + n[0] * b[1]
    u = (t - ta) / (tb - ta) if abs(tb - ta) > 1e-9 else 0.5
    return (a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1]))


def _off_at(n, c, t) -> float:
    p = _at(n, c.a, c.b, t)
    return n[0] * p[0] + n[1] * p[1]


def _shared_stretch(n, a1, b1, a2, b2) -> list[float]:
    """Where two copies of a wall are compared: both ends of the stretch they share, or the middle of the gap between
    them. Two copies a degree apart differ by centimetres between their own middles; at the same spot they do not."""
    al = (-n[1], n[0])
    s = sorted(al[0] * p[0] + al[1] * p[1] for p in (a1, b1))
    u = sorted(al[0] * p[0] + al[1] * p[1] for p in (a2, b2))
    lo, hi = max(s[0], u[0]), min(s[1], u[1])
    return [lo, hi] if hi > lo else [(lo + hi) / 2]


def _median(v: list[float]) -> float:
    v = sorted(v)
    return v[len(v) >> 1] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2


VW_TILT_DEG, VW_OFFSET_M, VW_GAP_M, VW_THICK_M = 3.0, 0.07, 0.30, 0.14  # the walls' grouping limits (deg, m)


def venue_walls(layout: Layout, frozen: list[list[str]] | None = None) -> tuple[list[VenueWall], dict]:
    """The walls of the venue: each scan's copies of a wall, facing the same way and close, joined into one, within one
    layer. frozen is an earlier grouping (lists of "scan#k"): those walls keep their members and only follow the poses."""
    items: list[_Copy] = []
    for s in layout.scans.values():
        for k, w in enumerate(s.walls):
            a, b = s.place((w["x1"], w["y1"])), s.place((w["x2"], w["y2"]))
            length = math.hypot(b[0] - a[0], b[1] - a[1])
            if length < MIN_WALL_M:
                continue
            f, sure = face_side(s, k)
            n = (-f * (b[1] - a[1]) / length, f * (b[0] - a[0]) / length)
            off = n[0] * (a[0] + b[0]) / 2 + n[1] * (a[1] + b[1]) / 2
            items.append(
                _Copy(scan=s, k=k, a=a, b=b, n=n, off=off, kind=w.get("kind") or "full", sure=sure, alone=False)
            )
    cos_tilt = math.cos(math.radians(VW_TILT_DEG))

    def t_on(it, p):
        return -it.n[1] * p[0] + it.n[0] * p[1]

    for it in items:  # an unsure face next to a sure copy facing the other way may be that wall's other face
        if it.sure:
            continue
        t0, t1 = sorted([t_on(it, it.a), t_on(it, it.b)])

        def other_face(o, it=it, t0=t0, t1=t1):
            if (
                not o.sure
                or o.scan.layer != it.scan.layer
                or (o.scan is it.scan and o.k == it.k)
                or it.n[0] * o.n[0] + it.n[1] * o.n[1] > -cos_tilt
            ):
                return False
            gap = abs(it.n[0] * (o.a[0] + o.b[0]) / 2 + it.n[1] * (o.a[1] + o.b[1]) / 2 - it.off)
            u0, u1 = sorted([t_on(it, o.a), t_on(it, o.b)])
            return gap <= VW_THICK_M + VW_OFFSET_M and min(t1, u1) - max(t0, u0) > 0

        it.alone = any(other_face(o) for o in items)
    items.sort(key=lambda c: -math.hypot(c.b[0] - c.a[0], c.b[1] - c.a[1]))
    used = [False] * len(items)
    walls: list[VenueWall] = []
    by_member: dict[str, VenueWall] = {}

    def join(group: list[_Copy]) -> None:
        seed = group[0]
        n = seed.n
        al = (-n[1], n[0])
        ts = [p[0] * al[0] + p[1] * al[1] for g in group for p in (g.a, g.b)]
        lo, hi = min(ts), max(ts)
        offs = sorted(_along(n, g) for g in group)
        off = _median(offs)
        base = (n[0] * off, n[1] * off)
        bt = base[0] * al[0] + base[1] * al[1]

        def end(t):
            return (base[0] + al[0] * (t - bt), base[1] + al[1] * (t - bt))

        vw = VenueWall(
            n=n,
            off=off,
            a=end(lo),
            b=end(hi),
            members=[(g.scan.name, g.k, g.a, g.b, g.sure) for g in group],
            scans={g.scan.name for g in group},
            spread=offs[-1] - offs[0],
        )
        walls.append(vw)
        for g in group:
            by_member[f"{g.scan.name}#{g.k}"] = vw

    if frozen:
        at = {f"{it.scan.name}#{it.k}": i for i, it in enumerate(items)}
        for keys in frozen:
            ids = [at[k] for k in keys if k in at]
            for i in ids:
                used[i] = True
            if ids:
                join([items[i] for i in ids])
    for i, seed in enumerate(items):
        if used[i]:
            continue
        used[i] = True
        group = [seed]
        al = (-seed.n[1], seed.n[0])

        def t_of(p, al=al):
            return p[0] * al[0] + p[1] * al[1]

        lo, hi = min(t_of(seed.a), t_of(seed.b)), max(t_of(seed.a), t_of(seed.b))
        grew = True
        while grew and not seed.alone:
            grew = False
            for j, it in enumerate(items):
                if used[j] or it.alone or it.kind != seed.kind or it.scan.layer != seed.scan.layer:
                    continue
                if seed.n[0] * it.n[0] + seed.n[1] * it.n[1] < cos_tilt:
                    continue
                t0, t1 = min(t_of(it.a), t_of(it.b)), max(t_of(it.a), t_of(it.b))
                if max(0.0, t0 - hi, lo - t1) > VW_GAP_M:
                    continue
                # Compared with the group's middle copy at the middle of the stretch they share, not at its own
                # middle: a copy turned a degree or two is still that face.
                tm = (max(t0, lo) + min(t1, hi)) / 2
                if abs(_off_at(seed.n, it, tm) - _median([_off_at(seed.n, g, tm) for g in group])) > VW_OFFSET_M:
                    continue
                used[j] = True
                group.append(it)
                lo, hi = min(lo, t0), max(hi, t1)
                grew = True
        join(group)
    return walls, by_member


def wall_grouping(layout: Layout) -> list[list[str]]:
    return [[f"{m[0]}#{m[1]}" for m in w.members] for w in venue_walls(layout)[0]]


def clicked_copies(layout: Layout, m: dict) -> dict | None:
    """The measurement on the two wall copies that were clicked: A's clicked spot squared onto A's copy, and its signed
    distance to B's copy. None when a scan or wall is gone."""
    sa, sb = layout.scans.get(m["a"]["scan"]), layout.scans.get(m["b"]["scan"])
    if sa is None or sb is None:
        return None
    ka, kb = find_wall(sa.walls, m["a"]["wall"]), find_wall(sb.walls, m["b"]["wall"])
    if ka is None or kb is None:
        return None
    wa, wb = sa.walls[ka], sb.walls[kb]
    b1, b2 = sb.place((wb["x1"], wb["y1"])), sb.place((wb["x2"], wb["y2"]))
    lb = math.hypot(b2[0] - b1[0], b2[1] - b1[1])
    if lb < MIN_WALL_M:
        return None
    a1, a2, at = sa.place((wa["x1"], wa["y1"])), sa.place((wa["x2"], wa["y2"])), sa.place(m["a"]["at"])
    nb = (-(b2[1] - b1[1]) / lb, (b2[0] - b1[0]) / lb)
    ta = (a2[0] - a1[0], a2[1] - a1[1])
    la2 = ta[0] ** 2 + ta[1] ** 2 or 1e-9
    u = ((at[0] - a1[0]) * ta[0] + (at[1] - a1[1]) * ta[1]) / la2
    pa = (a1[0] + ta[0] * u, a1[1] + ta[1] * u)
    dv = (pa[0] - b1[0], pa[1] - b1[1])
    return {"sa": sa, "sb": sb, "b1": b1, "nb": nb, "pA": pa, "dv": dv, "d": nb[0] * dv[0] + nb[1] * dv[1]}


def _end(layout: Layout, by_member: dict, end: dict):
    s = layout.scans.get(end["scan"])
    if s is None:
        return None
    k = find_wall(s.walls, end["wall"])
    vw = by_member.get(f"{s.name}#{k}") if k is not None else None
    if vw is None:
        return None
    p = s.place(end["at"])
    d = vw.n[0] * p[0] + vw.n[1] * p[1] - vw.off
    return vw, (p[0] - vw.n[0] * d, p[1] - vw.n[1] * d)


def reading(layout: Layout, m: dict, by_member: dict | None = None) -> dict:
    """What the layout reads for one measurement: diff_m is the layout minus the tape. gone, same_wall and faces_away say
    why moving scans cannot be judged by it."""
    by_member = by_member if by_member is not None else venue_walls(layout)[1]
    ea, eb, c = _end(layout, by_member, m["a"]), _end(layout, by_member, m["b"]), clicked_copies(layout, m)
    if not ea or not eb or not c:
        return {"gone": True}
    (va, pa), (vb, pb) = ea, eb
    away = (pb[0] - pa[0]) * va.n[0] + (pb[1] - pa[1]) * va.n[1] < 0 or (pa[0] - pb[0]) * vb.n[0] + (
        pa[1] - pb[1]
    ) * vb.n[1] < 0
    d = abs(c["d"])
    return {"gone": False, "layout_m": d, "diff_m": d - m["site_m"], "faces_away": away, "same_wall": va is vb, "c": c}


def tape_lines(layout: Layout) -> list[tuple[float, float, float, float, str]]:
    """One line per measurement the layout can read, across the two walls it was taken between, with a label that
    gives the tape and the layout's distance in millimetres."""
    by_member = venue_walls(layout)[1]
    out = []
    for m in layout.measurements:
        r = reading(layout, m, by_member)
        if r["gone"]:
            continue
        c = r["c"]
        a, nb, d = c["pA"], c["nb"], c["d"]
        out.append(
            (
                a[0],
                a[1],
                a[0] - nb[0] * d,
                a[1] - nb[1] * d,
                f"tape {m['site_m'] * 1000:.0f} mm, layout {abs(d) * 1000:.0f} mm",
            )
        )
    return out


def _usable(layout: Layout, m: dict) -> bool:
    r = reading(layout, m)
    return not r["gone"] and not r["same_wall"] and not r["faces_away"] and r["c"]["sa"] is not r["c"]["sb"]


def _faces_away(layout: Layout, m: dict) -> bool:
    r = reading(layout, m)
    return not r["gone"] and r["faces_away"]


SETTLE_FACE_M, SETTLE_MEASURE_M, SETTLE_ROUNDS = 0.01, 0.007, 6  # how tightly copies of a wall and a tape pull
SETTLE_PRIOR_M, SETTLE_PRIOR_DEG = 0.05, 0.5  # how far a scan may be pulled from where it is
SETTLE_ROBUST_M, SETTLE_DROP_M = 0.02, 0.05  # a copy this far from the others pulls less, then not at all


def settle(layout: Layout, use: list[int] | None = None) -> dict[str, tuple[float, float, float]]:
    """New (x, y, yaw) for each free scan so the measurements in `use` (all by default) read as taped. The layout is left
    as it was. The reference scan and locked scans stay still."""
    ref = layout.reference or next(iter(layout.scans), None)
    free = [s for s in layout.scans.values() if not s.locked and s.name != ref]
    ix = {s.name: i for i, s in enumerate(free)}
    n = 3 * len(free)
    start = {s.name: (s.x, s.y, s.yaw) for s in layout.scans.values()}
    frozen = wall_grouping(layout)
    away = [k for k, m in enumerate(layout.measurements) if (use is None or k in use) and _faces_away(layout, m)]
    try:
        for _ in range(SETTLE_ROUNDS if n else 0):
            a, g = np.zeros((n, n)), np.zeros(n)

            def add(terms, r, w):
                ts = [(3 * ix[nm], c) for nm, c in terms if nm in ix]
                for i, ci in ts:
                    for p in range(3):
                        g[i + p] += w * ci[p] * r
                        for j, cj in ts:
                            for q in range(3):
                                a[i + p][j + q] += w * ci[p] * cj[q]

            def turn(p, s):
                return (-(p[1] - s.y), p[0] - s.x)

            walls, by_member = venue_walls(layout, frozen)
            for w in walls:
                if len(w.members) < 2:
                    continue
                ms = [(layout.scans[name], pa, pb) for name, _k, pa, pb, _sure in w.members]
                wt = 1 / SETTLE_FACE_M**2 / (len(ms) - 1)
                for i in range(len(ms)):
                    for j in range(i + 1, len(ms)):
                        (sp, a1, b1), (sq, a2, b2) = ms[i], ms[j]
                        if sp is sq:
                            continue
                        # Pulled together at both ends of the stretch they share, so a copy turned off its wall is
                        # turned back, not slid. Weighed by the gap at that stretch's middle; ignored only when the two
                        # are apart at both ends, as a turned copy still meets its face at one end.
                        ts = _shared_stretch(w.n, a1, b1, a2, b2)
                        pts = [(_at(w.n, a1, b1, t), _at(w.n, a2, b2, t)) for t in ts]
                        rs = [w.n[0] * (p[0] - q[0]) + w.n[1] * (p[1] - q[1]) for p, q in pts]
                        rm = sum(rs) / len(rs)
                        near = min(abs(r) for r in rs) <= SETTLE_DROP_M
                        wp = wt / (1 + (rm / SETTLE_ROBUST_M) ** 2) / len(rs) if near else 0.0
                        for (pp, pq), r in zip(pts, rs, strict=True):
                            cp, cq = turn(pp, sp), turn(pq, sq)
                            add(
                                [
                                    (sp.name, (w.n[0] * cp[0] + w.n[1] * cp[1], w.n[0], w.n[1])),
                                    (sq.name, (-(w.n[0] * cq[0] + w.n[1] * cq[1]), -w.n[0], -w.n[1])),
                                ],
                                r,
                                wp,
                            )
            for k, m in enumerate(layout.measurements):
                if (use is not None and k not in use) or k in away:
                    continue
                c = clicked_copies(layout, m)
                if not c or c["sa"] is c["sb"]:
                    continue
                sa, sb, nb, dv, d = c["sa"], c["sb"], c["nb"], c["dv"], c["d"]
                sg = -1 if d < 0 else 1
                ca, cb, zn = turn(c["pA"], sa), turn(c["b1"], sb), (-nb[1], nb[0])
                add(
                    [
                        (sa.name, (sg * (nb[0] * ca[0] + nb[1] * ca[1]), sg * nb[0], sg * nb[1])),
                        (
                            sb.name,
                            (
                                sg * (zn[0] * dv[0] + zn[1] * dv[1] - (nb[0] * cb[0] + nb[1] * cb[1])),
                                -sg * nb[0],
                                -sg * nb[1],
                            ),
                        ),
                    ],
                    sg * d - m["site_m"],
                    1 / SETTLE_MEASURE_M**2,
                )
            wy, wp = 1 / math.radians(SETTLE_PRIOR_DEG) ** 2, 1 / SETTLE_PRIOR_M**2
            for i, s in enumerate(free):
                ox, oy, oyaw = start[s.name]
                a[3 * i][3 * i] += wy
                g[3 * i] += wy * (s.yaw - oyaw)
                a[3 * i + 1][3 * i + 1] += wp
                g[3 * i + 1] += wp * (s.x - ox)
                a[3 * i + 2][3 * i + 2] += wp
                g[3 * i + 2] += wp * (s.y - oy)
            step = np.linalg.solve(a, -g)
            for i, s in enumerate(free):
                s.yaw += float(step[3 * i])
                s.x += float(step[3 * i + 1])
                s.y += float(step[3 * i + 2])
        return {s.name: (s.x, s.y, s.yaw) for s in free}
    finally:
        for name, (x, y, yaw) in start.items():
            s = layout.scans[name]
            s.x, s.y, s.yaw = x, y, yaw


HOLD_MAX_MOVE_M = 0.25  # a run's settle never slides a scan further than this; past it the run's own answer stands


def hold(layout: Layout) -> dict | None:
    """What settling a finished run to its site measurements would do, for the run to apply: {"poses": new (x, y, yaw)
    per scan or {} when nothing should change, "applied", "why", "rows" (before and after, per measurement), "moved_m"}.
    None when the layout has no usable measurement. The layout is left as it was."""
    ok = [k for k, m in enumerate(layout.measurements) if _usable(layout, m)]
    if not ok:
        return None
    before = {k: reading(layout, layout.measurements[k])["diff_m"] for k in ok}
    poses = settle(layout, ok)
    keep = {n: (layout.scans[n].x, layout.scans[n].y, layout.scans[n].yaw) for n in poses}
    try:
        for n, (x, y, yaw) in poses.items():
            layout.scans[n].x, layout.scans[n].y, layout.scans[n].yaw = x, y, yaw
        after = {k: reading(layout, layout.measurements[k])["diff_m"] for k in ok}
    finally:
        for n, (x, y, yaw) in keep.items():
            layout.scans[n].x, layout.scans[n].y, layout.scans[n].yaw = x, y, yaw
    moved = max((math.hypot(poses[n][0] - keep[n][0], poses[n][1] - keep[n][1]) for n in poses), default=0.0)
    med_before = _median(sorted(abs(v) for v in before.values()))
    med_after = _median(sorted(abs(v) for v in after.values()))
    why = ""
    if moved > HOLD_MAX_MOVE_M:
        why = f"the settle would slide a scan {moved:.2f} m, more than the {HOLD_MAX_MOVE_M:.2f} m allowed"
    elif med_after >= med_before:
        why = "the settle did not bring the measurements closer"
    rows = [
        {"k": k, "site_m": layout.measurements[k]["site_m"], "before_m": before[k], "after_m": after[k]} for k in ok
    ]
    return {
        "poses": {} if why else poses,
        "applied": not why,
        "why": why,
        "rows": rows,
        "moved_m": moved,
        "median_before_m": med_before,
        "median_after_m": med_after,
    }


def accuracy_report(layout: Layout) -> dict:
    """For each measurement between two scans: diff_m as the layout stands, and loo_m after settling to every OTHER such
    measurement (None when there is no other), so a measurement the settle used never grades itself. Moves nothing."""
    ok = [k for k, m in enumerate(layout.measurements) if _usable(layout, m)]
    rows = []
    for k in ok:
        diff = reading(layout, layout.measurements[k])["diff_m"]
        others = [j for j in ok if j != k]
        loo = None
        if others:
            poses = settle(layout, others)
            keep = {n: (layout.scans[n].x, layout.scans[n].y, layout.scans[n].yaw) for n in poses}
            try:
                for n, (x, y, yaw) in poses.items():
                    layout.scans[n].x, layout.scans[n].y, layout.scans[n].yaw = x, y, yaw
                loo = reading(layout, layout.measurements[k])["diff_m"]
            finally:
                for n, (x, y, yaw) in keep.items():
                    layout.scans[n].x, layout.scans[n].y, layout.scans[n].yaw = x, y, yaw
        rows.append({"k": k, "site_m": layout.measurements[k]["site_m"], "diff_m": diff, "loo_m": loo})

    def stat(key):
        v = sorted(abs(r[key]) for r in rows if r[key] is not None)
        if not v:
            return None
        return {
            "n": len(v),
            "median_m": _median(v),
            "p90_m": v[math.ceil(0.9 * len(v)) - 1],
            "within": sum(1 for x in v if x <= ACCURACY_TARGET_M),
        }

    return {"rows": rows, "as_placed": stat("diff_m"), "left_out": stat("loo_m")}
