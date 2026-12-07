# The adapter contract: output limits, statuses and retries

SPEC §3.3 defines the adapter contract: how the harness invokes an adapter's image and what
`result.json` holds (`schemas/result.v1.json`). The README's "Adding an engine" shows how to
write an adapter. This page states the parts of the contract an adapter author cannot read
off the schema: the limits within which an output is read and scored, every status an
attempt can end with, that nothing is ever retried, and that a run starts only when each
pinned image was built from its adapter's current files.

## Output limits

An output is read and scored within fixed limits on its size, on how deep its structure
nests and on how large its tables are. They are part of the contract (ADR 0022, decision
B4), so exceeding one is a property of the output, which anyone can check, and never a
surprise of the scorers. They are defined once, in `src/docularity/adapters/limits.py`, which
carries a version. Every scoring receipt records that version (`output_limits` among the
component versions), and a change to any value, or to what a limit covers, is a new version.

Output limits, version 2 (`src/docularity/adapters/limits.py`):

| Limit | Value | What is measured | Exceeding it makes the attempt |
|---|---|---|---|
| `MAX_RESULT_BYTES` | 67,108,864 | size of `result.json`, in bytes | `malformed` |
| `MAX_BLOCK_NESTING` | 200 | nesting depth of Markdown blocks (block quotes, list items, footnote definitions) | `unscorable` |
| `MAX_HTML_NESTING` | 512 | nesting depth of elements in the parsed document | `unscorable` |
| `MAX_NESTING_WORK` | 20,000,000 | parsing work on depth: the sum, over every token parsed, of the elements open at it | `unscorable` |
| `MAX_TABLE_NESTING` | 8 | tables nested inside the cells of other tables, in levels | `unscorable` |
| `MAX_GRID_POSITIONS` | 200,000 | size of one table, in grid positions after spans | `unscorable` |
| `MAX_TABLE_NODE_PAIRS` | 4,000,000 | size of a pair of tables that differ, as the product of their sizes: tree nodes for `teds_policy`, `teds` and `teds_s`, grid positions for `grits_con` and `grits_top` | `unscorable` |

- `MAX_RESULT_BYTES` is applied by the runner when it reads `result.json`: a larger file is
  `malformed` (ADR 0004, rule 3).
- Every other limit is applied by `docularity score`. An output that is valid but exceeds one
  is `unscorable` as a whole: the attempt scores the worst value of every metric that applies
  to its document (0, or 1 for a metric where lower is better; SPEC §3.5), whichever limit it
  exceeded.
- `MAX_TABLE_NODE_PAIRS` is applied only in a run that computes a metric that compares a
  pair of tables: `teds_policy`, `teds`, `teds_s`, `grits_con` or `grits_top` (the last four
  since version 2; S15-Q15). Each of them measures the pair in its own reading: the nodes of
  the two trees for the three TEDS metrics (the table, its rows and its cells), the positions
  of the two grids for the two GriTS metrics. A table of 280 rows and 6 columns has 1,961
  nodes and 1,680 positions.
- The pair limit applies only to a pair of tables that differ. Two tables that are the same
  in a metric's reading score 1 at any size: the same shape with no cost at any node (TEDS),
  or with similarity 1 at every position (GriTS).
- The values are fixed. No run can set a limit; a new value is a new version of the limits,
  for every run.
- The limits sit far above what a document converter writes for the generated corpus (its
  largest pair of tables is 189 by 189 positions). The pair limit is the one a real document
  can reach: a table longer than about 280 rows of 6 columns that an engine does not
  reproduce exactly. The values are those the scorers used before they were published
  (`scoring/grid.py`, `scoring/html_dom.py` and the `teds_policy` scorer), unchanged.
- A `colspan` above 1,000 or a `rowspan` above 65,534 is not refused: it is read as 1,000 or
  65,534, as the HTML table model caps them.

A test keeps this table equal to the module, and another requires every refusal of the
scorers to stand at one of these limits.

## Statuses

Every attempt ends with exactly one status, and every attempt counts.

| Status | Assigned by | When |
|---|---|---|
| `ok` | the adapter | it wrote an output |
| `error` | the adapter | the engine failed |
| `unsupported` | the adapter | the input format is not one it supports |
| `timeout` | the runner | the attempt ran past the run's timeout (60 s by default) |
| `malformed` | the runner | `result.json` is missing, invalid or larger than `MAX_RESULT_BYTES` |
| `unscorable` | `docularity score` | an `ok` output exceeds one of the other output limits |

- The runner writes the first five into the attempt log (`attempts.jsonl`). `unscorable` is
  written only into the score record (`scores.jsonl`); the attempt record keeps the `ok` the
  runner wrote.
- Every status except `ok` scores the worst value of every metric that applies to the
  document (0, or 1 for a metric where lower is better) and stays in every denominator (SPEC
  principle 2). For a metric that is averaged over ground-truth tables, it scores the worst
  value for each of the document's tables.
- The report shows two rates next to each other (S1 remainder spec, decision D8): the
  failure rate (attempts the runner recorded with any status but `ok`) and the unscorable
  rate. An `unscorable` attempt is not a failure of the run, and not a success either.
- Only a published limit makes an output `unscorable`. Anything else that goes wrong while
  scoring is a defect of docularity: scoring stops and names the attempt, and nothing is
  charged to the engine.

## No retries

docularity never retries an attempt (SPEC §3.3; ADR 0022, addition D2). Every engine gets
exactly one chance per document and repetition, the same for all.

- An attempt is identified by engine, config, document and repetition. The runner runs each
  identity once. Whatever the outcome (a crash, a timeout, garbage, a refusal), it is recorded
  as it is and not tried again, and running the same run spec on a finished run directory
  runs nothing.
- An infrastructure failure (the container runtime itself fails) is not an outcome of the
  engine. The runner records nothing for that attempt and stops (ADR 0004, rule 7). The
  failure is fixed, and the run is resumed by running `docularity run` again on the same run
  directory: an explicit re-run, which executes exactly the attempts that have no record.
- A finished attempt is never run again, also when an interruption kept its record from
  being written: the resumed run adopts it from its evidence (ADR 0004, rule 11).
- `docularity verify` converts a sample of documents again to check determinism (V11). That
  is a separate, explicit run outside the run directory; it never replaces a recorded
  outcome.

`tests/runner/test_no_retries.py` shows that no attempt identity runs twice except by an
explicit re-run.

## The pinned image is the adapter as it is

Every image `docularity adapter build` makes carries the label
`org.opencontainers.image.revision`: the git tree object name of exactly the adapter's build
inputs, that is its directory without `adapter.yaml`, `README.md`, `tests/` and hidden files
(ADR 0026). Before any attempt runs, `docularity run` computes that name from each adapter
directory as it is now and compares it with the label of the pinned image (question Q104).

- If they differ, an input was changed after the image was built (an edited entrypoint, a new
  file), and the pin names an image of other files. The run refuses to start, names the
  adapter and both revisions, and asks for `docularity adapter build <name>`.
- An image without the label cannot be shown to come from the adapter's files and is refused
  the same way.
- Editing `adapter.yaml`, the README or the tests changes nothing: they are not build inputs.
- `docularity adapter test <name>` reports the same condition as a failure of check C2 and does
  not run the other checks.
