"""Learning from the user's A / B / No difference answers, on this machine only.

Every answer is one line in the project's choices.jsonl and a copy in the user folder (beside the projects), so
learning spans projects. The model is a small correction on top of the shipped judge (score.predict): a pairwise
logistic fit on clue differences, pulled toward zero, with ties as half-wins and a blend t as a soft label. It is
used only once there are enough answers and it beats the shipped judge on answers it was not fitted to."""

from __future__ import annotations

import datetime
import json
import math
import os

import numpy as np

from . import score
from .lib.files import append_jsonl, read_jsonl, write_json_atomic
from .lib.poses import yaw_gap_deg

CHOICES_FILE = "choices.jsonl"
RUN_CLUES_FILE = "choice-clues.json"
USER_DIRNAME = ".openpointstitcher"
MODEL_FILE = "choice-model.json"
SETTINGS_FILE = "choice-settings.json"

MIN_DECISIONS = 20
IMPLICIT_WEIGHT = 0.3
BETWEEN_WEIGHT = 0.5  # a blend beats each end, weighted below a plain answer
RIDGE = 0.5
FOLDS = 10
TIE_BAND = 0.15  # a prediction this close to 50/50 reads as "No difference"
MCNEMAR_P = 0.1  # the tuned judge must beat the shipped one by more than luck
UNDO_WINDOW_MIN = 30
UNDO_FRACTION = 0.5
SAME_POSE_M, SAME_POSE_DEG = 0.02, 0.5
DEG_AS_M = 0.05  # one degree of turn counts like 5 cm of travel when judging an undo
T_GRID = (0.0, 0.25, 0.5, 0.75, 1.0)


def user_dir_beside(projects_root: str) -> str:
    """OPENPOINT_USER_DIR, else a folder beside the project folders (which lists of projects skip)."""
    return os.environ.get("OPENPOINT_USER_DIR") or os.path.join(projects_root, USER_DIRNAME)


def user_dir(pdir: str) -> str:
    return user_dir_beside(os.path.dirname(os.path.abspath(pdir)))


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---- settings and the record --------------------------------------------------------------------------------------


def learning_on(udir: str) -> bool:
    try:
        with open(os.path.join(udir, SETTINGS_FILE)) as fh:
            return bool(json.load(fh).get("learn", True))
    except (OSError, ValueError):
        return True


def set_learning(udir: str, on: bool) -> None:
    write_json_atomic(os.path.join(udir, SETTINGS_FILE), {"learn": bool(on)})


def label(answer) -> float | None:
    """P(B is better than A) as the user said it: A 0, B 1, No difference 0.5, a blend its t. None if unreadable."""
    if answer in ("A", "B", "tie"):
        return {"A": 0.0, "B": 1.0, "tie": 0.5}[answer]
    if isinstance(answer, (int, float)) and not isinstance(answer, bool) and 0.0 <= answer <= 1.0:
        return float(answer)
    return None


def _at_t(rows: list, grid: list, t: float) -> list:
    """Clues at t, straight-line between the two nearest of the run's samples."""
    k = min(int(np.searchsorted(grid, t, side="right")) - 1, len(grid) - 2)
    k = max(k, 0)
    f = (t - grid[k]) / (grid[k + 1] - grid[k])
    return (np.asarray(rows[k]) * (1 - f) + np.asarray(rows[k + 1]) * f).tolist()


def choice_line(project: str, scan: str, answer, entry: dict | None, measured: dict | None = None) -> dict:
    """One choices.jsonl line. entry is the scan's record from the run's choice-clues.json (None: no clues, the answer
    is kept but cannot teach). Per neighbour: the clues at A, at B and, for a blend, at its t."""
    clues = {}
    if entry:
        grid = entry["t"]
        for nbr, rows in entry["nbrs"].items():
            c = {"A": rows[0], "B": rows[-1]}
            if answer not in ("A", "B", "tie") and label(answer) is not None and 0 < answer < 1:
                c["t"] = _at_t(rows, grid, float(answer))
            clues[nbr] = c
    return {
        "at": _now(),
        "project": project,
        "scan": scan,
        "neighbours": sorted(clues),
        "answer": answer,
        "source": "asked",
        "weight": 1.0,
        "clues": clues,
        "measured": measured,
    }


