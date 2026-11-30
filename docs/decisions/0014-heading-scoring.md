# 0014 — Heading view and `heading_f1`

- **Status:** accepted for M1, revised after the independent review of scorer 1.0.0 (now 1.1.0).
  Items marked **for the maintainer** read the representation policy where it leaves room
  (CLAUDE.md: ask-first); they are applied provisionally by the maintainer's decision of
  2026-11-30 to keep going, and can be overruled.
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
  (top, bottom, or a marked block)", says each "counts once, even if the engine repeats it", and
  that they are "not part of the heading sequence". An engine may mark such a block with heading
  syntax. *Applied (1.1.0):* an output heading whose text is a header or footer text of the
  document (a whole region, or one of its paragraphs) is *optional*: it is paired with a
  ground-truth heading if it can be, and otherwise left out of the count. So a running title (a
  header that repeats the document's title) written as a heading on every page costs nothing: one
  copy is the title, the others are the header. (1.0.0 left such a heading out only if its text
  was not also a heading text; the reviewer showed that this made the common running title cost
  precision.) *Alternative:* count every such heading as added. *Recommendation:* keep.
- **A heading that holds only a marker.** A ground-truth heading consisting of a footnote
  reference alone has no text and is not a heading to find. *Applied (1.1.0):* in a document with
  footnotes, an output heading that holds nothing but marker-shaped elements is optional in the
  same way, so rendering the marker is "neither rewarded nor penalized". (1.0.0 counted it as an
  added heading: the reviewer's fixture and the adversarial review both found this.)
- **Footnote markers in headings.** The marker is optional, and markup alone cannot tell a marker
  from content (ADR 0006). Each marker-shaped element of a heading is decided on its own: the
  heading matches if some choice gives exactly the ground truth's text. In a document without
  footnotes there is no marker such an element could be, so its text is content. *Consequence:*
  an engine that types a marker as ordinary text into a heading ("Aufbau1") loses that heading,
  as it loses a token in `text_f1`.
  *Not budgeted:* `text_f1` lets a document with n footnotes carry 3·n marker elements for free
  and counts the rest; `heading_f1` and the table metrics have no such budget, so one footnote in
  a document makes every marker-shaped element in every heading optional. *Alternative:* share
  one budget across the views. *Recommendation:* leave it; a budget across views needs positions.
- **Footnote text placed inline** (policy §2: "Inline placement of the footnote text is also
  accepted"). *Applied (1.1.0):* a ground-truth heading that holds a footnote reference also
  accepts its own text with that note's text placed at the reference. The reviewers split on
  this (one recommended to wait); it is applied because the policy sanctions the placement and
  requires sanctioned representations to score the same. No delimiters are accepted around the
  note: "Methodik (Online erhoben.)" has two tokens the document does not have.
- **Title style.** When a document uses the word processor's *Title* style
  (`render.title_style`), the tree still says: title at level 1, sections at level 2. An engine
  that renders the title and the sections at the same level, or the title not as a heading at
  all, loses headings. That is the policy as written; it is noted here because converters
  commonly do this (the first M1 run shows both behaviours).

## Matching

With several readings per output heading, several accepted texts per ground-truth heading and
several ground-truth headings of the same text and level, "how many headings match" is a maximum
bipartite matching with capacities (`matching.py`, augmenting paths, checked against exhaustive
search). For headings without marker-shaped elements it reduces to counting. The headings that
are not optional are placed first, which keeps every one of them that can be paired in the final
matching; the count of output headings is those plus the optional ones that are paired.

Whether a heading's text can be read as a given token sequence is decided without listing its
readings (`pieces.UnitText.matches`): each word's readings are tried against the positions of
the target that the words before it can reach. (1.0.0 listed all readings up to six
marker-shaped elements and only two beyond; a heading with seven then failed to match its own
reference rendering.)

A heading element inside another heading is part of that heading's text and not a heading of its
own. HTML does not let headings nest, and counting each level made a hostile output cost time
proportional to depth times text.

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

## Independent review

A reviewer who had not written the scorer derived 52 cases by hand (11 `reviewer-*.yaml` files);
100 of 103 expectations agreed with scorer 1.0.0. Of the three that did not, one was a defect
(the marker-only heading) and two were readings the reviewer argued against (the running title,
superscript digits as markers); all three are resolved in 1.1.0 as the reviewer recommended. An
adversarial reviewer reported 11 findings, each checked by a third agent: 7 confirmed (four
about cost on hostile input, the marker-only heading, a header-text reading hiding a match, the
seven-marker heading), 4 questions for the maintainer. All confirmed findings are fixed and have
regression tests.

## Known limits

- No partial credit for heading text (see 3).
- Order and nesting of headings are not scored; reading order is out of scope for slice 1.
- A body paragraph whose text equals a header or footer text, promoted to a heading, is not
  counted as an added heading.
- A word with more than six marker-shaped elements is tried only with all of them set apart or
  all of them kept.
