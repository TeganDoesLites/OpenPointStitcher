"""The align jobs: align from links, and the automatic align run."""

from __future__ import annotations

import json
import logging
import os
import time
from typing import TYPE_CHECKING

import numpy as np

from open_point_stitch import (
    find_corners,
    find_floors_ceilings,
    find_landmarks,
    find_open_doors,
    find_openings,
    layers,
    learn_choices,
    limits,
    pair_filter,
    point_trust,
    wall_checks,
)
from open_point_stitch.align_anchors import align_from_anchors
from open_point_stitch.align_graph import build_and_optimize
from open_point_stitch.align_points import seed_key
from open_point_stitch.config import PipelineConfig
from open_point_stitch.exclusions import filter_scans, payload_without_excluded
from open_point_stitch.lib.files import write_json_atomic
from open_point_stitch.lib.poses import ScanPose, pose_shift_m, yaw_gap_deg
from open_point_stitch.pair_filter import candidate_pairs
from open_point_stitch.pipeline import run_pairwise, screen_candidate_pairs
from open_point_stitch.placement import Exclusion, Placement, relative_transform
from open_point_stitch.prepare import preprocess_all_offloaded
from open_point_stitch.pts_file import load_folder
from open_point_stitch.server_jobs import _job, _thread_cap
from open_point_stitch.server_measurements import _hold_site_measurements, _measurement_accuracy_entry
from open_point_stitch.server_moves import (
    MoveCheck,
    _centre_shift_for_dropped_tilt,
    _decompose_pose,
    _final_placements,
    _limit_moves,
    _pick_root,
    _yaw_and_translation_only,
)
from open_point_stitch.server_placement import (
    _anchors_from_placement,
    _project_excluded_pairs,
    _read_placement,
    _record_run_pairs,
    _stamp_align,
    _stamp_last_run,
    _write_placement_merged,
    _write_timestamped_report,
)
from open_point_stitch.server_run_report import (
    _bent_scan_report,
    _choice_clues,
    _explain_run_moves,
    _held_back_rows,
    _held_back_sigma,
)
from open_point_stitch.server_tools import build_workspace

if TYPE_CHECKING:
    from open_point_stitch.server_session import App

log = logging.getLogger(__name__)


def _write_align_auto_report(out_dir: str, result: dict) -> str:
    return _write_timestamped_report(out_dir, "align_auto_pairs", {**result, **_measurement_accuracy_entry(out_dir)})


def _write_align_anchors_report(out_dir: str, result: dict) -> str:
    """Write the per-pair report of an align-from-links job. A different file prefix from automatic-align reports,
    since they are a different job kind."""
    return _write_timestamped_report(out_dir, "align_anchors_pairs", result)


def _attach_openings_and_landmarks(app: App, features, scan, prepared) -> None:
    """Attach doors and windows, and landmarks (furniture and fixtures; organic shapes already rejected), to one
    scan's features, found in the levelled frame the workspace shows. A scan without a built preview gets none and does
    not vote."""
    with app._lock:
        payload = app.payloads.get(scan.name)
    if payload is None:
        return
    level, floor_z = payload["level_rotation"], float(payload["floor_z"])
    find_openings.build_scan_openings(features, scan.points, prepared.down, level, floor_z)
    find_landmarks.build_scan_landmarks(features, prepared.down, level, floor_z)


def _open_door_progress(app: App, job_id: str):
    return lambda done, total, name: app.jobs.set_progress(job_id, "looking for open doors", f"{done}/{total}: {name}")


# How far a link may move a scan (Links button, and links as a run's second stage) unless the page says.
LINKS_MAX_SHIFT_M = 1.5


