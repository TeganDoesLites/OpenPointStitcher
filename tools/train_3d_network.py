"""Train a 3D network (a residual U-Net on 5 cm blocks) that sees each point at several distances, from its neighbours
out to the whole crop of 6.4 x 6.4 x 3.2 m, to name the points of a scan. It learns from the made-up rooms, then from
hand-labelled scans, and is judged on real scans it has not seen. Needs a graphics card. Two steps:

    python tools/train_3d_network.py prepare OUT PROJECT... --rooms 2000    # needs the tool's own Python packages
    python tools/train_3d_network.py train OUT --hours 4                    # needs only numpy and PyTorch

Nothing in the tool uses this network yet."""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

BLOCK_M = 0.05
GRID = (128, 128, 64)
# Before scanned rooms, the same things outright: (blocks, average spacing of the points from and to, share seen only
# from where a person might stand, share of blocks to get right before going on).
STAGES = ((0.025, 0.005, 0.015, 0.0, 0.95), (0.025, 0.015, 0.025, 0.5, 0.95),
          (0.05, 0.025, 0.04, 0.7, 0.95), (0.05, 0.04, 0.10, 0.8, 0.75))  # fmt: skip
BELOW_M = 0.2  # a crop starts this far under the floor
FURNITURE = {
    "fridge",
    "oven",
    "dishwasher",
    "washer",
    "counter top",
    "bed",
    "bookshelf",
    "sofa",
    "table",
    "chair",
    "clutter",
}


