"""The reference rendering scores exactly 1.0 on ``grits_con`` and ``grits_top`` for every
corpus table (S1.5 WP4; ADR 0040).

SPEC §3.9 and the plan's exit criterion 5 ask for the oracle at its best value on every
metric. The corpus of the frozen run (``golden/s1.5/corpus.json``) is regenerated in memory
from its manifest: every tree from its seed, category and index (each tree is rendered by
both producers, and both documents have the same ground truth). The reference rendering
writes a footnote marker in a cell as a superscript number, which S15-Q14 makes free; before
it was, 46 of the 372 tables scored below 1 on ``grits_con``.
"""

from __future__ import annotations

from pathlib import Path

from docularity.corpus.generator import build_tree, generated_index
from docularity.corpus.manifest import load_manifest
from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.grits_tables import reference_table_grids
from docularity.scoring.metrics import grits_con, grits_top
from docularity.scoring.reference import build_table_reference
from docularity.scoring.reference_markdown import render_reference_markdown

MANIFEST = Path(__file__).resolve().parents[2] / "golden" / "s1.5" / "corpus.json"


def _trees() -> dict[str, DocTree]:
    """Every document of the manifest's corpus with its tree, built once per tree."""
    built: dict[tuple[int, str, int], DocTree] = {}
    trees: dict[str, DocTree] = {}
    for entry in load_manifest(MANIFEST).manifest.documents:
        index = generated_index(entry)
        assert index is not None, entry.id
        key = (entry.provenance.seed, entry.category, index)
        if key not in built:
            built[key] = build_tree(*key)[0]
        trees[entry.id] = built[key]
    return trees


def test_the_reference_rendering_scores_one_on_every_corpus_table() -> None:
    trees = _trees()
    assert len(trees) == 400
    scored: dict[str, int] = {grits_con.NAME: 0, grits_top.NAME: 0}
    below: list[tuple[str, str, int, float]] = []
    by_tree: dict[int, dict[str, tuple[float, ...]]] = {}
    for doc_id, tree in trees.items():
        if id(tree) not in by_tree:
            reference = build_table_reference(tree)
            reference_grids = reference_table_grids(tree)
            output = project_markdown(render_reference_markdown(tree)).tables
            results: dict[str, tuple[float, ...]] = {}
            for metric in (grits_con, grits_top):
                got = metric.score(reference, reference_grids, output)
                results[metric.NAME] = () if got is None else got.f
                if got is not None:
                    assert got.unpaired_output == 0
                    assert got.precision == got.recall == got.f
            by_tree[id(tree)] = results
        for name, values in by_tree[id(tree)].items():
            scored[name] += len(values)
            below += [(doc_id, name, index, v) for index, v in enumerate(values) if v != 1.0]
    assert below == []
    assert scored == {grits_con.NAME: 372, grits_top.NAME: 372}
