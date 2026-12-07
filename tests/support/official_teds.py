"""HTML read the way the official TEDS code reads it, for docularity's engine (ADR 0039).

The official reference values of WP1 (``tests/reference/official/``, see its README) hold
table pairs in the input form of PubTabNet's ``TEDS.evaluate`` and what the official code
returned for them; PubTabNet's own sample pairs are fetched into that directory's
git-ignored cache by ``tests/reference/official/fetch_samples.py``. This module turns such
an HTML string into the tree and element count that :mod:`docularity.scoring.teds_core`
compares, so that its values can be checked against the official ones.

The reading is the official code's (github.com/ibm-aur-nlp/PubTabNet at 8ffde90,
``src/metric.py``, read and not copied): lxml's HTML parser without comments; the first
``table`` directly inside ``body``; every element below it a node, except inside a ``td``;
a ``td``'s content as tokens, one per character and one per opening and per closing tag of
each element inside it (with the text after that element); a ``th`` a node like any other
element, so its text is never read; and the element count as every element below the
table. It is the official code's reading of its own data, not docularity's reading of a
document's tables (:mod:`docularity.scoring.teds_reading`).
"""

from __future__ import annotations

import ast
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Final, cast

from lxml import etree
from lxml import html as lxml_html

from docularity.scoring.teds_core import CELL, TedsNode, TedsTree, structure_only, teds

type HtmlElement = etree._Element  # pyright: ignore[reportPrivateUsage]

#: The official reference values of WP1.
REFERENCE: Final = Path(__file__).resolve().parents[1] / "reference" / "official"


def _tag(element: HtmlElement) -> str:
    tag = cast("object", element.tag)
    if not isinstance(tag, str):  # a processing instruction or an entity: in no pair
        raise ValueError(f"an element without a tag name: {tag!r}")
    return tag


def _element_tokens(element: HtmlElement, into: list[str]) -> None:
    """An element inside a cell: its opening tag, its text, its children, its closing tag
    (none for the tag ``unk``), and the text after it (none after a ``td``)."""
    tag = _tag(element)
    into.append(f"<{tag}>")
    into.extend(element.text or "")
    for child in element:
        _element_tokens(child, into)
    if tag != "unk":
        into.append(f"</{tag}>")
    if tag != CELL:
        into.extend(element.tail or "")


def _cell_tokens(element: HtmlElement) -> tuple[str, ...]:
    """A ``td``'s content: what :func:`_element_tokens` gives it, without its own two tags."""
    tokens: list[str] = []
    tokens.extend(element.text or "")
    for child in element:
        _element_tokens(child, tokens)
    return tuple(tokens)


def _node(element: HtmlElement) -> TedsNode:
    tag = _tag(element)
    if tag == CELL:
        return TedsNode(
            CELL,
            colspan=int(element.get("colspan", "1")),
            rowspan=int(element.get("rowspan", "1")),
            content=_cell_tokens(element),
        )
    return TedsNode(tag, children=tuple(_node(child) for child in element))


def official_tree(markup: str) -> TedsTree | None:
    """The tree and element count of the first table directly inside ``body``; None if there
    is none (the official code then scores 0)."""
    parser = lxml_html.HTMLParser(remove_comments=True, encoding="utf-8")
    # The stubs leave the keyword arguments of lxml.html.fromstring untyped.
    document = lxml_html.fromstring(markup, parser=parser)  # pyright: ignore[reportUnknownMemberType]
    tables = cast("list[HtmlElement]", document.xpath("body/table"))
    if not tables:
        return None
    table = tables[0]
    elements = len(cast("list[object]", table.xpath(".//*")))
    return TedsTree(root=_node(table), elements=elements)


def official_value(prediction: str, truth: str, *, structure: bool = False) -> float:
    """What ``TEDS(structure_only=structure).evaluate(prediction, truth)`` gives, computed by
    docularity's engine. An empty string, or a document without a table directly inside its
    body, scores 0, as in the official code."""
    if not prediction or not truth:
        return 0.0
    predicted, true = official_tree(prediction), official_tree(truth)
    if predicted is None or true is None:
        return 0.0
    if structure:
        predicted, true = structure_only(predicted), structure_only(true)
    return teds(predicted, true)


