"""Pose maths for landing a run's results, and the limits on how far a run may move a scan."""

from __future__ import annotations

import dataclasses

import numpy as np

from open_point_stitch.lib.poses import (
    ScanPose,
    carry_pose,
    common_motion,
    pose_shift_m,
    rotation_angle_deg,
    tilt_of,
    world_cloud_points,
    yaw_gap_deg,
    yaw_matrix3,
    yaw_of,
    yaw_transform,
)
from open_point_stitch.placement import Placement


def _decompose_pose(
    world_matrix: np.ndarray, level_rotation: np.ndarray, floor_z: float = 0.0
) -> tuple[float, float, float, float, float]:
    """Inverse of Placement.matrix(): recover yaw_deg, x, y, z and the residual tilt (degrees) left after removing
    the scan's own levelling. floor_z is the scan's floor level, which matrix() takes off before rotating."""
    level_rotation = np.asarray(level_rotation, dtype=float)
    r_yaw_only = world_matrix[:3, :3] @ level_rotation.T
    yaw_deg = yaw_of(r_yaw_only)
    tilt_deg = tilt_of(r_yaw_only)
    t = world_matrix[:3, 3] + r_yaw_only @ np.array([0.0, 0.0, floor_z])
    return yaw_deg % 360.0, float(t[0]), float(t[1]), float(t[2]), tilt_deg


def _centre_shift_for_dropped_tilt(
    world: np.ndarray, kept: np.ndarray, centre_raw: np.ndarray
) -> tuple[np.ndarray, float]:
    """(shift, dropped tilt in degrees): the move that puts the scan's centre where world put it, once its tilt is
    replaced by the hand-set one in kept."""
    c = np.asarray(centre_raw, dtype=float)
    shift = (world[:3, :3] @ c + world[:3, 3]) - (kept[:3, :3] @ c + kept[:3, 3])
    turn = world[:3, :3] @ kept[:3, :3].T
    dropped = rotation_angle_deg(turn)
    return shift, dropped


def _yaw_and_translation_only(transform: np.ndarray) -> np.ndarray:
    """Keep only the yaw and translation of a 4x4 rigid transform, so the root's tilt is not applied to every scan."""
    return yaw_transform(yaw_of(transform), transform[:3, 3])


def _pick_root(largest: list[int], names: list[str], reference: str | None) -> int:
    """The scan a run is pinned to: the reference scan when it is in the joined-up group, else that group's first."""
    if reference in names and names.index(reference) in largest:
        return names.index(reference)
    return largest[0]


def _layout_bound_check(seed_shifts_m: dict[str, float], bound_mean_m: float) -> tuple[bool, float]:
    """Whole-layout bound: the mean seed-relative shift of every candidate scan this run, and whether it clears
    bound_mean_m. Zeros count."""
    if not seed_shifts_m:
        return False, 0.0
    mean_shift_m = sum(seed_shifts_m.values()) / len(seed_shifts_m)
    return mean_shift_m > bound_mean_m, mean_shift_m


@dataclasses.dataclass
class MoveCheck:
    """One scan's proposed move in a seeded run. anchor: the scan the run is pinned to; locked scans never move."""

    name: str
    start: ScanPose
    proposed: ScanPose
    payload: dict
    anchor: bool = False
    locked: bool = False
    fitness: float | None = None  # best accepted pair fit touching this scan, for the report


@dataclasses.dataclass
class LimitOutcome:
    final: dict  # name -> ScanPose to keep
    capped: set
    layout_tripped: bool
    mean_shift_m: float
    shifts: dict  # name -> (m, deg) as judged; 0 for a refused scan; locked scans absent
    rejected: list  # one row per correction a limit threw away
    common: tuple | None = None  # relative only: the whole layout's (yaw deg, [dx, dy, dz])


