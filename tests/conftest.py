"""Suite-wide pytest configuration.

Tests marked ``docker`` need a reachable Docker daemon. Without one they are
skipped with an explicit reason, so a green run never silently claims coverage
it did not have: the skip count is always visible in the summary (``-ra``).
"""

from __future__ import annotations

import shutil
import subprocess
from functools import cache

import pytest


@cache
def docker_available() -> bool:
    binary = shutil.which("docker")
    if binary is None:
        return False
    try:
        completed = subprocess.run(
            [binary, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return completed.returncode == 0 and bool(completed.stdout.strip())


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if docker_available():
        return
    skip = pytest.mark.skip(reason="no reachable Docker daemon")
    for item in items:
        if "docker" in item.keywords:
            item.add_marker(skip)
