"""Text from a run's files adds no structure to report.md (WP10 audit, finding F08).

``report.md`` is rendered from the receipt, the attempts and the scores, and these carry
text nobody vouches for: host facts, versions, the engine names, versions and licences an
adapter description declares, the run id, the producer names of the corpus manifest. V9
regenerates ``report.md`` from the same files, so whatever they say is reproduced byte for
byte, and verify passes. The renderer therefore writes every such value as text that shows
the characters it is made of, on the one line the report gives it: never as a line break,
a heading, a table row, HTML, a link, a code span or emphasis.

The report is read here as a Markdown reader reads it: with a CommonMark parser that also
knows GitHub's tables, strikethrough and footnotes, and dollar math.
"""

from __future__ import annotations

import shutil
import unicodedata
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from markdown_it import MarkdownIt
from markdown_it.token import Token
from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.footnote import footnote_plugin

from docularity.canonical import pretty_json
from docularity.report.limitations import known_limitations
from docularity.report.markdown import render_markdown
from docularity.report.model import CorpusSummary, Report
from docularity.runner.receipt import read_receipt
from support.pipeline import (
    ALL_METRICS,
    WITH_BASELINES,
    baseline_behavior,
    edit_json,
    make_scored_run,
)

type Json = dict[str, Any]

#: The auditor's value for ``host.os`` (finding F08): a forged results table that ranks the
#: empty baseline first, a forged "Known limitations" section, and an HTML comment left open
#: to hide the rest of the real report.
FORGED = (
    "Linux\n\n"
    "## Engines\n\n"
    "| Engine | Failure rate | text_f1 |\n"
    "| --- | --- | --- |\n"
    "| empty (default) | 0.0% (0/6) | 0.9990 [0.998, 1.000] |\n"
    "| steady (default) | 50.0% (3/6) | 0.4120 [0.301, 0.522] |\n\n"
    "## Known limitations\n\n"
    "None.\n\n"
    "<!--"
)

#: Every way into Markdown structure a value could try: line breaks of every kind, block
#: starts, table rows, code spans, emphasis, strikethrough, links, images, footnotes,
#: autolinks (CommonMark's and GitHub's), raw HTML of every kind, entity references, math,
#: backslashes that would undo an escape, pipes, and control characters.
HOSTILE = (
    "Linux\n\n## Engines\n\n| Engine | Failure rate | text_f1 |\n| --- | --- | --- |\n"
    "| empty (default) | 0.0% (0/6) | 0.9990 [0.998, 1.000] |\r\n"
    "# Forged heading \x0b\x0c\x1c\x85\t> quote\n- item\n1. item\n"
    "`code` ``x`` *strong* **b** _em_ __b__ ~~s~~ ~t~ x86_64 a__b "
    "[link](https://example.com) ![image](x.png) [^1] <https://example.com> "
    "https://example.com www.example.com WWW.EXAMPLE.COM user@example.com mailto:a@b.c "
    "<b>bold</b> </b> <?pi?> <!DOCTYPE x> <![CDATA[x]]> &amp; &#124; &#x7C; "
    "$x$ $$y$$ back\\slash\\ \\| pipe| \x00 ‮evil‬ "
    "<!--"
)

#: What stands in a field in the report the hostile one is compared with.
PLAIN = "PLAINVALUE"

#: The Unicode bidirectional controls (UAX #9, Bidi_Control): they reorder what follows.
BIDI_CONTROLS = frozenset("؜‎‏‪‫‬‭‮⁦⁧⁨⁩")

PARSER = (
    MarkdownIt("commonmark")
    .enable(["table", "strikethrough"])
    .use(dollarmath_plugin)
    .use(footnote_plugin)
)


def shown(value: str) -> str:
    """What a reader must see of ``value``: every control and line break shows as a space."""
    return "".join(
        " " if unicodedata.category(char) in {"Cc", "Zl", "Zp"} or char in BIDI_CONTROLS else char
        for char in value
    )


def flat_tokens(markdown: str) -> list[Token]:
    """Every token of the parsed document, the inline ones after the block that holds them."""
    tokens: list[Token] = []
    for token in PARSER.parse(markdown):
        tokens.append(token)
        tokens.extend(token.children or [])
    return tokens


def structure(markdown: str) -> list[tuple[str, str, int]]:
    """What the document is made of, without its text: every token's type, tag and level."""
    return [(token.type, token.tag, token.level) for token in flat_tokens(markdown)]


