"""V5, scorer fixtures (SPEC 3.8).

    "Scorer fixtures pass for the scorer versions recorded in the receipt."

The fixtures of SPEC 3.6 are declared expectations: a perfect output scores 1.0,
every representation the policy sanctions scores 1.0, and known-bad outputs
score inside declared bounds. Running them shows how the scorers installed here
behave. That says something about a run only if these same scorers scored it,
so the check has four parts:

1. **Scored.** The receipt has a scoring part. Without one the run was not
   scored and records no scorer version.
2. **The same scorers.** For every metric of the run spec, the receipt records
   the version of the scorer installed here, and no version for a metric the
   run spec does not name. The scoring components (projections, normalizer,
   tokenizer, bootstrap), the representation policy version and the scoring
   environment (interpreter, Unicode database, the parsers engine output goes
   through) recorded in the receipt are those of this harness: a different
   parser can change a score as much as a different scorer, and the fixtures
   state what this harness's policy sanctions. A metric of the run spec without
   a scorer here cannot be validated by any fixture.
3. **The fixtures pass.** Every declared fixture file loads, and every
   expectation of every case holds for the installed scorers. A fixtures
   directory that is unknown, missing, holds no fixture file or has a
   directory in it that cannot be listed fails.
4. **Coverage.** Every metric of the run, and every scorer the receipt names,
   has fixtures of every required kind (perfect, equivalence, known-bad) by
   every required author (implementer, reviewer): a metric without them is not
   validated (:func:`docularity.scoring.fixtures.coverage_gaps`). This covers
   the two metrics of policy 0.2, ``region_recall`` and ``footnote_recall``,
   and ``teds_policy`` like every other (S1 remainder spec, section 4). A
   directory without any fixture file is reported as such, not once more as a
   gap per metric.

The fixtures are the harness's own files, not the run's. Each is loaded on its
own, so that one broken file does not hide the results of the others. It is
loaded only once it was found to be a regular file within the size every
document is held to, and one whose YAML aliases do not expand it beyond
:data:`MAX_FIXTURE_NODES` nodes, so that loading it can neither block nor run
without end. A directory that cannot be listed is named, because the fixture
files in it would otherwise be left out without a word.

Not checked here: whether the stored scores are what these scorers give for
the stored outputs (V4 scores them again), and whether the declared
expectations are right (they are written and reviewed by different authors,
SPEC 3.6).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from importlib import metadata
from pathlib import Path

import yaml
from pydantic import ValidationError

from docularity.jsonl import FileReadError, describe_error, read_regular_file
from docularity.runner.receipt import ScoringEnvironment, ScoringReceipt
from docularity.scoring.fixtures import (
    FIXTURE_SUFFIXES,
    CaseResult,
    FixtureError,
    coverage_gaps,
    load_fixture,
    run_fixture,
)
from docularity.scoring.registry import SCORERS, component_versions
from docularity.scoring.run import scoring_environment
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext
from docularity.verify.model import summarize
from docularity.versions import POLICY_VERSION

#: Why a difference between the receipt and this harness matters.
_CONSEQUENCE = "the fixtures run here say nothing about the scores of this run"

#: The longest recorded value a finding repeats; a longer one is described by its length.
_MAX_SHOWN = 64

#: The most YAML nodes a fixture file may expand to once its aliases are resolved.
#: A fixture is one document and a few outputs, far below this; a few hundred
#: bytes of nested aliases can stand for billions of nodes, which no loader
#: finishes.
MAX_FIXTURE_NODES = 1_000_000


class _RefusedError(Exception):
    """A fixture file that is not handed to the loader, and why."""


def check(context: VerifyContext) -> Outcome:
    outcome = Outcome()
    reasons: list[str] = []

    def load[T](accessor: Callable[[], T]) -> T | None:
        try:
            return accessor()
        except UnavailableError as exc:
            reasons.append(str(exc))
            return None

    receipt = load(context.receipt)
    spec = load(context.spec)
    root = load(context.scorer_fixtures)
    outcome.findings.extend(
        f"cannot check the scorer fixtures: {reason}" for reason in dict.fromkeys(reasons)
    )
    metrics = spec.spec.metrics if spec is not None else None
    known = [metric for metric in metrics if metric in SCORERS] if metrics is not None else []

    if metrics is not None:
        outcome.findings.extend(_unknown_metrics(metrics))
    if receipt is not None:
        if receipt.scoring is None:
            outcome.findings.append(
                "the receipt has no scoring part: the run was not scored, so no scorer version "
                "is recorded for the fixtures to stand for"
            )
        else:
            if metrics is not None:
                outcome.findings.extend(_scorer_findings(receipt.scoring, metrics))
            outcome.findings.extend(_component_findings(receipt.scoring))
            outcome.findings.extend(_policy_findings(receipt.scoring))
            outcome.findings.extend(_environment_findings(receipt.scoring.environment))

    if root is None:
        outcome.checked = "no fixture ran: the fixtures directory is unknown"
        return outcome
    results, n_files, broken = _run_declared(root)
    outcome.findings.extend(broken)
    failed = [f"{result.label} ({result.detail})" for result in results if not result.passed]
    if failed:
        outcome.findings.append(
            summarize("fixture expectation(s) that the installed scorers do not meet", failed)
        )
    # Section 4 of the S1 remainder spec: fixtures exist for every scorer the receipt names.
    named = (
        [name for name in receipt.scoring.scorer_versions if name in SCORERS]
        if receipt is not None and receipt.scoring is not None
        else []
    )
    covered = [*known, *(name for name in named if name not in known)]
    if (metrics is not None or named) and n_files:
        gaps = coverage_gaps(results, covered)
        if gaps:
            outcome.findings.append(
                summarize(
                    "gap(s) in the fixtures of the run's metrics, which leave them unvalidated",
                    gaps,
                )
            )
    cases = {(result.fixture, result.case) for result in results}
    scope = ", ".join(known) if metrics is not None else "unknown, the run spec cannot be read"
    outcome.checked = (
        f"{len(cases)} fixture case(s) with {len(results)} expectation(s) in {n_files} "
        f"file(s), against the installed scorers; metrics of the run: {scope}"
    )
    return outcome


def _shown(value: str | None) -> str:
    """A value recorded in the receipt, as a finding names it.

    A short printable value (a version, a package name) is repeated so that a
    person sees both sides of a difference; anything else is described by its
    length, never quoted.
    """
    if value is None:
        return "none"
    if len(value) <= _MAX_SHOWN and value.isprintable():
        return repr(value)
    return f"a value of {len(value)} characters"


def _unknown_metrics(metrics: Sequence[str]) -> list[str]:
    """Metrics of the run spec that no scorer here scores, located by position, not quoted."""
    positions = [str(index) for index, metric in enumerate(metrics, 1) if metric not in SCORERS]
    if not positions:
        return []
    return [
        f"{len(positions)} metric(s) of the run spec (number {', '.join(positions)} of its "
        "metric list) have no scorer in this harness: no fixture can validate them"
    ]


def _scorer_findings(scoring: ScoringReceipt, metrics: Sequence[str]) -> list[str]:
    """The receipt records the installed scorer's version for every metric of the run, no other."""
    findings: list[str] = []
    for metric in metrics:
        scorer = SCORERS.get(metric)
        if scorer is None:
            continue
        recorded = scoring.scorer_versions.get(metric)
        if recorded is None:
            findings.append(
                f"the receipt records no scorer version for {metric}, a metric of the run: "
                f"{_CONSEQUENCE}"
            )
        elif recorded != scorer.version:
            findings.append(
                f"{metric} was scored by scorer version {_shown(recorded)}, the installed "
                f"scorer is version {_shown(scorer.version)}: {_CONSEQUENCE}"
            )
    foreign = sorted(name for name in scoring.scorer_versions if name not in metrics)
    if foreign:
        findings.append(
            summarize(
                "scorer version(s) recorded in the receipt for metrics the run spec does not name",
                [_shown(name) for name in foreign],
            )
        )
    return findings


