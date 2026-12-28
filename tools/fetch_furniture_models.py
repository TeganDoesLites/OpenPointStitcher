"""Fetch real furniture for the made-up training rooms (tests/support/furnished_rooms.py): models from Amazon Berkeley
Objects, thinned to a few thousand triangles with one colour each, one .npz per product.

    python tools/fetch_furniture_models.py catalogue_folder [--per-kind 40]

Only training uses these; the tool itself ships none of them and never downloads anything. Needs trimesh and
fast-simplification on top of the image (pip install trimesh fast-simplification), and about 15 MB of download per
model, not kept.

Amazon Berkeley Objects (https://amazon-berkeley-objects.s3.amazonaws.com) is licensed CC BY 4.0. Credit: Amazon.com
for the data, images and 3D models; the dataset by Matthieu Guillaumin, Thomas Dideriksen, Kenan Deng, Himanshu Arora
(Amazon.com), Jasmine Collins and Jitendra Malik (UC Berkeley)."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

BASE = "https://amazon-berkeley-objects.s3.amazonaws.com"
FACES = 3000
# kind -> (review label, product types, least and most (width, height, depth) in metres). The sizes throw out parts,
# sets and models made in the wrong unit.
KINDS = {
    "chair": ("chair", ("CHAIR", "BEAN_BAG_CHAIR"), (0.38, 0.6, 0.4), (1.1, 1.3, 1.1)),
    "stool": ("chair", ("STOOL_SEATING",), (0.28, 0.4, 0.28), (0.6, 1.2, 0.6)),
    "sofa": ("sofa", ("SOFA",), (1.2, 0.6, 0.7), (3.2, 1.2, 2.2)),
    "coffee table": ("table", ("TABLE",), (0.5, 0.3, 0.4), (1.5, 0.55, 1.1)),
    "desk": ("table", ("DESK", "TABLE"), (0.9, 0.68, 0.4), (2.4, 1.1, 1.1)),
    "bed": ("bed", ("BED", "BED_FRAME"), (0.9, 0.25, 1.85), (2.3, 1.7, 2.5)),
    "bookshelf": ("bookshelf", ("SHELF",), (0.4, 0.8, 0.2), (2.0, 2.4, 0.6)),
    "cabinet": ("cabinet", ("CABINET",), (0.4, 0.6, 0.25), (2.2, 2.4, 0.75)),
    "dresser": ("furniture", ("DRESSER", "CABINET"), (0.4, 0.4, 0.3), (2.0, 1.4, 0.7)),
    "clutter": ("clutter", ("PLANTER", "STORAGE_BOX", "VASE"), (0.15, 0.2, 0.15), (0.8, 1.6, 0.8)),
}  # fmt: skip


def _get(path: str) -> bytes:
    with urllib.request.urlopen(f"{BASE}/{path}", timeout=120) as r:
        return r.read()


def choose(per_kind: int, seed: int = 0) -> list[tuple[str, str, str]]:
    """(kind, model id, path) for up to per_kind models of each kind, no model twice."""
    rows = csv.DictReader(io.StringIO(gzip.decompress(_get("3dmodels/metadata/3dmodels.csv.gz")).decode()))
    models = {r["3dmodel_id"]: r for r in rows}
    types = {}
    with ThreadPoolExecutor(8) as pool:
        for blob in pool.map(_get, [f"listings/metadata/listings_{i:x}.json.gz" for i in range(16)]):
            for line in gzip.decompress(blob).decode().splitlines():
                item = json.loads(line)
                if item.get("3dmodel_id") in models:
                    types[item["3dmodel_id"]] = item["product_type"][0]["value"]
    rng, taken, out = np.random.default_rng(seed), set(), []
    for kind, (_, wanted, least, most) in KINDS.items():
        fits = []
        for i in sorted(set(types) - taken):
            size = [float(models[i][f"extent_{a}"]) for a in "xyz"]
            if types[i] in wanted and all(lo <= v <= hi for lo, v, hi in zip(least, size, most)):
                fits.append(i)
        for i in rng.permutation(fits)[:per_kind]:
            taken.add(str(i))
            out.append((kind, str(i), models[i]["path"]))
        print(f"{kind}: {min(len(fits), per_kind)} of {len(fits)}", flush=True)
    return out


def convert(blob: bytes):
    """A .glb as (v, f, colour): z up, facing -y, centred over its footprint, standing on z = 0."""
    import fast_simplification
    import trimesh
    from scipy.spatial import cKDTree

    mesh = trimesh.load(io.BytesIO(blob), file_type="glb").to_geometry()
    v, f = np.asarray(mesh.vertices, float), np.asarray(mesh.faces)
    colour = np.asarray(mesh.visual.to_color().vertex_colors)[:, :3][f].mean(axis=1)
    centre = v[f].mean(axis=1)
    if len(f) > FACES:
        joined = trimesh.Trimesh(v, f, process=True)  # seams in the texture split vertices: join them first
        joined.merge_vertices(merge_tex=True, merge_norm=True)
        v, f = fast_simplification.simplify(
            np.asarray(joined.vertices, np.float32), np.asarray(joined.faces, np.int32), target_count=FACES
        )
        colour = colour[cKDTree(centre).query(v[f].mean(axis=1))[1]]
    v = np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])  # glTF: y up, front +z
    v -= [*(v[:, :2].min(axis=0) + v[:, :2].max(axis=0)) / 2, v[:, 2].min()]
    return v.astype(np.float32), f.astype(np.int32), np.clip(colour, 0, 255).astype(np.uint8)


def fetch_models() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder")
    ap.add_argument("--per-kind", type=int, default=40)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    os.makedirs(args.folder, exist_ok=True)

    def one(job):
        kind, name, path = job
        out = os.path.join(args.folder, f"{name}.npz")
        if os.path.exists(out):
            return True
        try:
            v, f, colour = convert(_get(f"3dmodels/original/{path}"))
        except Exception as exc:  # one odd model must not stop the rest
            print(f"  skipped {name}: {exc}", flush=True)
            return False
        np.savez_compressed(out, v=v, f=f, colour=colour, kind=kind, label=KINDS[kind][0])
        return True

    jobs = choose(args.per_kind)
    with ThreadPoolExecutor(args.workers) as pool:
        ok = sum(pool.map(one, jobs))
    print(f"{ok} of {len(jobs)} models in {args.folder}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(fetch_models())
