"""Suite-wide pytest configuration.

Tests marked ``docker`` need a reachable Docker daemon. Without one they are
skipped with an explicit reason, so a green run never silently claims coverage
it did not have: the skip count is always visible in the summary (``-ra``).

Property tests run under a derandomized hypothesis profile by default.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from functools import cache

import pytest
from hypothesis import HealthCheck, settings

# Property tests are seeded like everything else in this project: the default
# profile derives its examples from the test itself, so a run is reproducible
# and a green suite stays green. Set HYPOTHESIS_PROFILE=explore to search for
# new counterexamples with fresh randomness and many more examples; whatever it
# finds becomes a regression test.
settings.register_profile("default", derandomize=True, deadline=None)
settings.register_profile(
    "explore",
    derandomize=False,
    deadline=None,
    max_examples=3000,
    suppress_health_check=list(HealthCheck),
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))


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
