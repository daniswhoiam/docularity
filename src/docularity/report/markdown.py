"""Rendering a report as Markdown (``report.md``).

A pure function of the report model: no clock, no environment, fixed number
formats. Engines appear in run-spec order and nothing is ranked or bolded as a
winner.
"""

from __future__ import annotations

from collections.abc import Sequence

from docularity.adapters.contract import SCORE_STATUSES
from docularity.baselines import BASELINE_ADAPTERS
from docularity.report.model import BaselineCheck, EngineReport, Report
from docularity.scoring.aggregate import GroupAggregate, PairwiseMetric
from docularity.scoring.bootstrap import Interval

NOT_APPLICABLE = "n/a"

#: The secondary metric of SPEC 3.5: "report alongside, do not rank by it".
SECONDARY_METRIC = "teds_policy"


def format_score(value: float | None) -> str:
    return NOT_APPLICABLE if value is None else f"{value:.4f}"


def _rounded(value: float, digits: int) -> float:
    """``value`` rounded, with a negative zero written as zero."""
    return round(value, digits) + 0.0


def format_interval(interval: Interval, *, signed: bool = False) -> str:
    """An interval to three decimals: its endpoints move in the fourth with the seed (ADR 0012)."""
    sign = "+" if signed else ""
    low, high = _rounded(interval.low, 3), _rounded(interval.high, 3)
    return f"[{low:{sign}.3f}, {high:{sign}.3f}]"


def format_difference(metric: PairwiseMetric) -> str:
    if metric.difference is None:
        return NOT_APPLICABLE
    mean = _rounded(metric.difference.mean, 4)
    return f"{mean:+.4f} {format_interval(metric.difference.interval, signed=True)}"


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
        if aggregate.interval is not None:
            text += f" {format_interval(aggregate.interval)}"
        if aggregate.mean is not None and aggregate.n_docs != group.n_docs:
            text += f" (n={aggregate.n_docs})"
        cells.append(text)
    return cells


def _confidence(report: Report) -> str:
    return f"{100 * report.bootstrap.confidence:g} %"


def _rate_cells(group: GroupAggregate) -> list[str]:
    """The failure rate and, next to it, the unscorable rate (decision D8)."""
    return [
        format_rate(group.n_failed, group.n_attempts),
        format_rate(group.n_unscorable, group.n_attempts),
    ]


def _engines_section(report: Report) -> list[str]:
    header = [
        "Engine",
        "Version",
        "Adapter (config)",
        "Failure rate",
        "Unscorable rate",
        *report.metrics,
    ]
    rows = [
        [
            engine.engine,
            engine.engine_version,
            _engine_label(engine),
            *_rate_cells(engine.overall),
            *_metric_cells(engine.overall, report.metrics),
        ]
        for engine in report.engines
    ]
    notes = [
        f"Mean over all {report.corpus.n_documents} documents. A failed attempt scores 0 on "
        "every metric and stays in the mean, and so does an unscorable one: an output that "
        "exceeds a published output limit of the adapter contract "
        f"(`docs/adapter-contract.md`). Square brackets hold the "
        f"{_confidence(report)} confidence interval of the mean (bootstrap over documents). "
        "`(n=...)` appears where a metric applies to fewer documents than the group has.",
    ]
    if SECONDARY_METRIC in report.metrics:
        notes += [
            "",
            f"`{SECONDARY_METRIC}` is a secondary metric: it is shown next to the others, and "
            "nothing should be ranked by it.",
        ]
    return ["## Engines", "", *notes, "", *table(header, rows)]


def _category_section(report: Report) -> list[str]:
    lines = ["## By category"]
    header = ["Engine", "Failure rate", "Unscorable rate", *report.metrics]
    for category, n_documents in report.corpus.categories.items():
        rows = [
            [
                _engine_label(engine),
                *_rate_cells(engine.by_category[category]),
                *_metric_cells(engine.by_category[category], report.metrics),
            ]
            for engine in report.engines
        ]
        lines += ["", f"### {category} ({n_documents} documents)", "", *table(header, rows)]
    return lines


