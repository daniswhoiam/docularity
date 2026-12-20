"""Healthy runs built once per test process, of which each test gets a copy.

A mutation test breaks the run it gets, and building and verifying that run is most of
what the test costs. So a module builds it once, in a session-scoped fixture: once per
pytest process, and under ``pytest -n`` once per worker. A session-scoped fixture is set up
before any function-scoped one, so no monkeypatch of a test reaches the template. Each test
gets its own copy of the whole tree, and the template's digest is compared before the copy
is made and after the test: no test can change what another starts from.

A copy verifies as its template and a fresh build do (``tests/test_templates.py``). Like
two fresh builds, it differs from one only in ``run.json``'s random token and in
``evidence.jsonl``: its container names carry the token, and its mount sources name the
directory the run was executed in, which no check compares with where the run is now.
"""

from __future__ import annotations

import hashlib
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest

from docularity.verify import run as verify_module
from docularity.verify.checks import all_checks
from support.generated_run import copy_run
from support.pipeline import ScoredRun


def tree_digest(root: Path) -> str:
    """SHA-256 over every entry under ``root``: its path, its mode, its content or link target."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            content = str(path.readlink()).encode()
        elif path.is_file():
            content = hashlib.sha256(path.read_bytes()).digest()
        else:
            content = b""
        entry = f"{path.relative_to(root).as_posix()}\0{path.lstat().st_mode:o}\0"
        digest.update(hashlib.sha256(entry.encode() + content).digest())
    return digest.hexdigest()


@dataclass(frozen=True)
class Template:
    """A run built and verified once, which tests copy and never change."""

    run: ScoredRun
    digest: str

    @classmethod
    def of(cls, run: ScoredRun) -> Template:
        return cls(run, tree_digest(run.env.root))

    def lend(self, target: Path) -> Iterator[ScoredRun]:
        """For a fixture to yield from: a copy at ``target``, the template checked around it."""
        self.check("before this test got its copy")
        yield copy_run(self.run, target)
        self.check("while this test ran")

    def check(self, when: str) -> None:
        assert tree_digest(self.run.env.root) == self.digest, (
            f"the template run at {self.run.env.root} changed {when}; tests change their copies"
        )


@contextmanager
def alone(*ids: str) -> Generator[None]:
    """``verify`` runs only the checks ``ids``, as the autouse fixtures of one check's tests do."""
    chosen = tuple(check for check in all_checks() if check.id in ids)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(verify_module, "all_checks", lambda: chosen)
        yield
