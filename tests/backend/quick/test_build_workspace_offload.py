"""server.py builds previews (build_scan_payload_cached) in a worker process, not the request thread. The payload
a scan's preview gets must be the same either way."""
from __future__ import annotations

import concurrent.futures
import multiprocessing
import os
import tempfile

import numpy as np

import build_workspace  # noqa: E402
from rooms import write_corner_room as _write_room


def test_offloaded_payload_is_identical_to_in_process():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "room.pts")
        _write_room(path, 1)
        cache_a = os.path.join(tmp, "cache_a")
        cache_b = os.path.join(tmp, "cache_b")

        inproc, was_cached_inproc = build_workspace.build_scan_payload_cached(path, cache_a)

        ctx = multiprocessing.get_context("spawn")
        with concurrent.futures.ProcessPoolExecutor(max_workers=1, mp_context=ctx) as pool:
            offloaded, was_cached_off = pool.submit(
                build_workspace.build_scan_payload_cached, path, cache_b).result()

        assert not was_cached_inproc and not was_cached_off  # both a fresh build, not a cache hit
        assert inproc.keys() == offloaded.keys()
        for key in inproc:
            a, b = inproc[key], offloaded[key]
            if isinstance(a, float):
                assert a == b, f"{key}: {a} != {b}"
            else:
                assert a == b, f"{key}: differs between in-process and offloaded"


def test_a_second_call_through_the_pool_hits_the_cache():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "room.pts")
        _write_room(path, 2)
        cache_dir = os.path.join(tmp, "cache")

        ctx = multiprocessing.get_context("spawn")
        with concurrent.futures.ProcessPoolExecutor(max_workers=1, mp_context=ctx) as pool:
            first, was_cached_1 = pool.submit(
                build_workspace.build_scan_payload_cached, path, cache_dir).result()
            second, was_cached_2 = pool.submit(
                build_workspace.build_scan_payload_cached, path, cache_dir).result()

        assert not was_cached_1 and was_cached_2
        assert first == second


def test_keeping_the_iphones_level_leaves_the_scan_unturned_and_still_finds_its_floor():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "room.pts")
        _write_room(path, 4, drop=1.2, tip_deg=2.0)
        plain = build_workspace.preview_options({})
        kept = build_workspace.preview_options({}, keep_level_scans=["room"])
        p_plain, _ = build_workspace.build_scan_payload_cached(path, os.path.join(tmp, "a"), None, None, plain)
        p_kept, _ = build_workspace.build_scan_payload_cached(path, os.path.join(tmp, "a"), None, None, kept)
        assert not np.allclose(p_plain["level_rotation"], np.eye(3)), "the plain build should level to the floor"
        assert np.allclose(p_kept["level_rotation"], np.eye(3)), p_kept["level_rotation"]
        assert abs(p_kept["tilt"] - 2.0) < 0.5, f"the floor's own slope is still reported: {p_kept['tilt']}"
        assert abs(p_kept["floor_z"] - (-1.2 / np.cos(np.radians(2.0)))) < 0.02, p_kept["floor_z"]
        assert build_workspace.load_cached_payload(path, os.path.join(tmp, "a"), options=kept) == p_kept
        assert build_workspace.load_cached_payload(path, os.path.join(tmp, "a"), options=plain) == p_plain, \
            "the plain saved preview must survive next to the kept-level one"
        other = build_workspace.preview_options({}, keep_level_scans=["some other scan"])
        assert build_workspace._cache_key(path, other) == build_workspace._cache_key(path, plain), \
            "another scan's switch must not invalidate this scan's saved preview"


def test_levelling_off_for_the_project_keeps_every_scan_at_the_iphones_level():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "room.pts")
        _write_room(path, 4, drop=1.2, tip_deg=2.0)
        off = build_workspace.preview_options({"level_tilt_deg": 0})
        p_off, _ = build_workspace.build_scan_payload_cached(path, os.path.join(tmp, "a"), None, None, off)
        assert np.allclose(p_off["level_rotation"], np.eye(3)), p_off["level_rotation"]
        assert abs(p_off["tilt"] - 2.0) < 0.5, p_off["tilt"]


def test_the_levelling_setting_reaches_the_worker_and_its_saved_preview_is_found_again():
    # Builds run in fresh worker processes, which never see a setting changed in the server process, so settings must
    # be passed in and be part of the cache key.
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "room.pts")
        _write_room(path, 3, tip_deg=5.0)                     # the whole room tipped 5 degrees
        strict = build_workspace.preview_options({"level_tilt_deg": 3})
        loose = build_workspace.preview_options({})
        ctx = multiprocessing.get_context("spawn")
        with concurrent.futures.ProcessPoolExecutor(max_workers=1, mp_context=ctx) as pool:
            p_strict, _ = pool.submit(build_workspace.build_scan_payload_cached, path, os.path.join(tmp, "a"), None, None,
                                      strict).result()
            p_loose, _ = pool.submit(build_workspace.build_scan_payload_cached, path, os.path.join(tmp, "b"), None, None,
                                     loose).result()
        assert abs(p_loose["tilt"] - 5.0) < 0.5, p_loose["tilt"]          # 15 degrees allowed: straightened
        assert p_strict["tilt"] < 1.0, p_strict["tilt"]                    # 3 allowed: left as it is
        assert build_workspace.load_cached_payload(path, os.path.join(tmp, "a"), options=strict) == p_strict
        assert build_workspace.load_cached_payload(path, os.path.join(tmp, "a"), options=loose) is None