def _differences(recorded: Mapping[str, str], installed: Mapping[str, str]) -> list[str]:
    return [
        f"{_shown(name)} (receipt {_shown(recorded.get(name))}, installed "
        f"{_shown(installed.get(name))})"
        for name in sorted(set(recorded) | set(installed))
        if recorded.get(name) != installed.get(name)
    ]


def _component_findings(scoring: ScoringReceipt) -> list[str]:
    differing = _differences(scoring.component_versions, component_versions())
    if not differing:
        return []
    return [
        summarize("scoring component version(s) differing from this harness's", differing)
        + f": {_CONSEQUENCE}"
    ]


def _policy_findings(scoring: ScoringReceipt) -> list[str]:
    """The fixtures state what the policy of this harness sanctions, and no other policy's."""
    if scoring.policy_version == POLICY_VERSION:
        return []
    return [
        f"the run was scored under representation policy {_shown(scoring.policy_version)}, "
        f"this harness implements {_shown(POLICY_VERSION)}: {_CONSEQUENCE}"
    ]


def _environment_findings(recorded: ScoringEnvironment) -> list[str]:
    try:
        installed = scoring_environment()
    except metadata.PackageNotFoundError as exc:
        return [f"the scoring environment of this harness cannot be determined: {exc}"]
    differing = _differences(
        {"python": recorded.python, "unicode_data": recorded.unicode_data},
        {"python": installed.python, "unicode_data": installed.unicode_data},
    ) + [
        f"package {difference}"
        for difference in _differences(recorded.packages, installed.packages)
    ]
    if not differing:
        return []
    return [
        summarize(
            "difference(s) between the scoring environment in the receipt and this harness's",
            differing,
        )
        + f": a different interpreter, Unicode database or parser can change a score, so "
        f"{_CONSEQUENCE}"
    ]


