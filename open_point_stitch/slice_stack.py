"""A scan read like a CT scan: the levelled cloud cut into thin horizontal bands (5 cm) over a plan grid (10 cm), so every plan cell has a height
profile (which bands it has points in). What a cell is follows from the shape of its profile, and what is in a band
follows from that band's plan image, without one top-down picture squashing every height together.

    floor to ceiling, solid ............ wall
    low bands only ..................... furniture, seats, clutter
    top bands only, empty below ........ soffit, duct, beam, dropped ceiling, or the header over a doorway
    solid, then a gap, then solid ...... a window in a wall (sill below, head above)
    a band image's outline ............. walls at that height, with the seats (or anything else short) left out

This module only builds the stack and reads profiles; slice_detect.py finds ceilings, curved walls and openings
from it. They are new detectors that sit beside the existing ones (find_walls, find_floors_ceilings, find_openings,
find_panels), not replacements, so the two can be compared on the same scans.

Points are levelled with the floor at 0 (lib.poses.levelled_points). Metres throughout."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

CELL_M = 0.10             # plan cell (10 cm: a 40 m theatre house is 400 x 400 cells, ~30 MB a stack)
BAND_M = 0.05             # height band
MIN_POINTS = 1            # points a cell needs in a band for the band to count as filled there
MAX_HEIGHT_M = 15.0       # bands stop here (theatre fly towers can be tall; nothing indoors is taller)
CEILING_MIN_M = 1.8       # the top of a column counts as ceiling only above this


@dataclass
class SliceStack:
    origin: np.ndarray        # (2,) plan position of cell (0, 0)'s corner
    cell: float
    band: float
    counts: np.ndarray        # (nx, ny, nz) uint8 points per cell and band, capped at 255
    upright: np.ndarray       # (nx, ny, nz) uint8 of those whose surface faces sideways (wall-like), if normals given

    @property
    def shape(self) -> tuple[int, int, int]:
        return self.counts.shape

    @property
    def filled(self) -> np.ndarray:
        return self.counts >= MIN_POINTS

    def heights(self) -> np.ndarray:
        """(nz,) the middle height of each band."""
        return (np.arange(self.shape[2]) + 0.5) * self.band

    def band_index(self, z: float) -> int:
        return int(np.clip(np.floor(z / self.band), 0, self.shape[2] - 1))

    def centres(self) -> tuple[np.ndarray, np.ndarray]:
        """Plan x and y of the cell centres, (nx,) and (ny,)."""
        nx, ny, _ = self.shape
        return (self.origin[0] + (np.arange(nx) + 0.5) * self.cell,
                self.origin[1] + (np.arange(ny) + 0.5) * self.cell)

    def cell_of(self, xy: np.ndarray) -> np.ndarray:
        return np.floor((np.asarray(xy, float) - self.origin) / self.cell).astype(np.int64)

    def band_image(self, z_lo: float, z_hi: float, upright_only: bool = False) -> np.ndarray:
        """(nx, ny) how many bands between z_lo and z_hi each cell is filled in: the plan picture of that slab."""
        a, b = self.band_index(z_lo), self.band_index(z_hi) + 1
        src = self.upright if upright_only else self.counts
        return (src[:, :, a:b] >= MIN_POINTS).sum(axis=2)

    def lowest(self) -> np.ndarray:
        """(nx, ny) height of the lowest filled band in each column, nan where empty."""
        f = self.filled
        any_ = f.any(axis=2)
        idx = np.argmax(f, axis=2).astype(float)
        idx[~any_] = np.nan
        return (idx + 0.5) * self.band

    def highest(self) -> np.ndarray:
        """(nx, ny) height of the highest filled band in each column, nan where empty."""
        f = self.filled[:, :, ::-1]
        any_ = f.any(axis=2)
        idx = (self.shape[2] - 1 - np.argmax(f, axis=2)).astype(float)
        idx[~any_] = np.nan
        return (idx + 0.5) * self.band

    def ceiling_map(self) -> np.ndarray:
        """(nx, ny) height of each column's top surface where it is above CEILING_MIN_M, nan elsewhere. A raised or
        dropped ceiling, a slope, a vault or a duct shows as this map changing across the plan."""
        h = self.highest()
        h[~(h > CEILING_MIN_M)] = np.nan
        return h

    def fill_between(self, z_lo: float, z_hi: float) -> np.ndarray:
        """(nx, ny) share of the bands between z_lo and z_hi that each column is filled in, 0..1."""
        a, b = self.band_index(z_lo), self.band_index(z_hi) + 1
        return self.filled[:, :, a:b].mean(axis=2)

    def profile(self, xy) -> np.ndarray:
        """(nz,) bool: the filled bands of the column at plan position xy."""
        i, j = self.cell_of(xy)
        nx, ny, nz = self.shape
        if not (0 <= i < nx and 0 <= j < ny):
            return np.zeros(nz, bool)
        return self.filled[i, j]


def build(levelled: np.ndarray, normals: Optional[np.ndarray] = None, cell: float = CELL_M, band: float = BAND_M,
          max_height: float = MAX_HEIGHT_M, upright_nz: float = 0.35) -> SliceStack:
    """The stack for a levelled scan (floor at 0). Points below the floor or above max_height are left out. With
    normals, the upright counts hold only points whose surface faces sideways (|normal z| < upright_nz)."""
    pts = np.asarray(levelled, dtype=float)
    keep = (pts[:, 2] >= -band) & (pts[:, 2] < max_height)
    pts = pts[keep]
    if len(pts) == 0:
        z = np.zeros((1, 1, 1), np.uint8)
        return SliceStack(np.zeros(2), cell, band, z, z.copy())
    origin = np.floor(pts[:, :2].min(axis=0) / cell) * cell
    ij = np.floor((pts[:, :2] - origin) / cell).astype(np.int64)
    k = np.clip(np.floor(pts[:, 2] / band).astype(np.int64), 0, None)
    nx, ny, nz = int(ij[:, 0].max() + 1), int(ij[:, 1].max() + 1), int(k.max() + 1)

    def fill(mask):
        out = np.zeros((nx, ny, nz), np.uint8)
        lin = (ij[mask, 0] * ny + ij[mask, 1]) * nz + k[mask]
        u, c = np.unique(lin, return_counts=True)
        out.reshape(-1)[u] = np.minimum(c, 255)
        return out

    counts = fill(np.ones(len(pts), bool))
    if normals is not None:
        side = np.abs(np.asarray(normals, float)[keep][:, 2]) < upright_nz
        up = fill(side)
    else:
        up = np.zeros_like(counts)
    return SliceStack(origin, cell, band, counts, up)

def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) of each run of True in a 1-D mask."""
    m = np.r_[False, np.asarray(mask, bool), False]
    d = np.diff(m.astype(np.int8))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def close_gaps(mask: np.ndarray, gap: int) -> np.ndarray:
    """A 1-D mask with False runs of at most gap between two True runs filled in (scan holes, not real gaps)."""
    out = np.asarray(mask, bool).copy()
    r = runs(out)
    for (_, e0), (s1, _) in zip(r, r[1:]):
        if s1 - e0 <= gap:
            out[e0:s1] = True
    return out
