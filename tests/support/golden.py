"""The golden run (WP9; ADR 0033): a scored, reported and verified run, frozen under
``golden/<name>/`` so that re-scoring its outputs can be checked byte for byte.

Layout of a golden directory::

    golden/<name>/
      run.yaml  run.json  receipt.json  attempts.jsonl  evidence.jsonl
      scores.jsonl  oracle.jsonl  report.json  report.md  verify.json
                            byte copies of the run's files
      corpus.json           the corpus manifest the run pins, byte for byte
      outputs.tar.sha256    the SHA-256 of the archive, as ``shasum -a 256`` writes it
      outputs.tar           the engine outputs (:mod:`support.golden_archive`); kept out of
                            git for the S1 run until it becomes a release asset (D7),
                            committed for the small run of every outcome

A golden directory is a run directory without ``inputs/`` and ``outputs/``, so the harness's
own loader reads it (:func:`docularity.runner.context.load_run`, pointed at ``corpus.json``).

What is checked, in this order:

1. **The committed files agree among themselves** (:func:`load_golden`), without the archive:
   the pins of the run spec, the corpus manifest and the receipt; one attempt, one score
   record and one evidence record per attempt; one oracle record per document; a report that
   names the run and prints its receipt; a ``verify.json`` in which every check passed.
2. **The golden run is current** (:func:`version_differences`): the spec, policy, scorer,
   scoring component, report schema and generator versions it was frozen with are those of
   this harness. Otherwise its files are not expected to reproduce, and it has to be frozen
   again; nothing is compared.
3. **The committed records follow from each other** (:func:`check_without_archive`): the
   golden directory is reconstituted in scratch space with its ground truth regenerated, and
   the checks of ``docularity verify`` that need neither a container nor the archive run on
   it, as they are: V2, V3, V6, V7, V8, V9, V12, and V4 without its two links that read
   stored outputs (:func:`docularity.verify.checks.v04_denominators.check_without_outputs`).
   So a clone without the archive still shows that the committed report follows from the
   committed scores.
4. **The committed records follow from the archived outputs** (:func:`reproduce_golden`):
   the archive, whose SHA-256 must be the committed one, is unpacked into the reconstituted
   directory, and every check of step 3 runs again with V4 in full (its link 1 holds each
   attempt record to its stored result and evidence). Then every attempt and the oracle are
   scored, the report is built with the committed receipt (as V9 does), and
   ``scores.jsonl``, ``oracle.jsonl``, ``report.json`` and ``report.md`` must equal the
   committed files byte for byte. Nothing is written into the golden directory.

V1 (the corpus documents and the staged inputs, which a golden directory does not hold),
V10 (re-renders every document, LibreOffice's in its container) and V11 (re-runs engines in
containers) do not run on a golden directory: ``verify.json`` records them, and the freeze
requires it to say they passed. V5 does not run there either: it judges the interpreter's
patch release, its Unicode database and the parsers, which the suite tests directly, not the
golden run. The freeze runs every check that needs no container (V1 to V9 and V12) on the run
itself, V5 included. Scoring and the checks use :func:`docularity.scoring.pool.default_jobs`
processes unless told otherwise; the bytes do not depend on it.
"""

from __future__ import annotations

import json
import os
import re
import stat
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final, cast

from pydantic import ValidationError

from docularity.adapters.contract import OK_STATUS
from docularity.canonical import pretty_json, sha256_bytes, sha256_file, write_bytes_atomic
from docularity.corpus.generator import build_tree, generated_index
from docularity.corpus.manifest import LoadedManifest
from docularity.jsonl import (
    FileReadError,
    JsonlError,
    read_regular_file,
    sha256_regular_file,
    write_records,
)
from docularity.report.build import (
    ReportError,
    build_report,
    check_scores_match_attempts,
    report_files,
)
from docularity.runner.attempts import read_evidence
from docularity.runner.context import RunContext, RunLoadError, load_run
from docularity.scoring.oracle import OracleError, oracle_keys, read_oracle, write_oracle
from docularity.scoring.pool import default_jobs
from docularity.scoring.records import read_scores
from docularity.scoring.registry import SCORERS, component_versions
from docularity.scoring.run import (
    ScoreError,
    check_attempts_complete,
    compute_oracle_scores,
    compute_scores,
    scoring_environment,
)
from docularity.verify.checks import Check, all_checks
from docularity.verify.checks import v04_denominators as v04
from docularity.verify.context import VerifyContext
from docularity.verify.model import CheckResult, VerifyReport, summarize
from docularity.verify.run import run_check
from docularity.versions import (
    GENERATOR_VERSION,
    POLICY_VERSION,
    REPORT_SCHEMA_VERSION,
    SPEC_VERSION,
)
from support.golden_archive import (
    ARCHIVE_LIMIT,
    ArchiveError,
    extract_outputs,
    pack_outputs,
    unpack,
)

