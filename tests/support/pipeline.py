"""A complete scored and reported run, built with the fake runtime.

The mutation tests start from here: a healthy run that ``verify`` accepts, which
each test then breaks in exactly one way.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docularity.adapters.runtime import ContainerRequest
from docularity.canonical import sha256_file
from docularity.report.build import report_run
from docularity.runner.layout import RunLayout
from docularity.scoring.run import score_run
from docularity.verify.model import VerifyReport
from docularity.verify.run import verify_run
from support.factories import EngineSpec, RunEnv, make_run_env
from support.fake_runtime import (
    Behavior,
    FakeBehavior,
    FakeRuntime,
    doc_of,
    engine_of,
    error_result,
    garbage_bytes,
    markdown_for,
    ok_markdown,
    timeout,
    unsupported_result,
)

type Json = dict[str, Any]

#: Two categories, three documents each.
DOCS: tuple[tuple[str, str], ...] = (
    ("alpha-doc-0", "prose"),
    ("alpha-doc-1", "prose"),
    ("alpha-doc-2", "prose"),
    ("beta-doc-0", "tables-simple"),
    ("beta-doc-1", "tables-simple"),
    ("beta-doc-2", "tables-simple"),
)

#: ``steady`` converts everything faithfully. ``shaky`` fails in every possible way.
ENGINES: tuple[str, ...] = ("steady", "shaky")


def half_markdown(doc_id: str) -> str:
    """The heading and first paragraph only: a real but incomplete conversion."""
    return f"# Title of {doc_id}\n\nFirst paragraph of {doc_id}.\n"


def repetition_of(request: ContainerRequest) -> int:
    return int(request.labels["docularity.repetition"])


def one_repetition_fails(request: ContainerRequest) -> FakeBehavior:
    """Every attempt succeeds, except that shaky times out on alpha-doc-1 in repetition 1.

    With two repetitions, shaky's honest mean over all six documents is
    (5 + 0.5) / 6 = 11/12; averaging over its successful repetitions only would
    give 1.0. Only a run whose repetitions of one document differ tells the two
    apart.
    """
    doc_id = doc_of(request)
    if engine_of(request) == "shaky" and doc_id == "alpha-doc-1" and repetition_of(request) == 1:
        return timeout()
    return ok_markdown(markdown_for(doc_id))


def mixed_behavior(request: ContainerRequest) -> FakeBehavior:
    """One perfect engine, and one that shows every outcome the harness knows."""
    doc_id = doc_of(request)
    if engine_of(request) == "steady":
        return ok_markdown(markdown_for(doc_id))
    outcomes: dict[str, FakeBehavior] = {
        "alpha-doc-0": ok_markdown(markdown_for(doc_id)),
        "alpha-doc-1": ok_markdown(half_markdown(doc_id)),
        "alpha-doc-2": error_result("ConversionError", "could not read the document"),
        "beta-doc-0": timeout(),
        "beta-doc-1": garbage_bytes(),
        "beta-doc-2": unsupported_result(),
    }
    return outcomes[doc_id]


#: An output past a published output limit (tables nested nine deep; the limit is
#: eight): ``docularity score`` finds it ``unscorable`` (ADR 0022, decision B4).
TOO_DEEP_TABLES = "<table><tr><td>" * 9 + "Title of the document"


def unscorable_behavior(request: ContainerRequest) -> FakeBehavior:
    """steady is faithful; shaky writes one unscorable output, one failure and faithful rest.

    shaky's alpha-doc-1 is ``ok`` in the attempt log and ``unscorable`` in the
    scores; its alpha-doc-2 fails with an error. Over six documents shaky's honest
    text_f1 mean is 4/6, its failure rate 1/6 and its unscorable rate 1/6.
    """
    doc_id = doc_of(request)
    if engine_of(request) == "shaky":
        if doc_id == "alpha-doc-1":
            return ok_markdown(TOO_DEEP_TABLES)
        if doc_id == "alpha-doc-2":
            return error_result("ConversionError", "could not read the document")
    return ok_markdown(markdown_for(doc_id))


#: The metrics of slice 1 (SPEC 3.5, and the two recall metrics of policy 0.2 section 2.1,
#: ADR 0028): the docularity family, each a similarity with one value per document.
SLICE_ONE_METRICS: tuple[str, ...] = (
    "text_f1",
    "region_recall",
    "footnote_recall",
    "heading_f1",
    "table_cell_f1",
    "teds_policy",
)

#: The field-standard metrics of slice 1.5 (ADR 0038 to 0040): ``ned`` is a distance, and the
#: four table metrics hold one value per reference table.
FIELD_METRICS: tuple[str, ...] = ("ned", "teds", "teds_s", "grits_con", "grits_top")

#: Every registered metric, in the order the run specs of these tests list them. V6 judges
#: the ``empty`` baseline on each, so a run that is to pass ``verify`` names them all.
ALL_METRICS: tuple[str, ...] = (*SLICE_ONE_METRICS, *FIELD_METRICS)

#: A run with one faithful engine and the two baseline adapters of SPEC 3.7.
WITH_BASELINES: tuple[str, ...] = ("steady", "empty", "raw-text")


def text_dump(doc_id: str) -> str:
    """The document's text without any structure: what the raw-text baseline writes."""
    return f"Title of {doc_id}\n\nFirst paragraph of {doc_id}.\n\nSecond paragraph of {doc_id}.\n"


