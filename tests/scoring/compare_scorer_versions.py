"""Compare the scores of two versions of the scorers on the same cases.

Run from the repository root::

    .venv/bin/python tests/scoring/compare_scorer_versions.py --baseline s1

The cases are every fixture case under ``tests/fixtures`` (scorer fixtures and
recorded disputes) and the inputs of the document-level property tests of
SPEC 3.6, drawn deterministically from this tree's strategies
(``tests/support/trees.py``): each tree's reference rendering, the rendering
with one block dropped, with foreign content appended, with every heading
shifted, without its tables, the outputs used to check applicability and the
unit interval, and two families aimed at sanctioned repetition (every header
and footer written twice more, every table written in the duplicated form of
policy 4.1, markers kept). Each case is scored by both code trees, each in a
process of its own with that tree's ``src`` first on the path: the baseline is
taken from a git revision with ``git archive``, the candidate is this working
tree's ``src`` (or another revision with ``--candidate``).

The script prints how many (case, metric) values are equal, higher and lower
with the candidate, and every lower one in full. It exits with status 1 if any
value is lower. Nothing here is part of the test suite: it needs a second code
tree, which a test run does not have.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]

from hypothesis import HealthCheck, Phase, given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from docularity.corpus.tree import DocTree, Heading, Paragraph, Table  # noqa: E402
from docularity.scoring.fixtures import load_fixtures  # noqa: E402
from docularity.scoring.reference_markdown import (  # noqa: E402
    _Renderer,  # pyright: ignore[reportPrivateUsage]
    render_reference_markdown,
)
from support.tables import document, paragraph, pipe_table, table  # noqa: E402
from support.trees import doc_trees  # noqa: E402

type Case = dict[str, Any]

#: The worker: scores every case with whatever ``docularity`` is first on the path.
_WORKER = """
import json, sys
import docularity
from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.reference import build_reference
from docularity.scoring.registry import SCORERS, scorer_versions

cases_path, out_path = sys.argv[1], sys.argv[2]
with open(out_path, "w", encoding="utf-8") as out:
    out.write(json.dumps({"module": docularity.__file__,
                          "versions": scorer_versions(list(SCORERS))}) + "\\n")
    for line in open(cases_path, encoding="utf-8"):
        case = json.loads(line)
        reference = build_reference(DocTree.model_validate(case["tree"]))
        try:
            candidate = project_markdown(case["output"])
        except ProjectionError as exc:
            out.write(json.dumps({"id": case["id"], "error": str(exc)}) + "\\n")
            continue
        values = {name: scorer.score(reference, candidate).value
                  for name, scorer in SCORERS.items()}
        out.write(json.dumps({"id": case["id"], "values": values}) + "\\n")