#: The run's files, copied byte for byte (the S1 remainder spec's list, WP9, and
#: ``oracle.jsonl``, a run file since question Q119).
COPIED: Final = (
    "run.yaml",
    "run.json",
    "receipt.json",
    "attempts.jsonl",
    "evidence.jsonl",
    "scores.jsonl",
    "oracle.jsonl",
    "report.json",
    "report.md",
    "verify.json",
)
MANIFEST: Final = "corpus.json"
ARCHIVE: Final = "outputs.tar"
ARCHIVE_HASH: Final = "outputs.tar.sha256"
#: Every file of a golden directory that is committed.
COMMITTED: Final = (*COPIED, MANIFEST, ARCHIVE_HASH)
#: The files re-scoring and re-reporting must reproduce byte for byte.
REPRODUCED: Final = ("scores.jsonl", "oracle.jsonl", "report.json", "report.md")
#: What a re-scoring needs of the run besides its outputs and its corpus.
_RUN_FILES: Final = ("run.yaml", "run.json", "receipt.json", "attempts.jsonl")

#: How a golden run is frozen (again).
FREEZE_SCRIPT: Final = "tests/golden/freeze_golden_run.py"

#: The repository this module belongs to, and the harness's own adapters and scorer fixtures,
#: which V2, V5 and V12 judge a run against.
REPOSITORY: Final = Path(__file__).resolve().parents[2]
REPOSITORY_ADAPTERS: Final = REPOSITORY / "adapters"
SCORER_FIXTURES: Final = REPOSITORY / "tests" / "fixtures" / "scorers"

#: Set to ``1``, an absent archive is a failure instead of a skip (ADR 0033): for the
#: maintainer's machine, where the archive belongs, and for a release CI that fetches it.
REQUIRE_ARCHIVE_VARIABLE: Final = "DOCULARITY_REQUIRE_GOLDEN_ARCHIVE"

#: The checks of ``docularity verify`` that run on a golden directory without its archive:
#: every check that needs neither a container runtime, nor the corpus documents and staged
#: inputs, nor the stored outputs, but V5. V5 judges the scorer fixtures, versions and the
#: scoring environment of the machine at hand (interpreter patch release, Unicode database,
#: parsers), which the suite tests directly; on a golden run it would fail every machine with
#: another patch release while the bytes reproduce. V4 runs in part
#: (:func:`v4_without_outputs`).
WITHOUT_ARCHIVE: Final = ("V2", "V3", "V6", "V7", "V8", "V9", "V12")
#: With the archive, V4 runs in full.
WITH_ARCHIVE: Final = ("V2", "V3", "V4", "V6", "V7", "V8", "V9", "V12")
#: On the run that is frozen, which holds its documents and staged inputs: every check but
#: the two that need a container runtime (V10, V11), whose verdicts ``verify.json`` records.
#: V5 among them: a run is frozen on a machine whose environment is the receipt's.
ON_FREEZE: Final = ("V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8", "V9", "V12")

_HASH_LINE: Final = re.compile(rb"([0-9a-f]{64})  " + re.escape(ARCHIVE.encode()) + rb"\n")


class GoldenError(Exception):
    """A golden run cannot be frozen, loaded or checked as it stands."""


@dataclass(frozen=True)
class GoldenRun:
    """A golden directory whose committed files agree among themselves."""

    root: Path
    context: RunContext
    report_schema: str
    """The ``schema_version`` of the committed ``report.json``."""
    archive_sha256: str
    """The SHA-256 the committed ``outputs.tar.sha256`` pins."""

    @property
    def archive(self) -> Path:
        return self.root / ARCHIVE


def hash_line(digest: str) -> bytes:
    """The content of ``outputs.tar.sha256``: the line ``shasum -a 256 outputs.tar`` prints."""
    return f"{digest}  {ARCHIVE}\n".encode("ascii")


def read_archive_hash(path: Path) -> str:
    """The SHA-256 a committed ``outputs.tar.sha256`` pins."""
    data = _read(path)
    match = _HASH_LINE.fullmatch(data)
    if match is None:
        raise GoldenError(
            f"{path} is not one line '<sha256>  {ARCHIVE}' as `shasum -a 256` writes it"
        )
    return match[1].decode("ascii")


def _read(path: Path) -> bytes:
    try:
        data = read_regular_file(path)
    except FileReadError as exc:
        raise GoldenError(str(exc)) from exc
    if data is None:
        raise GoldenError(f"{path} is missing")
    return data


# ---------------------------------------------------------------------------
# 1. The committed files agree among themselves
# ---------------------------------------------------------------------------


