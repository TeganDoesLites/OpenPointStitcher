"""What an automatic run did and why: bent scans, moves, held-back moves and choice clues."""

from __future__ import annotations

import dataclasses
import datetime
import logging
import math

import numpy as np

from open_point_stitch import explain, learn_choices, wall_checks
from open_point_stitch.config import PipelineConfig
from open_point_stitch.lib.poses import wrap_deg, yaw_gap_deg
from open_point_stitch.placement import Placement
from open_point_stitch.server_moves import _final_placements

log = logging.getLogger(__name__)


def _bent_scan_report(scans: list, placements: dict[str, Placement], payloads: dict, may_compare=None) -> dict:
    """The bent-scan check on placed full-resolution scans. Reports only; a failure here never fails the job.
    may_compare: which two scans' walls are compared (layers.joined_rule); None compares every two."""
    try:
        world = {}
        for s in scans:
            p = placements.get(s.name)
            if p is not None:
                m = p.matrix()
                world[s.name] = (s.points @ m[:3, :3].T + m[:3, 3]).astype(np.float32)
        info: dict = {}
        verdicts = wall_checks.find_bent_scans(world, placements, payloads, info=info, may_compare=may_compare)
        return wall_checks.as_report(verdicts, info)
    except Exception as exc:  # noqa: BLE001 - a report section must not cost the user their run
        log.exception("bent-scan check failed")
        return {"checked": 0, "flags": [], "error": f"{type(exc).__name__}: {exc}"}


def _explain_run_moves(placements: dict, pose_updates: dict, prepared: list, results: list, guard_on: bool) -> dict:
    """Moves, link fits and (with the guard) the scans kept at their starting pose, for the run report."""
    start = {n: p.matrix() for n, p in placements.items()}
    final = {n: p.matrix() for n, p in _final_placements(placements, pose_updates).items()}
    points = {pr.name: np.asarray(pr.down.points) for pr in prepared if pr.name in placements}
    outcomes = [r.as_row() for r in results]
    locked = {n for n, p in placements.items() if p.locked}
    if guard_on:
        _, moves, links, offered = explain.guard(points, start, final, outcomes, locked)
    else:
        links = explain.measure_links(points, start, final, outcomes)
        moves, offered = explain.explain(points, start, final, links, locked), {}
    return {
        "moves": [
            {
                "scan": m.scan,
                "text": m.text,
                "moved_m": round(m.moved_m, 4),
                "turned_deg": round(m.turned_deg, 3),
                "pulled_by": m.pulled_by,
                "held_by": m.held_by,
                "toward": m.toward,
                "toward_is_stronger": m.toward_is_stronger,
                "guarded": m.guarded,
                "hurt": [[o, round(b, 3), round(a, 3)] for o, b, a in m.hurt],
                "helped": [[o, round(b, 3), round(a, 3)] for o, b, a in m.helped],
            }
            for m in moves
        ],
        "summary": {**explain.summary(moves, links), "guard_on": guard_on},
        "kept_back": sorted(offered),
        "suggestions": {n: {k: pose_updates[n][k] for k in ("yaw_deg", "x_m", "y_m", "z_m")} for n in offered},
    }


def _held_back_sigma(move_report: dict, prepared: list, poses: dict, cfg: PipelineConfig) -> dict:
    """Per held-back scan, per neighbour in its helped and hurt fits: how thick the two scans' surfaces are where they
    overlap (point_trust.overlap_thickness), with every scan at `poses`. The workspace weighs each neighbour's vote by
    it when it looks for a pose between A and B. Thickness only, so it never fails the run: {} on any error."""
    try:
        from open_point_stitch import point_trust

        by = {pr.name: pr for pr in prepared}

        def world(name):
            pr, pl = by.get(name), poses.get(name)
            if pr is None or pl is None:
                return None
            m, pts = pl.matrix(), np.asarray(pr.down.points)
            return pts @ m[:3, :3].T + m[:3, 3], point_trust.surface_thickness(pr, cfg)

        why = {m["scan"]: m for m in move_report["moves"]}
        out: dict = {}
        for name in move_report["suggestions"]:
            me = world(name)
            if me is None:
                continue
            m = why.get(name, {})
            for other in {o[0] for o in m.get("helped", []) + m.get("hurt", [])}:
                them = world(other)
                got = them and point_trust.overlap_thickness(me[0], me[1], them[0], them[1])
                if got:
                    out.setdefault(name, {})[other] = got
        return out
    except Exception:  # noqa: BLE001 - a missing sigma only means equal weights
        log.warning("held-back surface thickness failed", exc_info=True)
        return {}