"""


# ---------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------


def _draw[T](strategy: st.SearchStrategy[T], count: int) -> list[T]:
    """``count`` examples of a strategy, the same on every run."""
    drawn: list[T] = []

    @settings(
        derandomize=True,
        database=None,
        max_examples=count,
        deadline=None,
        phases=[Phase.generate],
        suppress_health_check=[
            HealthCheck.too_slow,
            HealthCheck.filter_too_much,
            HealthCheck.data_too_large,
            HealthCheck.large_base_example,
        ],
    )
    @given(strategy)
    def collect(value: T) -> None:
        drawn.append(value)

    collect()
    return drawn[:count]


class _Duplicated(_Renderer):
    """The reference rendering with every table written in the duplicated form of
    policy 4.1: no spans, the anchor's content repeated in every covered cell,
    footnote markers included."""

    def _table(self, table: Table) -> str:  # pyright: ignore[reportIncompatibleMethodOverride]
        layout = table.grid()
        content: dict[tuple[int, int], str] = {}
        for placed in layout.cells:
            cell = placed.cell
            if cell.inlines is not None:
                text = self.html_inlines(cell.inlines)
            else:
                text = "".join(
                    f"<p>{self.html_inlines(block.inlines)}</p>"
                    if isinstance(block, Paragraph)
                    else self._html_list(block)  # pyright: ignore[reportPrivateUsage]
                    for block in cell.blocks or ()
                )
            for row in range(placed.row, placed.row + cell.rowspan):
                for col in range(placed.col, placed.col + cell.colspan):
                    content[row, col] = text
        rows = (
            "<tr>"
            + "".join(f"<td>{content[row, col]}</td>" for col in range(layout.n_cols))
            + "</tr>"
            for row in range(layout.n_rows)
        )
        return "<table>\n" + "\n".join(rows) + "\n</table>"


def _region_lines(tree: DocTree) -> list[str]:
    """Every header and footer line as the reference rendering writes it."""
    renderer = _Renderer(tree)
    lines = [
        renderer._line(block.inlines)  # pyright: ignore[reportPrivateUsage]
        for region in tree.regions
        for block in region.blocks
    ]
    return [line for line in lines if line]


def _regions_again(tree: DocTree) -> str:
    """Every header and footer line twice more, as an engine repeats them per page."""
    return "\n\n".join(_region_lines(tree) * 2)


def _note_chunks(renderer: _Renderer, tree: DocTree) -> list[str]:
    """The footnotes as the reference rendering writes them, in its order:
    those written as a superscript label and a paragraph first, then the
    Markdown footnote definitions."""
    html: list[str] = []
    markdown: list[str] = []
    numbers = renderer._numbers  # pyright: ignore[reportPrivateUsage]
    for footnote in tree.footnotes:
        first, *rest = footnote.blocks
        line = renderer._line  # pyright: ignore[reportPrivateUsage]
        if footnote.id in renderer._html_footnotes:  # pyright: ignore[reportPrivateUsage]
            html.append(f"<sup>{numbers[footnote.id]}</sup> {line(first.inlines)}")
            html.extend(line(block.inlines) for block in rest)
        else:
            paragraphs = [f"[^{footnote.id}]: {line(first.inlines)}"]
            paragraphs.extend(f"    {line(block.inlines)}" for block in rest)
            markdown.append("\n\n".join(paragraphs))
    return [chunk for chunk in (*html, *markdown) if chunk]


def _labelled(renderer: _Renderer, tree: DocTree) -> _Renderer:
    """``renderer`` writing every footnote as a superscript number and a
    paragraph, so that each note has a label "1", "2", ... (a faithful form)."""
    ids = {footnote.id for footnote in tree.footnotes}
    renderer._html_footnotes = ids  # pyright: ignore[reportPrivateUsage]
    return renderer


def _labels_around_copies(tree: DocTree) -> Iterator[tuple[str, str]]:
    """Faithful outputs that repeat the header and footer texts, or write the
    tables in the duplicated form, with every footnote written with a label and
    the labels placed before, between and after the copies: a label and a
    marker-shaped word of a copy can spell the same reference word."""
    if not tree.footnotes:
        return
    bare = tree.model_copy(update={"regions": ()})
    notes = "\n\n".join(_note_chunks(_labelled(_Renderer(bare), bare), bare))
    copy = "\n\n".join(_region_lines(tree))
    for name, renderer in (
        ("", _labelled(_Renderer(bare), bare)),
        ("duplicated-", _labelled(_Duplicated(bare), bare)),
    ):
        if name and not any(isinstance(block, Table) for block in tree.blocks):
            continue
        body = renderer.render().strip("\n").removesuffix(notes).strip("\n")
        yield f"{name}labels-first", "\n\n".join(filter(None, [notes, body, copy, copy]))
        if copy:
            yield f"{name}labels-between", "\n\n".join(filter(None, [body, copy, notes, copy]))
            yield (
                f"{name}labels-between-of-three",
                "\n\n".join(filter(None, [body, copy, notes, copy, copy])),
            )
        yield f"{name}labels-last", "\n\n".join(filter(None, [body, copy, copy, notes]))


def _with_page_footer(tree: DocTree) -> DocTree:
    """``tree`` with one footer "Page 1" whose number is a link into the document."""
    link = {"type": "link", "href": "#p1", "inlines": [{"type": "text", "text": "1"}]}
    paragraph = {"type": "paragraph", "inlines": [{"type": "text", "text": "Page "}, link]}
    page = {"type": "region", "kind": "footer", "blocks": [paragraph]}
    return DocTree.model_validate({**tree.model_dump(mode="json"), "regions": [page]})


def _with_shared_region(tree: DocTree) -> DocTree:
    """``tree`` with a header and a footer that share the text "Draft 1", whose
    number is a link into the document: the document carries the text twice."""
    link = {"type": "link", "href": "#v1", "inlines": [{"type": "text", "text": "1"}]}
    paragraph = {"type": "paragraph", "inlines": [{"type": "text", "text": "Draft "}, link]}
    regions = [
        {"type": "region", "kind": kind, "blocks": [paragraph]} for kind in ("header", "footer")
    ]
    return DocTree.model_validate({**tree.model_dump(mode="json"), "regions": regions})


def _shared_region_outputs(tree: DocTree) -> Iterator[tuple[str, str]]:
    """Faithful outputs of a tree whose header and footer share a text: the
    reference rendering, and the shared text written once, twice and three
    times, linked or plain, with every note labelled and the labels first,
    between the copies and last (each distinct text counts once, policy 2)."""
    yield "rendering", render_reference_markdown(tree)
    bare = tree.model_copy(update={"regions": ()})
    notes = "\n\n".join(_note_chunks(_labelled(_Renderer(bare), bare), bare))
    body = _labelled(_Renderer(bare), bare).render().strip("\n").removesuffix(notes).strip("\n")
    for spelling, copy in (("linked", "Draft [1](#v1)"), ("plain", "Draft 1")):
        for count in (1, 2, 3):
            copies = [copy] * count
            name = f"shared-{spelling}-{count}"
            yield f"{name}-labels-first", "\n\n".join(filter(None, [notes, body, *copies]))
            if count > 1:
                parts = [copies[0], body, notes, *copies[1:]]
                yield f"{name}-labels-between", "\n\n".join(filter(None, parts))
            yield f"{name}-labels-last", "\n\n".join(filter(None, [body, *copies, notes]))


def _without_tables(tree: DocTree) -> DocTree:
    others = tuple(block for block in tree.blocks if not isinstance(block, Table))
    return tree.model_copy(update={"blocks": others or document(paragraph("x")).blocks})


def _shifted(tree: DocTree) -> DocTree | None:
    levels = [block.level for block in tree.blocks if isinstance(block, Heading)]
    if not levels:
        return None
    shift = 1 if max(levels) < 6 else -1
    if min(levels) + shift < 1:
        return None
    return tree.model_copy(
        update={
            "blocks": tuple(
                block.model_copy(update={"level": block.level + shift})
                if isinstance(block, Heading)
                else block
                for block in tree.blocks
            )
        }
    )


_OTHER = "# Fremd\n\n" + pipe_table(["x", "y"], ["z", ""]) + "\nText[^1]\n\n[^1]: Anm.\n"
_FOREIGN = "\n\n# zzqx zzqx\n\n" + pipe_table(["zzqx", "zzqx"], ["zzqx", "zzqx"]) + "\nzzqx\n"
_APPLICABILITY = "# x\n\n| a |\n|---|\n| b |\n"


def _tree_outputs(tree: DocTree) -> Iterator[tuple[str, str]]:
    rendering = render_reference_markdown(tree)
    yield "rendering", rendering
    yield "empty", ""
    yield "applicability", _APPLICABILITY
    yield "other", _OTHER
    yield "rendering+other", rendering + "\n" + _OTHER
    yield "rendering+foreign", rendering + _FOREIGN
    chunks = rendering.strip("\n").split("\n\n")
    if len(chunks) > 1:
        for index in range(len(chunks)):
            kept = (chunk for position, chunk in enumerate(chunks) if position != index)
            yield f"drop-{index}", "\n\n".join(kept)
    shifted = _shifted(tree)
    if shifted is not None:
        yield "shifted", render_reference_markdown(shifted)
    if any(isinstance(block, Table) for block in tree.blocks):
        yield "no-tables", render_reference_markdown(_without_tables(tree))
        yield "duplicated-tables", _Duplicated(tree).render()
    if tree.regions:
        yield "regions-again", rendering + "\n\n" + _regions_again(tree)
    yield from _labels_around_copies(tree)


def _fixture_cases() -> Iterator[Case]:
    for root in (
        ROOT / "tests" / "fixtures" / "scorers",
        ROOT / "tests" / "fixtures" / "scorer-disputes",
    ):
        if not root.is_dir():
            continue
        for fixture in load_fixtures(root):
            tree = fixture.content.tree.model_dump(mode="json")
            for case in fixture.content.cases:
                yield {
                    "id": f"fixture:{root.name}/{fixture.name}/{case.id}",
                    "tree": tree,
                    "output": case.output,
                }


_GRID = [["a", "b", "c"], ["d", "e", "f"], ["g", "h", "i"]]


def _grid_cases(count: int) -> Iterator[Case]:
    """The position-preserving cell edits of the table_cell_f1 properties."""
    tree = document(table(*_GRID)).model_dump(mode="json")
    positions = st.tuples(st.integers(0, 2), st.integers(0, 2))
    changes = st.dictionaries(
        positions, st.sampled_from(["x", "y", "a", "e", "", "zzfremd"]), max_size=4
    )
    for number, change in enumerate(_draw(changes, count)):
        rows = [
            [change.get((row, col), value) for col, value in enumerate(line)]
            for row, line in enumerate(_GRID)
        ]
        yield {"id": f"property:grid-{number}", "tree": tree, "output": pipe_table(*rows)}


def build_cases(count: int) -> list[Case]:
    """Every case once: a (tree, output) pair drawn twice is kept under its first id."""
    cases = list(_fixture_cases())
    families: list[tuple[str, Callable[[], st.SearchStrategy[DocTree]]]] = [
        ("trees", doc_trees),
        ("trees-no-regions", lambda: doc_trees(with_regions=False)),
        ("trees-no-footnotes", lambda: doc_trees(with_footnotes=False)),
    ]
    for family, strategy in families:
        for number, tree in enumerate(_draw(strategy(), count)):
            dumped = tree.model_dump(mode="json")
            for label, output in _tree_outputs(tree):
                cases.append(
                    {"id": f"property:{family}-{number}:{label}", "tree": dumped, "output": output}
                )
    # A footer whose number, linked, spells the first footnote's label.
    for number, tree in enumerate(_draw(doc_trees(with_regions=False), count)):
        if not tree.footnotes:
            continue
        paged = _with_page_footer(tree)
        dumped = paged.model_dump(mode="json")
        for label, output in _labels_around_copies(paged):
            cases.append(
                {"id": f"property:page-footer-{number}:{label}", "tree": dumped, "output": output}
            )
    # A header and a footer that share a text holding a marker-shaped word.
    for number, tree in enumerate(_draw(doc_trees(with_regions=False), count)):
        if not tree.footnotes:
            continue
        shared = _with_shared_region(tree)
        dumped = shared.model_dump(mode="json")
        for label, output in _shared_region_outputs(shared):
            cases.append(
                {"id": f"property:shared-region-{number}:{label}", "tree": dumped, "output": output}
            )
    cases.extend(_grid_cases(count))
    unique: dict[str, Case] = {}
    for case in cases:
        unique.setdefault(json.dumps([case["tree"], case["output"]], sort_keys=True), case)
    return list(unique.values())


# ---------------------------------------------------------------------------
# Scoring with two code trees
# ---------------------------------------------------------------------------


def _source_tree(revision: str, into: Path) -> Path:
    """The ``src`` directory of a git revision, extracted under ``into``."""
    archive = into / f"{revision.replace('/', '_')}.tar"
    with archive.open("wb") as handle:
        subprocess.run(["git", "archive", revision, "src"], cwd=ROOT, stdout=handle, check=True)
    target = into / revision.replace("/", "_")
    with tarfile.open(archive) as bundle:
        bundle.extractall(target, filter="data")
    archive.unlink()
    return target / "src"


def _score(
    source: Path, cases_path: Path, scratch: Path, label: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    worker = scratch / "worker.py"
    worker.write_text(_WORKER, encoding="utf-8")
    out = scratch / f"scores-{label}.jsonl"
    environment = {**os.environ, "PYTHONPATH": str(source)}
    subprocess.run(
        [sys.executable, str(worker), str(cases_path), str(out)], env=environment, check=True
    )
    lines = out.read_text(encoding="utf-8").splitlines()
    header = json.loads(lines[0])
    module = Path(header["module"]).resolve()
    if source.resolve() not in module.parents:
        raise SystemExit(f"{label}: docularity was imported from {module}, not from {source}")
    return header, {record["id"]: record for record in map(json.loads, lines[1:])}


def _fmt(value: object) -> str:
    return "n/a" if value is None else f"{value:.6f}" if isinstance(value, float) else str(value)


def compare(baseline: dict[str, Any], candidate: dict[str, Any], cases: list[Case]) -> int:
    tally: Counter[tuple[str, str]] = Counter()
    lower: list[str] = []
    by_id = {case["id"]: case for case in cases}
    for case_id, before in baseline.items():
        after = candidate[case_id]
        if "error" in before or "error" in after:
            kind = "both refused" if "error" in before and "error" in after else "refused by one"
            tally["*", kind] += 1
            if "error" in after and "error" not in before:
                lower.append(f"{case_id}: refused by the candidate: {after['error']}")
            continue
        for metric, old in before["values"].items():
            new = after["values"].get(metric)
            if old is None and new is None:
                kind = "not applicable"
            elif old is None or new is None:
                kind = "applicability differs"
                lower.append(f"{case_id} [{metric}]: applicability {_fmt(old)} -> {_fmt(new)}")
            elif new == old:
                kind = "equal"
            elif new > old:
                kind = "higher"
            else:
                kind = "lower"
                lower.append(
                    f"{case_id} [{metric}]: {_fmt(old)} -> {_fmt(new)}\n"
                    f"    output: {json.dumps(by_id[case_id]['output'])[:400]}"
                )
            tally[metric, kind] += 1
    metrics = sorted({metric for metric, _ in tally})
    kinds = [
        "equal",
        "higher",
        "lower",
        "not applicable",
        "applicability differs",
        "both refused",
        "refused by one",
    ]
    print("| metric | " + " | ".join(kinds) + " |")
    print("|---|" + "---|" * len(kinds))
    for metric in metrics:
        print(f"| {metric} | " + " | ".join(str(tally[metric, kind]) for kind in kinds) + " |")
    print(f"\ncases: {len(baseline)}")
    print(f"\nlower or refused only by the candidate: {len(lower)}")
    for line in lower:
        print("  " + line)
    return 1 if lower else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--baseline", default="s1", help="git revision of the baseline scorers")
    parser.add_argument(
        "--candidate", default=None, help="git revision; default: this working tree"
    )
    parser.add_argument("--examples", type=int, default=150, help="trees per property family")
    parser.add_argument("--higher", action="store_true", help="also list every higher value")
    parser.add_argument("--json", default=None, help="write every case with both scores here")
    arguments = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="docularity-compare-") as name:
        scratch = Path(name)
        cases = build_cases(arguments.examples)
        cases_path = scratch / "cases.jsonl"
        cases_path.write_text("".join(json.dumps(case) + "\n" for case in cases), encoding="utf-8")
        baseline_src = _source_tree(arguments.baseline, scratch)
        candidate_src = (
            _source_tree(arguments.candidate, scratch) if arguments.candidate else ROOT / "src"
        )
        before_header, before = _score(baseline_src, cases_path, scratch, "baseline")
        after_header, after = _score(candidate_src, cases_path, scratch, "candidate")
        print(f"baseline  {arguments.baseline}: {before_header['versions']}")
        print(f"candidate {arguments.candidate or 'working tree'}: {after_header['versions']}\n")
        status = compare(before, after, cases)
        if arguments.json is not None:
            records = [
                {**case, "baseline": before[case["id"]], "candidate": after[case["id"]]}
                for case in cases
            ]
            Path(arguments.json).write_text(json.dumps(records), encoding="utf-8")
        if arguments.higher:
            print("\nhigher:")
            for case_id, record in after.items():
                old = before[case_id].get("values", {})
                for metric, value in record.get("values", {}).items():
                    if value is not None and old.get(metric) is not None and value > old[metric]:
                        print(f"  {case_id} [{metric}]: {_fmt(old[metric])} -> {_fmt(value)}")
        return status


if __name__ == "__main__":
    raise SystemExit(main())