def _run_declared(root: Path) -> tuple[list[CaseResult], int, list[str]]:
    """The results of every fixture file under ``root``, the number of files, and what failed.

    The files are those :func:`docularity.scoring.fixtures.load_fixtures` loads:
    every file under ``root`` with a fixture suffix, in sorted order.
    """
    try:
        if not root.is_dir():
            return [], 0, [f"the scorer fixtures directory {root} is missing or not a directory"]
        paths, unlisted = _fixture_paths(root)
    except (OSError, ValueError) as exc:
        return (
            [],
            0,
            [f"the scorer fixtures directory {root} cannot be read: {describe_error(exc)}"],
        )
    broken: list[str] = []
    if unlisted:
        noun, pronoun = ("directory", "it") if len(unlisted) == 1 else ("directories", "them")
        broken.append(
            summarize(
                f"{noun} in the scorer fixtures directory {root} that cannot be listed, so no "
                f"fixture file in {pronoun} ran",
                unlisted,
            )
        )
    if not paths:
        if not unlisted:
            broken.append(
                f"the scorer fixtures directory {root} holds no fixture file "
                f"({', '.join(FIXTURE_SUFFIXES)}): nothing validates the scorers"
            )
        return [], 0, broken

    results: list[CaseResult] = []
    unloadable: list[str] = []
    stopped: list[str] = []
    for path in paths:
        name = path.relative_to(root).as_posix()
        try:
            _screen(path)
            fixture = load_fixture(path, root)
        except FileReadError as exc:
            unloadable.append(f"{name} ({str(exc).removeprefix(f'{path} ')})")
            continue
        except _RefusedError as exc:
            unloadable.append(f"{name} ({exc})")
            continue
        except FixtureError as exc:
            unloadable.append(f"{name} ({_why(exc)})")
            continue
        except RecursionError:
            unloadable.append(f"{name} (nested too deeply)")
            continue
        except Exception as exc:
            # The YAML constructors raise more than YAMLError, for example on a
            # date that does not exist or an integer of thousands of digits.
            unloadable.append(f"{name} (the loader stopped with {type(exc).__name__})")
            continue
        try:
            results.extend(run_fixture(fixture))
        except Exception as exc:
            # A scorer that stops on a declared case does not meet its expectation.
            stopped.append(f"{name} ({type(exc).__name__})")
    if unloadable:
        broken.append(
            summarize(
                "fixture file(s) that cannot be loaded, so their cases did not run", unloadable
            )
        )
    if stopped:
        broken.append(
            summarize("fixture file(s) on whose cases the installed scorers stopped", stopped)
        )
    return results, len(paths), broken