def check_run_files(context: RunContext) -> str:
    """Check that the files of a scored, reported and verified run agree among themselves.

    Returns the ``schema_version`` of ``report.json``. Raises :class:`GoldenError` naming
    every disagreement found.
    """
    layout = context.layout
    receipt = context.receipt
    run_id = receipt.run_id
    problems: list[str] = []
    if receipt.scoring is None:
        problems.append("receipt.json has no scoring part: the run was not scored")

    try:
        check_attempts_complete(context)
    except ScoreError as exc:
        problems.append(f"attempts.jsonl: {exc}")
    if any(attempt.run_id != run_id for attempt in context.attempts):
        problems.append("attempts.jsonl holds records of another run")

    try:
        scores = read_scores(layout.scores)
    except JsonlError as exc:
        problems.append(f"scores.jsonl: {exc}")
    else:
        if [record.key for record in scores] != context.expected_keys:
            problems.append(
                "scores.jsonl does not hold exactly one score record per attempt of the run "
                "spec, in the order `docularity score` writes them"
            )
        else:
            try:
                check_scores_match_attempts(context, scores)
            except ReportError as exc:
                problems.append(f"scores.jsonl: {exc}")

    try:
        oracle = read_oracle(layout)
    except (OracleError, JsonlError) as exc:
        problems.append(f"oracle.jsonl: {exc}")
    else:
        if [record.key for record in oracle] != oracle_keys(context.docs):
            problems.append("oracle.jsonl does not hold exactly one record per document, in order")
        if any(record.run_id != run_id for record in oracle):
            problems.append("oracle.jsonl holds records of another run")

    try:
        evidence = read_evidence(layout.evidence)
    except JsonlError as exc:
        problems.append(f"evidence.jsonl: {exc}")
    else:
        if Counter(record.key for record in evidence) != Counter(
            attempt.key for attempt in context.attempts
        ):
            problems.append("evidence.jsonl does not hold exactly one record per attempt")
        if any(record.run_id != run_id for record in evidence):
            problems.append("evidence.jsonl holds records of another run")

    schema = ""
    try:
        report = cast(object, json.loads(_read(layout.report_json)))
    except (GoldenError, ValueError) as exc:
        problems.append(f"report.json cannot be read: {exc}")
    else:
        if not isinstance(report, dict):
            problems.append("report.json does not hold a JSON object")
        else:
            fields = cast(dict[str, object], report)
            if fields.get("run_id") != run_id:
                problems.append("report.json reports on another run than the receipt names")
            if fields.get("receipt") != json.loads(pretty_json(receipt)):
                problems.append("report.json does not print the receipt of the run")
            version = fields.get("schema_version")
            if not isinstance(version, str):
                problems.append("report.json names no schema version")
            else:
                schema = version
    try:
        _read(layout.report_md)
    except GoldenError as exc:
        problems.append(f"report.md: {exc}")

    problems += _verify_problems(layout.verify_json, run_id)
    if problems:
        raise GoldenError("\n".join(f"- {problem}" for problem in problems))
    return schema


def _verify_problems(path: Path, run_id: str) -> list[str]:
    """``verify.json`` names the run and says every check of this harness passed."""
    try:
        report = VerifyReport.model_validate_json(_read(path))
    except GoldenError as exc:
        return [f"verify.json: {exc}: verify the run before freezing it"]
    except ValidationError as exc:
        return [f"verify.json is not a verify report ({exc.error_count()} error(s))"]
    problems: list[str] = []
    if report.run_id != run_id:
        problems.append("verify.json verified another run")
    expected = [check.id for check in all_checks()]
    if [result.id for result in report.results] != expected:
        problems.append(f"verify.json does not report exactly the checks {', '.join(expected)}")
    failed = [result.id for result in report.results if result.status != "pass"]
    if failed:
        problems.append(summarize("check(s) of verify.json did not pass", failed))
    return problems


def load_golden(root: Path) -> GoldenRun:
    """The golden run in ``root``, after checking that its committed files agree."""
    missing = [name for name in COMMITTED if not (root / name).is_file()]
    if missing:
        raise GoldenError(f"{root} is not a frozen golden run: {', '.join(missing)} missing")
    archive_sha256 = read_archive_hash(root / ARCHIVE_HASH)
    try:
        context = load_run(root, corpus_manifest=root / MANIFEST)
    except RunLoadError as exc:
        raise GoldenError(f"{root}: {exc}") from exc
    try:
        schema = check_run_files(context)
    except GoldenError as exc:
        raise GoldenError(f"the committed files of {root} disagree:\n{exc}") from exc
    return GoldenRun(
        root=context.layout.root,
        context=context,
        report_schema=schema,
        archive_sha256=archive_sha256,
    )


# ---------------------------------------------------------------------------
# 2. The golden run is current
# ---------------------------------------------------------------------------