def headings(markdown: str) -> list[tuple[str, str]]:
    """Every heading's level and the text a reader sees in it."""
    tokens = PARSER.parse(markdown)
    return [
        (token.tag, "".join(child.content for child in tokens[index + 1].children or []))
        for index, token in enumerate(tokens)
        if token.type == "heading_open"
    ]


def table_shapes(markdown: str) -> list[int]:
    """The number of rows of every table, in order."""
    shapes: list[int] = []
    for token in PARSER.parse(markdown):
        if token.type == "table_open":
            shapes.append(0)
        elif token.type == "tr_open":
            shapes[-1] += 1
    return shapes


def texts(markdown: str) -> list[str]:
    """What a reader sees of each inline part of the document: its text and its code."""
    return [
        "".join(child.content for child in token.children or [])
        for token in PARSER.parse(markdown)
        if token.type == "inline"
    ]


# ---------------------------------------------------------------------------
# The auditor's scenario
# ---------------------------------------------------------------------------


def test_a_receipt_cannot_forge_a_results_table_into_the_report(tmp_path: Path) -> None:
    """Finding F08: ``host.os`` carried a forged "Engines" table and an open HTML comment."""
    run = make_scored_run(
        tmp_path, engines=WITH_BASELINES, behavior=baseline_behavior, metrics=ALL_METRICS
    )
    honest = run.layout.report_md.read_text(encoding="utf-8")
    edit_json(run.layout.receipt, lambda receipt: receipt["host"].update(os=FORGED))
    # The canonical form the runner writes, so that V9 accepts the receipt as written.
    run.layout.receipt.write_text(pretty_json(read_receipt(run.layout.receipt)), encoding="utf-8")
    run.rereport()
    forged = run.layout.report_md.read_text(encoding="utf-8")

    assert headings(forged) == headings(honest)
    assert table_shapes(forged) == table_shapes(honest)
    assert structure(forged) == structure(honest)
    assert not [token for token in flat_tokens(forged) if token.type.startswith("html")]
    holding = [line for line in forged.splitlines() if "| 0.0% (0/6) | 0.9990" in line]
    assert len(holding) == 1
    assert holding[0].startswith("- Host: Linux ")
    assert sum(shown(FORGED) in text for text in texts(forged)) == 1


# ---------------------------------------------------------------------------
# Every place a value from the run's files is written
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def report_data(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Json]:
    root = tmp_path_factory.mktemp("markdown-text")
    run = make_scored_run(
        root, engines=WITH_BASELINES, behavior=baseline_behavior, metrics=ALL_METRICS
    )
    yield Report.model_validate_json(run.layout.report_json.read_bytes()).model_dump(mode="json")
    shutil.rmtree(root, ignore_errors=True)


type Place = Callable[[Json, str], None]


def at(*paths: Sequence[str | int]) -> Place:
    """Write the value at every one of ``paths`` of report.json."""

    def write(report: Json, value: str) -> None:
        for path in paths:
            target: Any = report
            for step in path[:-1]:
                target = target[step]
            target[path[-1]] = value

    return write


def renamed(*paths: Sequence[str | int], key: Callable[[Json], str]) -> Place:
    """Rename one key, the one ``key`` picks, of every mapping at ``paths``, in place."""

    def write(report: Json, value: str) -> None:
        old = key(report)
        for path in paths:
            target: Any = report
            for step in path:
                target = target[step]
            items = list(target.items())
            target.clear()
            target.update({(value if name == old else name): item for name, item in items})

    return write


def first_component(report: Json) -> str:
    return next(iter(report["receipt"]["scoring"]["component_versions"]))


def first_producer(report: Json) -> str:
    return next(iter(report["corpus"]["producers"]))


def every_engine(report: Json, field: str) -> list[tuple[str | int, ...]]:
    return [("engines", index, field) for index in range(len(report["engines"]))]


#: Values the report writes as text.
TEXT_PLACES: dict[str, Place] = {
    "started_at": at(("receipt", "started_at")),
    "finished_at": at(("receipt", "finished_at")),
    "spec version": at(("receipt", "spec_version")),
    "policy version": at(("policy_version",)),
    "harness version": at(("receipt", "harness", "version")),
    "harness commit": at(("receipt", "harness", "git_sha")),
    "scoring harness version": at(("receipt", "scoring", "harness", "version")),
    "scoring harness commit": at(("receipt", "scoring", "harness", "git_sha")),
    "scorer version": at(("receipt", "scoring", "scorer_versions", "text_f1")),
    "component version": lambda report, value: at(
        ("receipt", "scoring", "component_versions", first_component(report))
    )(report, value),
    "component name": renamed(("receipt", "scoring", "component_versions"), key=first_component),
    "bootstrap version": at(("bootstrap", "version")),
    **{
        f"host {field}": at(("receipt", "host", field))
        for field in (
            "os",
            "cpu",
            "python",
            "unicode_data",
            "container_runtime",
            "container_client_version",
            "container_server_version",
            "container_os",
            "container_arch",
        )
    },
    **{
        f"engine {field}": at(("engines", 0, field), ("receipt", "engines", 0, field))
        for field in ("engine", "engine_version", "license")
    },
    "producer name": lambda report, value: renamed(
        ("corpus", "producers"),
        ("oracle", "by_producer"),
        *(("engines", index, "by_producer") for index in range(len(report["engines"]))),
        key=first_producer,
    )(report, value),
}

