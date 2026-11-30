"""Known limitations, stated in every report (SPEC 3.9).

Limitations that follow from the run itself are derived from its data, so they
disappear when they stop being true. The rest describe what this version of the
harness does not do yet.
"""

from __future__ import annotations

from docularity.baselines import BASELINE_ADAPTERS
from docularity.report.model import CorpusSummary
from docularity.runner.receipt import Receipt

#: The configuration SPEC 3.3 means by "the engine's documented defaults".
DEFAULT_CONFIG = "default"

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
    "`table_cell_f1` compares cells at fixed positions: a row or column an engine drops or "
    "adds shifts every cell after it. `teds` measures the same tables by edit distance and "
    "is reported next to it; it is a secondary metric and nothing should be ranked by it.",
    "Reading order is not scored. Text is compared as a multiset of tokens.",
    "Adapter images are built locally and pinned to the digest of that local build. They "
    "are not published, so another machine has to rebuild and re-pin them, which yields "
    "different digests.",
)


def known_limitations(corpus: CorpusSummary, receipt: Receipt) -> tuple[str, ...]:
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
    return (*derived, *_STANDING)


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
