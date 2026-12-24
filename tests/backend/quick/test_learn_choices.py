"""Learning from the user's A / B / No difference answers: the pairwise correction, its guard, the store and reset, and
the hand moves that count as weak answers."""

from __future__ import annotations

import json
import os
from types import SimpleNamespace

import numpy as np
import pytest

from open_point_stitch import learn_choices as lc
from open_point_stitch import score

JUDGE = score.load_model()
MEAN, STD = np.asarray(JUDGE["mean"]), np.asarray(JUDGE["std"])
RMSE = score.FEATURES.index("rmse")


def _decisions(n: int, rng, user, spread: float = 0.3) -> list[dict]:
    """n made-up answers, each a scan with two neighbours whose A and B clues sit close together, as two poses of
    one scan do."""
    out = []
    for _ in range(n):
        base = MEAN + STD * rng.normal(size=(2, len(MEAN)))
        a = base + spread * STD * rng.normal(size=base.shape)
        b = base + spread * STD * rng.normal(size=base.shape)
        clues = {f"n{k}": {"A": a[k].tolist(), "B": b[k].tolist()} for k in range(2)}
        out.append({"answer": user(a, b, rng), "source": "asked", "weight": 1.0, "clues": clues})
    return out


def _crisp_user(a, b, rng):
    """Always prefers the side whose surfaces meet more tightly (lower rmse); No difference when it cannot tell."""
    d = (a[:, RMSE].mean() - b[:, RMSE].mean()) / STD[RMSE]
    return "tie" if abs(d) < 0.05 else ("B" if d > 0 else "A")


def _random_user(a, b, rng):
    return str(rng.choice(["A", "B", "tie"]))


def test_crisp_user_is_learned_and_beats_the_shipped_judge():
    got = [lc.evaluate(_decisions(30, np.random.default_rng(s), _crisp_user), JUDGE) for s in range(10)]
    tuned = np.mean([g["agree_tuned"] for g in got])
    shipped = np.mean([g["agree_shipped"] for g in got])
    kept = sum(g["kept"] for g in got)
    w = np.mean([g["w"] for g in got], axis=0)
    top = sorted(zip(score.FEATURES, w), key=lambda fw: -abs(fw[1]))[:3]
    print(f"    held-out agreement tuned {tuned:.0%} vs shipped {shipped:.0%}, kept {kept}/10, biggest moves {top}")
    assert tuned > shipped + 0.1
    assert kept >= 6
    assert top[0][0] == "rmse" and top[0][1] < 0  # it learned to like tight surfaces


def test_guard_rejects_random_answers():
    got = [lc.evaluate(_decisions(30, np.random.default_rng(100 + s), _random_user), JUDGE) for s in range(20)]
    kept = sum(g["kept"] for g in got)
    print(f"    random answers kept {kept}/20")
    assert kept <= 3


def test_too_few_answers_are_never_used():
    got = lc.evaluate(_decisions(lc.MIN_DECISIONS - 1, np.random.default_rng(1), _crisp_user), JUDGE)
    assert not got["kept"] and got["n"] == lc.MIN_DECISIONS - 1


def test_tie_is_a_half_win_and_a_blend_beats_both_ends():
    line = _decisions(1, np.random.default_rng(2), lambda a, b, r: "tie")[0]
    (c,) = lc.comparisons([line], JUDGE)
    assert c["y"] == 0.5 and c["asked"]
    for nb in line["clues"].values():
        nb["t"] = list((np.asarray(nb["A"]) + np.asarray(nb["B"])) / 2)
    line["answer"] = 0.5
    comps = lc.comparisons([line], JUDGE)
    assert [x["y"] for x in comps] == [0.5, 1.0, 1.0]
    assert [x["w"] for x in comps] == [1.0, lc.BETWEEN_WEIGHT, lc.BETWEEN_WEIGHT]


def test_site_measurements_outrank_the_answer():
    line = _decisions(1, np.random.default_rng(3), lambda a, b, r: "B")[0]
    line["measured"] = {"A": 0.002, "B": 0.03, "n": 1, "target_m": 0.00635}
    (c,) = lc.comparisons([line], JUDGE)
    assert c["y"] == 0.0 and c["measured_y"] == 0.0
    line["measured"] = {"A": 0.002, "B": 0.004, "n": 1, "target_m": 0.00635}  # too close to call: the answer stands
    (c,) = lc.comparisons([line], JUDGE)
    assert c["y"] == 1.0 and c["measured_y"] is None


def test_correction_shifts_the_judge_logit_and_none_leaves_it_alone():
    x = MEAN[None, :] + STD[None, :]
    corr = {"w": [0.0] * len(MEAN), "mean": MEAN.tolist(), "std": STD.tolist()}
    assert score.predict(JUDGE, x, None)[0] == score.predict(JUDGE, x)[0]
    assert score.predict(JUDGE, x, corr)[0] == pytest.approx(score.predict(JUDGE, x)[0])
    corr["w"][RMSE] = -1.0
    p0, p1 = score.predict(JUDGE, x)[0], score.predict(JUDGE, x, corr)[0]
    assert np.log(p1 / (1 - p1)) == pytest.approx(np.log(p0 / (1 - p0)) - 1.0)


def _entry(rng, kind="held_back"):
    grid = list(lc.T_GRID) if kind == "held_back" else [0.0, 1.0]
    rows = (MEAN + 0.3 * STD * rng.normal(size=(len(grid), len(MEAN)))).tolist()
    return {
        "kind": kind,
        "t": grid,
        "start": {"x_m": 0.0, "y_m": 0.0, "z_m": 0.0, "yaw_deg": 10.0},
        "end": {"x_m": 0.4, "y_m": 0.0, "z_m": 0.0, "yaw_deg": 12.0},
        "nbrs": {"b": rows},
    }


