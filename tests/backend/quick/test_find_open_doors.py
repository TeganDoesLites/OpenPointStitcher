"""Doors standing open (open_point_stitch/find_open_doors.py): found at any angle from either side of the wall, their
points left out of a run while the frame, the wall and the export keep every point, and nothing found where no door
stands open."""

from __future__ import annotations

import numpy as np
import pytest
import synthetic_apartment as flat

from open_point_stitch import find_open_doors as fd
from open_point_stitch.exclusions import excluded_mask, filter_scan, for_export
from open_point_stitch.pts_file import Scan

HALF = flat.WALL_T / 2
# The guest bedroom's door, hung at x 8.4 on the bedroom's side of the wall along y 6.5; it swings into the bedroom.
HINGE, WIDTH, TOP, THICK = np.array([8.4, 6.5 + HALF]), 0.8, 2.03, 0.04


def _scan(name: str, swing_deg: float | None, seed: int = 1) -> np.ndarray:
    """One walk of the made-up flat (floor at 0, no turn), with the guest bedroom's door hung at swing_deg."""
    surfaces = flat._surfaces()
    if swing_deg is not None:
        a = np.radians(swing_deg)
        u = np.array([np.cos(a), np.sin(a)])
        for s in (-THICK / 2, THICK / 2):
            x, y = HINGE + s * np.array([-u[1], u[0]])
            surfaces.append(
                flat._rect((x, y, 0.01), (u[0] * WIDTH, u[1] * WIDTH, 0), (0, 0, TOP), (0.9, 0.88, 0.85), edgy=True)
            )
    walk, _ = flat.QA_WALKS[name]
    near = flat._within_reach(surfaces, walk)
    area = sum(float(np.linalg.norm(np.cross(s.e1, s.e2))) for s in near)
    return flat._scan(near, walk, np.eye(4), int(700 * area / 5.95), np.random.default_rng(seed))[0]


def _on_leaf(p: np.ndarray, swing_deg: float) -> np.ndarray:
    """Points on the true leaf, clear of its hinge and of the wall."""
    a = np.radians(swing_deg)
    u = np.array([np.cos(a), np.sin(a)])
    along, off = (p[:, :2] - HINGE) @ u, (p[:, :2] - HINGE) @ [-u[1], u[0]]
    return (along > 0.15) & (along < WIDTH) & (np.abs(off) < 0.05) & (p[:, 2] > 0.1) & (p[:, 2] < TOP)


@pytest.mark.parametrize("walk", ["05 guest bedroom", "03 hall"])
def test_an_open_door_is_left_out_and_its_frame_is_kept(walk):
    said = []
    for swing in (20, 45, 90, 120):
        p = _scan(walk, swing)
        scan = Scan(name=walk, path="", points=p, colors=np.zeros_like(p), intensity=np.arange(len(p)))
        regions, rows = fd.open_door_regions([scan], {walk: {"level_rotation": np.eye(3), "floor_z": 0.0}})
        assert len(regions) == 1, (swing, rows)
        assert abs(rows[0]["open_deg"] - swing) <= 8, rows
        out = excluded_mask(p, regions)
        leaf = _on_leaf(p, swing)
        assert out[leaf].mean() > 0.85, f"{swing} degrees: only {out[leaf].mean():.0%} of the leaf was left out"
        # The wall the door hangs in: both sides of the doorway (clear of the leaf's own thickness) and the header, to 1.5 cm off its faces.
        beside = (p[:, 0] < 8.37) | (p[:, 0] > 9.2) | (p[:, 2] > flat.DOOR_H)
        frame = beside & (np.abs(p[:, 1] - 6.5) < HALF + 0.015)
        assert frame.sum() > 1000 and not out[frame].any(), f"{swing} degrees: {out[frame].sum()} frame points cut"
        kept = filter_scan(scan, regions)
        assert len(kept.points) == len(p) - out.sum() == len(kept.intensity) == len(kept.colors)
        said.append(f"{swing}: {out[leaf].mean():.0%}")
    print(f"    share of the leaf left out from {walk}: {', '.join(said)}; no wall or frame point cut")


def test_no_open_door_is_made_up():
    for walk in flat.QA_WALKS:
        found = fd.find_open_doors(_scan(walk, None))
        assert found == [], (walk, [d.describe() for d in found])
    assert fd.find_open_doors(_scan("05 guest bedroom", 0)) == [], "a shut door is part of the wall"
    print(f"    {len(flat.QA_WALKS)} furnished scans with empty doorways and one with a shut door: none found")


def test_a_tilted_raw_scan_gives_the_same_door():
    p = _scan("05 guest bedroom", 60)
    turn = flat._transform(37.0, 1.5, -2.0, (3.0, -4.0, -1.4))
    raw = p @ turn[:3, :3].T + turn[:3, 3]
    rot = turn[:3, :3].T
    floor_z = float((rot @ turn[:3, 3])[2])
    scan = Scan(name="a", path="", points=raw, colors=None, intensity=None)
    regions, rows = fd.open_door_regions([scan], {"a": {"level_rotation": rot, "floor_z": floor_z}})
    assert len(rows) == 1 and abs(rows[0]["open_deg"] - 60) <= 8, rows
    out = excluded_mask(raw, regions)
    assert out[_on_leaf(p, 60)].mean() > 0.85 and out.sum() == rows[0]["n_points"]
    print(f"    found in the raw frame too: {rows[0]['text']}")


def test_doors_left_out_of_a_run_are_never_left_out_of_an_export():
    p = _scan("05 guest bedroom", 90)
    scan = Scan(name="a", path="", points=p, colors=None, intensity=None)
    regions, _ = fd.open_door_regions([scan], {"a": {"level_rotation": np.eye(3), "floor_z": 0.0}})
    assert regions and not any(r.is_removal for r in regions)
    assert for_export(regions, keep_excluded=True) == []
    assert fd.open_door_regions([scan], {}) == ([], []), "a scan without a preview is left whole"