def _differing(label: str, frozen: Mapping[str, str], installed: Mapping[str, str]) -> list[str]:
    """``<label> <name>: frozen with <a>, this harness has <b>`` for every name that differs."""
    return [
        f"{' '.join(part for part in (label, name) if part)}: frozen with "
        f"{frozen.get(name, 'none')}, this harness has {installed.get(name, 'none')}"
        for name in sorted({*frozen, *installed})
        if frozen.get(name) != installed.get(name)
    ]


def _one(label: str, frozen: str, installed: str) -> list[str]:
    return _differing(label, {"": frozen}, {"": installed})


def version_differences(context: RunContext, report_schema: str) -> list[str]:
    """Every version the run was frozen with that differs from this harness's.

    The versions that describe what produces the compared files: the spec, the
    representation policy (of the run and of its scoring), every scorer of the run's
    metrics, every scoring component (normalizer, tokenizer, projections, bootstrap, the
    published output limits), the report schema, and the generator whose trees the
    ground truth is regenerated from.
    """
    receipt = context.receipt
    found = _one("spec version", receipt.spec_version, SPEC_VERSION)
    found += _one("policy version", receipt.policy_version, POLICY_VERSION)
    if receipt.scoring is not None:
        scoring = receipt.scoring
        found += _one("policy version of the scoring", scoring.policy_version, POLICY_VERSION)
        installed = {
            metric: SCORERS[metric].version
            for metric in context.spec.spec.metrics
            if metric in SCORERS
        }
        found += _differing("scorer", scoring.scorer_versions, installed)
        found += _differing("scoring component", scoring.component_versions, component_versions())
    found += _one("report schema", report_schema, REPORT_SCHEMA_VERSION)
    generators = {
        entry.provenance.generator_version for entry in context.manifest.manifest.documents
    }
    if generators != {GENERATOR_VERSION}:
        found.append(
            f"generator: the corpus was generated with {', '.join(sorted(generators))}, this "
            f"harness has {GENERATOR_VERSION}"
        )
    return found


def environment_differences(context: RunContext) -> list[str]:
    """How the interpreter, its Unicode database and the parsers the scorers use differ from
    those the receipt records. Not versions of this harness: a byte difference is still a
    failure, and these are named next to it as possible causes."""
    scoring = context.receipt.scoring
    if scoring is None:
        return []
    recorded = scoring.environment
    installed = scoring_environment()
    found = _differing(
        "",
        {"python": recorded.python, "unicode_data": recorded.unicode_data},
        {"python": installed.python, "unicode_data": installed.unicode_data},
    )
    found += _differing("package", recorded.packages, installed.packages)
    return found


def stale_message(root: Path, differences: Sequence[str]) -> str:
    listed = "".join(f"\n  - {difference}" for difference in differences)
    return (
        f"The golden run in {root} was frozen under other versions than this harness has:"
        f"{listed}\n"
        "Its scores and report are not expected to reproduce, so they are not compared. "
        "Freeze the golden run again (ADR 0033, 'Freezing again'): score, report and verify "
        "a run with this harness, remove the golden directory, then run "
        f"`.venv/bin/python {FREEZE_SCRIPT} <run_dir> <golden_dir>` and commit the result."
    )


# ---------------------------------------------------------------------------
# 3. The checks of verify on a reconstituted golden directory
# ---------------------------------------------------------------------------


def archive_required() -> bool:
    """Whether :data:`REQUIRE_ARCHIVE_VARIABLE` turns an absent archive into a failure.

    Unset, empty or ``0``: no. ``1``: yes. Anything else is refused, so that a typo does not
    silently keep the skip.
    """
    value = os.environ.get(REQUIRE_ARCHIVE_VARIABLE, "")
    if value not in ("", "0", "1"):
        raise GoldenError(f"{REQUIRE_ARCHIVE_VARIABLE} must be 1 or 0 (or unset), not {value!r}")
    return value == "1"


def golden_archive(golden: GoldenRun) -> Path | None:
    """The archive of ``golden`` if it is in place, None if nothing is at its path.

    Only "nothing there" is absent. Anything else at the path that is not a regular file (a
    symbolic link, dangling or not, a directory, a FIFO) and an archive whose SHA-256 is not
    the committed one are a :class:`GoldenError`.
    """
    path = golden.archive
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise GoldenError(f"{path} cannot be examined: {exc}") from exc
    if not stat.S_ISREG(mode):
        if stat.S_ISLNK(mode):
            kind = "a symbolic link"
        elif stat.S_ISDIR(mode):
            kind = "a directory"
        else:
            kind = "a special file"
        raise GoldenError(
            f"{path} is not a regular file but {kind}: only nothing at that path counts as an "
            "absent archive. Put the pinned archive there as a file, or remove what is there."
        )
    try:
        digest = sha256_regular_file(path, limit=ARCHIVE_LIMIT)
    except FileReadError as exc:
        raise GoldenError(str(exc)) from exc
    if digest is None:
        raise GoldenError(f"{path} disappeared while it was read")
    if digest != golden.archive_sha256:
        raise GoldenError(
            f"{path} hashes to {digest}, but {ARCHIVE_HASH} pins {golden.archive_sha256}: it "
            "is not the archive this golden run was frozen with. Put the pinned archive in "
            "its place, or freeze the golden run again (ADR 0033)."
        )
    return path


