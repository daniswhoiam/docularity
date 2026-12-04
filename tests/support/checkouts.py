"""Temporary git checkouts, for tests that need a harness pinned to a commit.

A receipt records the commit of the checkout the harness ran from and whether
that checkout had uncommitted changes. Tests must not depend on the state of
the real checkout, so they pin their runs to a small repository of their own.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

GIT = shutil.which("git")
needs_git = pytest.mark.skipif(GIT is None, reason="git is not installed")

#: The user's git configuration (signing, hooks, templates, identity) stays out.
_ENVIRONMENT = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def git(repo: Path, *args: str) -> str:
    """Standard output of ``git -C repo args``; raises if git fails."""
    assert GIT is not None
    completed = subprocess.run(
        [GIT, "-C", str(repo), *args],
        capture_output=True,
        check=True,
        text=True,
        env={**os.environ, **_ENVIRONMENT},
    )
    return completed.stdout.strip()


def make_checkout(root: Path) -> Path:
    """A git work tree at ``root`` with one commit and nothing uncommitted."""
    root.mkdir(parents=True)
    git(root, "init", "--quiet")
    (root / "tracked.txt").write_text("v1\n", encoding="utf-8")
    git(root, "add", "tracked.txt")
    git(root, "commit", "--quiet", "--no-gpg-sign", "-m", "initial")
    return root


def make_dirty(checkout: Path) -> None:
    """Leave an uncommitted change in ``checkout``."""
    (checkout / "tracked.txt").write_text("v2\n", encoding="utf-8")