def _fixture_paths(root: Path) -> tuple[list[Path], list[str]]:
    """Every path under ``root`` with a fixture suffix, sorted, and the directories not listed.

    The paths are those ``root.rglob("*")`` yields, which is how the fixture
    loader finds them, except that a directory that cannot be listed is named
    (relative to ``root``) instead of passed over in silence. Raises
    :class:`OSError` if ``root`` itself cannot be listed.
    """
    errors: list[OSError] = []
    paths = sorted(
        directory / name
        for directory, dirnames, filenames in root.walk(on_error=errors.append)
        for name in (*dirnames, *filenames)
        if Path(name).suffix in FIXTURE_SUFFIXES
    )
    unlisted: list[str] = []
    for error in errors:
        where = Path(str(error.filename))
        if where == root:
            raise error
        try:
            name = where.relative_to(root).as_posix()
        except ValueError:
            name = where.name
        unlisted.append(f"{name} ({error.strerror or type(error).__name__})")
    return paths, sorted(unlisted)


def _screen(path: Path) -> None:
    """``path`` is a regular file the fixture loader can finish.

    Raises :class:`FileReadError` unless it is a regular file within the size
    any document of the harness is held to; reading it this way never blocks,
    which the loader's own read does not promise. Raises :class:`_RefusedError` if
    its YAML aliases expand it beyond :data:`MAX_FIXTURE_NODES` nodes or into
    itself. YAML the loader cannot parse is left to the loader to report.
    """
    data = read_regular_file(path)
    if data is None:
        raise FileReadError(f"{path} does not exist")
    if b"&" not in data:
        return  # Without an anchor there is no alias, and the file is its own size.
    try:
        node = yaml.compose(data, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return
    if node is not None and not _expands_within(node, MAX_FIXTURE_NODES):
        raise _RefusedError(
            f"its YAML aliases expand it beyond {MAX_FIXTURE_NODES} nodes or into itself"
        )


def _expands_within(root: yaml.Node, limit: int) -> bool:
    """Whether ``root`` stands for at most ``limit`` nodes with every alias resolved.

    An alias is the very node it refers to, so each node's expanded size is
    counted once and reused, without recursion. A node that contains itself
    expands without end.
    """
    sizes: dict[int, int] = {}
    open_nodes: set[int] = set()
    stack: list[tuple[yaml.Node, bool]] = [(root, False)]
    while stack:
        node, finished = stack.pop()
        key = id(node)
        children = _children(node)
        if finished:
            open_nodes.discard(key)
            sizes[key] = min(limit + 1, 1 + sum(sizes[id(child)] for child in children))
            continue
        if key in sizes:
            continue
        if key in open_nodes:
            return False
        open_nodes.add(key)
        stack.append((node, True))
        stack.extend((child, False) for child in children if id(child) not in sizes)
    return sizes[id(root)] <= limit


def _children(node: yaml.Node) -> list[yaml.Node]:
    if isinstance(node, yaml.MappingNode):
        pairs: list[tuple[yaml.Node, yaml.Node]] = node.value
        return [part for pair in pairs for part in pair]
    if isinstance(node, yaml.SequenceNode):
        items: list[yaml.Node] = node.value
        return items
    return []


def _why(exc: FixtureError) -> str:
    """Why a fixture file did not load, in the words of the project's loaders, without its text."""
    cause = exc.__cause__
    if isinstance(cause, yaml.MarkedYAMLError) and cause.problem_mark is not None:
        mark = cause.problem_mark
        return f"not valid YAML (line {mark.line + 1}, column {mark.column + 1})"
    if isinstance(cause, yaml.YAMLError):
        return "not valid YAML"
    if isinstance(cause, ValidationError | UnicodeDecodeError | OSError):
        return describe_error(cause)
    return "not a valid fixture file"