def baseline_behavior(request: ContainerRequest) -> FakeBehavior:
    """A faithful engine next to baselines that behave as SPEC 3.7 expects."""
    doc_id = doc_of(request)
    outputs = {"empty": "", "raw-text": text_dump(doc_id)}
    return ok_markdown(outputs.get(engine_of(request), markdown_for(doc_id)))


def structured_baseline_behavior(request: ContainerRequest) -> FakeBehavior:
    """As above, but the raw-text "baseline" writes headings: it must leave its bounds."""
    return ok_markdown("" if engine_of(request) == "empty" else markdown_for(doc_of(request)))


#: The declared scorer fixtures of this checkout (SPEC 3.6).
SCORER_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "scorers"

#: The producers of this checkout, whose images it pins (``producers/``).
PRODUCERS = Path(__file__).resolve().parents[2] / "producers"


@dataclass(frozen=True)
class ScoredRun:
    env: RunEnv
    layout: RunLayout
    behavior: Behavior = mixed_behavior
    """What the pretend containers of the run did, by request."""
    repo: Path | None = None
    """The checkout the run's receipt pins the harness to, if any."""

    @property
    def run_dir(self) -> Path:
        return self.layout.root

    def verify(self, **overrides: Any) -> VerifyReport:
        """``verify`` as the command line runs it, with the fake harness around the run.

        The checks get the run's own adapters, the real scorer fixtures, the
        producer pins of this checkout and a runtime whose containers behave as
        they did during the run. Any argument of :func:`verify_run` can be
        overridden.
        """
        arguments: dict[str, Any] = {
            "repo": self.repo,
            "adapters_dir": self.env.adapters_dir,
            "fixtures_dir": SCORER_FIXTURES,
            "producers_dir": PRODUCERS,
            "runtime": FakeRuntime(self.behavior),
            "write": False,
        }
        arguments.update(overrides)
        return verify_run(self.run_dir, **arguments)

    def rescore(self) -> None:
        score_run(self.run_dir, repo=self.repo)

    def rereport(self) -> None:
        report_run(self.run_dir)


def assert_passes(report: VerifyReport, *ids: str) -> None:
    """The named checks ran and passed. Says nothing about the other checks.

    A run built from the small hand-written corpus of :mod:`support.factories`
    cannot pass every check (its ground truth names no registered producer,
    for one), so the tests of one check judge that check.
    """
    by_id = {result.id: result for result in report.results}
    for check_id in ids:
        result = by_id[check_id]
        assert result.status == "pass", f"{check_id} is {result.status}: {list(result.findings)}"


def make_scored_run(
    root: Path,
    *,
    docs: int | Sequence[tuple[str, str]] = DOCS,
    engines: Sequence[EngineSpec] = ENGINES,
    repetitions: int = 1,
    behavior: Behavior = mixed_behavior,
    metrics: Sequence[str] = ("text_f1",),
    repo: Path | None = None,
) -> ScoredRun:
    """Execute, score and report a run under ``root``.

    ``repo`` is the checkout the receipt pins the harness to (see
    :mod:`support.checkouts`); without one the receipt says the commit is unknown.
    """
    env = make_run_env(root, docs=docs, engines=engines, repetitions=repetitions, metrics=metrics)
    outcome = env.execute(FakeRuntime(behavior), repo=repo)
    assert outcome.complete
    score_run(outcome.run_dir, repo=repo)
    report_run(outcome.run_dir)
    return ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=behavior, repo=repo)


# ---------------------------------------------------------------------------
# Breaking things
# ---------------------------------------------------------------------------


def read_jsonl(path: Path) -> list[Json]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_jsonl(path: Path, records: Sequence[Json]) -> None:
    path.write_text(
        "".join(
            json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
            for record in records
        ),
        encoding="utf-8",
    )


def edit_jsonl(path: Path, edit: Callable[[list[Json]], list[Json]]) -> None:
    """Rewrite a JSON Lines file through ``edit``."""
    write_jsonl(path, edit(read_jsonl(path)))


def edit_json(path: Path, edit: Callable[[Json], None]) -> None:
    """Rewrite a JSON file after ``edit`` changed its content in place."""
    document: Json = json.loads(path.read_text(encoding="utf-8"))
    edit(document)
    path.write_text(
        json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )


def is_attempt(record: Json, engine: str, doc_id: str, repetition: int = 0) -> bool:
    return (
        record["engine"] == engine
        and record["doc_id"] == doc_id
        and record["repetition"] == repetition
    )


def edit_attempt(path: Path, engine: str, doc_id: str, **fields: Any) -> None:
    """Overwrite ``fields`` of one attempt (repetition 0) in an attempt or evidence log."""

    def edit(records: list[Json]) -> list[Json]:
        targets = [record for record in records if is_attempt(record, engine, doc_id)]
        assert len(targets) == 1, f"expected one record of {engine}/{doc_id}, found {targets}"
        targets[0].update(fields)
        return records

    edit_jsonl(path, edit)


def rewrite_run_spec(run: ScoredRun, edit: Callable[[str], str]) -> None:
    """Edit the run directory's run.yaml and re-pin the receipt to it, as a forger would."""
    text = run.layout.spec.read_text(encoding="utf-8")
    changed = edit(text)
    assert changed != text, "the edit changed nothing"
    run.layout.spec.write_text(changed, encoding="utf-8")
    digest = sha256_file(run.layout.spec)
    edit_json(run.layout.receipt, lambda receipt: receipt.update(run_spec_sha256=digest))