def use_plain_points():
    """The other training tools with their hand-made features swapped for each point's place and colour."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path[:0] = [root, os.path.join(root, "tools"), os.path.join(root, "tests", "support")]
    import train_on_made_up_rooms as rooms
    from open_point_stitch import point_labels as pl

    def place_and_colour(levelled, colours, raw):
        if colours is None:
            colours = np.full((len(levelled), 3), 0.5)
        c = np.asarray(colours, float)
        return np.column_stack([levelled, c / 255.0 if c.max(initial=0) > 1.5 else c]).astype(np.float32)

    pl.features, pl.FEATURES = place_and_colour, ("place and colour",)
    rooms.PER_CLASS_PER_ROOM, rooms.NOT_LEARNED = 10**9, {"none"}
    return rooms, pl


def whole_room(job):
    """One made-up room outright, before any scanning: every triangle in it with its colour and label."""
    folder, seed = job
    path = os.path.join(folder, f"whole-{seed:06d}.npz")
    if os.path.exists(path):
        return
    rooms = use_plain_points()[0]
    import furnished_rooms as fr

    scene = fr.scene_of(fr.furnish(np.random.default_rng(seed), catalogue=rooms._CATALOGUE))
    np.savez_compressed(path + ".part.npz", t=np.rint(scene.v[scene.f] * 1000).astype(np.int16), y=scene.label,
                        c=np.rint(np.clip(scene.colour, 0, 1) * 255).astype(np.uint8), names=np.array(fr.LABELS),
                        finish=scene.finish, seed=scene.seed, lamps=scene.lamps.astype(np.float32))  # fmt: skip
    os.replace(path + ".part.npz", path)


def plain_room(job):
    use_plain_points()[0].make_one(job)


def prepare(args) -> int:
    rooms, pl = use_plain_points()
    assert FURNITURE == set(pl.FURNITURE_KINDS), set(pl.FURNITURE_KINDS) ^ FURNITURE
    folder, work = os.path.join(args.out, "rooms"), os.path.join(args.out, "work")
    os.makedirs(folder, exist_ok=True)
    os.makedirs(work, exist_ok=True)
    n = 0
    for project in args.projects:
        for t in rooms.tpl.scan_table(project, work, frozenset(args.skip)):
            place = os.path.basename(os.path.normpath(project))
            np.savez(os.path.join(args.out, f"real-{n:03d}.npz"), x=t["x"], y=np.asarray(t["y"]), place=place,
                     names=np.array(t["classes"], dtype=str))  # fmt: skip
            n += 1
    print(f"{n} labelled scans", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(args.workers, initializer=rooms._start, initargs=(args.catalogue,)) as pool:
        for _ in pool.map(whole_room, [(folder, 10**5 + k) for k in range(args.whole)], chunksize=4):
            pass
        print(f"{args.whole} whole rooms, {time.time() - t0:.0f}s", flush=True)
        for i, _ in enumerate(pool.map(plain_room, [(folder, k) for k in range(args.rooms)], chunksize=4), 1):
            if i % 200 == 0 or i == args.rooms:
                print(f"{i} of {args.rooms} rooms, {time.time() - t0:.0f}s", flush=True)
    return 0


def network(n_classes: int, width: int):
    """Residual U-Net: full detail, then blocks of 10, 20, 40 and 80 cm, and back up."""
    import torch
    from torch import nn

    class Block(nn.Module):
        def __init__(self, a, b):
            super().__init__()
            self.go = nn.Sequential(nn.Conv3d(a, b, 3, padding=1, bias=False), nn.GroupNorm(8, b), nn.SiLU(),
                                    nn.Conv3d(b, b, 3, padding=1, bias=False), nn.GroupNorm(8, b))  # fmt: skip
            self.skip = nn.Conv3d(a, b, 1) if a != b else nn.Identity()

        def forward(self, x):
            return nn.functional.silu(self.go(x) + self.skip(x))

    class UNet(nn.Module):
        def __init__(self):
            super().__init__()
            w = [width, width * 2, width * 4, width * 8, width * 8]
            self.first = Block(5, w[0])
            self.shrink = nn.ModuleList(nn.Conv3d(a, b, 2, stride=2) for a, b in zip(w, w[1:]))
            self.down = nn.ModuleList(nn.Sequential(Block(b, b), Block(b, b)) for b in w[1:])
            self.grow = nn.ModuleList(nn.ConvTranspose3d(b, a, 2, stride=2) for a, b in zip(w, w[1:]))
            self.up = nn.ModuleList(Block(2 * a, a) for a in w[:-1])
            self.last = nn.Conv3d(w[0], n_classes, 1)

        def forward(self, x):
            x = self.first(x)
            kept = []
            for shrink, down in zip(self.shrink, self.down):
                kept.append(x)
                x = down(shrink(x))
            for grow, up in zip(reversed(self.grow), reversed(self.up)):
                x = up(torch.cat([grow(x), kept.pop()], 1))
            return self.last(x)

    return UNet()


def blocks(torch, p, c, corner, block=BLOCK_M):
    """(index of each point's block or -1, the crop as a (5, *GRID) picture: filled, colour, height)."""
    k = torch.floor((p - corner) / block).long()
    size = torch.tensor(GRID, device=p.device)
    inside = ((k >= 0) & (k < size)).all(1)
    flat = torch.where(inside, (k[:, 0] * GRID[1] + k[:, 1]) * GRID[2] + k[:, 2], -1)
    at, n = flat[inside], GRID[0] * GRID[1] * GRID[2]
    count = torch.zeros(n, device=p.device).index_add_(0, at, torch.ones(len(at), device=p.device))
    values = torch.cat([torch.ones(len(at), 1, device=p.device), c[inside], p[inside, 2:3] / 3.0], 1)
    pic = torch.zeros(n, 5, device=p.device).index_add_(0, at, values) / count.clamp(min=1)[:, None]
    return flat, pic.T.reshape(5, *GRID)


class Trainer:
    def __init__(self, args):
        import torch

        self.torch, self.args = torch, args
        self.dev = "cuda" if torch.cuda.is_available() else "cpu"
        torch.backends.cudnn.benchmark = True
        self.rng = np.random.default_rng(args.seed)
        torch.manual_seed(args.seed)
        files = sorted(f for f in glob.glob(os.path.join(args.out, "rooms", "room-*.npz")) if ".part" not in f)
        names = np.load(files[0])["names"].tolist()
        self.classes = [n for n in names if n not in ("none", "stray", "window", "doorway", "opening")] + ["window"]
        self.rooms = [self.read(f, names) for f in files]
        self.real = []
        for f in sorted(glob.glob(os.path.join(args.out, "real-*.npz"))):
            with np.load(f) as z:
                mine = [n if n != "window" else "" for n in z["names"].tolist()]  # not judged, as in the other tools
                self.real.append({**self.read(f, mine), "place": str(z["place"])})
        count = np.sum([np.bincount(r["y"][r["y"] >= 0], minlength=len(self.classes)) for r in self.rooms], 0)
        weight = 1 / np.sqrt(np.maximum(count, 1000))
        self.weight = torch.tensor(weight / weight.mean(), dtype=torch.float32, device=self.dev)
        self.kinds = torch.tensor([i for i, c in enumerate(self.classes) if c in FURNITURE | {"furniture"}]).to(
            self.dev
        )
        self.plain = self.classes.index("furniture")
        print(f"{len(self.rooms)} rooms, {len(self.real)} real scans, on {self.dev}; {dict(zip(self.classes, count))}",
              flush=True)  # fmt: skip

    def read(self, f, names):
        to = np.array([self.classes.index(n) if n in self.classes else -1 for n in names] + [-1])
        with np.load(f) as z:
            x = z["x"]  # whole millimetres and 0 to 255: thousands of rooms fit in memory
            return {
                "p": np.rint(x[:, :3] * 1000).astype(np.int16),
                "c": np.rint(x[:, 3:] * 255).astype(np.uint8),
                "y": to[z["y"].astype(int)].astype(np.int8),
            }

    def tensors(self, s):
        t = self.torch
        p, c, y = (t.as_tensor(s[k], device=self.dev) for k in "pcy")
        return p.float() / 1000, c.float() / 255, y.long()

    def turn(self):
        """A random turn, mirrored half the time, stretched a little."""
        a, f = self.rng.uniform(0, 2 * np.pi), self.rng.uniform(0.9, 1.1, 2) * [self.rng.choice([-1, 1]), 1]
        m = [[np.cos(a) * f[0], np.sin(a) * f[0], 0], [-np.sin(a) * f[1], np.cos(a) * f[1], 0], [0, 0, 1]]
        return self.torch.tensor(m, dtype=self.torch.float32, device=self.dev)

    def crop_whole(self, w, stage):
        """A random crop of a room outright, its surfaces covered with points at random, so far apart on average."""
        t, rng = self.torch, self.rng
        block, near, far, hide, _ = stage
        turn = self.turn()
        v = t.as_tensor(w["t"], device=self.dev).float() / 1000 @ turn
        y, c = t.as_tensor(w["y"], device=self.dev).long(), t.as_tensor(w["c"], device=self.dev).float() / 255
        area = t.linalg.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]).norm(dim=1) / 2

        def scatter(which, n):
            """n points spread evenly over the triangles which: (places, triangle of each)."""
            up = area[which].double().cumsum(0)
            k = which[t.searchsorted(up, t.rand(n, device=self.dev).double() * up[-1]).clamp(max=len(which) - 1)]
            a, b = t.rand(n, 1, device=self.dev).sqrt(), t.rand(n, 1, device=self.dev)
            return v[k, 0] * (1 - a) + v[k, 1] * a * (1 - b) + v[k, 2] * a * b, k

        kinds = np.unique(w["y"][w["y"] >= 0])
        at = scatter(t.nonzero(y == int(rng.choice(kinds)))[:, 0], 1)[0][0]
        size = t.tensor(GRID, device=self.dev) * block
        corner = at - size * t.as_tensor(rng.uniform(0.3, 0.7, 3), dtype=t.float32, device=self.dev)
        corner[2] = -BELOW_M if at[2] < size[2] * 0.85 - BELOW_M else at[2] - size[2] * 0.6
        here = t.nonzero(((v.amax(1) > corner) & (v.amin(1) < corner + size)).all(1) & (area > 0))[:, 0]
        gap = rng.uniform(near, far)
        p, k = scatter(here, int(min(float(area[here].sum()) / gap**2, 1_500_000)) + 1)
        floor = t.nonzero(y == self.classes.index("floor"))[:, 0]
        if rng.random() < hide and len(floor):  # keep what is in sight from one to three spots on the floor
            spots, _ = scatter(floor, 12)
            spots = spots[(spots - at)[:, :2].norm(dim=1).argsort()[2 : 3 + int(rng.integers(3))]]
            step, seen = max(1.5 * gap / 2.5, 0.02), t.zeros(len(p), dtype=t.bool, device=self.dev)
            for eye in spots:
                d = p - eye - t.tensor([0.0, 0.0, 1.5], device=self.dev)
                far_off, wide = d.norm(dim=1), int(np.pi / step) + 2
                cell = (t.acos((d[:, 2] / far_off).clamp(-1, 1)) / step).long() * 2 * wide
                cell = cell + ((t.atan2(d[:, 1], d[:, 0]) + np.pi) / step).long()
                first = t.full((2 * wide * wide,), 1e9, device=self.dev).scatter_reduce_(0, cell, far_off, "amin")
                seen |= far_off < first[cell] + 0.08
            p, k = p[seen], k[seen]
        c = c[k] * self.close_up(w, p @ t.linalg.inv(turn), k)
        p = p + t.randn_like(p) * rng.uniform(0, min(gap / 3, 0.008))
        c = c * rng.uniform(0.7, 1.3) + t.as_tensor(rng.normal(0, 0.06, 3), dtype=t.float32, device=self.dev)
        c = (c + t.randn_like(c) * 0.03).clamp(0, 1) if rng.random() > 0.15 else c * 0 + 0.5
        flat, pic = blocks(t, p, c, corner, block)
        want = t.full((GRID[0] * GRID[1] * GRID[2],), -1, device=self.dev)
        ok = (flat >= 0) & (y[k] >= 0)
        want[flat[ok]] = y[k][ok]
        return pic, want

    def close_up(self, w, p, k):
        """The wood, tile, cloth and lamplight at places p on triangles k, as a scan of the same room shows them."""
        import surface_finish as sf

        t, dev = self.torch, self.dev
        corner = t.as_tensor(w["t"], device=dev).float()[k]
        n = t.linalg.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
        n = n / n.norm(dim=1, keepdim=True).clamp(min=1e-9)
        finish, seed = (t.as_tensor(w[name], device=dev).long()[k] for name in ("finish", "seed"))
        cast = t.as_tensor(sf.warm(self.rng), dtype=t.float32, device=dev)
        return sf.shade(t, p, n, finish, seed) * sf.light(t, p, n, t.as_tensor(w["lamps"], device=dev)) * cast

    def exam(self, state, files, stage, title):
        """How a stage went: one crop from each of the rooms in files, which it has never learned from."""
        t, kept = self.torch, self.rng
        net = network(len(self.classes), self.args.width).to(self.dev)
        net.load_state_dict(state)
        net.eval()
        self.rng, n = np.random.default_rng(7), len(self.classes)
        table = t.zeros(n * n, device=self.dev)
        with t.no_grad():
            for f in files:
                pic, want = self.crop_whole(self.read_whole(f), stage)
                with t.autocast(self.dev, dtype=t.bfloat16):
                    got = net(pic[None])[0].reshape(n, -1).argmax(0)
                on = want >= 0
                table += t.bincount(want[on] * n + got[on], minlength=n * n)
        self.rng, m = kept, table.reshape(n, n).cpu().numpy()
        hit, both = np.diag(m), m.sum(0) + m.sum(1) - np.diag(m)
        iou = {c: float(hit[i] / both[i]) for i, c in enumerate(self.classes) if m[i].sum()}
        res = {"right": float(hit.sum() / m.sum()), "mean_iou": float(np.mean(list(iou.values()))), "iou": iou}
        print(
            f"\n{title}: {res['right']:.1%} right in {len(files)} rooms it had not seen, mean IoU {res['mean_iou']:.3f}"
        )
        print("  " + ", ".join(f"{k} {v:.2f}" for k, v in sorted(iou.items(), key=lambda q: -q[1])), flush=True)
        self.results[title] = res
        return res

    def read_whole(self, f):
        with np.load(f) as z:
            names = z["names"].tolist()
            to = np.array([self.classes.index(n) if n in self.classes else -1 for n in names] + [-1])
            return {"t": z["t"], "c": z["c"], "y": to[z["y"].astype(int)].astype(np.int8),
                    **{k: z[k] for k in ("finish", "seed", "lamps")}}  # fmt: skip

    def learn_from(self, res):
        """What it got wrong most counts for more in the next round."""
        missed = [1.3 - res["iou"].get(c, 0.5) for c in self.classes]
        w = self.even * self.torch.tensor(missed, dtype=self.torch.float32, device=self.dev)
        self.weight = w / w.mean()

    def crop(self, s):
        """A random turned, stretched, recoloured and thinned crop, with parts missing: (picture, label of each block)."""
        t, rng = self.torch, self.rng
        p, c, y = self.tensors(s)
        turn = self.turn()
        p = p @ turn
        p = p + t.randn_like(p) * rng.uniform(0, 0.012)
        keep = t.rand(len(p), device=self.dev) < rng.uniform(0.25, 1.0)
        for _ in range(int(rng.integers(0, 4))):  # what the phone never saw
            hole = p[int(rng.integers(len(p)))]
            keep &= ((p - hole).abs() > t.as_tensor(rng.uniform(0.1, 0.6, 3), dtype=t.float32, device=self.dev)).any(1)
        c = (c * rng.uniform(0.7, 1.3) + t.as_tensor(rng.normal(0, 0.06, 3), dtype=t.float32, device=self.dev)).clamp(
            0, 1
        )
        if rng.random() < 0.15:
            c = c * 0 + 0.5
        labelled = np.flatnonzero(s["y"] >= 0)
        if rng.random() < 0.5:  # as often round the rare things as round the walls
            labelled = np.flatnonzero(s["y"] == rng.choice(np.unique(s["y"][labelled])))
        at = p[int(rng.choice(labelled))]
        size = t.tensor(GRID, device=self.dev) * BLOCK_M
        corner = at - size * t.as_tensor(rng.uniform(0.25, 0.75, 3), dtype=t.float32, device=self.dev)
        corner[2] = -BELOW_M if at[2] < 2.9 or rng.random() < 0.3 else at[2] - size[2] * 0.6
        p, c, y = p[keep], c[keep], y[keep]
        flat, pic = blocks(t, p, c, corner)
        want = t.full((GRID[0] * GRID[1] * GRID[2],), -1, device=self.dev)
        ok = (flat >= 0) & (y >= 0)
        want[flat[ok]] = y[ok]
        return pic, want

    def loss(self, out, want, real):
        """Cross entropy over filled blocks; a hand label "furniture" is right for any kind of furniture."""
        t = self.torch
        out = out.permute(0, 2, 3, 4, 1).reshape(len(out), -1, out.shape[1])
        total, share = 0.0, 0.0
        for o, w, is_real in zip(out, want, real):
            on = t.nonzero(w >= 0)[:, 0]
            if not len(on):
                continue
            logp, w = o[on].float().log_softmax(1), w[on]
            right = logp.gather(1, w[:, None])[:, 0]
            if is_real:
                right = t.where(w == self.plain, logp[:, self.kinds].logsumexp(1), right)
            total, share = total - (right * self.weight[w]).sum(), share + self.weight[w].sum()
        return total / share if share else out.sum() * 0

    def fit(self, hours, rooms, real=(), start=None, lr=2e-3, save=None, whole=(), stages=(), share=0.0):
        """Train for so long. With real scans, half of each batch comes from them. share
        of the made-up crops come from whole rooms, at any of stages."""
        t = self.torch
        net = network(len(self.classes), self.args.width).to(self.dev)
        opt = t.optim.AdamW(net.parameters(), lr=lr, weight_decay=0.02)
        done, n = 0.0, 0
        if start:
            net.load_state_dict(start)
        if save and os.path.exists(save):
            state = t.load(save, map_location=self.dev, weights_only=False)
            net.load_state_dict(state["net"])
            opt.load_state_dict(state["opt"])
            done, n = state["done"], state["n"]
        t0, said, seen, batch = time.time() - done, time.time(), [], self.args.batch
        stored = time.time()
        name = os.path.basename(save)[:-3].replace("-", " ") if save else "hand labels"
        print(f"{name}: starting, {hours:.2f} h", flush=True)
        while (spent := time.time() - t0) < hours * 3600:
            part = spent / (hours * 3600)
            for g in opt.param_groups:
                g["lr"] = lr * min(1, n / 300 + 0.01) * (0.5 + 0.5 * np.cos(np.pi * part)) + 1e-6
            is_real = [bool(real) and i % 2 == 0 for i in range(batch)]
            got = []
            for r in is_real:
                if not r and self.rng.random() < share:
                    stage = stages[int(self.rng.integers(len(stages)))]
                    got.append(self.crop_whole(whole[int(self.rng.integers(len(whole)))], stage))
                else:
                    from_ = real if r else rooms
                    got.append(self.crop(from_[int(self.rng.integers(len(from_)))]))
            try:
                with t.autocast(self.dev, dtype=t.bfloat16):
                    out = net(t.stack([g[0] for g in got]))
                loss = self.loss(out, [g[1] for g in got], is_real)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                t.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
                opt.step()
            except t.cuda.OutOfMemoryError:
                out = loss = None
                opt.zero_grad(set_to_none=True)
                t.cuda.empty_cache()
                if batch <= 2:
                    raise
                batch //= 2
                print(f"  the card is short of memory: {batch} crops at a time from here", flush=True)
                continue
            n += 1
            seen.append(loss.detach())
            if time.time() - said > 60:
                clock, loss = time.strftime("%a %H:%M"), float(t.stack(seen).mean())
                print(f"  {clock}  {name}: {part:.0%} done, {spent / 3600:.2f} of {hours:.2f} h, step {n}, "
                      f"error {loss:.3f} (lower is better)", flush=True)  # fmt: skip
                said, seen = time.time(), []
            if save and time.time() - stored > 600:
                stored = time.time()
                t.save({"net": net.state_dict(), "opt": opt.state_dict(), "done": spent, "n": n}, save + ".part")
                os.replace(save + ".part", save)
        print(f"  {n} steps in {hours:.2f} h", flush=True)
        return {k: v.detach().clone() for k, v in net.state_dict().items()}

    def answers(self, state, scans):
        """(class, how sure) of every point of each scan, from overlapping crops, looked at from four sides."""
        t = self.torch
        net = network(len(self.classes), self.args.width).to(self.dev)
        net.load_state_dict(state)
        net.eval()
        size, out = np.array(GRID) * BLOCK_M, []
        with t.no_grad():
            for s in scans:
                p, c, _ = self.tensors(s)
                total = t.zeros(len(p), len(self.classes), device=self.dev)
                for _ in range(4):
                    p = t.stack([-p[:, 1], p[:, 0], p[:, 2]], 1)
                    lo, hi = p.min(0)[0].tolist(), p.max(0)[0].tolist()
                    starts = [
                        np.arange(lo[i] - 0.3, max(hi[i] - size[i] / 2, lo[i]) + 0.01, size[i] / 2) for i in (0, 1)
                    ]
                    top = np.percentile(s["p"][:, 2], 99.5) / 1000
                    starts.append(np.arange(-BELOW_M, max(top - size[2] / 2, 0), size[2] / 2))
                    for corner in np.stack(np.meshgrid(*starts), -1).reshape(-1, 3):
                        flat, pic = blocks(t, p, c, t.as_tensor(corner, dtype=t.float32, device=self.dev))
                        on = flat >= 0
                        if int(on.sum()) < 50:
                            continue
                        with t.autocast(self.dev, dtype=t.bfloat16):
                            o = net(pic[None])[0]
                        total[on] += o.reshape(len(self.classes), -1).T[flat[on]].float().softmax(1)
                sure, kind = (total / total.sum(1, keepdim=True).clamp(min=1e-9)).max(1)
                out.append(np.column_stack([kind.cpu().numpy(), sure.cpu().numpy()]))
        return out

    def score(self, got, scans, title, merge=True):
        """Print and return the shares of labelled points right and the IoU per class."""
        want, got = np.concatenate([s["y"] for s in scans]), np.concatenate(got)
        got, want = got[want >= 0], want[want >= 0].astype(int)
        got, sure = got[:, 0].astype(int), got[:, 1]
        if merge:  # the hand labels call every kind of furniture furniture
            to = np.array([self.plain if c in FURNITURE else i for i, c in enumerate(self.classes)])
            got, want = to[got], to[want]
        iou = {self.classes[k]: float(((got == k) & (want == k)).sum() / ((got == k) | (want == k)).sum())
               for k in np.unique(want)}  # fmt: skip
        res = {"points": len(want), "right": float((got == want).mean()), "mean_iou": float(np.mean(list(iou.values()))),
               "iou": iou}  # fmt: skip
        print(f"\n{title}: {res['right']:.1%} right, mean IoU {res['mean_iou']:.3f} ({len(want):,} points)")
        print("  " + ", ".join(f"{k} {v:.2f}" for k, v in sorted(iou.items(), key=lambda q: -q[1])), flush=True)
        res["by_sureness"] = {}
        for low, high in ((0, 0.5), (0.5, 0.7), (0.7, 0.9), (0.9, 1.01)):
            band = (sure >= low) & (sure < high)
            if band.any():
                res["by_sureness"][f"{low:.0%} up"] = [float(band.mean()), float((got == want)[band].mean())]
        said = ", ".join(f"{k} sure: {n:.0%} of points, {ok:.0%} right" for k, (n, ok) in res["by_sureness"].items())
        print(f"  {said}", flush=True)
        self.results[title] = res
        with open(os.path.join(self.args.results, "results.json"), "w") as fh:
            json.dump(self.results, fh, indent=1)
        return res


