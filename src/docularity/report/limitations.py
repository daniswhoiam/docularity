"""Known limitations, stated in every report (SPEC 3.9).

Limitations that follow from the run itself are derived from its data, so they
disappear when they stop being true. The rest describe what this version of the
harness does not do yet.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from docularity.adapters.contract import DEFAULT_CONFIG
from docularity.baselines import BASELINE_ADAPTERS
from docularity.report.model import CorpusSummary
from docularity.runner.receipt import Receipt
from docularity.scoring.metrics import table_cell_f1, teds_policy
from docularity.scoring.registry import SCORERS

#: Limitations of the harness at this stage of slice 1, independent of the run.
_STANDING: tuple[str, ...] = (
    "Scope is DOCX input and Markdown output. Other formats, scanned documents and OCR "
    "are not covered.",
    "The corpus is generated. Results say how engines handle documents built from the "
    "generator's templates, not how they handle documents found in the wild.",
    "Quality only: latency, throughput and memory are not measured. Wall times in the "
    "attempt log are informational.",
    "Confidence intervals describe one thing: how a mean would vary if other documents were "
    "drawn from the same generator. They say nothing about documents of another kind, and "
    "they do not include run-to-run variation of an engine.",
    "Reading order is not scored. Text is compared as a multiset of tokens.",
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
    (decision D8 of the S1 remainder spec: both score 0).
    """
    baseline_unscorable = baseline_unscorable or {}
    derived: list[str] = []
    if len(corpus.producers) == 1:
        (producer,) = corpus.producers
        derived.append(
            f"Every document was written by a single producer ({producer}). Engines can "
            "behave differently on DOCX files written by other software; that is not "
            "covered by this run."
        )
    if len(corpus.categories) == 1:
        (category,) = corpus.categories
        derived.append(
            f"The corpus has a single category ({category}, {corpus.n_documents} documents)."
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
                "attempt scores 0 without any scorer running, so what this baseline scored "
                "says nothing about the scorers in this run, whatever its bounds show."
            )
        unscorable = baseline_unscorable.get(name, 0)
        if unscorable:
            derived.append(
                f"The baseline `{name}` wrote {unscorable} of its {total} outputs beyond a "
                "published output limit. An unscorable attempt scores 0 without its output "
                "being compared, so what this baseline scored says nothing about the scorers "
                "in this run, whatever its bounds show."
            )
    omitted = [name for name in SCORERS if name not in metrics]
    if omitted:
        derived.append(
            "The run does not compute every metric of this version of the harness (missing: "
            f"{', '.join(omitted)}). What {'it' if len(omitted) == 1 else 'they'} would show, "
            "about the engines and about the baselines, is not in this report."
        )
    return (*derived, *_metric_notes(metrics), *_STANDING)


def _metric_notes(metrics: Sequence[str]) -> list[str]:
    """What has to be known about the metrics this report shows, and only about those."""
    notes: list[str] = []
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
        f"{engine.adapter} ran config {engine.config!r}"
        for engine in receipt.engines
        if engine.config != DEFAULT_CONFIG
    ]
    if not tuned:
        return "Engines run with their documented default configuration only. No engine was tuned."
    return (
        f"Not every engine ran its documented default configuration: {', '.join(tuned)}. "
        "Their results describe that configuration, not the engine's defaults."
    )
