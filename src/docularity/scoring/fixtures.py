"""Scorer fixtures (SPEC 3.6): declared expectations the scorers must meet.

A fixture file holds one ground-truth tree and any number of cases. Each case is
an engine output plus bounds on the scores it must get::

    schema_version: 1
    author: implementer          # or: reviewer
    description: What this document is for.
    tree: { ...doctree v1... }
    cases:
      - id: perfect
        kind: perfect            # perfect | equivalence | known-bad
        policy: "5"              # policy section the case exercises
        description: The reference rendering.
        output: |
          Markdown, exactly as an engine would return it.
        expect:
          text_f1: {value: [1.0, 1.0]}

Bounds are inclusive ``[min, max]`` pairs on ``value``, ``precision`` and
``recall``. ``{applicable: false}`` states that the metric does not apply to the
document. A case may state expectations for several metrics.

Kinds, stated with each metric's best value: 1.0 where higher is better, 0.0 where
lower is better (the scorer registry says which; question S15-Q4):

* ``perfect``: a faithful output. Must score exactly the best value on every
  metric listed.
* ``equivalence``: another representation the policy sanctions. Must score
  exactly the best value as well; that is what "equally correct" means.
* ``known-bad``: a defective output. At least one metric must be bounded
  strictly away from its best value: below 1.0, or above 0.0 for a distance. A
  defect often leaves other metrics untouched (a heading written as a bold
  paragraph still has all its text), and a case can say so by expecting exactly
  the best value for them. Nothing in between: a bound that includes the best
  value without being it states nothing.

A case covers a metric as known-bad only where it bounds that metric away from
its best value, and a metric that does not apply is not covered at all. (A case
may consist of nothing but ``{applicable: false}`` statements: whether a metric
applies must not depend on the output.)

Fixtures are run by the test suite and by ``docularity verify`` (check V5).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import build_reference
from docularity.scoring.registry import SCORERS

FixtureKind = Literal["perfect", "equivalence", "known-bad"]
FixtureAuthor = Literal["implementer", "reviewer"]
Bounds = Annotated[tuple[float, float], Field(description="inclusive [min, max]")]

FIXTURE_SUFFIXES = (".yaml", ".yml")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Expectation(_Model):
    applicable: bool = True
    value: Bounds | None = None
    precision: Bounds | None = None
    recall: Bounds | None = None

    @model_validator(mode="after")
    def _well_formed(self) -> Expectation:
        bounds = {"value": self.value, "precision": self.precision, "recall": self.recall}
        if not self.applicable:
            if any(bound is not None for bound in bounds.values()):
                raise ValueError("a metric that does not apply cannot have bounds")
            return self
        if self.value is None:
            raise ValueError("an expectation needs bounds on 'value'")
        for name, bound in bounds.items():
            if bound is not None and not 0.0 <= bound[0] <= bound[1] <= 1.0:
                raise ValueError(f"{name} bounds must satisfy 0 <= min <= max <= 1")
        return self

    def expects_exactly(self, best: float) -> bool:
        """True if the value is expected to be exactly ``best``, the metric's best value."""
        return self.value == (best, best)

    def excludes(self, best: float) -> bool:
        """True if the bounds on the value leave ``best`` out."""
        return self.value is not None and not self.value[0] <= best <= self.value[1]


def best_value(metric: str) -> float:
    """The best value of ``metric``, from the scorer registry (S15-Q4). A metric without a
    scorer is read as a similarity; running a case on it fails as an unknown metric."""
    scorer = SCORERS.get(metric)
    return 1.0 if scorer is None else scorer.best


class FixtureCase(_Model):
    id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]
    kind: FixtureKind
    policy: Annotated[str, Field(min_length=1)]
    description: Annotated[str, Field(min_length=1)]
    output: str
    expect: Annotated[dict[str, Expectation], Field(min_length=1)]

    @model_validator(mode="after")
    def _bounds_fit_the_kind(self) -> FixtureCase:
        away = 0
        applicable = 0
        for metric, expectation in self.expect.items():
            if expectation.value is None:
                continue
            applicable += 1
            best = best_value(metric)
            if expectation.expects_exactly(best):
                continue
            if self.kind in ("perfect", "equivalence"):
                raise ValueError(
                    f"{self.id}: a {self.kind} case must expect {metric} value [{best}, {best}]"
                )
            if not expectation.excludes(best):
                raise ValueError(
                    f"{self.id}: {metric} must be bounded strictly "
                    f"{'below' if best == 1.0 else 'above'} {best} or be exactly "
                    f"[{best}, {best}]"
                )
            away += 1
        if self.kind == "known-bad" and applicable and away == 0:
            raise ValueError(
                f"{self.id}: a known-bad case must bound at least one metric strictly away "
                "from its best value (below 1.0, or above 0.0 for a distance)"
            )
        return self