def test_store_retrain_status_and_forget_round_trip(tmp_path, monkeypatch):
    """Answers land in the project and the user folder, the model is refitted from the user folder, and forgetting
    removes both and the model. Learning off records nothing."""
    from open_point_stitch.server_learn import _record_choice

    udir, pdir = tmp_path / "user", tmp_path / "projects" / "Venue"
    pdir.mkdir(parents=True)
    monkeypatch.setenv("OPENPOINT_USER_DIR", str(udir))
    rng = np.random.default_rng(4)
    with open(pdir / lc.RUN_CLUES_FILE, "w") as fh:
        json.dump({"at": "2026-12-23T10:00:00Z", "scans": {"a": _entry(rng)}}, fh)
    app = SimpleNamespace(out_dir=str(pdir))
    row = {"scan": "a", "kept": _entry(rng)["start"], "suggested": _entry(rng)["end"]}
    for answer in ("A", "B", "tie", 0.3):
        got = _record_choice(app, {**row, "answer": answer})
        assert got["recorded"] and got["with_clues"]
    other_run = {**row, "suggested": {**row["suggested"], "x_m": 0.6}, "answer": "B"}
    assert not _record_choice(app, other_run)["with_clues"]  # kept, but never taught with another run's clues
    lines = [json.loads(x) for x in open(pdir / lc.CHOICES_FILE)]
    assert [x["answer"] for x in lines] == ["A", "B", "tie", 0.3, "B"] and lines[4]["clues"] == {}
    assert "t" in lines[3]["clues"]["b"] and "t" not in lines[0]["clues"]["b"]
    assert open(udir / lc.CHOICES_FILE).read() == open(pdir / lc.CHOICES_FILE).read()
    st = lc.status(str(pdir))
    assert st["n"] == 4 and not st["kept"] and "after 20" in st["text"], st
    with pytest.raises(ValueError):
        _record_choice(app, {"scan": "a", "answer": "maybe"})

    lc.forget(str(pdir))
    assert not os.path.exists(pdir / lc.CHOICES_FILE) and not os.path.exists(udir / lc.CHOICES_FILE)
    assert lc.status(str(pdir))["n"] == 0
    lc.set_learning(str(udir), False)
    assert not _record_choice(app, {"scan": "a", "answer": "B"})["recorded"]
    assert not os.path.exists(pdir / lc.CHOICES_FILE)
    assert lc.correction(str(pdir)) is None


def test_hand_move_that_undoes_a_run_is_a_weak_answer():
    rng = np.random.default_rng(5)
    clues = {"at": "2026-12-23T10:00:00Z", "scans": {"a": _entry(rng, "moved")}}
    end = {"x": 0.4, "y": 0.0, "z": 0.0, "yaw": 12.0, "pitch": 0.0, "roll": 0.0}

    def move(after, at="2026-12-23T10:05:00Z", before=end):
        return {"scan": "a", "at": at, "before": before, "after": {**end, **after}}

    undo = lc.undone_runs("Venue", clues, [move({"x": 0.05, "yaw": 10.5})])
    assert len(undo) == 1 and undo[0]["answer"] == "A" and undo[0]["weight"] == lc.IMPLICIT_WEIGHT
    assert undo[0]["source"] == "hand move" and lc.comparisons(undo, JUDGE)[0]["asked"] is False
    assert lc.undone_runs("Venue", clues, [move({"x": 0.35})]) == []  # a nudge, not an undo
    assert lc.undone_runs("Venue", clues, [move({"x": 0.0, "yaw": 10.0}, at="2026-12-23T11:00:00Z")]) == []
    assert lc.undone_runs("Venue", clues, [move({"x": 0.0}, before={**end, "x": 1.0})]) == []  # not from the run's pose
    assert lc.undone_runs("Venue", None, [move({"x": 0.0})]) == []


def test_clues_for_a_held_back_scan_come_from_the_judges_own_scoring():
    """pose_clues scores a scan at each pose against its neighbour: the pose that sits on the neighbour's floor fits
    it better than one 5 cm above it, and the move is measured from the first pose."""
    import open3d as o3d

    from open_point_stitch.align_pair import pose_clues
    from open_point_stitch.config import PipelineConfig

    rng = np.random.default_rng(6)
    g = np.stack(np.meshgrid(np.arange(0, 3, 0.02), np.arange(0, 3, 0.02)), -1).reshape(-1, 2)
    wall = np.c_[np.zeros(1500), rng.uniform(0, 3, 1500), rng.uniform(0, 2.5, 1500)]

    def prep(name, shift):
        pts = np.vstack([np.c_[g, np.zeros(len(g))], wall]) + rng.normal(0, 0.002, (len(g) + 1500, 3))
        pcd = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts + shift))
        pcd.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.1, max_nn=30))
        return SimpleNamespace(name=name, down=pcd, index=0)

    a, b = prep("a", [0, 0, 0]), prep("b", [0, 0, 0])
    up = np.eye(4)
    up[2, 3] = 0.05
    cfg = PipelineConfig()
    at, above = pose_clues(a, b, [np.eye(4), up], cfg)
    f = {k: score.FEATURES.index(k) for k in ("surface_fit", "move_m", "fit_gain")}
    print(f"    surface fit on the floor {at[f['surface_fit']]:.2f}, 5 cm above {above[f['surface_fit']]:.2f}")
    assert len(at) == len(score.FEATURES)
    assert at[f["surface_fit"]] > above[f["surface_fit"]]
    assert at[f["move_m"]] == 0.0 and above[f["move_m"]] == pytest.approx(0.05)
    assert above[f["fit_gain"]] < 0 and at[f["fit_gain"]] == 0.0
