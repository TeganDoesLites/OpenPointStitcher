"""Where things are under tests/, and how a folder puts its marker on every test inside it."""

import os
from pathlib import Path

SUPPORT = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(SUPPORT, "fixtures")
ROOT = os.path.abspath(os.path.join(SUPPORT, "..", ".."))


def mark_folder(conftest_file, items, *marks) -> None:
    """Called from a folder's conftest.py: every collected test under that folder gets the marks, so a test is in a
    suite by where its file lives. A mark on the test itself (such as a longer timeout) still wins."""
    folder = Path(conftest_file).resolve().parent
    for item in items:
        if folder in item.path.resolve().parents:
            for mark in marks:
                item.add_marker(mark)
