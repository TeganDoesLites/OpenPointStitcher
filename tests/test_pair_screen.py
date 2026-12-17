"""The pair screen (OPS-09): score every pair cheaply, try only each scan's best partners, keep the graph connected."""
from __future__ import annotations

import os
import sys
from types import SimpleNamespace

import numpy as np
import open3d as o3d

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from open_point_stitch.align_grid import screen_pairs, screen_points, screen_score  # noqa: E402
from open_point_stitch.config import PipelineConfig  # noqa: E402
from open_point_stitch.lib.groups import connected_groups  # noqa: E402
from open_point_stitch.pipeline import screen_candidate_pairs  # noqa: E402


def _yaw(deg):
    r = np.radians(deg)
    return np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1.0]])


def _venue(seed=0):
    """A 34 x 14 m hall: outer walls, a floor and many random partitions and boxes, so no two stretches match. (A bare
    corridor would match itself at every shift: no screen can rank that.)"""
    rng = np.random.default_rng(seed)
    parts = []

    def wall(x1, y1, x2, y2, h=2.6):
        n = int(200 * max(abs(x2 - x1), abs(y2 - y1))) + 50
        t = rng.random(n)
        parts.append(np.c_[x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, rng.random(n) * h])

    wall(0, 0, 34, 0), wall(0, 14, 34, 14), wall(0, 0, 0, 14), wall(34, 0, 34, 14)
    for _ in range(40):
        x, y = rng.random() * 32 + 1, rng.random() * 12 + 1
        if rng.random() < 0.5:
            wall(x, y, x + rng.random() * 3 + 0.5, y)
        else:
            wall(x, y, x, min(14, y + rng.random() * 3 + 0.5))
    for _ in range(30):
        cx, cy, h = rng.random() * 33, rng.random() * 13, rng.random() * 1.5 + 0.3
        parts.append(np.c_[cx + rng.random(300) * 0.8, cy + rng.random(300) * 0.8, rng.random(300) * h])
    parts.append(np.c_[rng.random(20000) * 34, rng.random(20000) * 14, np.zeros(20000)])
    return np.vstack(parts)


def _scans(n=6, width=9.0, step=4.0):
    """n overlapping crops along the strip, each turned and moved into its own frame (floor still at 0)."""
    world = _venue()
    rng = np.random.default_rng(1)
    out = []
    for k in range(n):
        lo = k * step
        crop = world[(world[:, 0] >= lo) & (world[:, 0] < lo + width)]
        out.append((crop - [lo + width / 2, 7.0, 0]) @ _yaw(rng.random() * 360).T)
    return out


def test_each_scan_ranks_a_neighbour_among_its_best_partners():
    # The screen only has to rank: a scan's true neighbour should sit in its top 2 (the default keeps 4). Coarse boxes
    # alone failed this (2 of 6); refined, 6 of 6.
    s = _scans()
    n = len(s)
    sc = {(i, j): screen_score(s[i], s[j]) for i in range(n) for j in range(i + 1, n)}
    assert all(0 < v for v in sc.values())
    hits = 0
    for k in range(n):
        mine = sorted((p for p in sc if k in p), key=lambda p: -sc[p])[:2]
        hits += any(abs(p[0] - p[1]) == 1 for p in mine)
    assert hits >= n - 1, sc
    assert screen_score(s[0], s[1]) == screen_score(s[1], s[0]), "order does not matter"


def test_keeps_best_partners_connected_and_deterministic():
    s = _scans(n=4)
    pairs = [(i, j) for i in range(len(s)) for j in range(i + 1, len(s))]
    kept, scores = screen_pairs(s, pairs, k=1)
    assert len(kept) < len(pairs) and set(scores) == set(pairs)
    assert len(connected_groups(len(s), kept)) == 1, kept
    assert screen_pairs(s, pairs, k=1) == (kept, scores), "same input, same answer"
    assert kept == [p for p in pairs if p in set(kept)], "kept pairs stay in the input's order"


