"""Known limitations, stated in every report (SPEC 3.9).

Limitations that follow from the run itself are derived from its data, so they
disappear when they stop being true. The rest describe what this version of the
harness does not do yet.

Each limitation is a line of Markdown, written into ``report.md`` as it stands. A
name taken from the run (a producer, a category, an adapter or a config) goes in
through :func:`~docularity.report.markdown.escape_text`, so it adds no structure.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from docularity.adapters.contract import DEFAULT_CONFIG
from docularity.baselines import BASELINE_ADAPTERS
from docularity.corpus.producers import PRODUCER_ARCHITECTURE_NOTES
from docularity.report.markdown import escape_text
from docularity.report.model import CorpusSummary
from docularity.runner.receipt import Receipt
from docularity.scoring.metrics import ned, table_cell_f1, teds_policy
from docularity.scoring.registry import SCORERS, Family

#: Limitations of the harness at this stage, independent of the run. The S1 remainder spec
#: (WP5) names local image pins, one language pair and generated documents only; Q118 owes the
#: sentence on the scorers' limits. What the metrics of a run do and do not show is derived
#: from the metrics it computed (:func:`_metric_notes`).
_STANDING: tuple[str, ...] = (
    "Scope is DOCX input and Markdown output. Other formats, scanned documents and OCR "
    "are not covered.",
    "Generated documents only. Results say how engines handle documents built from the "
    "generator's templates, not how they handle documents found in the wild.",
    "One language pair: the documents mix German and English text, and no other language.",
    "The scorers have named limits: shapes of output, listed in ADR 0028 section 8, on "
    "which a faithful rendering does not score a metric's best value. None of them occurs in "
    "the slice-1 corpus (generator 0.3.0, seed 2026, 200 trees), where every tree's reference "
    "rendering scores the best value of every docularity metric in every accepted form "
    "(question Q118), and of every field-standard metric as the oracle row shows. A corpus of "
    "other documents can hold them.",
    "The order of tables is not scored. Every table metric pairs reference and output tables "
    "by their content, and the text metrics leave tables out or compare tokens, so a table "
    "written in another place costs nothing.",
    "Quality only: latency, throughput and memory are not measured. Wall times in the "
    "attempt log are informational.",
    "Confidence intervals describe one thing: how a mean would vary if other trees were "
    "drawn from the same generator, each with its renderings by every producer. They say "
    "nothing about documents of another kind, and they do not include run-to-run variation "
    "of an engine.",
    "Adapter images are built locally and pinned to the digest of that local build. They "
    "are not published, so another machine has to rebuild and re-pin them, which yields "
    "different digests.",
)


def known_limitations(
    corpus: CorpusSummary,
    receipt: Receipt,
    metrics: Sequence[str],
    baseline_attempts: Mapping[str, tuple[int, int]],
    baseline_unscorable: Mapping[str, int] | None = None,
) -> tuple[str, ...]:
    """What a reader of this run's report has to know before relying on it.

    ``metrics`` are the metrics the run computed. ``baseline_attempts`` gives,
    for each baseline adapter of the run, how many of its attempts failed and
    how many it had; ``baseline_unscorable`` how many were ``unscorable``
    (decision D8 of the S1 remainder spec: both score each metric's worst value).
    """
    baseline_unscorable = baseline_unscorable or {}
    derived: list[str] = []
    if len(corpus.producers) == 1:
        (producer,) = corpus.producers
        derived.append(
            f"Every document was written by a single producer ({escape_text(producer)}). "
            "Engines can behave differently on DOCX files written by other software; that is "
            "not covered by this run."
        )
    # Question Q69: the bytes of some producers' documents depend on the machine's architecture.
    derived.extend(
        note
        for producer, note in sorted(PRODUCER_ARCHITECTURE_NOTES.items())
        if producer in corpus.producers
    )
    if len(corpus.categories) == 1:
        (category,) = corpus.categories
        derived.append(
            f"The corpus has a single category ({escape_text(category)}, "
            f"{corpus.n_documents} documents)."
        )
    if receipt.harness.dirty or (receipt.scoring is not None and receipt.scoring.harness.dirty):
        derived.append(
            "The harness had uncommitted changes when this run was executed or scored. The "
            "recorded git commit does not fully describe the code that produced it."
        )
    if receipt.harness.git_sha is None:
        derived.append("The harness did not run from a git checkout; its exact code is unknown.")
    derived.append(_configurations(receipt))
    adapters = {engine.adapter for engine in receipt.engines}
    absent = [name for name in BASELINE_ADAPTERS if name not in adapters]
    if absent:
        derived.append(
            "The run does not include every baseline adapter (missing: "
            f"{', '.join(absent)}), so the scorers were not checked against "
            f"{'it' if len(absent) == 1 else 'them'} on this corpus."
        )
    for name in BASELINE_ADAPTERS:
        failed, total = baseline_attempts.get(name, (0, 0))
        if failed:
            derived.append(
                f"The baseline `{name}` failed on {failed} of its {total} attempts. A failed "
                "attempt scores the worst value of every metric without any scorer running, so "
                "what this baseline scored says nothing about the scorers in this run, whatever "
                "its bounds show."
            )
        unscorable = baseline_unscorable.get(name, 0)
        if unscorable:
            derived.append(
                f"The baseline `{name}` wrote {unscorable} of its {total} outputs beyond a "
                "published output limit. An unscorable attempt scores the worst value of every "
                "metric without its output being compared, so what this baseline scored says "
                "nothing about the scorers in this run, whatever its bounds show."
            )
    omitted = [name for name in SCORERS if name not in metrics]
    if omitted:
        derived.append(
            "The run does not compute every metric of this version of the harness (missing: "
            f"{', '.join(omitted)}). What {'it' if len(omitted) == 1 else 'they'} would show, "
            "about the engines and about the baselines, is not in this report."
        )
    return (*derived, *_metric_notes(metrics), *_STANDING)


def _names(metrics: Sequence[str]) -> str:
    return ", ".join(f"`{metric}`" for metric in metrics)


def _metric_notes(metrics: Sequence[str]) -> list[str]:
    """What has to be known about the metrics this report shows, and only about those."""
    notes: list[str] = []
    field = [
        metric
        for metric in metrics
        if metric in SCORERS and SCORERS[metric].family is Family.FIELD_STANDARD
    ]
    per_table = [metric for metric in field if SCORERS[metric].per_table]
    if field:
        notes.append(
            f"The field-standard metrics ({_names(field)}) follow the field's definitions, and "
            "they are computed on docularity's own reading of a document: which text is body, "
            "which tables there are and which output table belongs to which. Their values are "
            "comparable with published ones in definition only: this corpus is generated, and "
            "no other benchmark has scored it. `docs/metrics.md` states every definition, its "
            "source and each difference from the docularity metrics."
        )
        notes.append(
            "The field-standard metrics do not accept the forms the representation policy "
            "accepts. A merged cell written without spans, or the empty header row a pipe "
            "table gives a table that has none, costs there and not in the docularity metrics; "
            "one form is free in both, a footnote marker in a table cell of a document that "
            "has footnotes. They do not score headings, headers, footers or footnotes."
        )
    if per_table:
        notes.append(
            f"{_names(per_table)} are averaged over reference tables, not over documents: a "
            "document with many tables weighs more. A reference table the output does not have "
            "scores 0; an output table without a partner is counted and costs nothing, so an "
            "engine that adds tables is not charged for them here."
        )
    if ned.NAME in metrics:
        notes.append(
            f"`{ned.NAME}` compares the body text as one sequence of characters, tables left "
            "out on both sides, so it is the one metric here that scores reading order: a moved "
            "block costs up to twice its length. Which text is body is decided by the same "
            "allocation the docularity metrics use (ADR 0028), with its named limits. An output "
            "that writes a list as paragraphs with a typed bullet or number keeps those labels "
            f"as text, which costs in `{ned.NAME}` and in the precision of `text_f1` (question "
            "Q115)."
        )
    else:
        notes.append("Reading order is not scored. Text is compared as a multiset of tokens.")
    if table_cell_f1.NAME in metrics:
        notes.append(
            f"`{table_cell_f1.NAME}` compares cells at fixed positions: a row or column an "
            "engine drops or adds shifts every cell after it."
        )
    if teds_policy.NAME in metrics:
        notes.append(
            f"`{teds_policy.NAME}` measures tables by edit distance. It is a secondary metric and "
            "nothing should be ranked by it."
        )
    return notes


def _configurations(receipt: Receipt) -> str:
    """Whether every engine ran its documented defaults, from the configs the receipt records."""
    tuned = [
        f"{escape_text(engine.adapter)} ran config {escape_text(repr(engine.config))}"
        for engine in receipt.engines
        if engine.config != DEFAULT_CONFIG
    ]
    if not tuned:
        return "Engines run with their documented default configuration only. No engine was tuned."
    return (
        f"Not every engine ran its documented default configuration: {', '.join(tuned)}. "
        "Their results describe that configuration, not the engine's defaults."
    )
