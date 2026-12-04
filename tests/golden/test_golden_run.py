"""The golden test of slice 1 (WP9, exit criterion 6; ADR 0033).

``golden/s1/`` will hold the S1 run frozen: its small files in git, its engine outputs in
``golden/s1/outputs.tar``, which git ignores (decision D7), pinned by
``golden/s1/outputs.tar.sha256``. It is frozen from the final S1 run; until then it is listed in
:data:`NOT_YET_FROZEN`, and a test fails as soon as its files appear, so that the commit that
freezes it also puts it under the golden test. ``golden/outcomes/`` holds a small run of every
outcome an attempt can have (:mod:`support.golden_outcomes`), archive included, so that what
S1 never shows (failures, ``unscorable`` output, two repetitions) is checked in every
checkout; its archive is never optional. For every golden run:

- The committed files must agree among themselves. This needs no archive and runs always.
- The golden run must be current: frozen with the spec, policy, scorer, scoring component,
  report schema and generator versions this harness has. If not, it has to be frozen again,
  and the tests say so instead of reporting a check's finding or a byte difference.
- The checks of ``docularity verify`` that need neither a container nor the archive (all but
  V1, V5, V10 and V11; ADR 0033) must pass on the golden directory, reconstituted with its
  ground truth regenerated: the committed report follows from the committed scores. This
  runs always too.
- With the archive: the same checks with V4 in full (each attempt record against its stored
  result), and re-scoring the archived outputs, scoring the oracle again and rebuilding the
  report must reproduce ``scores.jsonl``, ``oracle.jsonl``, ``report.json`` and ``report.md``
  byte for byte. This runs once per golden run per test session. Without the archive these
  tests are skipped with the reason, or fail where the archive is required
  (``DOCULARITY_REQUIRE_GOLDEN_ARCHIVE=1``); an archive whose hash differs from the pinned
  one is a failure.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from support.golden import (
    ARCHIVE,
    COMMITTED,
    REPOSITORY,
    REPOSITORY_ADAPTERS,
    REPRODUCED,
    Compared,
    GoldenError,
    GoldenRun,
    Refused,
    Reproduction,
    Skipped,
    archive_required,
    check_without_archive,
    checks_message,
    difference_message,
    failed_checks,
    golden_archive,
    load_golden,
    reproduce_golden,
    stale_message,
    version_differences,
)
from support.golden_outcomes import write_adapters

GOLDEN = REPOSITORY / "golden"


@dataclass(frozen=True)
class Golden:
    """A golden run of the repository and what its checks are given."""

    root: Path
    adapters: Callable[[Path], Path]
    """The adapters the run was made with, found or written into the scratch directory given."""
    archive_always: bool
    """Whether the archive is committed with it, so that its absence is always a failure."""


def repository_adapters(_: Path) -> Path:
    return REPOSITORY_ADAPTERS


def outcome_adapters(work: Path) -> Path:
    return write_adapters(work / "adapters")


GOLDENS: dict[str, Golden] = {
    "outcomes": Golden(GOLDEN / "outcomes", outcome_adapters, archive_always=True),
}

#: Golden runs that are not frozen yet. ``golden/s1`` is frozen from the final S1 run (ADR
#: 0033), in the commit that moves it from here into :data:`GOLDENS`.
NOT_YET_FROZEN: dict[str, Golden] = {
    "s1": Golden(GOLDEN / "s1", repository_adapters, archive_always=False),
}


@dataclass(frozen=True)
class Loaded:
    golden: Golden
    run: GoldenRun | GoldenError


@pytest.fixture(scope="session", params=sorted(GOLDENS))
def loaded(request: pytest.FixtureRequest) -> Loaded:
    golden: Golden = GOLDENS[request.param]
    try:
        return Loaded(golden, load_golden(golden.root))
    except GoldenError as exc:
        return Loaded(golden, exc)


def golden_of(loaded: Loaded) -> GoldenRun:
    if isinstance(loaded.run, GoldenError):
        pytest.fail(str(loaded.run), pytrace=False)
    return loaded.run


def stale_of(run: GoldenRun) -> str | None:
    differences = version_differences(run.context, run.report_schema)
    return stale_message(run.root, differences) if differences else None


@pytest.fixture(scope="session")
def checks_without_archive(
    loaded: Loaded, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[str | None]:
    """What the archive-free checks found (None: nothing), once per golden run per session."""
    if isinstance(loaded.run, GoldenError):
        yield str(loaded.run)
        return
    stale = stale_of(loaded.run)
    if stale is not None:
        yield stale
        return
    work = tmp_path_factory.mktemp("golden-checks")
    try:
        results = check_without_archive(
            loaded.run, work / "work", adapters_dir=loaded.golden.adapters(work)
        )
        failing = failed_checks(results)
        yield checks_message(loaded.run.root, failing) if failing else None
    finally:
        shutil.rmtree(work, ignore_errors=True)


@pytest.fixture(scope="session")
def reproduction(
    loaded: Loaded, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Reproduction]:
    """Re-scoring the golden run, once per golden run per session; scratch removed after."""
    if isinstance(loaded.run, GoldenError):
        yield Refused(str(loaded.run))
        return
    work = tmp_path_factory.mktemp("golden-rescoring")
    try:
        try:
            required = loaded.golden.archive_always or archive_required()
            outcome = reproduce_golden(
                loaded.run,
                work / "work",
                adapters_dir=loaded.golden.adapters(work),
                require_archive=required,
            )
        except GoldenError as exc:
            outcome = Refused(str(exc))
        yield outcome
    finally:
        shutil.rmtree(work, ignore_errors=True)


@pytest.mark.parametrize("name", sorted(NOT_YET_FROZEN))
def test_a_golden_run_not_yet_frozen_has_no_files(name: str) -> None:
    """An explicit expected state, not a skip: it fails as soon as the golden run's committed
    files appear, so that the freeze puts the run under the golden test in the same commit."""
    root = NOT_YET_FROZEN[name].root
    present = [file for file in COMMITTED if (root / file).exists()]
    assert not present, (
        f"{root} now holds {', '.join(present)}: move {name!r} from NOT_YET_FROZEN into "
        "GOLDENS, so that the golden test runs on it (ADR 0033)"
    )


def test_the_committed_files_agree(loaded: Loaded) -> None:
    assert golden_of(loaded).context.receipt.scoring is not None


def test_the_golden_run_is_current(loaded: Loaded) -> None:
    stale = stale_of(golden_of(loaded))
    if stale is not None:
        pytest.fail(stale, pytrace=False)


def test_the_checks_of_verify_pass_without_the_archive(checks_without_archive: str | None) -> None:
    if checks_without_archive is not None:
        pytest.fail(checks_without_archive, pytrace=False)


@pytest.mark.parametrize("name", REPRODUCED)
def test_rescoring_reproduces_the_committed_file(name: str, reproduction: Reproduction) -> None:
    match reproduction:
        case Skipped(reason=reason):
            pytest.skip(reason)
        case Refused(message=message):
            pytest.fail(message, pytrace=False)
        case Compared(differences=differences, environment=environment):
            if name in differences:
                pytest.fail(difference_message(name, differences[name], environment), pytrace=False)


def test_a_tampered_copy_of_the_archive_is_refused(loaded: Loaded, tmp_path: Path) -> None:
    """The archive in place, with one bit changed in a copy, is refused as a failure."""
    golden = golden_of(loaded)
    if not golden.archive.exists():
        pytest.skip(f"{golden.archive} is absent (decision D7)")
    copy = Path(shutil.copytree(golden.root, tmp_path / "golden"))
    try:
        data = bytearray((copy / ARCHIVE).read_bytes())
        data[len(data) // 2] ^= 0x01
        (copy / ARCHIVE).write_bytes(bytes(data))
        tampered = load_golden(copy)
        with pytest.raises(GoldenError, match="hashes to"):
            golden_archive(tampered)
        outcome = reproduce_golden(
            tampered, tmp_path / "work", adapters_dir=loaded.golden.adapters(tmp_path)
        )
        assert isinstance(outcome, Refused)
        assert not (tmp_path / "work").exists()
    finally:
        shutil.rmtree(copy, ignore_errors=True)