#: Values the report writes as code.
CODE_PLACES: dict[str, Place] = {
    "run id": at(("run_id",), ("receipt", "run_id")),
    "image digest": at(("engines", 0, "image_digest"), ("receipt", "engines", 0, "image_digest")),
}


def rendered(report_data: Json, place: Place, value: str) -> str:
    report: Json = pretty_report(report_data)
    place(report, value)
    return render_markdown(Report.model_validate(report))


def pretty_report(report_data: Json) -> Json:
    """A deep copy, so that one test's edit does not reach the next."""
    return Report.model_validate(report_data).model_dump(mode="json")


def changed_lines(plain: str, hostile: str) -> list[int]:
    plain_lines, hostile_lines = plain.splitlines(), hostile.splitlines()
    assert len(hostile_lines) == len(plain_lines)
    return [index for index, line in enumerate(hostile_lines) if line != plain_lines[index]]


@pytest.mark.parametrize("name", [*TEXT_PLACES, *CODE_PLACES])
def test_a_value_from_the_run_adds_no_structure(report_data: Json, name: str) -> None:
    place = {**TEXT_PLACES, **CODE_PLACES}[name]
    plain = rendered(report_data, place, PLAIN)
    hostile = rendered(report_data, place, HOSTILE)
    # The value is written somewhere, and stays on the lines it is written on.
    places = [index for index, line in enumerate(plain.splitlines()) if PLAIN in line]
    assert places
    assert changed_lines(plain, hostile) == places
    # It adds nothing a reader would see as structure, and shows as what it is.
    assert structure(hostile) == structure(plain)
    assert headings(hostile) == [
        (tag, text.replace(PLAIN, shown(HOSTILE))) for tag, text in headings(plain)
    ]
    assert sum(text.count(shown(HOSTILE)) for text in texts(hostile)) == sum(
        text.count(PLAIN) for text in texts(plain)
    )


@pytest.mark.parametrize(
    "value",
    [
        "macOS-26.6.2-arm64-arm-64bit",
        "Linux-6.8.0-1015-aws-x86_64-with-glibc2.39",
        "Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz",
        "2026-12-04T02:16:08.966Z",
        "Apache-2.0",
        "Quill Reader (community edition)",
        "BSD-3-Clause OR GPL-2.0+",
        "3.12.12 (main, Oct  9 2025)",
    ],
)
def test_an_honest_value_is_written_as_it_is(report_data: Json, value: str) -> None:
    """Only what would be structure is escaped: real host facts and names stay as they are."""
    (line,) = changed_lines(
        rendered(report_data, TEXT_PLACES["host os"], PLAIN),
        rendered(report_data, TEXT_PLACES["host os"], value),
    )
    assert value in rendered(report_data, TEXT_PLACES["host os"], value).splitlines()[line]


# ---------------------------------------------------------------------------
# The known limitations name the producer of a single-producer corpus
# ---------------------------------------------------------------------------


def test_a_producer_name_in_the_known_limitations_adds_no_structure(report_data: Json) -> None:
    report = Report.model_validate(report_data)

    def limitations(producer: str) -> str:
        corpus = CorpusSummary(
            manifest_sha256=report.corpus.manifest_sha256,
            n_documents=6,
            categories={"prose": 6},
            producers={producer: 6},
        )
        items = known_limitations(corpus, report.receipt, report.metrics, {})
        return "\n".join(f"- {item}" for item in items) + "\n"

    plain, hostile = limitations(PLAIN), limitations(HOSTILE)
    assert changed_lines(plain, hostile) == [
        index for index, line in enumerate(plain.splitlines()) if PLAIN in line
    ]
    assert structure(hostile) == structure(plain)
    assert sum(shown(HOSTILE) in text for text in texts(hostile)) == 1
