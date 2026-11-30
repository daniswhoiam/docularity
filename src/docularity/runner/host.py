"""What a receipt records about the harness and the machine a run executed on.

Everything here is descriptive. A machine that hides some of these facts (no
git, a sandbox that forbids ``sysctl``, a platform without ``sysconf``) still
runs benchmarks: every lookup degrades to an explicit "unknown" value instead
of raising.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
import unicodedata
from pathlib import Path

import docularity
from docularity.adapters.runtime import RuntimeInfo
from docularity.paths import git_output
from docularity.runner.receipt import HarnessVersion, HostInfo

_PROBE_TIMEOUT_S = 10.0
_UNKNOWN = "unknown"


def harness_version(repo: Path | None) -> HarnessVersion:
    """The package version plus the git commit and dirty flag of ``repo``.

    ``repo`` is the checkout the running code was imported from, as
    :func:`docularity.paths.harness_checkout` finds it. When it is None, not a
    git checkout, or git is unavailable, ``git_sha`` and ``dirty`` are both None
    (unknown), never guessed.
    """
    version = docularity.__version__
    if repo is None:
        return HarnessVersion(version=version, git_sha=None, dirty=None)
    head = git_output(repo, "rev-parse", "--verify", "HEAD")
    status = git_output(repo, "status", "--porcelain", "--untracked-files=normal")
    sha = head.strip() if head is not None else ""
    if status is None or not _is_commit_id(sha):
        return HarnessVersion(version=version, git_sha=None, dirty=None)
    return HarnessVersion(version=version, git_sha=sha, dirty=bool(status.strip()))


def host_info(runtime: RuntimeInfo) -> HostInfo:
    return HostInfo(
        os=platform.platform(),
        machine=platform.machine() or _UNKNOWN,
        cpu=cpu_brand(),
        cpu_count=os.cpu_count() or 0,
        ram_bytes=physical_memory(),
        python=platform.python_version(),
        unicode_data=unicodedata.unidata_version,
        container_runtime=runtime.runtime,
        container_client_version=runtime.client_version,
        container_server_version=runtime.server_version,
        container_os=runtime.os,
        container_arch=runtime.arch,
        container_cpus=runtime.cpus,
        container_mem_bytes=runtime.mem_bytes,
    )


def cpu_brand() -> str:
    """The CPU's marketing name, or the best coarser description available."""
    brand: str | None = None
    if sys.platform == "darwin":
        output = _run(["sysctl", "-n", "machdep.cpu.brand_string"], _PROBE_TIMEOUT_S)
        brand = output.strip() if output is not None else None
    elif sys.platform.startswith("linux"):
        brand = cpuinfo_model_name(Path("/proc/cpuinfo"))
    if brand:
        return brand
    # Not every platform names its processor (ARM Linux has no "model name").
    # Its architecture is a coarser description, and a known one.
    return platform.processor() or platform.machine() or _UNKNOWN


def physical_memory() -> int:
    """Installed RAM in bytes; 0 if the platform does not say."""
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, OSError, ValueError):
        return 0
    if pages <= 0 or page_size <= 0:
        return 0
    return pages * page_size


def cpuinfo_model_name(path: Path) -> str | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() == "model name" and value.strip():
            return value.strip()
    return None


def _run(argv: list[str], timeout: float) -> str | None:
    """Standard output of a command that succeeded, else None. Never raises."""
    try:
        completed = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.decode("utf-8", errors="replace")


def _is_commit_id(text: str) -> bool:
    """A full SHA-1 (40 hex) or SHA-256 (64 hex) object name."""
    return len(text) in (40, 64) and all(char in "0123456789abcdef" for char in text)