def regenerate_corpus(manifest: LoadedManifest, target: Path) -> Path:
    """A corpus directory under ``target`` with ``manifest`` and its ground truth regenerated.

    Each tree is built by the generator from the seed, category and index its document's
    provenance and id name, written as the generator writes ground truth, and checked
    against the manifest's ``gt_sha256``. The documents themselves are not rendered: scoring
    reads only the ground truth. Returns the path of the manifest copy.
    """
    data = _read(manifest.path)
    if sha256_bytes(data) != manifest.sha256:
        raise GoldenError(f"{manifest.path} changed since it was loaded")
    target.mkdir(parents=True)
    copy = target / manifest.path.name
    write_bytes_atomic(copy, data)
    built: dict[tuple[int, str, int], bytes] = {}
    wrong: list[str] = []
    for entry in manifest.manifest.documents:
        index = generated_index(entry)
        if index is None:
            wrong.append(f"{entry.id} (not an id the generator assigns)")
            continue
        key = (entry.provenance.seed, entry.category, index)
        if key not in built:
            try:
                built[key] = pretty_json(build_tree(*key)[0]).encode("utf-8")
            except (KeyError, ValueError) as exc:
                wrong.append(f"{entry.id} ({exc})")
                continue
        if sha256_bytes(built[key]) != entry.gt_sha256:
            wrong.append(entry.id)
            continue
        write_bytes_atomic(target / PurePosixPath(entry.gt_path), built[key])
    if wrong:
        raise GoldenError(
            summarize(
                "document(s) whose ground truth the generator no longer builds as the manifest "
                "pins it",
                wrong,
            )
            + f" (generator {GENERATOR_VERSION}): a change to the trees needs a new generator "
            "version and a new run"
        )
    return copy


def reconstitute(golden: GoldenRun, work: Path, *, archive: Path | None) -> tuple[Path, Path]:
    """A run directory and a corpus under ``work`` that hold what ``golden`` holds.

    The run directory gets byte copies of the committed run files and, with ``archive``, the
    stored outputs unpacked from it (an output of an attempt the run does not have is
    refused). The corpus gets the manifest and the ground truth regenerated from the
    generator (:func:`regenerate_corpus`). Returns the run directory and the manifest's path.
    """
    run_dir = work / "run"
    run_dir.mkdir(parents=True)
    for name in COPIED:
        write_bytes_atomic(run_dir / name, _read(golden.root / name))
    if archive is not None:
        try:
            keys = extract_outputs(archive, golden.archive_sha256, run_dir)
        except ArchiveError as exc:
            raise GoldenError(f"the archive cannot be read: {exc}") from exc
        attempts = {attempt.key for attempt in golden.context.attempts}
        unknown = [key for key in keys if key not in attempts]
        if unknown:
            raise GoldenError(
                f"the archive holds {len(unknown)} output(s) of attempts the golden run does "
                "not have"
            )
    return run_dir, regenerate_corpus(golden.context.manifest, work / "corpus")


def _verify_context(
    run_dir: Path,
    *,
    corpus_manifest: Path,
    adapters_dir: Path,
    fixtures_dir: Path,
    jobs: int | None,
) -> VerifyContext:
    """What ``verify`` reads for ``run_dir``: no container runtime, this harness's files."""
    return VerifyContext(
        run_dir=run_dir,
        corpus_manifest=corpus_manifest,
        adapters_dir=adapters_dir,
        fixtures_dir=fixtures_dir,
        jobs=default_jobs() if jobs is None else jobs,
    )


def run_checks(
    run_dir: Path,
    ids: Sequence[str],
    *,
    corpus_manifest: Path,
    adapters_dir: Path,
    fixtures_dir: Path,
    jobs: int | None = None,
) -> list[CheckResult]:
    """The checks of ``docularity verify`` named by ``ids``, run as they are on ``run_dir``.

    No container runtime is given: a check that needed one would fail for want of it. The
    adapters and the scorer fixtures are the harness's own, and so is the core source, as
    ``verify`` takes them. ``jobs`` processes may score (by default one per processor); what
    the checks find does not depend on it. Nothing is written.
    """
    context = _verify_context(
        run_dir,
        corpus_manifest=corpus_manifest,
        adapters_dir=adapters_dir,
        fixtures_dir=fixtures_dir,
        jobs=jobs,
    )
    return [run_check(check, context) for check in all_checks() if check.id in ids]