class FixtureFile(_Model):
    schema_version: Literal[1]
    author: FixtureAuthor
    description: Annotated[str, Field(min_length=1)]
    tree: DocTree
    cases: Annotated[tuple[FixtureCase, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _case_ids_are_unique(self) -> FixtureFile:
        ids = [case.id for case in self.cases]
        if len(set(ids)) != len(ids):
            raise ValueError("case ids must be unique within a fixture file")
        return self


class FixtureError(ValueError):
    """A fixture file is missing, unreadable or invalid."""


@dataclass(frozen=True)
class LoadedFixture:
    name: str
    """Path of the file relative to the fixture directory, without its suffix."""
    path: Path
    content: FixtureFile


@dataclass(frozen=True)
class CaseResult:
    fixture: str
    case: str
    kind: FixtureKind
    author: FixtureAuthor
    metric: str
    passed: bool
    detail: str
    covers: FixtureKind | None = None
    """The kind of validation this result provides for its metric: the case's
    kind, except that a known-bad case covers only the metrics it bounds away
    from their best value and no case covers a metric that does not apply."""

    @property
    def label(self) -> str:
        return f"{self.fixture}/{self.case}[{self.metric}]"


def load_fixture(path: Path, root: Path) -> LoadedFixture:
    try:
        raw: object = yaml.safe_load(path.read_text(encoding="utf-8"))
        content = FixtureFile.model_validate(raw)
    except (OSError, UnicodeDecodeError, yaml.YAMLError, ValidationError) as exc:
        raise FixtureError(f"{path}: invalid fixture: {exc}") from exc
    return LoadedFixture(
        name=path.relative_to(root).with_suffix("").as_posix(), path=path, content=content
    )


def load_fixtures(root: Path) -> list[LoadedFixture]:
    """Load every fixture file under ``root``, sorted by name."""
    if not root.is_dir():
        raise FixtureError(f"fixture directory not found: {root}")
    paths = sorted(path for path in root.rglob("*") if path.suffix in FIXTURE_SUFFIXES)
    return [load_fixture(path, root) for path in paths]


def _check(name: str, actual: float | None, bounds: Bounds | None) -> str | None:
    if bounds is None:
        return None
    if actual is None:
        return f"{name} is missing"
    low, high = bounds
    if not low <= actual <= high:
        return f"{name} = {actual!r} is outside [{low}, {high}]"
    return None


def _judge(score: MetricScore, expectation: Expectation) -> str | None:
    """Return why ``score`` violates ``expectation``, or None if it does not."""
    if not expectation.applicable:
        return None if not score.applicable else f"expected not applicable, got {score.value!r}"
    if not score.applicable:
        return "metric reported as not applicable"
    problems = [
        problem
        for problem in (
            _check("value", score.value, expectation.value),
            _check("precision", score.precision, expectation.precision),
            _check("recall", score.recall, expectation.recall),
        )
        if problem is not None
    ]
    return "; ".join(problems) if problems else None


def run_fixture(fixture: LoadedFixture) -> list[CaseResult]:
    """Score every case of a fixture with the current scorers."""
    reference = build_reference(fixture.content.tree)
    results: list[CaseResult] = []
    for case in fixture.content.cases:
        try:
            candidate = project_markdown(case.output)
        except ProjectionError as exc:
            candidate = None
            projection_problem = f"output could not be projected: {exc}"
        else:
            projection_problem = None
        for metric, expectation in case.expect.items():
            scorer = SCORERS.get(metric)
            if scorer is None:
                problem: str | None = f"unknown metric {metric!r}"
            elif candidate is None:
                problem = projection_problem
            else:
                problem = _judge(scorer.score(reference, candidate), expectation)
            covers: FixtureKind | None = case.kind
            if not expectation.applicable or (
                case.kind == "known-bad" and expectation.expects_exactly(best_value(metric))
            ):
                covers = None
            results.append(
                CaseResult(
                    fixture=fixture.name,
                    case=case.id,
                    kind=case.kind,
                    author=fixture.content.author,
                    metric=metric,
                    passed=problem is None,
                    detail=problem or "ok",
                    covers=covers,
                )
            )
    return results


def run_fixtures(root: Path) -> list[CaseResult]:
    return [result for fixture in load_fixtures(root) for result in run_fixture(fixture)]


#: Kinds every metric must be covered by, and by whom (SPEC 3.6: the agent that
#: implements a scorer must not be the only author of its fixtures).
REQUIRED_KINDS: tuple[FixtureKind, ...] = ("perfect", "equivalence", "known-bad")
REQUIRED_AUTHORS: tuple[FixtureAuthor, ...] = ("implementer", "reviewer")


def coverage_gaps(results: list[CaseResult], metrics: list[str]) -> list[str]:
    """What is missing for ``metrics`` to count as validated by fixtures."""
    gaps: list[str] = []
    for metric in metrics:
        mine = [result for result in results if result.metric == metric and result.covers]
        for kind in REQUIRED_KINDS:
            if not any(result.covers == kind for result in mine):
                gaps.append(f"{metric}: no {kind} fixture")
        for author in REQUIRED_AUTHORS:
            if not any(result.author == author for result in mine):
                gaps.append(f"{metric}: no fixture written by the {author}")
    return gaps
