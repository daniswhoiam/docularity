# 0001 — Tooling and dependencies

- **Status:** accepted (M0)
- **Date:** 2026-11-30

## Context

SPEC §4 fixes the stack: Python ≥ 3.12 managed with `uv`, `typer`, `pydantic` v2, `pytest` +
`hypothesis`, `ruff`, `pyright` strict, `python-docx`. Core dependencies must be MIT, BSD or
Apache-2.0 compatible. CLAUDE.md asks for first-principles code and forbids porting from other
benchmark harnesses.

## Decision

Core runtime dependencies, all permissive:

| Package | Licence | Used for |
|---|---|---|
| typer | MIT | CLI |
| pydantic | MIT | every model and schema |
| python-docx (with lxml, BSD) | MIT | rendering trees to DOCX |
| pyyaml | MIT | `run.yaml`, `adapter.yaml`, scorer fixtures |
| jsonschema | MIT | validating ground truth against the published schema |
| markdown-it-py, mdit-py-plugins | MIT | parsing engine output as CommonMark + GFM tables, strikethrough, footnotes |
| html5lib (with six MIT, webencodings BSD) | MIT | parsing the rendered output with the HTML5 tree-construction algorithm |

Development only: pytest (MIT), hypothesis (MPL-2.0), ruff (MIT), pyright (MIT), type stubs.

- **hypothesis is MPL-2.0.** SPEC §4 names it, it is a test-time dependency only, and nothing of it
  is redistributed. Recorded here because it is the one non-permissive licence in the tree.
- **No numpy or scipy.** The Hungarian algorithm, tree edit distance and the bootstrap are small
  and are written here. Sums go through `math.fsum`, so aggregates do not depend on a BLAS, on
  SIMD width or on summation order.
- **The Docker CLI is driven through `subprocess`,** not the Docker SDK: one fewer dependency, and
  the exact command lines are visible in the code and in tests.
- **pydantic models are the single source of truth for schemas.** `schemas/*.json` is generated
  from them (`python -m docularity.schemas`) and a test fails on drift.

## Alternatives considered

- *A regex-based Markdown stripper.* Rejected: policy §5 step 1 ("strip Markdown and HTML syntax")
  cannot be done faithfully without parsing. See ADR 0006.
- *lxml's HTML parser* for the rendered output. Already installed, but libxml2's recovery rules are
  its own; html5lib implements the HTML5 specification, which defines a tree for every input.
- *numpy for the bootstrap.* Faster, but `Generator` streams are not guaranteed stable across
  numpy versions, and byte-identical reports matter more than speed here.