def record(pdir: str, line: dict) -> None:
    """Into the project's choices.jsonl and the user folder's copy."""
    append_jsonl(os.path.join(pdir, CHOICES_FILE), [line])
    append_jsonl(os.path.join(user_dir(pdir), CHOICES_FILE), [line])


def forget(pdir: str) -> None:
    """Remove what was taught: the user folder's answers and model, and this project's answers."""
    for path in (
        os.path.join(user_dir(pdir), CHOICES_FILE),
        os.path.join(user_dir(pdir), MODEL_FILE),
        os.path.join(pdir, CHOICES_FILE),
    ):
        if os.path.exists(path):
            os.remove(path)


# ---- implicit answers from hand moves -----------------------------------------------------------------------------


def _pose_gap(a: dict, b: dict) -> float:
    """Travel plus turn between two hand-move poses (x, y, z, yaw), in metres."""
    d = math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"]))
    return d + DEG_AS_M * yaw_gap_deg(a["yaw"], b["yaw"])


def same_pose(a: dict, b) -> bool:
    """Two placement poses (x_m, y_m, z_m, yaw_deg) within SAME_POSE_M and SAME_POSE_DEG of each other."""
    if not isinstance(b, dict) or not all(isinstance(b.get(k), (int, float)) for k in ("x_m", "y_m", "z_m", "yaw_deg")):
        return False
    near = math.dist((a["x_m"], a["y_m"], a["z_m"]), (b["x_m"], b["y_m"], b["z_m"])) <= SAME_POSE_M
    return near and yaw_gap_deg(a["yaw_deg"], b["yaw_deg"]) <= SAME_POSE_DEG


def _as_hand(p: dict) -> dict:
    return {"x": p["x_m"], "y": p["y_m"], "z": p["z_m"], "yaw": p["yaw_deg"]}


def undone_runs(project: str, clues: dict | None, moves: list) -> list[dict]:
    """Implicit lines: a hand move soon after a run, starting where the run put a scan, that takes back at least half
    of the run's move reads as a weak "A over B" (the start over the run's pose)."""
    if not clues:
        return []
    ran = datetime.datetime.strptime(clues["at"], "%Y-%m-%dT%H:%M:%SZ")
    out = []
    for m in moves:
        entry = clues["scans"].get(m.get("scan"))
        if not entry or entry.get("kind") != "moved":
            continue
        at = datetime.datetime.strptime(m["at"], "%Y-%m-%dT%H:%M:%SZ")
        if not 0 <= (at - ran).total_seconds() <= UNDO_WINDOW_MIN * 60:
            continue
        start, end = _as_hand(entry["start"]), _as_hand(entry["end"])
        before, after = m["before"], m["after"]
        if math.dist((before["x"], before["y"]), (end["x"], end["y"])) > SAME_POSE_M:
            continue
        if yaw_gap_deg(before["yaw"], end["yaw"]) > SAME_POSE_DEG:
            continue
        run_move = _pose_gap(start, end)
        if run_move <= 0 or 1 - _pose_gap(after, start) / run_move < UNDO_FRACTION:
            continue
        line = choice_line(project, m["scan"], "A", entry)
        line.update(source="hand move", weight=IMPLICIT_WEIGHT)
        out.append(line)
    return out


# ---- the model ----------------------------------------------------------------------------------------------------


def _judge_scale(model: dict) -> tuple[np.ndarray, np.ndarray]:
    if "mean" in model:
        return np.asarray(model["mean"], float), np.maximum(np.asarray(model["std"], float), 1e-9)
    n = len(score.FEATURES)
    return np.zeros(n), np.ones(n)


def _sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -50, 50)))


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def _side(judge: dict, clue_rows: list) -> tuple[np.ndarray, float]:
    """One pose seen from all its neighbours: mean standardised clues and mean judge logit."""
    x = np.asarray(clue_rows, float)
    mean, std = _judge_scale(judge)
    return ((x - mean) / std).mean(axis=0), float(_logit(score.predict(judge, x)).mean())


