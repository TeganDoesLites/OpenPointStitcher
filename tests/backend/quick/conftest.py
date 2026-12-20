"""Every test in this folder is a quick test: pure checks on synthetic data."""

import pytest
from folders import mark_folder


def pytest_collection_modifyitems(items):
    mark_folder(__file__, items, pytest.mark.quick)
