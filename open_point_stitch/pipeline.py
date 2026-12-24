"""End-to-end orchestration: load, prepare, pairwise, pose graph, merge.

The report is written even on failure, and each pair registers the smaller cloud as the source."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from collections.abc import Callable

import numpy as np

from .pair_filter import candidate_pairs
from .config import PipelineConfig
from .align_points import load_seeds, seed_key
from .merge import MergeResult, merge_scans, export
from .align_pair import PairResult, register_pair, reset_gpu_stop
from .align_graph import GlobalResult, build_and_optimize
from .prepare import Prepared, preprocess_all
from .pts_file import Scan, load_folder
from .report import build_report, write_report, write_pair_csv
from .limits import apply_seed
from . import explain as _why

log = logging.getLogger(__name__)


@dataclass
class StitchOutcome:
    scans: list[Scan]
    prepared: list[Prepared]
    pairs: list[PairResult]
    global_result: GlobalResult | None
    merged: MergeResult | None
    report: dict
    error: str | None = None


def _invert(result: PairResult) -> PairResult:
    """Flip a PairResult so it reads source -> target in the opposite direction."""
    inv = np.linalg.inv(result.transform)
    result.transform = inv
    result.source, result.target = result.target, result.source
    result.source_name, result.target_name = result.target_name, result.source_name
    return result


def _failed_pair(a: Prepared, b: Prepared, exc: Exception) -> PairResult:
    """A rejected result for a pair whose registration raised, so the rest of the run and its report carry on."""
    log.exception("pair %s <-> %s failed; recorded as rejected", a.name, b.name)
    error = f"{type(exc).__name__}: {exc}"
    return PairResult(
        source=a.index,
        target=b.index,
        source_name=a.name,
        target_name=b.name,
        transform=np.eye(4),
        information=np.eye(6),
        reason=f"registration failed: {error}",
        why=_why.rejected(f"the registration stopped with an error ({error})"),
    )


def run_pairwise(
    prepared: list[Prepared],
    pairs: list[tuple[int, int]],
    cfg: PipelineConfig,
    seeds: dict[str, np.ndarray] | None = None,
    progress_cb: Callable[[int, int, str], None] | None = None,
    scans: list[Scan] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    seeded_local_only: bool = False,
    prepared_gpu: list | None = None,
    features: list | None = None,
    reject_on_error: bool = False,
) -> list[PairResult]:
    """Register every planned pair; all keyword arguments are optional. progress_cb runs per pair and should_cancel
    between pairs; a pair's current stage (RANSAC, wall matching, corners, ...) is folded into desc as it runs.
    reject_on_error records a pair whose registration raises as rejected, with the error, instead of raising."""
    seeds = seeds or {}
    reset_gpu_stop()
    use_gpu_pipeline = cfg.use_gpu_pipeline and prepared_gpu is not None
    if cfg.use_gpu_pipeline and prepared_gpu is None:
        log.warning(
            "cfg.use_gpu_pipeline is on but no prepared_gpu was supplied - falling back to the CPU path for every pair"
        )

    # Read by stage_cb (below) from whichever thread is currently mid-pair;
    # only ever written from the loops at the bottom of this function.
    done_count = 0

    def full_res_pair(prep: Prepared) -> Scan | None:
        return scans[prep.index] if scans is not None else None

    def feature_pair(prep: Prepared):
        return features[prep.index] if features is not None else None

    def make_stage_cb(desc: str):
        if progress_cb is None:
            return None

        def stage_cb(stage: str) -> None:
            progress_cb(done_count, len(pairs), f"{desc}: {stage}")

        return stage_cb

    budget_s = float(getattr(cfg, "pair_time_budget_s", 0) or 0)

    def work(pair: tuple[int, int]) -> PairResult:
        t_pair = time.time()
        try:
            result = _work(pair)
        except Exception as exc:
            if not reject_on_error:
                raise
            result = _failed_pair(prepared[pair[0]], prepared[pair[1]], exc)
        took = time.time() - t_pair
        result.elapsed_s = round(took, 1)  # the per-pair time report reads this
        if budget_s > 0 and took > budget_s:
            log.warning(
                "pair %s <-> %s took %.0f s, over the %.0f s budget (pair_time_budget_s)",
                prepared[pair[0]].name,
                prepared[pair[1]].name,
                took,
                budget_s,
            )
        return result

    def _work(pair: tuple[int, int]) -> PairResult:
        i, j = pair
        a, b = prepared[i], prepared[j]
        stage_cb = make_stage_cb(f"{a.name} <-> {b.name}")

        key = seed_key(a.name, b.name)
        rev = seed_key(b.name, a.name)
        init = seeds.get(key)
        if init is None and rev in seeds:
            init = np.linalg.inv(seeds[rev])  # seeded the other way round
        if init is not None:
            return register_pair(
                a,
                b,
                cfg,
                init=init,
                seeded_from="manual",
                src_scan=full_res_pair(a),
                tgt_scan=full_res_pair(b),
                local_only=seeded_local_only,
                src_features=feature_pair(a),
                tgt_features=feature_pair(b),
                progress_cb=stage_cb,
            )

        # No seed: register the smaller cloud into the larger one.
        if use_gpu_pipeline:
            from .align_gpu import register_pair_cuda_gated

            if a.n_down <= b.n_down:
                return register_pair_cuda_gated(
                    a, b, prepared_gpu[i], prepared_gpu[j], cfg, src_scan=full_res_pair(a), tgt_scan=full_res_pair(b)
                )
            return _invert(
                register_pair_cuda_gated(
                    b, a, prepared_gpu[j], prepared_gpu[i], cfg, src_scan=full_res_pair(b), tgt_scan=full_res_pair(a)
                )
            )
        if a.n_down <= b.n_down:
            return register_pair(
                a,
                b,
                cfg,
                src_scan=full_res_pair(a),
                tgt_scan=full_res_pair(b),
                src_features=feature_pair(a),
                tgt_features=feature_pair(b),
                progress_cb=stage_cb,
            )
        return _invert(
            register_pair(
                b,
                a,
                cfg,
                src_scan=full_res_pair(b),
                tgt_scan=full_res_pair(a),
                src_features=feature_pair(b),
                tgt_features=feature_pair(a),
                progress_cb=stage_cb,
            )
        )

    results: list[PairResult] = []
    if cfg.concurrency <= 1:
        for k, pair in enumerate(pairs, 1):
            desc = f"{prepared[pair[0]].name} <-> {prepared[pair[1]].name}"
            log.info("[%d/%d] registering %s", k, len(pairs), desc)
            results.append(work(pair))
            done_count = k
            if progress_cb:
                progress_cb(k, len(pairs), desc)
            if should_cancel and should_cancel():
                log.info("cancelled after %d/%d pair(s) - keeping what finished", k, len(pairs))
                break
    else:
        with ThreadPoolExecutor(max_workers=cfg.concurrency) as pool:
            futures = {pool.submit(work, p): p for p in pairs}
            done = 0
            for fut in as_completed(futures):
                done += 1
                done_count = done
                pair = futures[fut]
                desc = f"{prepared[pair[0]].name} <-> {prepared[pair[1]].name}"
                log.info("[%d/%d] finished %s", done, len(pairs), desc)
                results.append(fut.result())
                if progress_cb:
                    progress_cb(done, len(pairs), desc)
                if should_cancel and should_cancel():
                    # cancel_futures=True so the whole pool drains
                    pool.shutdown(wait=False, cancel_futures=True)
                    log.info(
                        "cancelled after %d/%d pair(s) finished - discarding unstarted "
                        "pairs, waiting only on whatever is already running",
                        done,
                        len(pairs),
                    )
                    break

    results.sort(key=lambda r: (min(r.source, r.target), max(r.source, r.target)))
    return results


def slow_pairs(results: list[PairResult], budget_s: float) -> list[dict]:
    """Pairs that ran past `budget_s` seconds, slowest first, as {"pair", "elapsed_s"}. Empty when the budget is off."""
    if not budget_s or budget_s <= 0:
        return []
    slow = [r for r in results if (getattr(r, "elapsed_s", None) or 0) > budget_s]
    slow.sort(key=lambda r: r.elapsed_s, reverse=True)
    return [{"pair": f"{r.source_name} <-> {r.target_name}", "elapsed_s": r.elapsed_s} for r in slow]


def pair_time_summary(results: list[PairResult], budget_s: float) -> dict:
    """The per-pair time report: total, slowest pairs, and those over budget."""
    timed = [r for r in results if getattr(r, "elapsed_s", None) is not None]
    timed.sort(key=lambda r: r.elapsed_s, reverse=True)
    return {
        "budget_s": budget_s,
        "n_pairs": len(timed),
        "total_s": round(sum(r.elapsed_s for r in timed), 1),
        "slowest": [{"pair": f"{r.source_name} <-> {r.target_name}", "elapsed_s": r.elapsed_s} for r in timed[:5]],
        "over_budget": slow_pairs(results, budget_s),
    }


def screen_candidate_pairs(
    prepared: list[Prepared],
    pairs: list[tuple[int, int]],
    cfg: PipelineConfig,
    keep: set | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
) -> tuple[list[tuple[int, int]], dict]:
    """Trim `pairs` to each scan's best cfg.pair_screen_k partners by the grid screen (align_grid.screen_pairs),
    kept connected. Pairs in `keep` (seeded ones) are never screened or dropped. Returns (pairs, info for the
    report); info["used"] is False when the screen was off or had nothing to drop."""
    k = int(getattr(cfg, "pair_screen_k", 0) or 0)
    keep = set(keep or ())
    todo = [p for p in pairs if p not in keep]
    n_scans = len({s for p in todo for s in p})
    info = {"used": False, "k": k, "n_before": len(pairs), "n_after": len(pairs), "elapsed_s": 0.0, "pairs": []}
    if k <= 0 or not todo or max((sum(1 for p in todo if s in p) for s in range(len(prepared))), default=0) <= k:
        return list(pairs), info  # every scan has k or fewer partners: nothing to drop
    from .align_grid import screen_points, screen_pairs

    t0 = time.time()
    used = sorted({s for p in todo for s in p})
    points: list = [None] * len(prepared)
    for s in used:
        points[s] = screen_points(prepared[s].down, prepared[s].name)
    kept, scores = screen_pairs(points, todo, k, progress_cb=progress_cb)
    kept_set = set(kept) | keep
    out = [p for p in pairs if p in kept_set]
    info.update(
        used=True,
        n_after=len(out),
        elapsed_s=round(time.time() - t0, 1),
        pairs=[
            {"a": prepared[i].name, "b": prepared[j].name, "score": scores[(i, j)], "kept": (i, j) in kept_set}
            for i, j in todo
        ],
    )
    log.info(
        "pair screen: %d of %d pair(s) kept (each scan's best %d partners, kept connected, %d scan(s)), %.1f s",
        len(out),
        len(pairs),
        k,
        n_scans,
        info["elapsed_s"],
    )
    return out, info


def stitch_folder(
    folder: str,
    cfg: PipelineConfig,
    output_path: str | None = None,
    report_path: str | None = None,
    pair_csv_path: str | None = None,
    pattern: str = "*.pts",
    largest_component_only: bool = True,
    seed_file: str | None = None,
) -> StitchOutcome:
    t0 = time.time()
    apply_seed(cfg.random_seed)

    scans = load_folder(folder, pattern)
    log.info("loaded %d scan(s)", len(scans))
    for s in scans:
        log.info("  %s", s.describe())

    if len(scans) < 2:
        raise ValueError("Need at least 2 scans to stitch.")

    prepared = preprocess_all(scans, cfg)
    pairs = candidate_pairs(prepared, cfg)
    seeds = load_seeds(seed_file) if seed_file else {}
    if seeds:
        log.info("loaded %d manual seed(s) from %s", len(seeds), seed_file)
    if cfg.adjacency_mode == "all":  # sequential and bbox already chose their pairs
        seeded = {
            (i, j)
            for i, j in pairs
            if seed_key(prepared[i].name, prepared[j].name) in seeds
            or seed_key(prepared[j].name, prepared[i].name) in seeds
        }
        pairs, screen_info = screen_candidate_pairs(prepared, pairs, cfg, keep=seeded)
    else:
        screen_info = {"used": False, "k": cfg.pair_screen_k, "n_before": len(pairs), "n_after": len(pairs)}
    log.info("attempting %d pairwise registration(s)", len(pairs))

    prepared_gpu = None
    if cfg.use_gpu_pipeline:
        from .align_gpu import prepare_all_gpu

        prepared_gpu = prepare_all_gpu(prepared, cfg)
        log.info("prepared %d scan(s) on the GPU for the unseeded path", len(prepared_gpu))

    results = run_pairwise(prepared, pairs, cfg, seeds, scans=scans, prepared_gpu=prepared_gpu, reject_on_error=True)

    global_result: GlobalResult | None = None
    merged: MergeResult | None = None
    error: str | None = None

    # From here on, failures must still produce a report.
    try:
        global_result = build_and_optimize(len(scans), results, cfg)
        indices = None
        if largest_component_only and not global_result.connected:
            indices = global_result.components[0]
        merged = merge_scans(scans, global_result.poses, cfg, only_indices=indices)
        if output_path:
            export(merged, output_path, cfg)
    except Exception as exc:
        error = str(exc)
        log.error("stitch could not complete: %s", exc)

    report = build_report(
        cfg=cfg,
        scan_names=[s.name for s in scans],
        scan_sizes=[s.n_points for s in scans],
        scan_density=[
            {"point_spacing_m": round(p.spacing_m, 5), "voxel_survival": round(p.survival, 4)} for p in prepared
        ],
        results=results,
        global_result=global_result,
        merged_points=merged.n_after_clean if merged else None,
        output_path=output_path if merged else None,
        elapsed_s=time.time() - t0,
    )
    times = pair_time_summary(results, cfg.pair_time_budget_s)
    report["pair_times"] = times
    report["pair_screen"] = screen_info
    if times["over_budget"]:
        names = ", ".join(f"{s['pair']} ({s['elapsed_s']:.0f} s)" for s in times["over_budget"][:5])
        more = len(times["over_budget"]) - 5
        report.setdefault("warnings", []).append(
            f"{len(times['over_budget'])} pair(s) took longer than {cfg.pair_time_budget_s:.0f} s: {names}"
            + (f" and {more} more" if more > 0 else "")
        )
    if error:
        report["error"] = error
        report.setdefault("warnings", []).insert(0, f"RUN FAILED: {error}")

    if report_path:
        write_report(report_path, report)
        log.info("report written to %s", report_path)
    if pair_csv_path:
        write_pair_csv(pair_csv_path, results)

    return StitchOutcome(scans, prepared, results, global_result, merged, report, error)
