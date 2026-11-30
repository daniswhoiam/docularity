"""Harness version and host facts degrade to "unknown" instead of failing."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import unicodedata
from pathlib import Path

import pytest

import docularity
from docularity.runner import host
from docularity.runner.host import harness_version, host_info
from support.fake_runtime import FAKE_RUNTIME_INFO

_GIT = shutil.which("git")
needs_git = pytest.mark.skipif(_GIT is None, reason="git is not installed")


@pytest.fixture
def isolated_git(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the user's git configuration (signing, hooks, templates) out of the test."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "test")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "test@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "test")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "test@example.invalid")


def _git(repo: Path, *args: str) -> str:
    assert _GIT is not None
    completed = subprocess.run(
        [_GIT, "-C", str(repo), *args], capture_output=True, check=True, text=True
    )
    return completed.stdout.strip()


def _repo_with_one_commit(root: Path) -> Path:
    root.mkdir()
    _git(root, "init", "--quiet")
    (root / "tracked.txt").write_text("v1\n", encoding="utf-8")
    _git(root, "add", "tracked.txt")
    _git(root, "commit", "--quiet", "--no-gpg-sign", "-m", "initial")
    return root


def test_no_repo_means_unknown() -> None:
    version = harness_version(None)
    assert version.version == docularity.__version__
    assert (version.git_sha, version.dirty) == (None, None)


@needs_git
@pytest.mark.usefixtures("isolated_git")
def test_a_directory_that_is_not_a_checkout_means_unknown(tmp_path: Path) -> None:
    version = harness_version(tmp_path)
    assert (version.git_sha, version.dirty) == (None, None)


def test_missing_git_means_unknown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    version = harness_version(tmp_path)
    assert (version.git_sha, version.dirty) == (None, None)


@needs_git
@pytest.mark.usefixtures("isolated_git")
def test_clean_checkout(tmp_path: Path) -> None:
    repo = _repo_with_one_commit(tmp_path / "repo")
    version = harness_version(repo)
    assert version.git_sha == _git(repo, "rev-parse", "HEAD")
    assert version.dirty is False


@needs_git
@pytest.mark.usefixtures("isolated_git")
def test_modified_file_is_dirty(tmp_path: Path) -> None:
    repo = _repo_with_one_commit(tmp_path / "repo")
    (repo / "tracked.txt").write_text("v2\n", encoding="utf-8")
    assert harness_version(repo).dirty is True


@needs_git
@pytest.mark.usefixtures("isolated_git")
def test_untracked_file_is_dirty(tmp_path: Path) -> None:
    repo = _repo_with_one_commit(tmp_path / "repo")
    (repo / "new.txt").write_text("new\n", encoding="utf-8")
    assert harness_version(repo).dirty is True


@needs_git
@pytest.mark.usefixtures("isolated_git")
def test_repository_without_commits_means_unknown(tmp_path: Path) -> None:
    repo = tmp_path / "empty-repo"
    repo.mkdir()
    _git(repo, "init", "--quiet")
    assert harness_version(repo).git_sha is None


def test_host_info_copies_the_runtime_and_describes_the_machine() -> None:
    info = host_info(FAKE_RUNTIME_INFO)
    assert info.os == platform.platform()
    assert info.python == platform.python_version()
    assert info.unicode_data == unicodedata.unidata_version
    assert info.cpu
    assert info.cpu_count == (os.cpu_count() or 0)
    assert info.ram_bytes >= 0
    assert (info.container_runtime, info.container_os, info.container_cpus) == (
        FAKE_RUNTIME_INFO.runtime,
        FAKE_RUNTIME_INFO.os,
        FAKE_RUNTIME_INFO.cpus,
    )


def test_host_info_survives_a_hostile_platform(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_sysconf(name: str) -> int:
        raise ValueError(name)

    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setattr(host.os, "sysconf", no_sysconf)
    monkeypatch.setattr(host.platform, "processor", lambda: "")
    info = host_info(FAKE_RUNTIME_INFO)
    assert info.ram_bytes == 0
    assert info.cpu  # /proc/cpuinfo on Linux, else "unknown"


def test_cpuinfo_model_name(tmp_path: Path) -> None:
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text(
        "processor\t: 0\nvendor_id\t: Example\nmodel name\t: Example CPU @ 3.0GHz\n",
        encoding="utf-8",
    )
    assert host.cpuinfo_model_name(cpuinfo) == "Example CPU @ 3.0GHz"
    assert host.cpuinfo_model_name(tmp_path / "absent") is None
