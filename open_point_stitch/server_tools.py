"""tools/build_workspace.py, importable from the server modules: it is the one place a preview payload is built."""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_workspace  # noqa: E402, F401  (the server modules import it from here)
