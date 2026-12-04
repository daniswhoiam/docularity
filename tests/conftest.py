"""Suite-wide pytest configuration.

Tests marked ``docker`` need a reachable Docker daemon. Without one they are
skipped with an explicit reason, so a green run never silently claims coverage
it did not have: the skip count is always visible in the summary (``-ra``).

Tests marked ``processes`` start worker processes (ADR 0036). Some sandboxes forbid
the semaphores a process pool needs; there these tests are skipped the same way.

The suite can run on several workers (``pytest -n 8``, pytest-xdist; ADR 0036). Every
test keeps to its own ``tmp_path``, so the workers share nothing but the Docker daemon,
and the Docker tests are kept on one worker.

Property tests run under a derandomized hypothesis profile by default.
"""

from __future__ import annotations

import multiprocessing
import os
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor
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


@cache
def processes_available() -> bool:
    """Whether this system lets a program start a pool of worker processes."""
    try:
        ProcessPoolExecutor(
            max_workers=1, mp_context=multiprocessing.get_context("spawn")
        ).shutdown()
    except (OSError, NotImplementedError):
        return False
    return True


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    # On several workers (pytest -n 8) the Docker tests stay together on one of them: they
    # build images once per session and hold their containers to time limits, and neither
    # goes well with a copy of the same tests on the worker next door.
    for item in items:
        if "docker" in item.keywords:
            item.add_marker(pytest.mark.xdist_group("docker"))
    needs = {
        "docker": (docker_available, "no reachable Docker daemon"),
        "processes": (processes_available, "worker processes cannot be started here"),
    }
    for marker, (available, reason) in needs.items():
        marked = [item for item in items if marker in item.keywords]
        if marked and not available():
            for item in marked:
                item.add_marker(pytest.mark.skip(reason=reason))