def v4_without_outputs(
    run_dir: Path,
    *,
    corpus_manifest: Path,
    adapters_dir: Path,
    fixtures_dir: Path,
    jobs: int | None = None,
) -> CheckResult:
    """V4 without its two links that read stored outputs, for a golden directory without them
    (:func:`docularity.verify.checks.v04_denominators.check_without_outputs`): the scorer and
    component versions, the form of the report and the logs, what the report says about its
    numbers, and every aggregate recomputed from the attempts and the scores.
    :func:`reproduce_golden` runs V4 in full."""
    context = _verify_context(
        run_dir,
        corpus_manifest=corpus_manifest,
        adapters_dir=adapters_dir,
        fixtures_dir=fixtures_dir,
        jobs=jobs,
    )
    (full,) = [check for check in all_checks() if check.id == "V4"]
    partial = Check(
        id=full.id,
        title=f"{full.title} (links 3 to 5: without the stored outputs)",
        run=v04.check_without_outputs,
    )
    return run_check(partial, context)


def failed_checks(results: Sequence[CheckResult]) -> list[str]:
    """``<id> (<title>): <findings>`` for every check that did not pass."""
    return [
        f"{result.id} ({result.title}): {'; '.join(result.findings) or result.status}"
        for result in results
        if result.status != "pass"
    ]


def check_without_archive(
    golden: GoldenRun,
    work: Path,
    *,
    adapters_dir: Path = REPOSITORY_ADAPTERS,
    fixtures_dir: Path = SCORER_FIXTURES,
    jobs: int | None = None,
) -> list[CheckResult]:
    """The checks of :data:`WITHOUT_ARCHIVE` and :func:`v4_without_outputs` on ``golden``,
    reconstituted under ``work`` without its outputs."""
    run_dir, manifest = reconstitute(golden, work, archive=None)
    results = run_checks(
        run_dir,
        WITHOUT_ARCHIVE,
        corpus_manifest=manifest,
        adapters_dir=adapters_dir,
        fixtures_dir=fixtures_dir,
        jobs=jobs,
    )
    partial = v4_without_outputs(
        run_dir,
        corpus_manifest=manifest,
        adapters_dir=adapters_dir,
        fixtures_dir=fixtures_dir,
        jobs=jobs,
    )
    return [*results, partial]


def checks_message(root: Path, failing: Sequence[str]) -> str:
    listed = "".join(f"\n  - {failure}" for failure in failing)
    return (
        f"Checks of `docularity verify` fail on the golden run in {root}, reconstituted:"
        f"{listed}\n"
        "Its committed records do not follow from each other or from its outputs, so it is "
        "not a golden run. Find out how it came to be committed, and freeze it again from a "
        "run that verify passes (ADR 0033)."
    )


# ---------------------------------------------------------------------------
# 4. Re-scoring reproduces it
# ---------------------------------------------------------------------------


def _rescore(run_dir: Path, manifest: Path, jobs: int | None = None) -> dict[str, bytes]:
    """Score the stored outputs and the oracle again and rebuild the report, in ``run_dir``.

    The report is built from the receipt in ``run_dir``, the committed one, as V9 rebuilds it:
    the receipt records who scored the run and where, and a fresh one would name this machine.
    Returns the bytes of every file of :data:`REPRODUCED`. ``jobs`` processes may score
    (by default one per processor); the bytes do not depend on it.
    """
    processes = default_jobs() if jobs is None else jobs
    try:
        context = load_run(run_dir, corpus_manifest=manifest)
        records = compute_scores(context, jobs=processes)
        oracle = compute_oracle_scores(context, jobs=processes)
        write_records(context.layout.scores, records)
        write_oracle(context.layout, oracle)
        report_json, report_md = report_files(build_report(context, records))
    except (RunLoadError, ScoreError, ReportError) as exc:
        raise GoldenError(f"the golden run cannot be scored and reported again: {exc}") from exc
    return {
        "scores.jsonl": _read(context.layout.scores),
        "oracle.jsonl": _read(context.layout.oracle),
        "report.json": report_json.encode("utf-8"),
        "report.md": report_md.encode("utf-8"),
    }


def reproduce(golden: GoldenRun, archive: Path, work: Path) -> dict[str, bytes]:
    """The files of :data:`REPRODUCED` as re-scoring the archived outputs writes them."""
    run_dir, manifest = reconstitute(golden, work, archive=archive)
    return _rescore(run_dir, manifest)


def first_difference(committed: bytes, reproduced: bytes) -> str:
    """Where ``reproduced`` first departs from ``committed``, by line, and whose record it is."""
    ours = committed.split(b"\n")
    theirs = reproduced.split(b"\n")
    for number, (line, other) in enumerate(zip(ours, theirs, strict=False), start=1):
        if line != other:
            return f"first at line {number}{_record_of(line)}"
    return (
        f"first at line {min(len(ours), len(theirs))}: the committed file has {len(ours)} "
        f"line(s), the re-scored one {len(theirs)}"
    )