def test_bridges_groups_the_top_k_leaves_apart():
    # two tight pairs (0,1) and (2,3) score high, the bridges low: k=1 alone would leave two groups
    pts = [np.zeros((1, 3))] * 4
    pairs = [(0, 1), (2, 3), (0, 2), (1, 3)]
    fake = {(0, 1): 0.9, (2, 3): 0.9, (0, 2): 0.2, (1, 3): 0.3}
    import open_point_stitch.align_grid as G
    real = G.screen_score
    G.screen_score = lambda a, b, _it=iter([fake[p] for p in pairs]): next(_it)
    try:
        kept, _ = screen_pairs(pts, pairs, k=1)
    finally:
        G.screen_score = real
    assert kept == [(0, 1), (2, 3), (1, 3)]


def test_zero_keeps_every_pair():
    pairs = [(0, 1), (0, 2), (1, 2)]
    assert screen_pairs([None] * 3, pairs, k=0) == (pairs, {})


def _prepared(clouds):
    out = []
    for i, p in enumerate(clouds):
        pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(p))
        out.append(SimpleNamespace(name=f"scan{i}", index=i, down=pc))
    return out


def test_pipeline_screen_leaves_small_jobs_and_seeded_pairs_alone():
    s = _scans()
    prep = _prepared(s)
    cfg = PipelineConfig(pair_screen_k=4)
    pairs5 = [(i, j) for i in range(5) for j in range(i + 1, 5)]
    out, info = screen_candidate_pairs(prep[:5], pairs5, cfg)      # 5 scans: each has 4 partners, nothing to drop
    assert out == pairs5 and not info["used"]

    pairs = [(i, j) for i in range(6) for j in range(i + 1, 6)]
    cfg = PipelineConfig(pair_screen_k=1)
    out, info = screen_candidate_pairs(prep, pairs, cfg, keep={(0, 5)})
    assert info["used"] and info["n_after"] == len(out) < len(pairs)
    assert (0, 5) in out, "a seeded pair is never dropped"
    assert all(r["a"] != "scan0" or r["b"] != "scan5" for r in info["pairs"]), "a seeded pair is not screened"
    out0, info0 = screen_candidate_pairs(prep, pairs, PipelineConfig(pair_screen_k=0))
    assert out0 == pairs and not info0["used"]


def test_screen_points_levels_and_thins_reproducibly():
    s = _scans()[0]
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(s @ _yaw(10).T))
    a, b = screen_points(pc, "x"), screen_points(pc, "x")
    assert np.array_equal(a, b)
    assert abs(np.percentile(a[:, 2], 5)) < 0.05


def test_config_and_cli_default():
    from open_point_stitch.cli import build_parser
    assert PipelineConfig().pair_screen_k == 4
    args = build_parser().parse_args(["stitch", "/scans"])
    assert args.pairs_per_scan == 4
    assert build_parser().parse_args(["stitch", "/scans", "--pairs-per-scan", "0"]).pairs_per_scan == 0


def test_per_scan_work_runs_once_per_cloud():
    from open_point_stitch.lib.clouds import as_cloud, memo_by_cloud
    calls = []

    @memo_by_cloud(maxsize=2)
    def work(pcd, rot=None, k=1):
        calls.append(1)
        return {"n": len(pcd.points), "k": k}

    a, b = as_cloud(np.zeros((5, 3))), as_cloud(np.ones((6, 3)))
    first = work(a, np.eye(3), k=2)
    first["n"] = -1                                      # a caller's change does not leak into the cache
    assert work(as_cloud(np.zeros((5, 3))), np.eye(3), k=2) == {"n": 5, "k": 2} and len(calls) == 1
    work(a, np.eye(3), k=3), work(b, np.eye(3), k=2)    # other arguments or points: computed again
    assert len(calls) == 3
    work(a, 2 * np.eye(3), k=2)                          # third distinct entry evicts the oldest (maxsize 2)
    work(a, np.eye(3), k=2)
    assert len(calls) == 5


if __name__ == "__main__":
    from support import run_tests
    raise SystemExit(run_tests(globals()))
