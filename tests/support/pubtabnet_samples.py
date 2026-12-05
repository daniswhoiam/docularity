"""PubTabNet's sample tables and the TEDS values its demo notebook published (ADR 0039).

The files are not committed: their tables come from PubMed Central articles under
mixed terms. ``tests/scoring/fetch_pubtabnet_samples.py`` downloads them at the pinned
commit into a git-ignored cache and checks their SHA-256; the tests that read them
are skipped, with a stated reason, while the cache is empty.

The HTML is read here the way the official code reads it (github.com/ibm-aur-nlp/
PubTabNet at 8ffde90, ``src/metric.py``, read and not copied): with lxml's HTML
parser without comments, the first ``table`` directly inside ``body``, every element
below it a node except inside a ``td``, a ``td``'s content as tokens (one per
character, one per opening and per closing tag of an element inside it), and the
element count as every element below the table. That reading is the official code's,
for its own data; docularity's reading of a document's tables is another
(:mod:`docularity.scoring.teds_reading`).
"""

from __future__ import annotations

import ast
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Final, cast

from lxml import etree
from lxml import html as lxml_html

from docularity.scoring.teds_core import CELL, TedsNode, TedsTree, teds

type HtmlElement = etree._Element  # pyright: ignore[reportPrivateUsage]

#: The commit of github.com/ibm-aur-nlp/PubTabNet the files are taken from.
COMMIT: Final = "8ffde9024bd331f5a61c3c549fdf30dd3c3e43a5"
#: Where in the repository they are.
SOURCE_DIRECTORY: Final = "src"
#: Each file and its SHA-256 at that commit.
FILES: Final = {
    "demo.ipynb": "ac76eebbc732bb300571bd68c3fe146aa1d86a22927dbba902671c4c94e69568",
    "sample_gt.json": "22d72df4640037f21f75440644a5deee621f129c3aab7adcc43713db731476ce",
    "sample_pred.json": "64b1658bc1396141554ba081a0f6de5de27eae8cfde603420dec2f58d91f3dce",
}
#: The git-ignored cache the fetch script fills.
CACHE: Final = Path(__file__).resolve().parents[2] / ".cache" / f"pubtabnet-{COMMIT[:7]}"

#: The scores the demo notebook printed for the 20 sample pairs (its cell 9, output
#: kept in the notebook at the commit above): ``TEDS(n_jobs=4).batch_evaluate``.
PUBLISHED: Final = {
    "PMC2094709_004_00.png": 1.0,
    "PMC2871264_002_00.png": 1.0,
    "PMC2915972_003_00.png": 0.9298260149130074,
    "PMC3160368_005_00.png": 0.994615695248351,
    "PMC3568059_003_00.png": 0.9609420535891124,
    "PMC3707453_006_00.png": 0.8538903625110521,
    "PMC3765162_003_01.png": 0.9867342100509474,
    "PMC3872294_001_00.png": 0.9863636363636363,
    "PMC4196076_004_00.png": 0.9958653089334908,
    "PMC4219599_004_00.png": 0.6029978075326913,
    "PMC4297392_007_00.png": 0.8070175438596492,
    "PMC4311460_007_00.png": 0.6576923076923077,
    "PMC4357206_002_00.png": 0.9295181638546892,
    "PMC4445578_009_01.png": 0.6754965084868096,
    "PMC4969833_016_01.png": 1.0,
    "PMC5303243_003_00.png": 0.6494374120956399,
    "PMC5451934_004_00.png": 0.9978213507625272,
    "PMC5755158_010_01.png": 1.0,
    "PMC5849724_006_00.png": 0.9653439200120101,
    "PMC6022086_007_00.png": 1.0,
}
#: The score the notebook printed for its single example pair (its cell 10).
PUBLISHED_SINGLE: Final = 0.9781765018607124


def missing_files(cache: Path = CACHE) -> list[str]:
    """The files that are not in the cache with their pinned SHA-256."""
    return [
        name
        for name, digest in FILES.items()
        if not (cache / name).is_file()
        or hashlib.sha256((cache / name).read_bytes()).hexdigest() != digest
    ]


@dataclass(frozen=True)
class Samples:
    predictions: dict[str, str]
    """File name -> predicted HTML."""
    truths: dict[str, str]
    """File name -> ground-truth HTML."""
    single: tuple[str, str]
    """The notebook's single example: (prediction, ground truth)."""


def load_samples(cache: Path = CACHE) -> Samples:
    predictions = cast(
        "dict[str, str]", json.loads((cache / "sample_pred.json").read_text("utf-8"))
    )
    truths = cast(
        "dict[str, dict[str, object]]", json.loads((cache / "sample_gt.json").read_text("utf-8"))
    )
    return Samples(
        predictions=predictions,
        truths={name: cast("str", entry["html"]) for name, entry in truths.items()},
        single=_notebook_pair(cache / "demo.ipynb"),
    )


def _notebook_pair(path: Path) -> tuple[str, str]:
    """The string literals assigned to ``pred`` and ``true`` in the notebook's code, read as
    literals (nothing of the notebook is run)."""
    notebook = cast("dict[str, list[dict[str, object]]]", json.loads(path.read_text("utf-8")))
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


# ---------------------------------------------------------------------------
# The official code's reading of an HTML string
# ---------------------------------------------------------------------------


def _tag(element: HtmlElement) -> str:
    tag = cast("object", element.tag)
    if not isinstance(tag, str):  # a processing instruction or an entity: not in the samples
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


def official_value(prediction: str, truth: str) -> float:
    """What ``TEDS().evaluate(prediction, truth)`` gives, computed by docularity's engine."""
    if not prediction or not truth:
        return 0.0
    predicted, true = official_tree(prediction), official_tree(truth)
    if predicted is None or true is None:
        return 0.0
    return teds(predicted, true)
