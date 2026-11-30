"""Rendering a report as Markdown (``report.md``).

A pure function of the report model: no clock, no environment, fixed number
formats. Engines appear in run-spec order and nothing is ranked or bolded as a
winner.
"""

from __future__ import annotations

from collections.abc import Sequence

from docularity.adapters.contract import ATTEMPT_STATUSES
from docularity.report.model import EngineReport, Report
from docularity.scoring.aggregate import GroupAggregate

NOT_APPLICABLE = "n/a"


def format_score(value: float | None) -> str:
    return NOT_APPLICABLE if value is None else f"{value:.4f}"


def format_rate(failed: int, attempts: int) -> str:
    if attempts == 0:
        return NOT_APPLICABLE
    return f"{100 * failed / attempts:.1f}% ({failed}/{attempts})"


def format_bytes(count: int) -> str:
    return f"{count / 1024**3:.1f} GiB" if count else "unknown"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(_cell(cell) for cell in header) + " |"]
    lines.append("|" + "|".join("---" for _ in header) + "|")
    lines.extend("| " + " | ".join(_cell(cell) for cell in row) + " |" for row in rows)
    return lines


def _engine_label(engine: EngineReport) -> str:
    return f"{engine.adapter} ({engine.config})"


def _metric_cells(group: GroupAggregate, metrics: Sequence[str]) -> list[str]:
    cells: list[str] = []
    for metric in metrics:
        aggregate = group.metrics[metric]
        text = format_score(aggregate.mean)
        if aggregate.mean is not None and aggregate.n_docs != group.n_docs:
            text += f" (n={aggregate.n_docs})"
        cells.append(text)
    return cells


def _engines_section(report: Report) -> list[str]:
    header = ["Engine", "Version", "Adapter (config)", "Failure rate", *report.metrics]
    rows = [
        [
            engine.engine,
            engine.engine_version,
            _engine_label(engine),
            format_rate(engine.overall.n_failed, engine.overall.n_attempts),
            *_metric_cells(engine.overall, report.metrics),
        ]
        for engine in report.engines
    ]
    return [
        "## Engines",
        "",
        f"Mean over all {report.corpus.n_documents} documents. A failed attempt scores 0 on "
        "every metric and stays in the mean.",
        "",
        *table(header, rows),
    ]


def _category_section(report: Report) -> list[str]:
    lines = ["## By category"]
    header = ["Engine", "Failure rate", *report.metrics]
    for category, n_documents in report.corpus.categories.items():
        rows = [
            [
                _engine_label(engine),
                format_rate(
                    engine.by_category[category].n_failed,
                    engine.by_category[category].n_attempts,
                ),
                *_metric_cells(engine.by_category[category], report.metrics),
            ]
            for engine in report.engines
        ]
        lines += ["", f"### {category} ({n_documents} documents)", "", *table(header, rows)]
    return lines


def _outcomes_section(report: Report) -> list[str]:
    header = ["Engine", "Attempts", *ATTEMPT_STATUSES]
    rows = [
        [
            _engine_label(engine),
            str(engine.overall.n_attempts),
            *(str(engine.overall.status_counts[status]) for status in ATTEMPT_STATUSES),
        ]
        for engine in report.engines
    ]
    return [
        "## Attempt outcomes",
        "",
        "Every attempt is counted. `timeout` and `malformed` are assigned by the harness; "
        "everything except `ok` is a failure.",
        "",
        *table(header, rows),
    ]


def _receipt_section(report: Report) -> list[str]:
    receipt = report.receipt
    host = receipt.host

    def harness_line(label: str, version: str, sha: str | None, dirty: bool | None) -> str:
        commit = sha or "unknown commit"
        state = {True: ", uncommitted changes", False: "", None: ", state unknown"}[dirty]
        return f"- {label}: docularity {version}, {commit}{state}"

    lines = [
        "## Receipt",
        "",
        f"- Run: `{receipt.run_id}`, started {receipt.started_at}, finished {receipt.finished_at}",
        f"- Run spec SHA-256: `{receipt.run_spec_sha256}`",
        f"- Corpus manifest SHA-256: `{receipt.corpus_manifest_sha256}`",
        f"- Spec version {receipt.spec_version}, policy version {report.policy_version}",
        f"- Repetitions: {report.repetitions}, timeout: {report.timeout_s:g} s per document",
        harness_line(
            "Harness (run)",
            receipt.harness.version,
            receipt.harness.git_sha,
            receipt.harness.dirty,
        ),
    ]
    if receipt.scoring is not None:
        scoring = receipt.scoring
        lines.append(
            harness_line(
                "Harness (scoring)",
                scoring.harness.version,
                scoring.harness.git_sha,
                scoring.harness.dirty,
            )
        )
        scorers = ", ".join(
            f"{name} {version}" for name, version in scoring.scorer_versions.items()
        )
        components = ", ".join(
            f"{name} {version}" for name, version in sorted(scoring.component_versions.items())
        )
        lines.append(f"- Scorers: {scorers}")
        lines.append(f"- Scoring components: {components}")
    lines += [
        f"- Host: {host.os}, {host.cpu} ({host.cpu_count} logical CPUs), "
        f"{format_bytes(host.ram_bytes)} RAM, Python {host.python}, Unicode {host.unicode_data}",
        f"- Container runtime: {host.container_runtime} {host.container_server_version} "
        f"(client {host.container_client_version}), {host.container_os}, "
        f"{host.container_arch}, {host.container_cpus} CPUs, "
        f"{format_bytes(host.container_mem_bytes)}",
        "",
        *table(
            ["Adapter (config)", "Engine", "Version", "License", "Deterministic", "Image digest"],
            [
                [
                    f"{engine.adapter} ({engine.config})",
                    engine.engine,
                    engine.engine_version,
                    engine.license,
                    "no" if engine.nondeterministic else "yes",
                    f"`{engine.image_digest}`" if engine.image_digest else "not pinned",
                ]
                for engine in receipt.engines
            ],
        ),
    ]
    return lines


def render_markdown(report: Report) -> str:
    corpus = report.corpus
    n_engines = len(report.engines)
    intro = (
        f"Run `{report.run_id}`: {n_engines} engine{'s' if n_engines != 1 else ''}, "
        f"{corpus.n_documents} documents in {len(corpus.categories)} "
        f"categor{'ies' if len(corpus.categories) != 1 else 'y'}, "
        f"{report.repetitions} repetition{'s' if report.repetitions != 1 else ''}."
    )
    sections = [
        ["# docularity report", "", intro, "",
         "This report shows every engine, every metric and every failure. It has no "
         "composite score and no ranking; engines are listed in the order of the run spec."],
        _engines_section(report),
        _category_section(report),
        _outcomes_section(report),
        _receipt_section(report),
        ["## Known limitations", "", *(f"- {item}" for item in report.known_limitations)],
    ]  # fmt: skip
    return "\n\n".join("\n".join(section) for section in sections) + "\n"
