# Scorer fixtures

Declared expectations the scorers must meet (SPEC 3.6). They are run by the test
suite (`tests/scoring/test_fixtures.py`) and by `docularity verify` (check V5).

## Format

One YAML file holds one ground-truth tree and any number of cases. A case is an
engine output plus inclusive `[min, max]` bounds on the scores it must get.

```yaml
schema_version: 1
author: implementer          # or: reviewer
description: What this document is and how many reference units it has.
tree:                        # a document tree, schemas/doctree.v1.json
  schema_version: "1"
  blocks:
    - type: paragraph
      inlines:
        - {type: text, text: "Hello world"}
cases:
  - id: perfect              # lower-case letters, digits and hyphens
    kind: perfect            # perfect | equivalence | known-bad
    policy: "5"              # the policy section the case exercises
    description: Why this output deserves these bounds.
    output: |
      Hello world
    expect:
      text_f1: {value: [1.0, 1.0], precision: [1.0, 1.0], recall: [1.0, 1.0]}
```

- `value` bounds are required; `precision` and `recall` bounds are optional.
- `{applicable: false}` states that a metric does not apply to the document.
- A case may state expectations for several metrics.

## Kinds

| Kind | Meaning | Bounds |
|---|---|---|
| `perfect` | A faithful output. | exactly the metric's best value: `[1.0, 1.0]`, or `[0.0, 0.0]` for `ned` |
| `equivalence` | Another representation the policy sanctions. "Equally correct" means it scores the same as perfect. | exactly the best value |
| `known-bad` | A defective output: something missing, added, duplicated, shuffled or empty. | at least one metric declared strictly away from its best value: below 1.0, or above 0.0 for `ned` |

**Each metric's best value** is what the scorer registry states (question S15-Q4): 1.0 where
higher is better, and 0.0 for `ned`, the one metric where lower is better. For the four metrics
that are scored per reference table (`teds`, `teds_s`, `grits_con`, `grits_top`) a case's
`value` is the document's mean over its reference tables.

**A form the policy sanctions is an equivalence only for the metrics that accept it.** The
field-standard metrics accept none of the policy's alternative forms except a footnote marker
in a table cell: a merged cell written without spans is an equivalence for `table_cell_f1` and a
known-bad case for `teds` and `grits_top`.

A defect often leaves other metrics untouched: a heading written as a bold
paragraph is missing from `heading_f1`, and all its text is still there for
`text_f1`. A known-bad case can state that by expecting exactly the best value for
those metrics. Every bound is either strictly away from the best value or exactly it.
A case counts as a known-bad fixture only for the metrics it bounds away from their best
value, and no case counts for a metric that does not apply to its document.

For known-bad cases, derive the bounds from the metric's definition and say how
in the description (for example "19 of 38 tokens remain, F1 = 38/57"). Keep them
tight: a bound of `[0.0, 0.99]` proves nothing.

## Authorship

The agent that implements a scorer must not be the only author of its fixtures.
Files written by the implementer say `author: implementer`; files written by an
independent reviewer say `author: reviewer`. `verify` requires both, and all
three kinds, for every metric of a run.

## Writing outputs

`output` is exactly what an engine would put into `output.content`. Characters
that are invisible in an editor (no-break spaces, zero-width joiners) should be
written with escapes in a double-quoted YAML string, for example
`"12\u00a0%"`, so the fixture says what it means.
