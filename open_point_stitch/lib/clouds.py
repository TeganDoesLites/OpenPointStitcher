"""Point arrays to and from Open3D clouds."""

from __future__ import annotations

import copy
import functools
import hashlib
import threading

import numpy as np
import open3d as o3d


PER_POINT_KEYS = ("xy", "h", "rgb", "agreement")   # a preview payload's lists with one entry per point


def payload_subset(payload: dict, keep: np.ndarray) -> dict:
    """The preview payload with only the points where keep is True: every per-point list is cut the same way and
    marked stairs are renumbered to the points that remain."""
    keep = np.asarray(keep, dtype=bool)
    out = dict(payload)
    for k in PER_POINT_KEYS:
        if payload.get(k) is None:
            continue
        v = np.asarray(payload[k], dtype=float if k in ("xy", "h") else None)
        out[k] = v.reshape(-1, 2)[keep].ravel() if k == "xy" else v[keep]
    if payload.get("stairs"):
        stairs = np.asarray(payload["stairs"], dtype=int)
        out["stairs"] = (np.cumsum(keep) - 1)[stairs[keep[stairs]]].tolist()
    return out


def as_cloud(points: np.ndarray, colors: np.ndarray | None = None,
             normals: np.ndarray | None = None) -> o3d.geometry.PointCloud:
    """An Open3D cloud holding copies of the given N x 3 arrays; colours in 0..1."""
    pcd = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(points))
    if normals is not None:
        pcd.normals = o3d.utility.Vector3dVector(normals)
    if colors is not None:
        pcd.colors = o3d.utility.Vector3dVector(colors)
    return pcd


def _key_part(v) -> bytes:
    if isinstance(v, np.ndarray):
        return v.tobytes() + str(v.shape).encode()
    return repr(v).encode()


def memo_by_cloud(maxsize: int = 64, copy_result: bool = True):
    """Remember f(cloud, ...) by the cloud's points and normals and the other arguments, so per-scan work asked for
    by every pair (levelling, walls) runs once per scan. Hashing a 200k-point cloud takes a few milliseconds. Each
    caller gets its own deep copy (copy_result), so nothing a caller changes leaks into the next; turn that off
    only for results every caller just reads."""
    def wrap(fn):
        store: dict[bytes, object] = {}
        lock = threading.Lock()

        @functools.wraps(fn)
        def inner(pcd, *args, **kwargs):
            h = hashlib.sha1(np.asarray(pcd.points).tobytes())
            if pcd.has_normals():
                h.update(np.asarray(pcd.normals).tobytes())
            for v in args:
                h.update(_key_part(v))
            for k in sorted(kwargs):
                h.update(k.encode() + _key_part(kwargs[k]))
            key = h.digest()
            with lock:
                hit = store.get(key)
            if hit is None:
                hit = fn(pcd, *args, **kwargs)
                with lock:
                    if len(store) >= maxsize:
                        store.pop(next(iter(store)))
                    store[key] = hit
            return copy.deepcopy(hit) if copy_result else hit
        inner.cache_clear = store.clear
        return inner
    return wrap


def peel_planes(work: o3d.geometry.PointCloud, distance_threshold: float, seed: int, min_support: int,
                rounds: int):
    """Yield (model, inliers, cloud before removal) for up to `rounds` RANSAC planes, each taken out of the cloud
    before the next is searched. Stops when fewer than min_support points are left or found. Runs single-threaded
    with the seed set inside the lock: RANSAC's guesses race across threads. Breaking out of the loop ends it."""
    from ..limits import single_threaded
    with single_threaded():
        try:
            o3d.utility.random.seed(int(seed))
        except Exception:
            pass
        for _ in range(rounds):
            if len(work.points) < min_support:
                return
            try:
                model, inliers = work.segment_plane(distance_threshold=distance_threshold, ransac_n=3,
                                                    num_iterations=2000)
            except RuntimeError:
                return
            if len(inliers) < min_support:
                return
            before, work = work, work.select_by_index(inliers, invert=True)
            yield model, inliers, before