def train(args) -> int:
    """Rounds of learning on made-up rooms. After each, the answers for rooms it never saw are compared with their
    labels, and what it gets wrong most counts for more in the next. Then hand labels, judged on scans left out."""
    args.results = args.results or args.out
    os.makedirs(args.results, exist_ok=True)
    tr = Trainer(args)
    tr.results = {}
    cut = max(1, len(tr.rooms) // 20)
    held, rooms = tr.rooms[-cut:], tr.rooms[:-cut]
    state, best = None, (-1.0, None)
    if args.start:
        state = tr.torch.load(args.start, map_location=tr.dev)
        for k in ("last.weight", "last.bias"):  # a kind it did not know yet starts from nothing
            more = len(tr.classes) - len(state[k])
            state[k] = tr.torch.cat([state[k], tr.torch.zeros(more, *state[k].shape[1:], device=tr.dev)])
    if state:
        tr.score(tr.answers(state, tr.real), tr.real, "all real scans, the network it starts from")
    tr.even = tr.weight.clone()
    files = sorted(glob.glob(os.path.join(args.out, "rooms", "whole-??????.npz")))
    unseen, whole = files[: args.exam], [tr.read_whole(f) for f in files[args.exam :]]
    for n, stage in enumerate(STAGES if whole else (), 1):
        for k in range(1, args.stage_rounds + 1):
            # Mostly this stage; one crop in four from any before it, so they are not forgotten.
            mix = [stage] * (3 * (n - 1) or 1) + list(STAGES[: n - 1])
            state = tr.fit(args.stage_hours, rooms, start=state, lr=1e-3 * 0.8 ** (k - 1), whole=whole, stages=mix,
                           share=1.0, save=os.path.join(args.results, f"stage-{n}-{k}.pt"))  # fmt: skip
            title = f"stage {n} round {k}, points {stage[1] * 1000:.0f} to {stage[2] * 1000:.0f} mm apart"
            res = tr.exam(state, unseen, stage, title)
            tr.learn_from(res)
            if res["right"] >= stage[4]:
                break
        print(f"stage {n} {'passed' if res['right'] >= stage[4] else 'NOT passed'}: needed {stage[4]:.0%}", flush=True)
    for k in range(1, args.rounds + 1):
        hours = args.hours
        if args.until:  # share out what is left, keeping time for the hand labels and the tests
            left = (args.until - time.time()) / 3600 - 7 * args.tune_hours - 0.12 * (args.rounds - k) - 0.7
            hours = max(left / (args.rounds - k + 1), min(0.1, args.hours))
            print(f"round {k} gets {hours:.1f} h", flush=True)
        state = tr.fit(hours, rooms, start=state, lr=(1e-3 if state else 2e-3) * 0.75 ** (k - 1), whole=whole,
                       stages=STAGES[2:], share=0.2 if whole else 0.0,
                       save=os.path.join(args.results, f"round-{k}.pt"))  # fmt: skip
        res = tr.score(tr.answers(state, held), held, f"round {k}: scanned made-up rooms it had not seen", merge=False)
        if res["mean_iou"] > best[0]:
            best = (res["mean_iou"], state)
        tr.learn_from(res)
    base = best[1]
    tr.torch.save(base, os.path.join(args.results, "made-up-final.pt"))
    tr.score(tr.answers(base, tr.real), tr.real, "all real scans, made-up rooms only")
    order = np.random.default_rng(2).permutation(len(tr.real))
    groups, got = [[tr.real[i] for i in order[k::6]] for k in range(6) if len(order[k::6])], []
    for test in groups:
        mine = {id(s) for s in test}
        others = [s for s in tr.real if id(s) not in mine and (s["y"] >= 0).any()]
        got += tr.answers(tr.fit(args.tune_hours, rooms, others, base, lr=5e-4), test)
    tr.score(got, [s for g in groups for s in g], "scans left out six ways, made-up rooms then hand labels")
    final = tr.fit(args.tune_hours, tr.rooms, [s for s in tr.real if (s["y"] >= 0).any()], base, lr=5e-4)
    tr.torch.save(
        {"net": final, "classes": tr.classes, "width": args.width}, os.path.join(args.results, "network-3d.pt")
    )
    print("ALL DONE", flush=True)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(required=True)
    a = sub.add_parser("prepare")
    a.add_argument("out")
    a.add_argument("projects", nargs="+")
    a.add_argument("--rooms", type=int, default=2000)
    a.add_argument("--whole", type=int, default=0, help="rooms kept outright, for the stages before scanned ones")
    a.add_argument("--catalogue", help="real furniture models from tools/fetch_furniture_models.py")
    a.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    a.add_argument("--skip", action="append", default=[], help="a label id to leave out (repeat for more)")
    a.set_defaults(run=prepare)
    b = sub.add_parser("train")
    b.add_argument("out")
    b.add_argument("--hours", type=float, default=4.0, help="each round on made-up rooms")
    b.add_argument("--until", type=float, help="when to be done, in seconds since 1970: sets --hours by itself")
    b.add_argument("--rounds", type=int, default=1)
    b.add_argument("--stage-hours", type=float, default=0.4, help="each round on whole rooms")
    b.add_argument("--stage-rounds", type=int, default=3, help="most rounds a stage may take")
    b.add_argument("--exam", type=int, default=1000, help="whole rooms kept back to test on")
    b.add_argument("--start", help="made-up-final.pt of an earlier run, to go on from")
    b.add_argument("--results", help="folder for the results, if not OUT")
    b.add_argument("--tune-hours", type=float, default=0.25, help="then on hand labels, for each comparison")
    b.add_argument("--batch", type=int, default=4)
    b.add_argument("--width", type=int, default=24)
    b.add_argument("--seed", type=int, default=1)
    b.set_defaults(run=train)
    args = ap.parse_args()
    sys.exit(args.run(args))
