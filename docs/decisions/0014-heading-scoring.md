# 0014 — Heading view and `heading_f1`

- **Status:** accepted for M1. Items marked **for the maintainer** read the representation policy
  where it leaves room (CLAUDE.md: ask-first); they are applied provisionally by the maintainer's
  decision of 2026-11-30 to keep going, and can be overruled.
- **Date:** 2026-11-30
- **Code:** `src/docularity/scoring/` (`candidate.py`, `pieces.py`, `reference.py`, `matching.py`,
  `metrics/heading_f1.py`)
- **Tests:** `tests/scoring/test_heading_f1.py`, `tests/scoring/test_matching.py`,
  `tests/scoring/test_metric_properties.py`, fixtures in `tests/fixtures/scorers/heading_f1/`
- **Sources:** SPEC §3.5 and §3.6; `docs/representation-policy.md` 0.1, §2, §3 and §5; the
  CommonMark specification for what a heading is; for the matching, H. W. Kuhn, "The Hungarian
  method for the assignment problem", *Naval Research Logistics Quarterly* 2 (1955), and L. R.
  Ford and D. R. Fulkerson, "Maximal flow through a network", *Canadian Journal of Mathematics* 8
  (1956) (augmenting paths). No other benchmark's code or scorer was read.

## Context

SPEC §3.5 asks for a heading view, "an ordered list of (relative level, normalized text)", and for
`heading_f1`, "F1 over headings matched by normalized text, where a match also requires the correct
relative level (policy §3)". Policy §3 is marked PROPOSED and was confirmed for implementation by
the maintainer's answers of 2026-11-30.

## Decision

The full definition is the docstring of `metrics/heading_f1.py`. What it settles:

1. **What a heading is, in the output.** Every `h1` to `h6` element of the rendered output that
   holds text: ATX and setext headings and raw HTML headings alike (maintainer decision: HTML
   headings count), wherever they stand. A heading written as a bold paragraph is not a heading
   element and is therefore missing; its text still counts in `text_f1` (policy §3).
2. **What a heading is, in the ground truth.** Every `heading` block of the body with at least
   one token. Headers and footers are "not part of the heading sequence" (policy §2).
3. **Text must match exactly** as a token sequence after the normalization of policy §5. There is
   no partial credit for a heading: an added section number or a changed case makes it a different
   heading.
4. **Order is not scored** (maintainer decision): headings are compared as multisets.
5. **Relative levels.** For each offset `d` from −5 to 5, the number of headings that can be paired
   with equal text and `output level − ground-truth level = d` is counted; the best offset is used.
   This is the policy's "single global level offset that maximizes agreement". The view's
   "relative level" is therefore not a per-document renumbering (for example "lowest level becomes
   1"): that would penalize an output that loses its title but keeps every section at its level,
   which the policy's wording does not.
6. **Applicability** is decided by the ground truth alone: the metric applies if the document has
   a heading with text (maintainer decision: otherwise the document is left out of the mean).
7. **`F1 = 2·matched / (|O| + |G|)`**, one division on integers, as for `text_f1` (ADR 0006).

### Readings of the policy, for the maintainer

- **A header or footer written as a heading.** Policy §2 lets headers and footers stand "anywhere
  (top, bottom, or a marked block)" and says they are "not part of the heading sequence". An
  engine may mark such a block with heading syntax. *Applied:* an output heading whose text is a
  header or footer text of the document (a whole region, or one of its paragraphs), and not the
  text of any ground-truth heading, is left out of the heading sequence: it is neither a match nor
  an added heading. *Alternative:* count it as an added heading, which makes repeating a header
  on every page costly in `heading_f1` although policy §2 says the repetition "counts once".
  *Recommendation:* keep the applied reading.
- **Footnote markers in headings.** The marker is "optional and neither rewarded nor penalized"
  (policy §2), and markup alone cannot tell a marker from content (ADR 0006). A heading that
  contains marker-shaped elements is compared in every reading (each element set apart or kept in
  place, all combinations up to six elements). In a document without footnotes there is no marker
  such an element could be, so only the reading that keeps everything is open. *Consequence:* an
  engine that types a marker as plain text into a heading ("Aufbau1") loses that heading, as it
  loses a token in `text_f1`.
- **Title style.** When a document uses the word processor's *Title* style
  (`render.title_style`), the tree still says: title at level 1, sections at level 2. An engine
  that renders the title and the sections at the same level is "inconsistent" in the sense of
  policy §3 and loses either the title or the sections. That is the policy as written; it is noted
  here because converters commonly do this.

## Matching several readings

With several readings per output heading and several ground-truth headings of the same text and
level, "how many headings match" is a maximum bipartite matching with capacities
(`matching.py`, augmenting paths, checked against exhaustive search). For headings without
marker-shaped elements it reduces to counting.

## Validation

- Unit tests state the definition case by case; property tests show that scores stay in [0, 1],
  that the reference itself scores 1.0 at every shift that fits into levels 1 to 6, that deleting
  an output heading never raises recall and that adding a heading the document lacks never raises
  precision.
- Tree-level property tests (`test_metric_properties.py`): a tree's own reference rendering
  scores exactly 1.0 over hostile trees; a uniform shift of all heading levels changes nothing.
- Fixtures: the implementer's files cover perfect output, sanctioned alternatives and the
  known-bad list of SPEC §3.6 with hand-derived bounds; an independent reviewer's files are
  required as well (SPEC §3.6, "Fixture authorship").

## Known limits

- No partial credit for heading text (see 3).
- Order and nesting of headings are not scored; reading order is out of scope for slice 1.
- A heading whose text equals a header or footer text and is also a ground-truth heading counts
  as a heading every time it appears.
