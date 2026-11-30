"""Locating the repository checkout.

Slice 1 runs from a source checkout: adapters, published schemas, the policy
document and the scorer fixtures all live in the repository, outside the
installed package.
"""

from __future__ import annotations

import os
from pathlib import Path

_ENV_VAR = "DOCULARITY_ROOT"
_MARKERS = ("SPEC.md", "pyproject.toml", "adapters")


class RepoRootError(RuntimeError):
    """The repository checkout could not be located."""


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
