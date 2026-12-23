"""Soft colour pictures of points: each point is spread into its neighbouring pixels and colours are blended, so a
cloud reads as a blurry photograph to trace over. Flat (2D) only; a picture's pixels sit on an exact metric grid."""

from __future__ import annotations

import math

import cv2
import numpy as np

MAX_PIXELS = 60_000_000  # past this the pixel grows rather than the picture
FILL_STEPS = 3  # a sparse patch is retried with the blur doubled, up to this many times
FILL_SPACINGS = 2.0  # a pixel is drawn when a point is within this many local point spacings of it
TILE_PX = 1024


class SplatGrid:
    """Sums of colour on a pixel grid in metres. u runs right, v runs up; row 0 of the picture is the top (v1).
    Add points with add(), then image() blends them, one tile at a time."""

    def __init__(self, lo: tuple[float, float], hi: tuple[float, float], px_per_m: float) -> None:
        px = 1.0 / px_per_m
        while ((hi[0] - lo[0]) / px) * ((hi[1] - lo[1]) / px) > MAX_PIXELS:
            px *= 1.25
        self.px = px
        self.u0 = math.floor(lo[0] / px) * px
        self.v0 = math.floor(lo[1] / px) * px
        self.w = max(1, math.ceil((hi[0] - self.u0) / px))
        self.h = max(1, math.ceil((hi[1] - self.v0) / px))
        self.colour = self.weight = self.hit = None  # made on the first point, so an unseen wall costs nothing

    @property
    def empty(self) -> bool:
        return self.hit is None or not self.hit.any()

    @property
    def extent(self) -> tuple[float, float, float, float]:
        """u0, v0, u1, v1: the picture's outer edges in metres."""
        return self.u0, self.v0, self.u0 + self.w * self.px, self.v0 + self.h * self.px

    def add(self, uv: np.ndarray, rgb: np.ndarray, weight: np.ndarray | None = None) -> int:
        """Points (n, 2) metres with colours (n, 3) in 0..1. A heavier point wins more of its pixel's colour.
        Returns how many points landed on the grid."""
        col = np.floor((uv[:, 0] - self.u0) / self.px).astype(np.int64)
        row = self.h - 1 - np.floor((uv[:, 1] - self.v0) / self.px).astype(np.int64)
        keep = (col >= 0) & (col < self.w) & (row >= 0) & (row < self.h)
        idx = row[keep] * self.w + col[keep]
        if not len(idx):
            return 0
        n = self.h * self.w
        if self.hit is None:
            self.colour, self.weight, self.hit = (
                np.zeros((n, 3), np.float32),
                np.zeros(n, np.float32),
                np.zeros(n, bool),
            )
        wt = np.ones(len(idx)) if weight is None else weight[keep]
        self.hit[idx] = True
        self.weight += np.bincount(idx, wt, minlength=n).astype(np.float32)
        for c in range(3):
            self.colour[:, c] += np.bincount(idx, wt * rgb[keep, c], minlength=n).astype(np.float32)
        return int(len(idx))

    def image(self, blur_m: float, transparent: bool = True) -> np.ndarray:
        """(h, w, 4) uint8 RGBA. A pixel is drawn when a point lies within FILL_SPACINGS of the local point spacing (or
        the blur), so sparse patches close up and real gaps stay open. Its colour is the blur-weighted mean of nearby
        points, the blur doubled (up to FILL_STEPS times) until it reaches about one point. Undrawn pixels are clear,
        or white when `transparent` is off."""
        sigmas = [max(blur_m / self.px, 0.5) * 2**k for k in range(FILL_STEPS + 1)]
        margin = int(math.ceil(3 * sigmas[-1]))
        out = np.zeros((self.h, self.w, 4), np.uint8)
        if not transparent:
            out[:] = 255
        if self.empty:
            return out
        hit = self.hit.reshape(self.h, self.w)
        weight = self.weight.reshape(self.h, self.w)
        colour = self.colour.reshape(self.h, self.w, 3)
        for r0 in range(0, self.h, TILE_PX):
            for c0 in range(0, self.w, TILE_PX):
                ra, rb = max(r0 - margin, 0), min(r0 + TILE_PX + margin, self.h)
                ca, cb = max(c0 - margin, 0), min(c0 + TILE_PX + margin, self.w)
                occ = hit[ra:rb, ca:cb].astype(np.float32)
                if not occ.any():
                    continue
                gap = cv2.distanceTransform((occ == 0).astype(np.uint8), cv2.DIST_L2, 5)
                density = cv2.GaussianBlur(occ, (0, 0), sigmas[-1], borderType=cv2.BORDER_CONSTANT)
                spacing = np.minimum(1.0 / np.sqrt(np.maximum(density, 1e-12)), sigmas[-1])
                drawn = gap <= np.maximum(FILL_SPACINGS * spacing, sigmas[0])
                mean = colour[ra:rb, ca:cb] / np.maximum(weight[ra:rb, ca:cb], 1e-30)[..., None] * occ[..., None]
                rgb = np.zeros(mean.shape, np.float32)
                todo = drawn.copy()
                for k, s in enumerate(sigmas):
                    cover = cv2.GaussianBlur(occ, (0, 0), s, borderType=cv2.BORDER_CONSTANT)
                    take = todo & ((cover * 2 * math.pi * s * s >= 1.0) | (k == len(sigmas) - 1))
                    if take.any():
                        blurred = cv2.GaussianBlur(mean, (0, 0), s, borderType=cv2.BORDER_CONSTANT)
                        rgb[take] = blurred[take] / np.maximum(cover[take], 1e-12)[:, None]
                        todo &= ~take
                    if not todo.any():
                        break
                rows = slice(r0 - ra, r0 - ra + min(TILE_PX, self.h - r0))
                cols = slice(c0 - ca, c0 - ca + min(TILE_PX, self.w - c0))
                tile = out[r0 : r0 + TILE_PX, c0 : c0 + TILE_PX]
                show = drawn[rows, cols]
                tile[show, :3] = np.clip(rgb[rows, cols][show] * 255 + 0.5, 0, 255).astype(np.uint8)
                tile[show, 3] = 255
        return out

    def mirror(self) -> None:
        """Flip left to right in place, as if u ran the other way (u becomes -u)."""
        for name in ("colour", "weight", "hit"):
            a = getattr(self, name)
            if a is None:
                continue
            setattr(self, name, a.reshape(self.h, self.w, -1)[:, ::-1].reshape(a.shape).copy())
        self.u0 = -(self.u0 + self.w * self.px)

    def world_file(self) -> str:
        """An ESRI world file (.pgw beside a .png): pixel size, no rotation, and the centre of the top-left pixel."""
        u0, _, _, v1 = self.extent
        lines = (self.px, 0.0, 0.0, -self.px, u0 + self.px / 2, v1 - self.px / 2)
        return "\n".join(f"{x:.10f}" for x in lines) + "\n"


def png_rgba(img: np.ndarray) -> bytes:
    """RGBA (h, w, 4) as PNG bytes, the alpha channel kept."""
    ok, png = cv2.imencode(".png", cv2.cvtColor(img, cv2.COLOR_RGBA2BGRA))
    return png.tobytes() if ok else b""
