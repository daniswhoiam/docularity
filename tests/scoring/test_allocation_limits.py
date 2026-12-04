"""ADR 0028 section 8: limits under which a defective output scores 1.0 everywhere.

The fixture format has no kind for "a defective output that scores 1.0" (a known-bad case must
bound a metric below 1.0, and an equivalence case would call the output faithful). So these
limits are held here, each at the value ADR 0028 version 4.7 gives it. They are deferred to the
slice's checkpoint (Q110); a change to any of them changes the definition.
"""

from __future__ import annotations

import pytest

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.reference import build_reference
from docularity.scoring.registry import SCORERS

type Json = dict[str, object]


def _t(text: str) -> Json:
    return {"type": "text", "text": text}


def _paragraph(*inlines: Json) -> Json:
    return {"type": "paragraph", "inlines": list(inlines)}


def _region(kind: str, *inlines: Json) -> Json:
    return {"type": "region", "kind": kind, "blocks": [_paragraph(*inlines)]}


def _note(ident: str, text: str) -> Json:
    return {"type": "footnote", "id": ident, "blocks": [_paragraph(_t(text))]}


def _scores(tree: Json, markdown: str) -> dict[str, float | None]:
    reference = build_reference(DocTree.model_validate(tree))
    candidate = project_markdown(markdown)
    return {
        metric: scorer.score(reference, candidate).value
        for metric, scorer in SCORERS.items()
        if metric in ("text_f1", "region_recall", "footnote_recall")
    }


X1_X2 = {
    "schema_version": "1",
    "blocks": [
        {"type": "heading", "level": 1, "inlines": [_t("Annual Report")]},
        _paragraph(_t("Sales rose.")),
    ],
    "regions": [_region("header", _t("Annual Report"))],
}
L2 = {
    "schema_version": "1",
    "blocks": [_paragraph(_t("See Page"), {"type": "footnote_ref", "id": "n"})],
    "footnotes": [_note("n", "Noted.")],
    "regions": [
        _region("footer", _t("Page "), {"type": "link", "href": "#p1", "inlines": [_t("1")]})
    ],
}
L6_X12 = {
    "schema_version": "1",
    "blocks": [
        {"type": "heading", "level": 1, "inlines": [_t("12"), {"type": "footnote_ref", "id": "f"}]},
        {
            "type": "list",
            "ordered": False,
            "items": [{"inlines": [_t("1"), {"type": "footnote_ref", "id": "g"}]}],
        },
    ],
    "footnotes": [_note("f", "Estimated."), _note("g", "Checked.")],
}
L8 = {
    "schema_version": "1",
    "blocks": [
        {
            "type": "table",
            "rows": [{"cells": [{"inlines": [_t("Wages"), {"type": "footnote_ref", "id": "t"}]}]}],
        }
    ],
    "footnotes": [_note("t", "Noted.")],
    "regions": [_region("footer", _t("1 Noted."))],
}


@pytest.mark.parametrize(
    ("limit", "tree", "markdown", "policy"),
    [
        (
            "X2 (Q103): the title lost, the equal header written twice",
            X1_X2,
            "Annual Report\n\nSales rose.\n\nAnnual Report\n",
            "text_f1 below 1",
        ),
        (
            "L2 = X8 (Q110): the body lost 'Page'; the footer 'Page [1](#p1)' written twice",
            L2,
            "See<sup>1</sup>\n\nPage [1](#p1)\n\nPage [1](#p1)\n\n<sup>1</sup> Noted.\n",
            "text_f1 2/3",
        ),
        (
            "X12 (Q110, the other side of L6): the item's '1' lost, the note typed '1 Checked.'",
            L6_X12,
            "# 12[^f]\n\n- <sup>2</sup>\n\n[^f]: Estimated.\n\n1 Checked.\n",
            "text_f1 below 1",
        ),
        (
            "L8 = X13 (version 4.2, Q110): the note missing, the footer '1 Noted.' written twice",
            L8,
            "| Wages<sup>1</sup> |\n|---|\n\n1 Noted.\n\n1 Noted.\n",
            "footnote_recall 0",
        ),
    ],
)
def test_a_limit_scores_one_although_the_output_is_defective(
    limit: str, tree: Json, markdown: str, policy: str
) -> None:
    """Each output below loses something the policy counts (``policy``), and ADR 0028
    scores it 1.0 on every metric that applies: the limit as accepted."""
    scores = _scores(tree, markdown)
    assert all(value in (None, 1.0) for value in scores.values()), (limit, policy, scores)
