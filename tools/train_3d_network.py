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


def blocks(torch, p, c, corner):
    """(index of each point's block or -1, the crop as a (5, *GRID) picture: filled, colour, height)."""
    k = torch.floor((p - corner) / BLOCK_M).long()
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
        self.classes = [n for n in names if n not in ("none", "stray", "window", "doorway", "opening")]
        self.rooms = [self.read(f, names) for f in files]
        self.real = []
        for f in sorted(glob.glob(os.path.join(args.out, "real-*.npz"))):
            with np.load(f) as z:
                self.real.append({**self.read(f, z["names"].tolist()), "place": str(z["place"])})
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
            return {"p": z["x"][:, :3], "c": z["x"][:, 3:].astype(np.float16), "y": to[z["y"].astype(int)]}

    def tensors(self, s):
        t = self.torch
        return [t.as_tensor(np.asarray(a, d), device=self.dev) for a, d in
                ((s["p"], np.float32), (s["c"], np.float32), (s["y"], np.int64))]  # fmt: skip

    def crop(self, s):
        """A random turned, stretched, recoloured and thinned crop, with parts missing: (picture, label of each block)."""
        t, rng = self.torch, self.rng
        p, c, y = self.tensors(s)
        a, f = rng.uniform(0, 2 * np.pi), rng.uniform(0.9, 1.1, 2) * [rng.choice([-1, 1]), 1]
        turn = np.array([[np.cos(a) * f[0], -np.sin(a) * f[1], 0], [np.sin(a) * f[0], np.cos(a) * f[1], 0], [0, 0, 1]])
        p = p @ t.as_tensor(turn, dtype=t.float32, device=self.dev).T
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

    def fit(self, hours, rooms, real=(), start=None, lr=2e-3, save=None):
        """Train for so long. With real scans, half of each batch comes from them."""
        t = self.torch
        net = network(len(self.classes), self.args.width).to(self.dev)
        opt = t.optim.AdamW(net.parameters(), lr=lr, weight_decay=0.02)
        done, n = 0.0, 0
        if start:
            net.load_state_dict(start)
        if save and os.path.exists(save):
            state = t.load(save, map_location=self.dev)
            net.load_state_dict(state["net"])
            opt.load_state_dict(state["opt"])
            done, n = state["done"], state["n"]
        t0, said, seen, batch = time.time() - done, time.time(), [], self.args.batch
        while (spent := time.time() - t0) < hours * 3600:
            part = spent / (hours * 3600)
            for g in opt.param_groups:
                g["lr"] = lr * min(1, n / 300 + 0.01) * (0.5 + 0.5 * np.cos(np.pi * part)) + 1e-6
            is_real = [bool(real) and i % 2 == 0 for i in range(batch)]
            got = [
                self.crop((real if r else rooms)[int(self.rng.integers(len(real if r else rooms)))]) for r in is_real
            ]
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
            if time.time() - said > 600:
                print(f"  {spent / 3600:.2f} h, step {n}, loss {float(t.stack(seen).mean()):.3f}", flush=True)
                said, seen = time.time(), []
                if save:
                    t.save({"net": net.state_dict(), "opt": opt.state_dict(), "done": spent, "n": n}, save + ".part")
                    os.replace(save + ".part", save)
        print(f"  {n} steps in {hours:.2f} h", flush=True)
        return {k: v.detach().clone() for k, v in net.state_dict().items()}

    def answers(self, state, scans):
        """The class of every point of each scan, from overlapping crops."""
        t = self.torch
        net = network(len(self.classes), self.args.width).to(self.dev)
        net.load_state_dict(state)
        net.eval()
        size, out = np.array(GRID) * BLOCK_M, []
        with t.no_grad():
            for s in scans:
                p, c, _ = self.tensors(s)
                total = t.zeros(len(p), len(self.classes), device=self.dev)
                lo, hi = s["p"].min(0), s["p"].max(0)
                starts = [np.arange(lo[i] - 0.3, max(hi[i] - size[i] / 2, lo[i]) + 0.01, size[i] / 2) for i in (0, 1)]
                starts.append(np.arange(-BELOW_M, max(np.percentile(s["p"][:, 2], 99.5) - size[2] / 2, 0), size[2] / 2))
                for corner in np.stack(np.meshgrid(*starts), -1).reshape(-1, 3):
                    flat, pic = blocks(t, p, c, t.as_tensor(corner, dtype=t.float32, device=self.dev))
                    on = flat >= 0
                    if int(on.sum()) < 50:
                        continue
                    with t.autocast(self.dev, dtype=t.bfloat16):
                        o = net(pic[None])[0]
                    total[on] += o.reshape(len(self.classes), -1).T[flat[on]].float().softmax(1)
                out.append(total.argmax(1).cpu().numpy())
        return out

    def score(self, got, scans, title, merge=True):
        """Print and return the shares of labelled points right and the IoU per class."""
        want, got = np.concatenate([s["y"] for s in scans]), np.concatenate(got)
        got, want = got[want >= 0], want[want >= 0]
        if merge:  # the hand labels call every kind of furniture furniture
            to = np.array([self.plain if c in FURNITURE else i for i, c in enumerate(self.classes)])
            got, want = to[got], to[want]
        iou = {self.classes[k]: float(((got == k) & (want == k)).sum() / ((got == k) | (want == k)).sum())
               for k in np.unique(want)}  # fmt: skip
        res = {"points": len(want), "right": float((got == want).mean()), "mean_iou": float(np.mean(list(iou.values()))),
               "iou": iou}  # fmt: skip
        print(f"\n{title}: {res['right']:.1%} right, mean IoU {res['mean_iou']:.3f} ({len(want):,} points)")
        print("  " + ", ".join(f"{k} {v:.2f}" for k, v in sorted(iou.items(), key=lambda q: -q[1])), flush=True)
        self.results[title] = res
        with open(os.path.join(self.args.out, "results.json"), "w") as fh:
            json.dump(self.results, fh, indent=1)