def _limit_moves(
    checks: list[MoveCheck], bound_m: float, bound_deg: float, layout_bound_m: float, relative: bool
) -> LimitOutcome:
    """Per-scan and whole-layout limits. relative=True first removes the turn and shift all scans made together; a
    refused scan is then carried with the layout, and a fixed scan out of step declines the run."""
    measured = "against the other scans" if relative else "from where it started"
    final = {c.name: c.proposed for c in checks}
    shifts, capped, rejected = {}, set(), []

    def refuse(c: MoveCheck, limit: str, m: float, d: float, lim_m: float, lim_deg: float | None) -> None:
        rejected.append(
            {
                "scan": c.name,
                "limit": limit,
                "measured": measured,
                "correction_m": m,
                "correction_deg": d,
                "limit_m": lim_m,
                "limit_deg": lim_deg,
                "fitness": c.fitness,
            }
        )

    common = None
    if relative:
        before = {c.name: world_cloud_points(c.payload, c.start) for c in checks}
        after = {c.name: world_cloud_points(c.payload, c.proposed) for c in checks}
        names = [c.name for c in checks]
        fit_on = names
        yaw, shift = common_motion([before[n] for n in fit_on], [after[n] for n in fit_on])
        for _ in range(3):  # refit without the scans moving against the rest, so they cannot drag it
            r = yaw_matrix3(yaw)
            rel = {n: float(np.linalg.norm(before[n] @ r.T + shift - after[n], axis=1).mean()) for n in names}
            inliers = [n for n in names if rel[n] <= bound_m]
            if len(inliers) < 2 or inliers == fit_on:
                break
            fit_on = inliers
            yaw, shift = common_motion([before[n] for n in fit_on], [after[n] for n in fit_on])
        r = yaw_matrix3(yaw)
        common = (round(float(yaw), 4), [round(float(v), 4) for v in shift])
        judged = {
            c.name: (
                round(float(np.linalg.norm(before[c.name] @ r.T + shift - after[c.name], axis=1).mean()), 4),
                round(yaw_gap_deg(c.proposed.yaw_deg, c.start.yaw_deg + yaw), 3),
            )
            for c in checks
        }
    else:
        judged = {
            c.name: (
                round(pose_shift_m(c.payload, c.start, c.proposed), 4),
                round(yaw_gap_deg(c.proposed.yaw_deg, c.start.yaw_deg), 3),
            )
            for c in checks
            if not c.locked
        }

    fixed_out = False
    for c in checks:
        if c.name not in judged:
            continue
        m, d = judged[c.name]
        if not c.locked:
            shifts[c.name] = (m, d)
        if m <= bound_m and d <= bound_deg:
            continue
        if relative and (c.anchor or c.locked):
            refuse(c, "fixed scan", m, d, bound_m, bound_deg)
            fixed_out = True
            continue
        if c.locked:
            continue
        refuse(c, "per scan", m, d, bound_m, bound_deg)
        capped.add(c.name)
        shifts[c.name] = (0.0, 0.0)
        final[c.name] = carry_pose(c.start, common[0], np.asarray(common[1])) if relative else c.start

    tripped, mean_m = _layout_bound_check({n: s[0] for n, s in shifts.items()}, layout_bound_m)
    if tripped or fixed_out:
        for c in checks:
            moved = c.name in shifts and shifts[c.name][0] != 0.0
            if tripped and moved:
                refuse(c, "whole layout", shifts[c.name][0], shifts[c.name][1], layout_bound_m, None)
            if moved or relative:  # relative: a refused scan was carried with the layout, so it goes back too
                final[c.name] = c.start
    return LimitOutcome(
        final=final,
        capped=capped,
        layout_tripped=tripped or fixed_out,
        mean_shift_m=mean_m,
        shifts=shifts,
        rejected=rejected,
        common=common,
    )


def _final_placements(placements: dict, pose_updates: dict) -> dict[str, Placement]:
    """Each scan's placement with this run's pose updates applied."""
    out = {}
    for n, p in placements.items():
        u = pose_updates.get(n, {})
        out[n] = Placement(
            name=n,
            level_rotation=p.level_rotation,
            floor_z=p.floor_z,
            yaw_deg=u.get("yaw_deg", p.yaw_deg),
            tx=u.get("x_m", p.tx),
            ty=u.get("y_m", p.ty),
            tz=u.get("z_m", p.tz),
            pitch_deg=p.pitch_deg,
            roll_deg=p.roll_deg,
        )
    return out