# ---------------------------------------------------------------------------
# The files of WP1
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OfficialPair:
    id: str
    shows: str
    true: str
    pred: str
    teds: dict[str, object]
    """``{"value": v}``, or ``{"raised": name, ...}`` where the official code raised."""
    teds_s: dict[str, object]


def official_pairs() -> list[OfficialPair]:
    """The pairs of ``pairs.json`` with the official TEDS and TEDS-S of each."""
    pairs = cast("dict[str, list[dict[str, object]]]", _json(REFERENCE / "pairs.json"))
    values = cast("dict[str, list[dict[str, object]]]", _json(REFERENCE / "official_values.json"))
    by_id = {cast("str", record["id"]): record for record in values["values"]}
    found: list[OfficialPair] = []
    for pair in pairs["pairs"]:
        form = cast("dict[str, str]", pair["teds"])
        record = by_id[cast("str", pair["id"])]
        found.append(
            OfficialPair(
                id=cast("str", pair["id"]),
                shows=cast("str", pair["shows"]),
                true=form["true"],
                pred=form["pred"],
                teds=cast("dict[str, object]", record["teds"]),
                teds_s=cast("dict[str, object]", record["teds_s"]),
            )
        )
    return found


@dataclass(frozen=True)
class SampleScores:
    notebook: float
    """The score the demo notebook's saved output shows."""
    teds: float
    """What the official code returned in the reference image."""
    teds_s: float


def sample_scores() -> dict[str, SampleScores]:
    """The 20 sample pairs by id, and the notebook's own pair as ``"demo"``."""
    samples = cast("dict[str, object]", _json(REFERENCE / "pubtabnet_samples.json"))
    entries = [
        *cast("list[dict[str, object]]", samples["samples"]),
        {"id": "demo", **cast("dict[str, object]", samples["demo"])},
    ]
    scores: dict[str, SampleScores] = {}
    for entry in entries:
        container = cast("dict[str, dict[str, float]]", entry["container"])
        scores[cast("str", entry["id"])] = SampleScores(
            notebook=cast("float", entry["notebook"]),
            teds=container["teds"]["value"],
            teds_s=container["teds_s"]["value"],
        )
    return scores


def sample_markup(cache: Path) -> dict[str, tuple[str, str]]:
    """(prediction, ground truth) of each sample pair by id, and of the notebook's pair as
    ``"demo"``, read from the files ``fetch_samples.py`` puts into ``cache``."""
    predictions = cast("dict[str, str]", _json(cache / "sample_pred.json"))
    truths = cast("dict[str, dict[str, str]]", _json(cache / "sample_gt.json"))
    markup = {name: (predictions.get(name, ""), entry["html"]) for name, entry in truths.items()}
    markup["demo"] = _notebook_pair(cache / "demo.ipynb")
    return markup


def _json(path: Path) -> object:
    return cast("object", json.loads(path.read_text(encoding="utf-8")))


def _notebook_pair(path: Path) -> tuple[str, str]:
    """The string literals assigned to ``pred`` and ``true`` in the notebook's code, read as
    literals (nothing of the notebook is run)."""
    notebook = cast("dict[str, list[dict[str, object]]]", _json(path))
    found: dict[str, str] = {}
    for entry in notebook["cells"]:
        if entry.get("cell_type") != "code":
            continue
        source = "".join(cast("list[str]", entry["source"]))
        for statement in ast.parse(source).body:
            if (
                isinstance(statement, ast.Assign)
                and len(statement.targets) == 1
                and isinstance(statement.targets[0], ast.Name)
                and isinstance(statement.value, ast.Constant)
                and isinstance(statement.value.value, str)
            ):
                found[statement.targets[0].id] = statement.value.value
    return found["pred"], found["true"]