def _measured_winner(m: dict | None) -> float | None:
    """0 when the site measurements read clearly truer at A, 1 at B, None when they do not say."""
    if not m or m.get("A") is None or m.get("B") is None or abs(m["A"] - m["B"]) <= m["target_m"]:
        return None
    return 0.0 if m["A"] < m["B"] else 1.0


def comparisons(lines: list[dict], judge: dict) -> list[dict]:
    """Every answer as pairwise comparisons: d (clue difference, second minus first), o (the judge's logit difference),
    y (P(second is better)), w (weight). A blend also says it beats each end."""
    out = []
    for i, ln in enumerate(lines):
        y = label(ln.get("answer"))
        nbrs = ln.get("clues") or {}
        if y is None or not nbrs:
            continue
        my = _measured_winner(ln.get("measured"))
        y = y if my is None else my  # site measurements outrank the answer
        sides = {k: _side(judge, [c[k] for c in nbrs.values()]) for k in ("A", "B")}
        if all("t" in c for c in nbrs.values()):
            sides["t"] = _side(judge, [c["t"] for c in nbrs.values()])
        w = float(ln.get("weight", 1.0))
        asked = ln.get("source", "asked") == "asked"

        def pair(a, b, yy, ww):
            out.append({"i": i, "d": sides[b][0] - sides[a][0], "o": sides[b][1] - sides[a][1], "y": yy, "w": ww})

        pair("A", "B", y, w)
        out[-1].update(asked=asked, measured_y=my)
        if "t" in sides:
            pair("A", "t", 1.0, w * BETWEEN_WEIGHT)
            pair("B", "t", 1.0, w * BETWEEN_WEIGHT)
    return out


def fit(comps: list[dict], ridge: float = RIDGE) -> np.ndarray:
    """The correction w: minimises weighted cross-entropy of sigmoid(o + w.d) against y, plus ridge/2 |w|^2."""
    n = len(score.FEATURES)
    w = np.zeros(n)
    if not comps:
        return w
    d = np.array([c["d"] for c in comps])
    o = np.array([c["o"] for c in comps])
    y = np.array([c["y"] for c in comps])
    sw = np.array([c["w"] for c in comps])
    for _ in range(25):
        p = _sigmoid(o + d @ w)
        g = d.T @ (sw * (p - y)) + ridge * w
        h = (d * (sw * p * (1 - p))[:, None]).T @ d + ridge * np.eye(n)
        step = np.linalg.solve(h, g)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return w


def _verdict(p: float) -> int:
    return 0 if p < 0.5 - TIE_BAND else 2 if p > 0.5 + TIE_BAND else 1


def _mcnemar_p(wins: int, losses: int) -> float:
    """One-sided exact sign test: the chance of at least `wins` of wins + losses by luck."""
    n = wins + losses
    return sum(math.comb(n, k) for k in range(wins, n + 1)) / 2**n if n else 1.0