def _pairwise_section(report: Report) -> list[str]:
    lines = ["## Pairwise differences", ""]
    if not report.pairwise:
        return [*lines, "The run has a single engine, so there is nothing to compare."]
    header = ["First - second", *report.metrics]
    rows = [
        [
            f"{pair.engine} ({pair.config}) - {pair.other_engine} ({pair.other_config})",
            *(format_difference(pair.metrics[metric]) for metric in report.metrics),
        ]
        for pair in report.pairwise
    ]
    return [
        *lines,
        "Mean of the first engine minus mean of the second, over the documents a metric "
        f"applies to, with a paired {_confidence(report)} confidence interval: in every "
        "resample both engines are judged on the same documents. An interval that contains 0 "
        "does not show a difference. Pairs are listed in the order of the run spec.",
        "",
        *table(header, rows),
    ]


def _bound(check: BaselineCheck) -> str:
    return f"{check.kind} {check.limit:g}"


def _within(check: BaselineCheck) -> str:
    if check.within is None:
        return "not applicable (the metric applies to no document)"
    return "yes" if check.within else "NO"


def _baselines_section(report: Report) -> list[str]:
    lines = [
        "## Baselines",
        "",
        "Two adapters are not engines under test but checks on the scorers: "
        f"`{BASELINE_ADAPTERS[0]}` outputs nothing and `{BASELINE_ADAPTERS[1]}` dumps the "
        "text without any structure. Their scores must stay within fixed bounds. If one "
        "leaves its bounds, the scorers are suspect.",
        "",
    ]
    present = {baseline.adapter for baseline in report.baselines}
    missing = [name for name in BASELINE_ADAPTERS if name not in present]
    if report.baselines:
        rows = [
            [
                f"{baseline.adapter} ({baseline.config})",
                check.metric,
                _bound(check),
                format_score(check.observed),
                _within(check),
            ]
            for baseline in report.baselines
            for check in baseline.checks
        ]
        lines += table(["Baseline", "Metric", "Bound", "Observed", "Within bounds"], rows)
        failed = {
            engine.adapter: engine.overall
            for engine in report.engines
            if engine.adapter in present and engine.overall.n_failed
        }
        for adapter, overall in failed.items():
            lines += [
                "",
                f"`{adapter}` failed on {overall.n_failed} of its {overall.n_attempts} "
                "attempts. A failed attempt scores 0 without any scorer running, so the row"
                f"{'s' if len(report.metrics) != 1 else ''} above say nothing about the "
                "scorers.",
            ]
        unscorable = {
            engine.adapter: engine.overall
            for engine in report.engines
            if engine.adapter in present and engine.overall.n_unscorable
        }
        for adapter, overall in unscorable.items():
            lines += [
                "",
                f"`{adapter}` wrote {overall.n_unscorable} of its {overall.n_attempts} outputs "
                "beyond a published output limit. An unscorable attempt scores 0 without being "
                "compared, so the row"
                f"{'s' if len(report.metrics) != 1 else ''} above say nothing about the "
                "scorers.",
            ]
    if missing:
        if report.baselines:
            lines.append("")
        names = " and ".join(f"`{name}`" for name in missing)
        lines.append(
            f"Not part of this run: {names}. The scorers were not checked against "
            f"{'it' if len(missing) == 1 else 'them'}."
        )
    return lines


def _outcomes_section(report: Report) -> list[str]:
    header = ["Engine", "Attempts", *SCORE_STATUSES]
    rows = [
        [
            _engine_label(engine),
            str(engine.overall.n_attempts),
            *(str(engine.overall.status_counts[status]) for status in SCORE_STATUSES),
        ]
        for engine in report.engines
    ]
    return [
        "## Attempt outcomes",
        "",
        "Every attempt is counted. `timeout` and `malformed` are assigned by the harness when "
        "it runs the attempt, and every status the run recorded except `ok` is a failure. "
        "`unscorable` is assigned when the run is scored, to an `ok` output that exceeds a "
        "published output limit; it is not counted as a failure and has a rate of its own. "
        "Failed and unscorable attempts both score 0.",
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
    bootstrap = report.bootstrap
    lines.append(
        f"- Confidence intervals: percentile bootstrap, {bootstrap.resamples} resamples of "
        f"documents, seed {bootstrap.seed}, {_confidence(report)} "
        f"(bootstrap version {bootstrap.version})"
    )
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
         "This report shows every engine of the run, every metric the run computed and "
         "every failure. It has no composite score and no ranking; engines are listed in "
         "the order of the run spec."],
        _engines_section(report),
        _category_section(report),
        _pairwise_section(report),
        _baselines_section(report),
        _outcomes_section(report),
        _receipt_section(report),
        ["## Known limitations", "", *(f"- {item}" for item in report.known_limitations)],
    ]  # fmt: skip
    return "\n\n".join("\n".join(section) for section in sections) + "\n"