def train(args) -> int:
    tr = Trainer(args)
    tr.results = {}
    cut = max(1, len(tr.rooms) // 20)
    held, rooms = tr.rooms[-cut:], tr.rooms[:-cut]
    kept = os.path.join(args.out, "made-up.pt")
    base = tr.fit(args.hours, rooms, save=kept)
    tr.torch.save(base, os.path.join(args.out, "made-up-final.pt"))
    tr.score(tr.answers(base, held), held, "made-up rooms it had not seen, every kind told apart", merge=False)
    tr.score(tr.answers(base, tr.real), tr.real, "all real scans, made-up rooms only")
    places = sorted({s["place"] for s in tr.real})
    splits = {f"place {i + 1} never seen": [[s for s in tr.real if s["place"] == p]] for i, p in enumerate(places)}
    for title, test in splits.items():
        tr.score(tr.answers(base, test[0]), test[0], f"{title}, made-up rooms only")
    order = np.random.default_rng(2).permutation(len(tr.real))
    splits["scans left out six ways"] = [[tr.real[i] for i in order[k::6]] for k in range(6) if len(order[k::6])]
    for title, groups in splits.items():
        got = []
        for test in groups:
            mine = {id(s) for s in test}
            others = [s for s in tr.real if id(s) not in mine and (s["y"] >= 0).any()]
            got += tr.answers(tr.fit(args.tune_hours, rooms, others, base, lr=5e-4), test)
        tr.score(got, [s for g in groups for s in g], f"{title}, made-up rooms then hand labels")
    final = tr.fit(args.tune_hours, tr.rooms, [s for s in tr.real if (s["y"] >= 0).any()], base, lr=5e-4)
    tr.torch.save({"net": final, "classes": tr.classes, "width": args.width}, os.path.join(args.out, "network-3d.pt"))
    print("ALL DONE", flush=True)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(required=True)
    a = sub.add_parser("prepare")
    a.add_argument("out")
    a.add_argument("projects", nargs="+")
    a.add_argument("--rooms", type=int, default=2000)
    a.add_argument("--catalogue", help="real furniture models from tools/fetch_furniture_models.py")
    a.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    a.add_argument("--skip", action="append", default=[], help="a label id to leave out (repeat for more)")
    a.set_defaults(run=prepare)
    b = sub.add_parser("train")
    b.add_argument("out")
    b.add_argument("--hours", type=float, default=4.0, help="training on made-up rooms")
    b.add_argument("--tune-hours", type=float, default=0.25, help="then on hand labels, for each comparison")
    b.add_argument("--batch", type=int, default=4)
    b.add_argument("--width", type=int, default=24)
    b.add_argument("--seed", type=int, default=1)
    b.set_defaults(run=train)
    args = ap.parse_args()
    sys.exit(args.run(args))