def evaluate(lines: list[dict], judge: dict, ridge: float = RIDGE) -> dict:
    """Fit on everything, and check it k-fold on the asked answers it was not fitted to. kept says whether to use it."""
    comps = comparisons(lines, judge)
    asked = [c for c in comps if c.get("asked")]
    n = len(asked)
    w_all = fit(comps, ridge)
    res = {"n": n, "n_hand": sum(1 for c in comps if c.get("asked") is False), "w": w_all.tolist(), "kept": False}
    if n < MIN_DECISIONS:
        res["why"] = f"{n} of {MIN_DECISIONS} answers so far"
        return res
    ids = sorted({c["i"] for c in asked})
    fold_of = {i: k % FOLDS for k, i in enumerate(ids)}
    tuned_ok = shipped_ok = wins = losses = 0
    m_tuned = m_shipped = 0
    for f in range(FOLDS):
        train = [c for c in comps if fold_of.get(c["i"]) != f]
        w = fit(train, ridge)
        for c in asked:
            if fold_of[c["i"]] != f:
                continue
            pt, ps = float(_sigmoid(c["o"] + c["d"] @ w)), float(_sigmoid(c["o"]))
            truth = _verdict(c["y"])
            a, b = _verdict(pt) == truth, _verdict(ps) == truth
            tuned_ok += a
            shipped_ok += b
            wins += a and not b
            losses += b and not a
            if c["measured_y"] is not None:
                m_tuned += (pt > 0.5) == (c["measured_y"] > 0.5)
                m_shipped += (ps > 0.5) == (c["measured_y"] > 0.5)
    res.update(agree_tuned=tuned_ok / n, agree_shipped=shipped_ok / n, p_luck=_mcnemar_p(wins, losses))
    if m_tuned < m_shipped:
        res["why"] = "it agrees with the site measurements less often than the built-in judge"
    elif tuned_ok <= shipped_ok or res["p_luck"] > MCNEMAR_P:
        res["why"] = "it does not agree with your answers clearly more often than the built-in judge"
    else:
        res["kept"], res["why"] = True, "it agrees with your answers more often than the built-in judge"
    return res


def retrain(pdir: str) -> dict:
    """Refit from the user folder's answers and save the result beside them."""
    udir = user_dir(pdir)
    got = evaluate(read_jsonl(os.path.join(udir, CHOICES_FILE)), score.load_model())
    got["features"] = list(score.FEATURES)
    write_json_atomic(os.path.join(udir, MODEL_FILE), got, indent=1)
    return got


def correction(pdir: str) -> dict | None:
    """What a run should add to the judge: {"w", "mean", "std"}, or None when learning is off or the model not kept."""
    udir = user_dir(pdir)
    if not learning_on(udir):
        return None
    try:
        with open(os.path.join(udir, MODEL_FILE)) as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return None
    if not got.get("kept") or got.get("features") != list(score.FEATURES):
        return None
    mean, std = _judge_scale(score.load_model())
    return {"w": got["w"], "mean": mean.tolist(), "std": std.tolist()}


def status(pdir: str) -> dict:
    """For the Settings line."""
    udir = user_dir(pdir)
    try:
        with open(os.path.join(udir, MODEL_FILE)) as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        got = {"n": 0, "kept": False}
    n = got.get("n", 0)
    many = f"{n} choice" + ("" if n == 1 else "s")
    hand = got.get("n_hand", 0)
    many += f" and {hand} hand move" + ("" if hand == 1 else "s") if hand else ""
    if not learning_on(udir):
        text = f"Off. {many} kept; nothing is learned or used."
    elif n < MIN_DECISIONS:
        text = f"Learned from {many} so far; it starts using them after {MIN_DECISIONS}."
    elif got.get("kept"):
        text = (
            f"Learned from {many}; agrees with you {got['agree_tuned']:.0%} of the time "
            f"vs {got['agree_shipped']:.0%} before."
        )
    else:
        text = (
            f"Learned from {many}, but not in use: {got.get('why', '')} "
            f"({got.get('agree_tuned', 0):.0%} vs {got.get('agree_shipped', 0):.0%})."
        )
    return {"learn": learning_on(udir), "n": n, "kept": bool(got.get("kept")), "text": text}


def least_sure_first(rows: list[dict], clues: dict | None, corr: dict | None) -> list[dict]:
    """Held-back rows ordered so the one the judge is least sure about (closest to 50/50) comes first."""
    if not clues:
        return rows
    judge = score.load_model()

    def doubt(row):
        entry = clues["scans"].get(row["scan"])
        if not entry or not entry["nbrs"]:
            return 1.0
        a = [r[0] for r in entry["nbrs"].values()]
        b = [r[-1] for r in entry["nbrs"].values()]
        la = _logit(score.predict(judge, np.asarray(a), corr)).mean()
        lb = _logit(score.predict(judge, np.asarray(b), corr)).mean()
        return abs(float(_sigmoid(lb - la)) - 0.5)

    return sorted(rows, key=doubt)
