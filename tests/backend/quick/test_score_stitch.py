"""tools/score_stitch.py: a stitch report scored against a hand placement names the scans and links that are off."""

from __future__ import annotations

import numpy as np

from open_point_stitch.placement import Placement
from score_stitch import score


def _shift(x, y=0.0):
    m = np.eye(4)
    m[0, 3], m[1, 3] = x, y
    return m


def test_names_the_scan_and_the_link_that_are_off():
    rng = np.random.default_rng(0)
    points = {n: rng.random((500, 3)) * 4 for n in ("a", "b", "c")}
    placements = {"a": Placement("a"), "b": Placement("b", tx=3.0), "c": Placement("c", tx=6.0)}
    # the run's own frame is moved 10 m from the placement's; c landed 2 m off, and so did the link that put it there
    run = {"a": _shift(10), "b": _shift(13), "c": _shift(18)}
    report = {
        "scans": [{"name": n} for n in "abc"],
        "pose_graph": {
            "components": [[0, 1, 2]],
            "full_poses": [{"index": i, "name": n, "matrix": run[n].tolist()} for i, n in enumerate("abc")],
        },
        "pairs": [
            {
                "source_name": "a",
                "target_name": "b",
                "accepted": True,
                "seeded_from": "walls",
                "transform": _shift(-3).tolist(),
            },
            {
                "source_name": "b",
                "target_name": "c",
                "accepted": True,
                "seeded_from": "gravity",
                "transform": _shift(-5).tolist(),
            },
            {"source_name": "a", "target_name": "c", "accepted": False, "transform": np.eye(4).tolist()},
        ],
        "pair_times": {"n_pairs": 3, "total_s": 12.0},
        "elapsed_seconds": 15.0,
    }
    s = score(report, placements, points)
    assert s["n_within_10cm"] == 2 and list(s["scans_off"]) == ["c"]
    assert abs(s["scans_off"]["c"] - 2.0) < 1e-6
    assert s["n_links_accepted"] == 2
    assert [(l["a"], l["b"], l["from"]) for l in s["links_off"]] == [("b", "c", "gravity")]
