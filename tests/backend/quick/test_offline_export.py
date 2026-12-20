"""The offline export (tools/build_workspace.py build): a self-contained page with every preview baked in, in the flat
coordinate format the page reads."""

from __future__ import annotations

import json
import os
import tempfile

import numpy as np

import build_workspace  # noqa: E402
from rooms import write_corner_room as _write_room


def test_the_offline_file_carries_flat_finite_coordinates_the_page_reads():
    with tempfile.TemporaryDirectory() as folder:
        scans = os.path.join(folder, "scans")
        os.makedirs(scans)
        counts = [_write_room(os.path.join(scans, "room a.pts"), 1), _write_room(os.path.join(scans, "room b.pts"), 2)]
        out = os.path.join(folder, "offline.html")
        build_workspace.build(scans, out)
        with open(out, encoding="utf-8") as fh:
            html = fh.read()
    start = html.index("window.SCANDATA=") + len("window.SCANDATA=")
    data = json.loads(html[start : html.index(";</script>", start)])
    assert [s["name"] for s in data["scans"]] == ["room a", "room b"], [s["name"] for s in data["scans"]]
    for s, n in zip(data["scans"], counts):
        xy, h = np.asarray(s["xy"], dtype=float), np.asarray(s["h"], dtype=float)
        assert xy.ndim == 1 and xy.size == 2 * h.size, (
            f"xy must be one flat list of numbers, two per point ({xy.shape} vs {h.shape})"
        )
        assert np.isfinite(xy).all() and np.isfinite(h).all()
        assert s["ready"] is True and s["points"] == n, (s["points"], n)
    assert "standalone (offline export" in html, "the build badge should say this is an offline export"
