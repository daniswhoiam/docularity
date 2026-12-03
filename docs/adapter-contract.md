# The adapter contract: output limits, statuses and retries

SPEC §3.3 defines the adapter contract: how the harness invokes an adapter's image and what
`result.json` holds (`schemas/result.v1.json`). The README's "Adding an engine" shows how to
write an adapter. This page states the parts of the contract an adapter author cannot read
off the schema: the limits within which an output is read and scored, every status an
attempt can end with, and that nothing is ever retried.

## Output limits

An output is read and scored within fixed limits on its size, on how deep its structure
nests and on how large its tables are. They are part of the contract (ADR 0022, decision
B4), so exceeding one is a property of the output, which anyone can check, and never a
surprise of the scorers. They are defined once, in `src/docularity/adapters/limits.py`, which
carries a version. Every scoring receipt records that version (`output_limits` among the
component versions), and a change to any value is a new version.

Output limits, version 1 (`src/docularity/adapters/limits.py`):

| Limit | Value | What is measured | Exceeding it makes the attempt |
|---|---|---|---|
| `MAX_RESULT_BYTES` | 67,108,864 | size of `result.json`, in bytes | `malformed` |
| `MAX_BLOCK_NESTING` | 200 | nesting depth of Markdown blocks (block quotes, list items, footnote definitions) | `unscorable` |
| `MAX_HTML_NESTING` | 512 | nesting depth of elements in the parsed document | `unscorable` |
| `MAX_NESTING_WORK` | 20,000,000 | parsing work on depth: the sum, over every token parsed, of the elements open at it | `unscorable` |
| `MAX_TABLE_NESTING` | 8 | tables nested inside the cells of other tables, in levels | `unscorable` |
| `MAX_GRID_POSITIONS` | 200,000 | size of one table, in grid positions after spans | `unscorable` |
| `MAX_TABLE_NODE_PAIRS` | 4,000,000 | size of a pair of tables `teds_policy` compares, as the product of their tree sizes | `unscorable` |

- `MAX_RESULT_BYTES` is applied by the runner when it reads `result.json`: a larger file is
  `malformed` (ADR 0004, rule 3).
- Every other limit is applied by `docularity score`. An output that is valid but exceeds one
  is `unscorable` as a whole: the attempt scores 0 on every metric that applies to its
  document, whichever limit it exceeded.
- `MAX_TABLE_NODE_PAIRS` is applied only in a run that computes `teds_policy`, and only to a
  pair of tables that differ; two equal tables are recognized at any size.
- The limits sit far above what a document converter writes. The values are those the scorers
  used before they were published (`scoring/grid.py`, `scoring/html_dom.py` and the
  `teds_policy` scorer), unchanged.
- A `colspan` above 1,000 or a `rowspan` above 65,534 is not refused: it is read as 1,000 or
  65,534, as the HTML table model caps them.

A test keeps this table equal to the module, and another requires every refusal of the
scorers to stand at one of these limits.