def _held_back_rows(move_report: dict, by_name: dict, sigma: dict | None = None) -> list:
    """One row per scan the collateral guard kept back: kept and suggested poses, and what the move would change.
    sigma (from _held_back_sigma), when given, adds each neighbour's surface thickness in the overlap."""
    why = {m["scan"]: m for m in move_report["moves"]}
    rows = []
    for name, suggested in move_report["suggestions"].items():
        start = by_name.get(name)
        if start is None:
            continue
        m = why.get(name, {})
        rows.append(
            {
                "scan": name,
                "kept": {k: start.get(k, 0.0) for k in ("yaw_deg", "x_m", "y_m", "z_m")},
                "suggested": suggested,
                "moved_m": m.get("moved_m"),
                "turned_deg": m.get("turned_deg"),
                "helped": m.get("helped", []),
                "hurt": m.get("hurt", []),
            }
        )
        if sigma and sigma.get(name):
            rows[-1]["sigma"] = sigma[name]
    return rows


def _choice_clues(move_report, placements, final, prepared, features, results, cfg, moved: bool) -> dict:
    """The judge's clues for every held-back scan between its kept and suggested pose (learn_choices.T_GRID), and with
    moved set, for every scan the run moved, at its start and its end; each against its neighbours where they ended.
    Saved per run as learn_choices.RUN_CLUES_FILE so an answer can be learned from. {} on any error."""
    try:
        from open_point_stitch.align_pair import pose_clues

        by = {pr.name: pr for pr in prepared}
        feat = {pr.name: (features[pr.index] if features is not None else None) for pr in prepared}
        links: dict = {}
        for r in results:
            if r.accepted:
                links.setdefault(r.source_name, set()).add(r.target_name)
                links.setdefault(r.target_name, set()).add(r.source_name)
        why = {m["scan"]: m for m in move_report["moves"]}
        jobs = {}
        for name, sug in move_report["suggestions"].items():
            m = why.get(name, {})
            nbrs = {o[0] for o in m.get("helped", []) + m.get("hurt", [])}
            start = placements[name]
            poses = [
                dataclasses.replace(
                    start,
                    tx=start.tx + (sug["x_m"] - start.tx) * t,
                    ty=start.ty + (sug["y_m"] - start.ty) * t,
                    tz=start.tz + (sug["z_m"] - start.tz) * t,
                    yaw_deg=start.yaw_deg + wrap_deg(sug["yaw_deg"] - start.yaw_deg) * t,
                )
                for t in learn_choices.T_GRID
            ]
            jobs[name] = ("held_back", list(learn_choices.T_GRID), poses, nbrs)
        if moved:
            for name, end in final.items():
                start = placements[name]
                if name in jobs or (
                    math.dist((start.tx, start.ty, start.tz), (end.tx, end.ty, end.tz)) < learn_choices.SAME_POSE_M
                    and yaw_gap_deg(start.yaw_deg, end.yaw_deg) < learn_choices.SAME_POSE_DEG
                ):
                    continue
                jobs[name] = ("moved", [0.0, 1.0], [start, end], links.get(name, set()))
        out = {}
        for name, (kind, grid, poses, nbrs) in jobs.items():
            rows = {}
            for other in sorted(n for n in nbrs if n in by and n in final):
                inv = np.linalg.inv(final[other].matrix())
                got = pose_clues(by[name], by[other], [inv @ p.matrix() for p in poses], cfg, feat[name], feat[other])
                rows[other] = [c.tolist() for c in got]
            ends = [{"x_m": p.tx, "y_m": p.ty, "z_m": p.tz, "yaw_deg": p.yaw_deg} for p in (poses[0], poses[-1])]
            out[name] = {"kind": kind, "t": grid, "start": ends[0], "end": ends[1], "nbrs": rows}
        return {"at": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "scans": out}
    except Exception:  # noqa: BLE001 - without clues an answer is still recorded, it just cannot teach
        log.warning("clues for learning from choices failed", exc_info=True)
        return {}
