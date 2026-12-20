"""Every test in this folder is a slow test: whole registrations on real or generated venues."""

import pytest
from folders import mark_folder


def pytest_collection_modifyitems(items):
    mark_folder(__file__, items, pytest.mark.slow)
