"""Locating the harness checkout: from where the running code lives, never from the cwd."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import docularity
from docularity.paths import harness_checkout
from docularity.runner.host import harness_version

_GIT = shutil.which("git")
needs_git = pytest.mark.skipif(_GIT is None, reason="git is not installed")

PROBE = "from docularity.paths import harness_checkout; print(harness_checkout())"


def git(repo: Path, *args: str) -> None:
    assert _GIT is not None
    subprocess.run(
        [_GIT, "-C", str(repo), *args], capture_output=True, check=True, env=isolated_env()
    )


def isolated_env(**extra: str) -> dict[str, str]:
    """The environment minus the user's git configuration (identity, signing, hooks, templates).

    Every ``GIT_*`` variable goes too: one exported by a hook could point git at another
    repository or index, and the setup commits would then land there.
    """
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in ("DOCULARITY_ROOT", "PYTHONPATH") and not key.startswith("GIT_")
    }
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="test",
        GIT_AUTHOR_EMAIL="test@example.invalid",
        GIT_COMMITTER_NAME="test",
        GIT_COMMITTER_EMAIL="test@example.invalid",
    )
    env.update(extra)
    return env


def probe(cwd: Path, *, pythonpath: Path, isolated: bool = False, **env: str) -> str:
    """``harness_checkout()`` as a fresh interpreter importing docularity from ``pythonpath``."""
    flags = ["-S"] if isolated else []
    completed = subprocess.run(
        [sys.executable, *flags, "-c", PROBE],
        cwd=cwd,
        env=isolated_env(PYTHONPATH=str(pythonpath), **env),
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


def decoy_checkout(root: Path) -> Path:
    """A directory with every marker of a docularity checkout, committed to its own repo."""
    root.mkdir()
    for name in ("SPEC.md", "pyproject.toml", "adapters/.keep", "src/docularity/__init__.py"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("decoy\n", encoding="utf-8")
    if _GIT is not None:
        git(root, "init", "--quiet")
        git(root, "add", ".")
        git(root, "commit", "--quiet", "--no-gpg-sign", "-m", "decoy")
    return root


def package_copy(src: Path) -> Path:
    """A copy of the code harness_checkout() needs, at ``src/docularity``."""
    package = src / "docularity"
    package.mkdir(parents=True, exist_ok=True)
    origin = Path(docularity.__file__).parent
    for name in ("__init__.py", "paths.py"):
        shutil.copyfile(origin / name, package / name)
    return package


def test_the_checkout_holds_the_running_package() -> None:
    checkout = harness_checkout()
    if checkout is not None:
        package = Path(docularity.__file__).resolve().parent
        assert (checkout / "src" / "docularity").resolve() == package


@needs_git
def test_neither_the_cwd_nor_docularity_root_changes_the_answer(tmp_path: Path) -> None:
    decoy = decoy_checkout(tmp_path / "decoy")
    here = str(harness_checkout())
    code = Path(docularity.__file__).resolve().parents[1]
    assert probe(decoy, pythonpath=code) == here
    assert probe(decoy / "adapters", pythonpath=code, DOCULARITY_ROOT=str(decoy)) == here
    assert probe(tmp_path, pythonpath=code, DOCULARITY_ROOT=str(decoy)) == here
    assert here != str(decoy)


@needs_git
def test_a_committed_checkout_is_found(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    package_copy(checkout / "src")
    git(checkout, "init", "--quiet")
    git(checkout, "add", ".")
    git(checkout, "commit", "--quiet", "--no-gpg-sign", "-m", "harness")
    found = probe(tmp_path, pythonpath=checkout / "src", isolated=True)
    assert found == str(checkout.resolve())


@needs_git
def test_git_variables_in_the_environment_do_not_redirect_the_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A git hook or wrapper that exports GIT_DIR must not pin another repository's commit."""
    decoy = decoy_checkout(tmp_path / "decoy")
    checkout = tmp_path / "checkout"
    package_copy(checkout / "src")
    git(checkout, "init", "--quiet")
    git(checkout, "add", ".")
    git(checkout, "commit", "--quiet", "--no-gpg-sign", "-m", "harness")
    pinned = harness_version(checkout)
    assert pinned.git_sha is not None
    assert pinned.dirty is False

    redirect = {"GIT_DIR": str(decoy / ".git"), "GIT_WORK_TREE": str(decoy)}
    for name, value in redirect.items():
        monkeypatch.setenv(name, value)
    assert harness_version(checkout) == pinned
    found = probe(tmp_path, pythonpath=checkout / "src", isolated=True, **redirect)
    assert found == str(checkout.resolve())


def test_a_copy_outside_any_checkout_has_none(tmp_path: Path) -> None:
    package_copy(tmp_path / "install" / "src")
    assert probe(tmp_path, pythonpath=tmp_path / "install" / "src", isolated=True) == "None"


@needs_git
def test_a_copy_git_does_not_track_has_none(tmp_path: Path) -> None:
    """A package that merely sits in a repository is not that repository's code."""
    checkout = decoy_checkout(tmp_path / "repo")
    (checkout / "src" / "docularity" / "__init__.py").unlink()
    git(checkout, "commit", "--quiet", "--no-gpg-sign", "-am", "drop the package")
    package_copy(checkout / "src")
    assert probe(tmp_path, pythonpath=checkout / "src", isolated=True) == "None"


@needs_git
def test_an_installed_copy_inside_a_checkout_has_none(tmp_path: Path) -> None:
    """``site-packages`` inside a repository: the enclosing repository did not write this code."""
    repo = tmp_path / "repo"
    site = repo / ".venv" / "lib" / "python3.12" / "site-packages"
    package_copy(site)
    git(repo, "init", "--quiet")
    git(repo, "add", "--force", ".")
    git(repo, "commit", "--quiet", "--no-gpg-sign", "-m", "vendored")
    assert probe(tmp_path, pythonpath=site, isolated=True) == "None"


@needs_git
def test_a_subdirectory_of_another_repository_has_none(tmp_path: Path) -> None:
    """The candidate must be the top of its work tree, not any directory git finds upward."""
    outer = tmp_path / "outer"
    package_copy(outer / "nested" / "src")
    git(outer, "init", "--quiet")
    git(outer, "add", ".")
    git(outer, "commit", "--quiet", "--no-gpg-sign", "-m", "nested")
    assert probe(tmp_path, pythonpath=outer / "nested" / "src", isolated=True) == "None"


def test_missing_git_means_none(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    package_copy(checkout / "src")
    (checkout / ".git").mkdir()
    found = probe(
        tmp_path, pythonpath=checkout / "src", isolated=True, PATH=str(tmp_path / "empty")
    )
    assert found == "None"