def _record_of(line: bytes) -> str:
    """`` (the record of engine/config/doc, repetition n)`` for a line of a score log."""
    try:
        record = cast(object, json.loads(line))
    except ValueError:
        return ""
    if not isinstance(record, dict):
        return ""
    fields = cast(dict[str, object], record)
    names = [fields.get(name) for name in ("engine", "config", "doc_id", "repetition")]
    if not all(isinstance(name, str | int) for name in names):
        return ""
    engine, config, doc_id, repetition = names
    return f" (the record of {engine}/{config}/{doc_id}, repetition {repetition})"


@dataclass(frozen=True)
class Skipped:
    """The archive is absent (decision D7)."""

    reason: str


@dataclass(frozen=True)
class Refused:
    """The golden run is stale, its archive is not the pinned one or not in place, a check of
    ``verify`` fails on it, or it cannot be re-scored."""

    message: str


@dataclass(frozen=True)
class Compared:
    """Every check passed, and the re-scored files were compared with the committed ones."""

    differences: dict[str, str]
    """File name -> where it first differs. Empty when every file reproduced."""
    environment: tuple[str, ...]
    """How the scoring environment differs from the receipt's (:func:`environment_differences`)."""


type Reproduction = Skipped | Refused | Compared


def _snapshot(root: Path) -> dict[str, str]:
    return {path.name: sha256_file(path) for path in sorted(root.iterdir()) if path.is_file()}


def absent_message(golden: GoldenRun, *, required: bool) -> str:
    message = (
        f"{golden.archive} is absent: the engine outputs are kept out of git (decision D7). "
        f"Put the archive that {ARCHIVE_HASH} pins there to run the golden test (ADR 0033)."
    )
    if required:
        return message + f" It is required here ({REQUIRE_ARCHIVE_VARIABLE}=1, or always)."
    return message + f" Set {REQUIRE_ARCHIVE_VARIABLE}=1 to make its absence a failure."


def reproduce_golden(
    golden: GoldenRun,
    work: Path,
    *,
    adapters_dir: Path = REPOSITORY_ADAPTERS,
    fixtures_dir: Path = SCORER_FIXTURES,
    require_archive: bool = False,
    jobs: int | None = None,
) -> Reproduction:
    """Check that ``golden``'s records follow from its archived outputs and that re-scoring
    reproduces them, with scratch space under ``work``.

    Stale versions are refused before anything else, so that a version bump reads as "freeze
    again" and never as a byte difference. Then an absent archive is a skip (a refusal with
    ``require_archive``), and anything but the pinned archive at its path a refusal. Then the
    checks of :data:`WITH_ARCHIVE` run on the reconstituted directory, the outputs are scored
    again and the files compared. A failing check is a refusal, which also names the files
    that differ.
    """
    stale = version_differences(golden.context, golden.report_schema)
    if stale:
        return Refused(stale_message(golden.root, stale))
    try:
        archive = golden_archive(golden)
    except GoldenError as exc:
        return Refused(str(exc))
    if archive is None:
        message = absent_message(golden, required=require_archive)
        return Refused(message) if require_archive else Skipped(message)
    before = _snapshot(golden.root)
    try:
        run_dir, manifest = reconstitute(golden, work, archive=archive)
        results = run_checks(
            run_dir,
            WITH_ARCHIVE,
            corpus_manifest=manifest,
            adapters_dir=adapters_dir,
            fixtures_dir=fixtures_dir,
            jobs=jobs,
        )
        reproduced = _rescore(run_dir, manifest, jobs)
    except GoldenError as exc:
        return Refused(str(exc))
    if _snapshot(golden.root) != before:
        return Refused(f"{golden.root} changed while the golden run was scored again")
    differences = {
        name: first_difference(committed, reproduced[name])
        for name in REPRODUCED
        if (committed := _read(golden.root / name)) != reproduced[name]
    }
    environment = tuple(environment_differences(golden.context))
    failing = failed_checks(results)
    if failing:
        message = checks_message(golden.root, failing)
        if differences:
            listed = "; ".join(f"{name} {where}" for name, where in differences.items())
            message += f" Re-scoring the archived outputs also differs: {listed}."
        return Refused(message)
    return Compared(differences=differences, environment=environment)


def difference_message(name: str, where: str, environment: Sequence[str]) -> str:
    """Why a re-scored file that differs from the committed one is a failure."""
    message = (
        f"{name} re-scored from the archived outputs differs from the committed file, {where}. "
        "The golden run was frozen with the versions this harness has, so this is a change of "
        "behaviour without a version bump: find it, or bump the version that describes it and "
        "freeze the golden run again (ADR 0033)."
    )
    if environment:
        listed = "; ".join(environment)
        message += (
            f" The scoring environment differs from the receipt's ({listed}): a different "
            "interpreter, Unicode database or parser can change a score."
        )
    return message


