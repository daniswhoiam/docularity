"""Locating the repository checkout.

Slice 1 runs from a source checkout: adapters, published schemas, the policy
document and the scorer fixtures all live in the repository, outside the
installed package.

Two different questions are answered here. :func:`repo_root` finds the checkout
whose adapters and fixtures a command should use, and may follow the working
directory. :func:`harness_checkout` finds the checkout the running code was
imported from, which is what a receipt pins, and never looks anywhere else.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

_ENV_VAR = "DOCULARITY_ROOT"
_MARKERS = ("SPEC.md", "pyproject.toml", "adapters")
_GIT_TIMEOUT_S = 30.0

#: Variables that make git use another repository, work tree, index or object
#: store than the one at the directory it is pointed at, as git itself lists them
#: (``git rev-parse --local-env-vars``). A git hook or wrapper may export them.
_GIT_REPOSITORY_ENV = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_CONFIG",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_PARAMETERS",
        "GIT_DIR",
        "GIT_GRAFT_FILE",
        "GIT_IMPLICIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_NO_REPLACE_OBJECTS",
        "GIT_OBJECT_DIRECTORY",
        "GIT_PREFIX",
        "GIT_REPLACE_REF_BASE",
        "GIT_SHALLOW_FILE",
        "GIT_WORK_TREE",
    }
)


class RepoRootError(RuntimeError):
    """The repository checkout could not be located."""


def core_package() -> Path:
    """The directory of the running ``docularity`` package: the code that is the core."""
    return Path(__file__).resolve().parent


def adapters_of(checkout: Path) -> Path:
    """Where a checkout keeps its adapters, one directory per engine."""
    return checkout / "adapters"


def producers_of(checkout: Path) -> Path:
    """Where a checkout keeps the container images of its corpus producers (not engines)."""
    return checkout / "producers"


def scorer_fixtures_of(checkout: Path) -> Path:
    """Where a checkout keeps the declared scorer fixtures (SPEC 3.6)."""
    return checkout / "tests" / "fixtures" / "scorers"


def _is_root(candidate: Path) -> bool:
    return all((candidate / marker).exists() for marker in _MARKERS)


def repo_root(start: Path | None = None) -> Path:
    """Find the repository root.

    Order: the ``DOCULARITY_ROOT`` environment variable, then ``start`` (or the
    current directory) and its parents, then the location of this file.
    """
    override = os.environ.get(_ENV_VAR)
    if override:
        root = Path(override).resolve()
        if not _is_root(root):
            raise RepoRootError(f"{_ENV_VAR}={override} is not a docularity checkout")
        return root
    origin = (start or Path.cwd()).resolve()
    for candidate in (origin, *origin.parents):
        if _is_root(candidate):
            return candidate
    packaged = Path(__file__).resolve().parents[2]
    if _is_root(packaged):
        return packaged
    raise RepoRootError(
        f"could not find the docularity checkout; run from inside it or set {_ENV_VAR} to its path"
    )


def harness_checkout() -> Path | None:
    """The git checkout the running ``docularity`` package was imported from, if any.

    That is the directory two levels above the package, provided it is the top
    of a git work tree that tracks ``src/docularity/__init__.py`` and its
    ``src/docularity`` is this very package. Anything else, such as a copy
    installed into ``site-packages`` (even inside some repository) or a package
    that merely sits in a repository without being tracked there, gives None:
    the commit of a checkout that did not supply the running code would be a
    wrong pin, and an unknown one is honest.

    Neither the working directory, ``DOCULARITY_ROOT`` nor a git variable such as
    ``GIT_DIR`` is consulted.
    """
    package = Path(__file__).resolve().parent
    candidate = package.parents[1]
    if package.parent.name != "src" or (candidate / "src" / "docularity").resolve() != package:
        return None
    toplevel = git_output(candidate, "rev-parse", "--show-toplevel")
    if toplevel is None or Path(toplevel.rstrip("\n")).resolve() != candidate:
        return None
    tracked = git_output(
        candidate, "ls-files", "--error-unmatch", "--", "src/docularity/__init__.py"
    )
    if tracked is None:
        return None
    return candidate


def git_output(directory: Path, *args: str) -> str | None:
    """Standard output of ``git -C directory args`` if it succeeded, else None. Never raises.

    git answers for the repository at ``directory`` only: variables that would
    point it at another one are left out of its environment.
    """
    binary = shutil.which("git")
    if binary is None:
        return None
    env = {key: value for key, value in os.environ.items() if key not in _GIT_REPOSITORY_ENV}
    try:
        completed = subprocess.run(
            [binary, "-C", str(directory), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=_GIT_TIMEOUT_S,
            check=False,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.decode("utf-8", errors="replace")