@_job("align job failed")
def _run_align(app: App, job_id: str, params: dict) -> None:
    data = _read_placement(app.out_dir)
    if data is None:
        app.jobs.fail(job_id, "No saved placement yet. Save a placement before aligning.")
        return

    # Previews build in the background, so wait for them before aligning.
    app.jobs.set_progress(job_id, "waiting for scan previews", "")
    app.wait_for_all()
    if app.build_errors:
        log.warning(
            "align: %d scan(s) never got a preview and will be treated as unknown: %s",
            len(app.build_errors),
            list(app.build_errors),
        )

    subset = params.get("scan_names")
    subset_set = set(subset) if subset else None
    # The "gpu" parameter is accepted but not used: align runs on the browser-preview point clouds, a few thousand
    # points per scan, which is not the workload the GPU tensor path
    # (open_point_stitch/align_gpu.py) was built for. Not wired up.
    max_shift = float(params.get("max_shift_m", LINKS_MAX_SHIFT_M))

    poses = {}
    locked = {}
    for s in data["scans"]:
        poses[s["name"]] = ScanPose.from_dict(s, strict=True)
        locked[s["name"]] = bool(s.get("locked", False))

    anchors = _anchors_from_placement(data)
    if not anchors:
        app.jobs.fail(
            job_id,
            "No anchors in the saved placement. Draw anchors with the Anchor tool, or name "
            "the same landmark in two scans in review, for the scans you want aligned.",
        )
        return

    app.jobs.set_progress(job_id, "aligning", f"0/{len(anchors)} anchor(s)")
    cap = _thread_cap(params)

    def progress_cb(done: int, total: int) -> None:
        app.jobs.set_progress(job_id, "aligning", f"{done}/{total} anchor(s)")

    exclusions = [Exclusion.from_dict(e) for e in data.get("exclusions", [])]
    open_doors = []
    if params.get("leave_out_open_doors", True):
        linked = {m.scan for a in anchors for m in a.members}
        scans = [s for s in load_folder(app.scans_dir) if s.name in linked]
        door_regions, open_doors = find_open_doors.open_door_regions(
            filter_scans(scans, exclusions), app.payloads, _open_door_progress(app, job_id)
        )
        exclusions = exclusions + door_regions
    with app._lock:
        align_payloads = {n: payload_without_excluded(p, exclusions) for n, p in app.payloads.items()}
    with cap:
        result = align_from_anchors(
            align_payloads,
            poses,
            anchors,
            locked,
            subset_set,
            exclusions=exclusions,
            scans_folder=app.scans_dir,
            max_shift_m=max_shift,
            reference_scan=params.get("reference_scan") or data.get("reference_scan"),
            progress_cb=progress_cb,
            should_cancel=lambda: app.jobs.is_cancel_requested(job_id),
        )

    if result.cancelled:
        # Cancelled: no pose written; whatever ran is kept only in the report.
        report = {
            "rows": [],
            "skipped_anchors": result.skipped,
            "cancelled": True,
            "n_anchors": len(anchors),
            "n_anchors_completed": result.n_anchors_completed,
        }
        _write_align_anchors_report(app.out_dir, report)
        app.jobs.finish_cancelled(job_id, report)
        return

    by_name = {s["name"]: s for s in data["scans"]}
    pose_updates: dict[str, dict] = {}
    for name, pose in result.poses.items():
        s = by_name[name]
        update = {
            "yaw_deg": round(pose.yaw_deg, 4),
            "x_m": round(pose.x_m, 5),
            "y_m": round(pose.y_m, 5),
            "z_m": round(pose.z_m, 5),
            # align_from_anchors carries pitch/roll forward unchanged; written explicitly anyway.
            "pitch_deg": round(pose.pitch_deg, 4),
            "roll_deg": round(pose.roll_deg, 4),
        }
        human = ScanPose.from_dict(s, strict=True, prefix="human_")
        if name in app.payloads:
            update["align_moved_m"] = round(pose_shift_m(app.payloads[name], human, pose), 4)
            update["align_moved_deg"] = round(yaw_gap_deg(pose.yaw_deg, s["human_yaw_deg"]), 3)
        # else: this scan's preview never built, so align_from_anchors
        # could not have moved it either (it can only move a scan whose
        # payload it has); leave whatever align_moved_* it already had.
        pose_updates[name] = update

    def _apply(fresh: dict) -> None:
        # Merge these pose updates onto what is on disk now, not the snapshot read at job start.
        fresh_by_name = {s["name"]: s for s in fresh.get("scans", [])}
        for name, update in pose_updates.items():
            s = fresh_by_name.get(name)
            if s is None:
                continue  # scan no longer in the placement
            s.update(update)
        _stamp_align(fresh, "align")
        _stamp_last_run(
            fresh,
            "align",
            {
                "n_anchors": len(anchors),
                "n_moved": len(pose_updates),
                "n_skipped_anchors": len(result.skipped),
            },
        )

    app.jobs.commit(job_id)  # writing results from here; Cancel waits
    _write_placement_merged(app.out_dir, _apply)

    report = {
        "rows": [vars(r) for r in result.rows],
        "skipped_anchors": result.skipped,
        "n_anchors": len(anchors),
        "n_anchors_completed": result.n_anchors_completed,
        "open_doors": open_doors,
    }
    _write_align_anchors_report(app.out_dir, report)
    app.jobs.finish(job_id, report)


_SEARCH_KNOBS = {
    "local_search_n": int,
    "local_search_radius_m": float,
    "local_search_yaw_deg": float,
    "local_search_height_m": float,
    "local_only_bound_m": float,
    "local_only_bound_deg": float,
    "min_improvement_frac": float,
    "scan_bound_m": float,
    "scan_bound_deg": float,
    "candidate_bound_m": float,
    "candidate_bound_deg": float,
    "proposal_gate_m": float,
    "proposal_gate_deg": float,
}