# ---------------------------------------------------------------------------
# Freezing
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Frozen:
    root: Path
    archive_sha256: str
    archive_bytes: int
    members: int


def freeze(
    run_dir: Path,
    target: Path,
    *,
    corpus_manifest: Path | None = None,
    adapters_dir: Path | None = None,
    fixtures_dir: Path = SCORER_FIXTURES,
    jobs: int | None = None,
) -> Frozen:
    """Freeze a scored, reported and verified run into the golden directory ``target``.

    The run is read only. It must load with its pins, its files must agree among themselves,
    ``verify.json`` must say every check passed, and it must have been scored and reported
    under this harness's versions. ``target`` must be absent or empty. Its outputs are packed
    into one archive, which must read back with an output for every ``ok`` attempt and none
    for an attempt the run does not have. Then every check of ``verify`` that needs no
    container (:data:`ON_FREEZE`) runs on the run itself, as it is now, and must pass:
    ``verify.json`` says only what ``verify`` found when it was written. V2 and V12 judge the
    run against ``adapters_dir``, by default the adapters ``run.json`` says the runner used.
    Only then is anything written; if writing or the final check of the written directory
    fails, what was written is removed.
    """
    try:
        context = load_run(run_dir, corpus_manifest=corpus_manifest)
    except RunLoadError as exc:
        raise GoldenError(f"the run cannot be loaded: {exc}") from exc
    layout = context.layout
    missing = [name for name in COPIED if not (layout.root / name).is_file()]
    if missing:
        raise GoldenError(
            f"{layout.root} has no {', '.join(missing)}: score, report and verify the run "
            "before freezing it"
        )
    try:
        schema = check_run_files(context)
    except GoldenError as exc:
        raise GoldenError(f"the files of the run disagree:\n{exc}") from exc
    stale = version_differences(context, schema)
    if stale:
        raise GoldenError(
            "the run was scored or reported under other versions than this harness has: "
            + "; ".join(stale)
            + ". Score, report and verify it with this harness before freezing it."
        )
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise GoldenError(f"{target} is not empty: remove the golden run there first")

    copies = {name: _read(layout.root / name) for name in COPIED}
    manifest = _read(context.manifest.path)
    if sha256_bytes(manifest) != context.manifest.sha256:
        raise GoldenError(f"{context.manifest.path} changed since the run was loaded")
    try:
        archive = pack_outputs(layout.outputs)
        members = unpack(archive)
    except ArchiveError as exc:
        raise GoldenError(f"the outputs cannot be archived: {exc}") from exc
    archived = {key for key, _ in members}
    attempts = {attempt.key for attempt in context.attempts}
    if archived - attempts:
        raise GoldenError(
            f"the outputs hold {len(archived - attempts)} output(s) of attempts the run does "
            "not have"
        )
    unstored = [
        attempt.key
        for attempt in context.attempts
        if attempt.status == OK_STATUS and attempt.key not in archived
    ]
    if unstored:
        raise GoldenError(f"{len(unstored)} ok attempt(s) have no stored output")
    failing = failed_checks(
        run_checks(
            layout.root,
            ON_FREEZE,
            corpus_manifest=context.manifest.path,
            adapters_dir=(
                adapters_dir
                if adapters_dir is not None
                else layout.resolve(context.state.adapters_dir)
            ),
            fixtures_dir=fixtures_dir,
            jobs=jobs,
        )
    )
    if failing:
        raise GoldenError(
            "checks of `docularity verify` fail on the run as it is now:"
            + "".join(f"\n  - {failure}" for failure in failing)
            + "\nIts verify.json is older than its files, or was not written by verify. Verify "
            "the run again, and freeze it only when every check passes."
        )
    digest = sha256_bytes(archive)

    created = not target.exists()
    written: list[Path] = []
    try:
        target.mkdir(parents=True, exist_ok=True)
        files = {**copies, MANIFEST: manifest, ARCHIVE: archive, ARCHIVE_HASH: hash_line(digest)}
        for name, data in files.items():
            written.append(target / name)
            write_bytes_atomic(target / name, data)
        golden = load_golden(target)
        if golden_archive(golden) is None:  # pragma: no cover - it was just written
            raise GoldenError(f"{golden.archive} is missing right after it was written")
    except BaseException:
        for path in written:
            path.unlink(missing_ok=True)
        if created and target.is_dir() and not any(target.iterdir()):
            target.rmdir()
        raise
    return Frozen(
        root=golden.root, archive_sha256=digest, archive_bytes=len(archive), members=len(members)
    )