def _run_align_auto(app: App, job_id: str, params: dict) -> None:
    """Automatic align: solve from full-resolution geometry with the same registration as the stitch CLI, then
    carry the result so the root scan keeps its placed pose. With use_anchors set, a second stage runs
    align_from_anchors on this stage's result before anything is written, as one combined run."""
    if os.environ.get("OPENPOINT_DUMP_CANDIDATES"):  # measurement only: label recorded candidates by run
        os.environ["OPENPOINT_DUMP_RUN"] = job_id
    try:
        data = _read_placement(app.out_dir)
        if data is None:
            app.jobs.fail(job_id, "No saved placement yet. Save a placement before aligning.")
            return
        # Re-check one scan's links: only pairs with this scan; every other scan held for this run only.
        focus_scan = params.get("focus_scan")
        if focus_scan:
            for s in data["scans"]:
                if s["name"] != focus_scan:
                    s["locked"] = True

        placements: dict[str, Placement] = {}
        for s in data["scans"]:
            placements[s["name"]] = Placement.from_dict(s, strict=True)  # hand tilt kept for the root's target

        # The exclusion list the workspace draws, parsed the same way as load_placements.
        exclusions = [Exclusion.from_dict(e) for e in data.get("exclusions", [])]

        # Previews feed the moved-by readouts, the movement limits, links and the height settle below.
        app.jobs.set_progress(job_id, "waiting for scan previews", "")
        app.wait_for_all()

        app.jobs.set_progress(job_id, "loading full-resolution scans", "")
        scans = load_folder(app.scans_dir)
        if len(scans) < 2:
            app.jobs.fail(job_id, "Need at least 2 scans to align automatically.")
            return
        if exclusions:
            scans = filter_scans(scans, exclusions)
            log.info(
                "automatic align: %d exclusion region(s) applied across %d scan(s)",
                len(exclusions),
                len({e.scan for e in exclusions}),
            )
        # Doors standing open move between scans: this run aligns on their frames. Never saved, so exports keep them.
        open_doors = []
        if params.get("leave_out_open_doors", True):
            door_regions, open_doors = find_open_doors.open_door_regions(
                scans, app.payloads, _open_door_progress(app, job_id)
            )
            exclusions = exclusions + door_regions
            scans = filter_scans(scans, door_regions)
        # Every later step that reads preview points (links, height settle) sees them with the same cuts.
        with app._lock:
            align_payloads = {n: payload_without_excluded(p, exclusions) for n, p in app.payloads.items()}

        threads = params.get("threads")
        concurrency = max(1, int(params.get("concurrency", 1)))
        # The search voxel can be overridden per job.
        search_voxel = params.get("search_voxel_size")
        cfg_kwargs = {"concurrency": concurrency}
        if float(params.get("range_limit_m") or 0) > 0:
            cfg_kwargs["max_range_m"] = float(params["range_limit_m"])
        if search_voxel is not None:
            cfg_kwargs["search_voxel_size"] = float(search_voxel)
        if params.get("wall_tightness_weighting"):
            cfg_kwargs["wall_tightness_weighting"] = True
        cfg_kwargs["thickness_trust"] = bool(params.get("thickness_trust", True))
        cfg_kwargs["midair_trust"] = bool(params.get("midair_trust", False))
        cfg_kwargs["learned_trust"] = bool(params.get("learned_trust", False))
        cfg_kwargs["seed_judge"] = bool(params.get("seed_judge", False))
        cfg_kwargs["judge_correction"] = learn_choices.correction(app.out_dir)
        gpu_wanted = bool(params.get("gpu", False)) and limits.resolve_use_gpu(True)
        # The weighted step's search runs on the GPU whenever the run has the GPU on.
        cfg_kwargs["trust_search_on_gpu"] = gpu_wanted
        if params.get("layout_bound_mean_m") is not None:  # diagnostic override
            cfg_kwargs["local_only_layout_bound_mean_m"] = float(params["layout_bound_mean_m"])
        # Only used with seed_from_placement, the one branch that builds per-scan ScanFeatures. A job that does not
        # say takes PipelineConfig's default.
        cfg_kwargs["detector_vote_enabled"] = bool(
            params.get("detector_vote_enabled", PipelineConfig.detector_vote_enabled)
        )
        cfg_kwargs["adaptive_search_voxel"] = bool(
            params.get("adaptive_search_voxel", PipelineConfig.adaptive_search_voxel)
        )
        cfg_kwargs["use_landmarks"] = bool(params.get("use_landmarks", PipelineConfig.use_landmarks))
        cfg_kwargs["use_keypoint_solver"] = bool(params.get("use_keypoint_solver", PipelineConfig.use_keypoint_solver))
        cfg_kwargs["use_grid_aligner"] = bool(params.get("use_grid_aligner", PipelineConfig.use_grid_aligner))
        # Pairs per scan to try: the request's value, else the project's saved setting, else the default.
        screen_k = params.get("pair_screen_k", (data.get("settings") or {}).get("pair_screen_k"))
        if screen_k is not None:
            cfg_kwargs["pair_screen_k"] = max(0, int(screen_k))
        # Unseeded runs use the CUDA pipeline (two pairs at once at most, since they share one card); seeded runs
        # screen their candidates on the GPU and keep the best, or let the CPU confirm it with gpu_cpu_check.
        seeded_job = bool(params.get("seed_from_placement", False))
        use_gpu_pipeline = gpu_wanted and not seeded_job
        # The unseeded pipeline cannot move pairs off the card part way, so it checks once at the start.
        start_full = limits.card_too_full(limits.GPU_RUN_NEEDS_GB) if use_gpu_pipeline else ""
        if start_full:
            log.warning("%s; this run uses the CPU", start_full)
            use_gpu_pipeline = False
        if use_gpu_pipeline:
            cfg_kwargs["use_gpu_pipeline"] = True
            cfg_kwargs["concurrency"] = min(concurrency, 2)
        if gpu_wanted and seeded_job:
            cfg_kwargs["use_gpu_ladder"] = True
            for knob in ("gpu_verify_top", "gpu_screen_iterations"):  # measurement knobs; the page never sets them
                if params.get(knob) is not None:
                    cfg_kwargs[knob] = int(params[knob])
            cfg_kwargs["gpu_cpu_check"] = bool(params.get("gpu_cpu_check", False))
        for knob, cast in _SEARCH_KNOBS.items():  # search experiments
            if params.get(knob) is not None:
                cfg_kwargs[knob] = cast(params[knob])
        if params.get("proposals_path"):  # diagnostics only
            with open(params["proposals_path"]) as fh:
                loaded = json.load(fh)
            cfg_kwargs["proposals"] = {k: v["transform"] for k, v in loaded.items()}
            cfg_kwargs["proposal_agree"] = {k: int(v.get("agree", 0)) for k, v in loaded.items()}
        cfg_kwargs["excluded_pairs"] = _project_excluded_pairs(data)
        if (data.get("wall_model") or {}).get("thickness_m"):  # measured by the wall report
            cfg_kwargs["wall_thickness_m"] = float(data["wall_model"]["thickness_m"])
        # The reference scan (top of the page's list) is the one the solve holds still and the result is pinned to.
        reference_scan = params.get("reference_scan") or data.get("reference_scan")
        scan_names = [sc.name for sc in scans]
        if reference_scan in scan_names:
            cfg_kwargs["posegraph_reference_node"] = scan_names.index(reference_scan)
        cfg = PipelineConfig(**cfg_kwargs)

        # Each with needs a fresh limited_to() (one-shot), and the cap must not wrap the concurrent pairwise stage
        # or it deadlocks.
        def _cap():
            return _thread_cap(params)

        t_align_start = time.time()
        marks = [("start", t_align_start)]  # stage timings for the report
        # Prepare in worker processes: several Open3D calls hold the GIL for seconds, which would freeze the workspace.
        # Stoppable between scans.
        app.jobs.set_progress(job_id, "preparing scans", f"0/{len(scans)}")
        prepared = preprocess_all_offloaded(
            scans,
            cfg,
            threads=int(threads) if threads else None,
            should_cancel=lambda: app.jobs.is_cancel_requested(job_id),
            progress_cb=lambda done, total: app.jobs.set_progress(job_id, "preparing scans", f"{done}/{total}"),
        )
        if prepared is None:
            result = {
                "pairs": [],
                "cancelled": True,
                "cancelled_during": "preparing scans",
                "n_pairs_before_filter": 0,
                "n_pairs_after_filter": 0,
                "n_pairs_completed": 0,
                "n_placement_seeds": 0,
                "adjacency_method": None,
                "adjacency_padding_m": float(params.get("adjacency_padding_m", 3.0)),
                "use_gpu_pipeline": cfg.use_gpu_pipeline,
                "use_gpu_ladder": cfg.use_gpu_ladder,
                "gpu_cpu_check": cfg.gpu_cpu_check,
                "detector_vote_enabled": cfg.detector_vote_enabled,
                "adjacency_fractions": [],
                "pairwise_elapsed_s": 0.0,
                "total_elapsed_s": round(time.time() - t_align_start, 1),
            }
            _write_align_auto_report(app.out_dir, result)
            app.jobs.finish_cancelled(job_id, result)
            return
        with _cap():
            # Scans in different layers are only tried together when a drawn link joins them.
            drawn = _anchors_from_placement(data)
            all_pairs, cross_layer = layers.same_layer_pairs(
                candidate_pairs(prepared, cfg), scan_names, layers.scan_layers(data), layers.linked_scan_pairs(drawn)
            )
            # "Run from my alignment": bounded local refinement only.
            seed_from_placement = bool(params.get("seed_from_placement", False))
            # With use_anchors, a second stage runs align_from_anchors on this result (see below).
            use_anchors = bool(params.get("use_anchors", False))
            padding_m = float(params.get("adjacency_padding_m", 3.0))
            adjacency_fraction_rows: list[dict] = []
            features = None
            pair_screen_info: dict = {"used": False}
            if seed_from_placement:
                # Attempt pairs matched by static surfaces, plus those found by the raw-point measure.
                surf, fractions, features = pair_filter.feature_surface_pairs(
                    scans,
                    prepared,
                    placements,
                    cfg,
                    progress_cb=lambda detail: app.jobs.set_progress(job_id, "finding features", detail),
                )
                if cfg.detector_vote_enabled:
                    # The same per-scan pass, also given corners, with its own progress line.
                    n_placed = sum(1 for f in features if f is not None)
                    k = 0
                    for i, f in enumerate(features):
                        if f is not None:
                            k += 1
                            app.jobs.set_progress(
                                job_id,
                                "finding features",
                                f"corners, edges, doors and landmarks: {k}/{n_placed}: {scans[i].name}",
                            )
                            find_corners.build_scan_corners(f)
                            find_corners.build_scan_edges(f)
                            _attach_openings_and_landmarks(app, f, scans[i], prepared[i])
                surf_set = set(surf)
                pairs = [p for p in all_pairs if p in surf_set]
                adjacency_method = "feature"
                attempted_set = set(pairs)
                for (i, j), f in fractions.items():
                    adjacency_fraction_rows.append(
                        {
                            "a": scans[i].name,
                            "b": scans[j].name,
                            "frac": f["frac"],
                            "method": f.get("method", "feature"),
                            "radius_m": f.get("radius_m"),
                            "n_matches": f.get("n_matches"),
                            "attempted": (i, j) in attempted_set,
                        }
                    )
                log.info(
                    "automatic align: %d candidate pair(s) (all), %d after feature-surface "
                    "filtering (union: >=%.1f%% matched OR >=%.1f%% raw-point within %.2fm)",
                    len(all_pairs),
                    len(pairs),
                    cfg.adjacency_feature_min_frac * 100,
                    cfg.adjacency_surface_min_frac * 100,
                    cfg.local_only_bound_m,
                )
            else:
                # Decides which pairs are attempted (placed boxes plus padding), never the search within a pair.
                placed = pair_filter.placed_pairs(scans, placements, padding_m)
                pairs = [p for p in all_pairs if p in set(placed)]
                adjacency_method = "bbox"
                log.info(
                    "automatic align: %d candidate pair(s) (all), %d after placed-position filtering at %.1fm padding",
                    len(all_pairs),
                    len(pairs),
                    padding_m,
                )
                # Unseeded pairs take minutes each: try only each scan's best few partners.
                if not focus_scan:
                    pairs, pair_screen_info = screen_candidate_pairs(
                        prepared,
                        pairs,
                        cfg,
                        progress_cb=lambda done, total: app.jobs.set_progress(
                            job_id, "screening pairs", f"{done}/{total}"
                        ),
                    )

            if focus_scan:
                pairs = [p for p in pairs if focus_scan in (scans[p[0]].name, scans[p[1]].name)]
                log.info("automatic align: %d pair(s) with %s, the scan being re-checked", len(pairs), focus_scan)
            seeds: dict[str, np.ndarray] = {}
            if seed_from_placement:
                for i, j in pairs:
                    name_i, name_j = scans[i].name, scans[j].name
                    if name_i in placements and name_j in placements:
                        seeds[seed_key(name_i, name_j)] = relative_transform(placements[name_i], placements[name_j])
                log.info(
                    "automatic align: seeded %d of %d attempted pair(s) from the current placement",
                    len(seeds),
                    len(pairs),
                )

        prepared_gpu = None
        if cfg.use_gpu_pipeline:
            from open_point_stitch.align_gpu import prepare_all_gpu

            app.jobs.set_progress(job_id, "preparing scans on the GPU", f"{len(prepared)} scan(s)")
            prepared_gpu = prepare_all_gpu(prepared, cfg)
        marks.append(("preparing scans and finding features", time.time()))
        app.jobs.set_progress(job_id, "registering pairs", f"0/{len(pairs)}")

        def progress_cb(done: int, total: int, desc: str) -> None:
            from open_point_stitch.align_pair import gpu_busy_now

            busy = " (on the processor: the graphics card is full)" if gpu_busy_now() else ""
            app.jobs.set_progress(job_id, "registering pairs", f"{done}/{total}{busy}: {desc}")

        t_pairwise_start = time.time()
        results = run_pairwise(
            prepared,
            pairs,
            cfg,
            seeds=seeds,
            progress_cb=progress_cb,
            scans=scans,
            should_cancel=lambda: app.jobs.is_cancel_requested(job_id),
            seeded_local_only=seed_from_placement,
            features=features,
            prepared_gpu=prepared_gpu,
        )
        pairwise_elapsed_s = round(time.time() - t_pairwise_start, 1)
        marks.append(("matching pairs", time.time()))
        from open_point_stitch.align_pair import gpu_moved_pairs, gpu_stop_reason

        gpu_note = ""
        if start_full:
            gpu_note = f"{start_full[0].upper()}{start_full[1:]}, so this run used the processor, which is slower."
        elif gpu_stop_reason():
            why, moved = gpu_stop_reason(), gpu_moved_pairs()
            gpu_note = (
                f"{why[0].upper()}{why[1:]}, so {moved} of {len(pairs)} pair(s) ran on the processor "
                "while it was full, which is slower."
            )

        if len(results) < len(pairs):
            # Cancelled: return before any pose is touched, keep finished pairs in the report.
            result = {
                "pairs": [r.as_row() for r in results],
                "cancelled": True,
                "n_pairs_before_filter": len(all_pairs),
                "n_pairs_after_filter": len(pairs),
                "n_pairs_completed": len(results),
                "n_placement_seeds": len(seeds),
                "adjacency_method": adjacency_method,
                "adjacency_padding_m": padding_m,
                # Which GPU paths and whether the detector vote were on for this run.
                "use_gpu_pipeline": cfg.use_gpu_pipeline,
                "use_gpu_ladder": cfg.use_gpu_ladder,
                "gpu_cpu_check": cfg.gpu_cpu_check,
                "detector_vote_enabled": cfg.detector_vote_enabled,
                "adjacency_fractions": adjacency_fraction_rows,
                "pairwise_elapsed_s": pairwise_elapsed_s,
                "total_elapsed_s": round(time.time() - t_align_start, 1),
            }
            _write_align_auto_report(app.out_dir, result)
            app.jobs.finish_cancelled(job_id, result)
            return

        if focus_scan and not any(r.accepted for r in results):
            # A re-check where no link held is an answer, not a failure: report it and move nothing.
            app.jobs.commit(job_id)  # writing results from here; Cancel waits
            result = {
                "pairs": [r.as_row() for r in results],
                "no_link_held": focus_scan,
                "n_pairs_before_filter": len(all_pairs),
                "n_pairs_after_filter": len(pairs),
                "pairwise_elapsed_s": pairwise_elapsed_s,
                "total_elapsed_s": round(time.time() - t_align_start, 1),
            }
            _write_align_auto_report(app.out_dir, result)
            app.jobs.finish(job_id, result)
            return

        noise_stage = None
        if params.get("noise_trust"):  # diagnostics option
            app.jobs.set_progress(job_id, "measuring each scan's noise on flat walls", "")
            noise = {
                s.name: point_trust.scan_noise(s.name, s.points, placements[s.name].level_rotation)
                for s in scans
                if s.name in placements
            }
            for r in results:
                if r.accepted and r.information is not None:
                    r.information = r.information * point_trust.pair_weight(
                        noise.get(r.source_name), noise.get(r.target_name)
                    )
            noise_stage = {n: (None if v is None else round(v * 1000, 2)) for n, v in noise.items()}

        with _cap():
            app.jobs.set_progress(job_id, "solving pose graph", f"{len(scans)} scan(s)")
            # Trusted edges are the placement-adjacent pairs.
            global_result = build_and_optimize(len(scans), results, cfg, trusted_pairs=set(pairs))
        marks.append(("solving the layout", time.time()))

        largest = global_result.components[0]
        largest_set = set(largest)
        unregistered = [scans[i].name for i in range(len(scans)) if i not in largest_set]

        root_idx = _pick_root(largest, scan_names, reference_scan)
        root_name = scans[root_idx].name
        root_target = placements[root_name].matrix() if root_name in placements else np.eye(4)
        # Rigid whole-shape correction so the root scan lands exactly on its current placed pose. The root's own
        # hand-set pitch/roll must not be handed to every other scan, so they get only the yaw and translation.
        correction = root_target @ np.linalg.inv(global_result.poses[root_idx])
        correction_yaw_only = _yaw_and_translation_only(correction)

        by_name = {s["name"]: s for s in data["scans"]}
        pose_rows = []
        pose_updates: dict[str, dict] = {}
        proposals: dict[str, tuple] = {}
        best_fit: dict[int, float] = {}
        for r in results:
            if r.accepted:
                for i in (r.source, r.target):
                    best_fit[i] = max(best_fit.get(i, 0.0), float(r.fitness))
        for idx in largest:
            name = scans[idx].name
            if name not in placements or name not in by_name:
                continue
            if placements[name].locked:
                pose_rows.append(
                    {"scan": name, "applied": False, "reason": "locked; automatic align does not move a locked scan"}
                )
                continue
            # The root lands exactly on its placed pose by construction; every other scan gets only the yaw and
            # translation of the correction.
            world = root_target if idx == root_idx else correction_yaw_only @ global_result.poses[idx]
            yaw_deg, x_m, y_m, z_m, tilt_deg = _decompose_pose(
                world, placements[name].level_rotation, placements[name].floor_z
            )
            placed = placements[name]
            kept = Placement(
                name=name,
                level_rotation=placed.level_rotation,
                floor_z=placed.floor_z,
                yaw_deg=yaw_deg,
                tx=x_m,
                ty=y_m,
                tz=z_m,
                pitch_deg=placed.pitch_deg,
                roll_deg=placed.roll_deg,
            ).matrix()
            centre_shift, dropped_tilt = _centre_shift_for_dropped_tilt(world, kept, scans[idx].points.mean(axis=0))
            if params.get(
                "tilt_drop_keeps_centre", True
            ):  # the solved tilt is dropped; keep its centre, not its origin
                x_m, y_m, z_m = x_m + centre_shift[0], y_m + centre_shift[1], z_m + centre_shift[2]
            s = by_name[name]
            new_pose = ScanPose(yaw_deg=round(yaw_deg, 4), x_m=round(x_m, 5), y_m=round(y_m, 5), z_m=round(z_m, 5))
            update = {"yaw_deg": new_pose.yaw_deg, "x_m": new_pose.x_m, "y_m": new_pose.y_m, "z_m": new_pose.z_m}
            # human is the user's original hand placement, which may be much older and is never changed by an alignment.
            human = ScanPose.from_dict(s, strict=True, prefix="human_")
            if name in app.payloads:
                update["align_moved_m"] = round(pose_shift_m(app.payloads[name], human, new_pose), 4)
                update["align_moved_deg"] = round(yaw_gap_deg(new_pose.yaw_deg, s["human_yaw_deg"]), 3)
            pose_updates[name] = update
            row = {
                "scan": name,
                "applied": True,
                "residual_tilt_deg": round(tilt_deg, 3),
                "dropped_tilt_deg": round(dropped_tilt, 3),
                "centre_shift_m": [round(float(v), 4) for v in centre_shift],
            }
            pose_rows.append(row)
            proposals[name] = (new_pose, idx, row)

        # Movement limits, against the pose this run was seeded from (never the possibly stale hand placement): per
        # scan, then the whole layout, since moves each inside the per-scan limit can still add up.
        limits_relative = bool(params.get("limits_relative", False))
        limit_outcome = None
        if seed_from_placement:
            checks = [
                MoveCheck(
                    name=n,
                    start=ScanPose.from_dict(by_name[n], strict=True),
                    proposed=p[0],
                    payload=app.payloads[n],
                    anchor=p[1] == root_idx,
                    fitness=best_fit.get(p[1]),
                )
                for n, p in proposals.items()
                if n in app.payloads
            ]
            if limits_relative:
                checks += [
                    MoveCheck(
                        name=s["name"],
                        start=ScanPose.from_dict(s, strict=True),
                        proposed=ScanPose.from_dict(s, strict=True),
                        payload=app.payloads[s["name"]],
                        locked=True,
                    )
                    for s in data["scans"]
                    if s.get("locked") and s["name"] in app.payloads and s["name"] in placements
                ]
            limit_outcome = _limit_moves(
                checks,
                cfg.scan_bound_m if cfg.scan_bound_m is not None else cfg.local_only_bound_m,
                cfg.scan_bound_deg if cfg.scan_bound_deg is not None else cfg.local_only_bound_deg,
                cfg.local_only_layout_bound_mean_m,
                relative=limits_relative,
            )
            for n, (new_pose, _, row) in proposals.items():
                kept = limit_outcome.final.get(n, new_pose)
                if kept == new_pose:
                    continue
                s = by_name[n]
                human = ScanPose.from_dict(s, strict=True, prefix="human_")
                if n not in limit_outcome.capped or limit_outcome.layout_tripped or not limits_relative:
                    kept = ScanPose.from_dict(s, strict=True)  # back to where this run started
                else:  # carried with the layout
                    kept = ScanPose(
                        yaw_deg=round(kept.yaw_deg, 4),
                        x_m=round(kept.x_m, 5),
                        y_m=round(kept.y_m, 5),
                        z_m=round(kept.z_m, 5),
                    )
                # align_moved_m/deg keep reporting real distance from the ORIGINAL hand placement, so the
                # "moved by align" readout and Revert still mean what they always have.
                pose_updates[n] = {
                    "yaw_deg": kept.yaw_deg,
                    "x_m": kept.x_m,
                    "y_m": kept.y_m,
                    "z_m": kept.z_m,
                    "align_moved_m": round(pose_shift_m(app.payloads[n], human, kept), 4),
                    "align_moved_deg": round(yaw_gap_deg(kept.yaw_deg, s["human_yaw_deg"]), 3),
                }
                row["residual_tilt_deg"] = None  # the solved pose was discarded
                if n in limit_outcome.capped:
                    row["kept_placement_bound_exceeded"] = True
                if limit_outcome.layout_tripped and (n not in limit_outcome.capped or limits_relative):
                    row["layout_bound_exceeded"] = True
            for r in limit_outcome.rejected:
                log.info(
                    "%s: %s limit refused a %.2fm/%.1fdeg correction (measured %s, fit %s)",
                    r["scan"],
                    r["limit"],
                    r["correction_m"],
                    r["correction_deg"] or 0.0,
                    r["measured"],
                    r["fitness"],
                )
        layout_bound_tripped = bool(limit_outcome and limit_outcome.layout_tripped)
        mean_shift_m = limit_outcome.mean_shift_m if limit_outcome else 0.0

        # Second stage: the user's links refine this job's result (align_from_anchors), so a link can move a scan the
        # geometry search moved or left alone.
        anchor_stage = None
        if use_anchors:
            stage2_anchors = _anchors_from_placement(data)
            if not stage2_anchors:
                anchor_stage = {"n_anchors": 0}
            else:
                app.jobs.set_progress(job_id, "applying your anchors", f"0/{len(stage2_anchors)} anchor(s)")
                anchor_poses: dict[str, ScanPose] = {}
                anchor_locked: dict[str, bool] = {}
                for s in data["scans"]:
                    u = pose_updates.get(s["name"], {})
                    anchor_poses[s["name"]] = ScanPose.from_dict({**s, **u}, strict=True)
                    anchor_locked[s["name"]] = bool(s.get("locked", False))
                # Not the library's 8 m default: this refines an already-seeded position, and 8 m allowed runaway moves.
                anchor_result = align_from_anchors(
                    align_payloads,
                    anchor_poses,
                    stage2_anchors,
                    anchor_locked,
                    None,
                    exclusions=exclusions,
                    scans_folder=app.scans_dir,
                    max_shift_m=float(params.get("max_shift_m", LINKS_MAX_SHIFT_M)),
                    reference_scan=root_name,
                    progress_cb=lambda done, total: app.jobs.set_progress(
                        job_id, "applying your anchors", f"{done}/{total} anchor(s)"
                    ),
                    should_cancel=lambda: app.jobs.is_cancel_requested(job_id),
                )
                if anchor_result.cancelled:
                    # The geometry stage above already finished and is kept below - only this
                    # stage's own partial work is discarded, same reasoning align_from_anchors
                    # already gives for why a partial graph.solve() answers nothing.
                    anchor_stage = {
                        "cancelled": True,
                        "n_anchors": len(stage2_anchors),
                        "n_anchors_completed": anchor_result.n_anchors_completed,
                    }
                else:
                    for name, pose in anchor_result.poses.items():
                        update = pose_updates.setdefault(name, {})
                        update.update(
                            {
                                "yaw_deg": round(pose.yaw_deg, 4),
                                "x_m": round(pose.x_m, 5),
                                "y_m": round(pose.y_m, 5),
                                "z_m": round(pose.z_m, 5),
                            }
                        )
                        s = by_name.get(name)
                        if s is not None and name in app.payloads:
                            human = ScanPose.from_dict(s, strict=True, prefix="human_")
                            update["align_moved_m"] = round(pose_shift_m(app.payloads[name], human, pose), 4)
                            update["align_moved_deg"] = round(yaw_gap_deg(pose.yaw_deg, s["human_yaw_deg"]), 3)
                    anchor_stage = {
                        "rows": [vars(r) for r in anchor_result.rows],
                        "skipped_anchors": anchor_result.skipped,
                        "n_anchors": len(stage2_anchors),
                        "n_anchors_completed": anchor_result.n_anchors_completed,
                    }

        # Last: settle heights on floors and ceilings that overlapping scans share, for scans this run could move;
        # skipped when the whole run was declined.
        marks.append(("limits and links stage", time.time()))
        height_stage = None
        if params.get("height_settle", True) and not layout_bound_tripped:
            app.jobs.set_progress(job_id, "settling heights on shared floors and ceilings", "")
            settle_poses: dict[str, ScanPose] = {}
            for s in data["scans"]:
                u = pose_updates.get(s["name"], {})
                settle_poses[s["name"]] = ScanPose.from_dict({**s, **u}, strict=True)
            locked_names = {s["name"] for s in data["scans"] if s.get("locked")}
            # Floors and ceilings marked in review.
            floor_marks = {
                s["name"]: [float(s[k]) for k in ("floor_h_m", "ceiling_h_m") if s.get(k) is not None]
                for s in data["scans"]
            }
            floor_marks = {n: v for n, v in floor_marks.items() if v}
            settle_pieces = None
            if params.get("settle_on_pieces", False):  # off by default
                settle_pieces = find_floors_ceilings.pieces_for_scans(
                    app.scans_dir,
                    build_workspace.cache_dir_for(app.out_dir),
                    app.payloads,
                    data,
                    [s["name"] for s in data["scans"]],
                    progress=lambda i, n, name: app.jobs.set_progress(
                        job_id, "finding each scan's floors and ceilings", f"{i + 1}/{n}: {name}"
                    ),
                )
            settle_dz, settle_gaps = find_floors_ceilings.settle(
                align_payloads,
                settle_poses,
                locked_names,
                only=set(pose_updates) - locked_names,
                marks=floor_marks,
                pieces=settle_pieces,
                along_normal=bool(params.get("settle_along_normal", True)),
                layer_of=layers.scan_layers(data),
            )
            for name, d in settle_dz.items():
                pose_updates[name]["z_m"] = round(settle_poses[name].z_m + d, 5)
            height_stage = {
                "n_pairs": len(settle_gaps),
                "dz_m": {n: round(d, 4) for n, d in settle_dz.items()},
                "marked": sorted(floor_marks),
                "on_pieces": sorted(n for n, v in (settle_pieces or {}).items() if v and n not in floor_marks),
            }

        # Why each scan moved and what that did to its other links; the guard keeps back a scan whose move made a
        # good link worse.
        marks.append(("height settle", time.time()))
        app.jobs.set_progress(job_id, "explaining each move", "")
        move_report = _explain_run_moves(
            placements, pose_updates, prepared, results, bool(params.get("collateral_guard", True))
        )
        for name in move_report["kept_back"]:
            s = by_name[name]
            pose_updates[name] = {
                **pose_updates[name],
                "yaw_deg": s["yaw_deg"],
                "x_m": s["x_m"],
                "y_m": s["y_m"],
                "z_m": s["z_m"],
            }
        # Surface thickness where each held-back scan meets the neighbours involved, for the workspace's best blend.
        held_sigma = (
            _held_back_sigma(move_report, prepared, _final_placements(placements, pose_updates), cfg)
            if move_report["kept_back"]
            else {}
        )
        # Clues for learning from the user's answers (and hand moves that undo this run), when learning is on.
        choice_clues = {}
        if learn_choices.learning_on(learn_choices.user_dir(app.out_dir)):
            app.jobs.set_progress(job_id, "noting what each move looked like", "")
            moved_too = bool((data.get("settings") or {}).get("hand_log", True))
            final_now = _final_placements(placements, pose_updates)
            choice_clues = _choice_clues(
                move_report, placements, final_now, prepared, features, results, cfg, moved_too
            )
        clue_path = os.path.join(app.out_dir, learn_choices.RUN_CLUES_FILE)
        if choice_clues:
            write_json_atomic(clue_path, choice_clues)
        elif os.path.exists(clue_path):
            os.remove(clue_path)  # an older run's clues must never be read as this run's

        # What this run used, saved in last_run and returned in the result alike.
        run_settings = {
            "n_pairs_before_filter": len(all_pairs),
            "n_placement_seeds": len(seeds),
            "adjacency_method": adjacency_method,
            "adjacency_padding_m": padding_m,
            "use_gpu_pipeline": cfg.use_gpu_pipeline,
            "use_gpu_ladder": cfg.use_gpu_ladder,
            "gpu_cpu_check": cfg.gpu_cpu_check,
            "detector_vote_enabled": cfg.detector_vote_enabled,
            "use_anchors": use_anchors,
            "layout_bound_tripped": layout_bound_tripped,
            "layout_mean_shift_m": round(mean_shift_m, 4),
        }

        def _apply(fresh: dict) -> None:
            # Merge onto the current on-disk placement, including the links stage above, if any.
            fresh_by_name = {s["name"]: s for s in fresh.get("scans", [])}
            for name, update in pose_updates.items():
                s = fresh_by_name.get(name)
                if s is None:
                    continue
                s.update(update)

            # Persist each link's outcome and both sides' poses at landing time, so a reload can show them.
            def _pose_at_landing(name: str) -> list | None:
                s = fresh_by_name.get(name)
                if s is None:
                    return None
                return [s.get("x_m", 0.0), s.get("y_m", 0.0), s.get("yaw_deg", 0.0)]

            _record_run_pairs(
                fresh,
                [
                    {
                        **r.as_row(),
                        "a_pose_at_align": _pose_at_landing(r.source_name),
                        "b_pose_at_align": _pose_at_landing(r.target_name),
                    }
                    for r in results
                ],
            )
            # "align_auto_anchors" only when the links stage actually applied something.
            stamp_kind = "align_auto_anchors" if (anchor_stage and anchor_stage.get("n_anchors")) else "align_auto"
            _stamp_align(fresh, stamp_kind)
            # Persist the filter and seed counts in last_run.
            _stamp_last_run(
                fresh,
                stamp_kind,
                {
                    "n_pairs_attempted": len(pairs),
                    "n_accepted": sum(1 for r in results if r.accepted),
                    "connected": global_result.connected,
                    "n_unregistered": len(unregistered),
                    "elapsed_s": round(time.time() - t_align_start, 1),
                    **run_settings,
                    "n_anchors": (anchor_stage or {}).get("n_anchors", 0),
                    "bent_scans": [
                        {"scan": f["scan"], "kind": f["kind"], "text": f["text"]} for f in bent_report["flags"]
                    ],
                    # Moves the guard kept back, so the workspace can show them A/B after a reload: where the scan stayed,
                    # where the run wanted it, and the fits (other scan, before, after) the move helped and hurt.
                    "held_back": learn_choices.least_sure_first(
                        _held_back_rows(move_report, by_name, held_sigma),
                        choice_clues,
                        cfg.judge_correction,
                    ),
                },
            )

        marks.append(("explaining moves", time.time()))
        app.jobs.set_progress(job_id, "checking for bent scans", "")
        with app._lock:
            payloads_now = wall_checks.with_wall_edits(dict(app.payloads), wall_checks.edits_by_scan(data))
        bent_report = _bent_scan_report(
            scans, _final_placements(placements, pose_updates), payloads_now, layers.joined_rule(data, drawn)
        )
        marks.append(("bent-scan check", time.time()))
        app.jobs.commit(job_id)  # writing results from here; Cancel waits
        _write_placement_merged(app.out_dir, _apply)
        measurement_hold = _hold_site_measurements(
            app.out_dir,
            bool(params.get("hold_measurements", (data.get("settings") or {}).get("hold_measurements", True))),
        )

        result = {
            "pairs": layers.mark_cross_layer([r.as_row() for r in results], layers.scan_layers(data)),
            "layers": layers.layer_report(data, drawn, len(cross_layer)),
            "poses": pose_rows,
            "measurement_hold": measurement_hold,  # None when off or the project has no usable measurement
            "n_odometry_edges": global_result.n_odometry_edges,
            "n_loop_edges": global_result.n_loop_edges,
            "connected": global_result.connected,
            "unregistered": unregistered,
            # Counts before and after filtering, plus wall clock.
            **run_settings,
            "n_pairs_after_filter": len(pairs),
            "adjacency_fractions": adjacency_fraction_rows,
            "pair_screen": pair_screen_info,
            "pairwise_elapsed_s": pairwise_elapsed_s,
            "total_elapsed_s": round(time.time() - t_align_start, 1),
            "stage_seconds": {name: round(t - marks[k][1], 1) for k, (name, t) in enumerate(marks[1:])},
            # The links stage's report, or None when use_anchors was not set. {"n_anchors": 0} means it was set but
            # nothing was saved to apply.
            "anchor_stage": anchor_stage,
            "open_doors": open_doors,  # doors this run left out, one row each
            "height_stage": height_stage,  # None when turned off or the run was declined
            "noise_mm": noise_stage,  # each scan's flat-wall noise when noise_trust was on, else None
            "moves": move_report["moves"],  # one plain-language account per moved scan
            "move_summary": move_report["summary"],
            "move_suggestions": move_report["suggestions"],  # solved poses the guard kept back
            "bent_scans": bent_report,  # reports only; moves nothing
            # Every correction a movement limit threw away: which limit, how big, and the best fit behind it.
            "limits_measured": "against the other scans" if limits_relative else "from where each scan started",
            "rejected_corrections": limit_outcome.rejected if limit_outcome else [],
            "layout_common_move": limit_outcome.common if limit_outcome else None,
            "reference_scan": root_name,  # the scan this run was pinned to
            # Why the run used the CPU though the GPU was on, or "".
            "gpu_note": gpu_note,
        }
        _write_align_auto_report(app.out_dir, result)
        app.jobs.finish(job_id, result)
    except Exception as exc:  # noqa: BLE001 - job errors must reach the job, not the log alone
        log.exception("automatic align job failed")
        app.jobs.fail(job_id, f"{type(exc).__name__}: {exc}")
