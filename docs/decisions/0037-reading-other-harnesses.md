# 0037 — Other harnesses' code may be read, and is not copied

- **Status:** accepted (2026-12-05), decided by the maintainer
- **Date:** 2026-12-05
- **Changes:** the first ground rule of `CLAUDE.md`; `docs/agents/scorer-reviewer.md` and
  `docs/agents/adapter-builder.md`; the rule `process-first-principles` in `docs/rules.yaml`
- **Builds on:** ADR 0001 (which recorded the earlier rule)

## Context

The working agreement began with "Build from first principles. Do not read, port or adapt code
from other document benchmark harnesses". Through slice 1 every decision was checked against
papers, official documentation and READMEs only, and each decision record says that no harness
code was read.

Slice S1.5 adds the field's own metrics. Its research (`docs/slices/s1.5.md`, §9) found that
the papers do not settle them: what TEDS-S drops, how GriTS-Con normalizes its text similarity,
the cost of a gap in GriTS's alignment, the divisor of the cell distance in TEDS, and the unit
and divisor of OmniDocBench's edit distance are stated only in the official code. Question
S15-Q1 offered ways around the rule, the recommended one being to run the official code as a
black box and infer its behaviour from probes. The S2 plan has questions that are open for the
same reason.

## Decision

The maintainer, 2026-12-05: "I would remove the ground rule forbiding to look into other
harnesses' code. In the beginning I just wanted to avoid us copying patterns."

The rule now reads:

> **Build our own; read others to learn, not to copy.** You may read published papers, official
> docs and the source code of other benchmark harnesses and metric implementations, to learn
> metric definitions, protocols and behaviour. Do not copy, port or adapt their code, and do not
> take over their architecture. Cite everything you read, with repository and commit, in
> `docs/decisions/`.

## What stays

- **Docularity's implementations are its own.** No code is copied or ported. Reading obliges
  nothing; ported code would carry its licence terms into an MIT project.
- **The design is ours.** The architecture, the integrity checks and the representation policy
  are not taken from another harness. This was the purpose of the first rule.
- **An adapter's configuration comes from the engine's usage documentation only**
  (`docs/agents/adapter-builder.md`). A setting taken from a benchmark harness, the vendor's
  own included, would tune an engine beyond its documented default, which the working
  agreement forbids for a different reason: neutrality.
- **A scorer reviewer's expected values are derived by hand**, as before.
- **Earlier records stay as written.** Their statements that no harness code was read are true
  of the work they describe.

## What changes in practice

- A point that only the official code settles is read there and cited with repository and
  commit, in the decision record of the metric.
- S15-Q1 is settled by this: the open points of TEDS, TEDS-S and GriTS are read in the
  official implementations; docularity's implementations are written by us; their values are
  compared with values the official code gives for a fixed set of table pairs.
- Field-practice checks may cite what an evaluator does, not only what its paper says.

## Alternatives

- **Keep the rule and probe the official code as a black box** (S15-Q1 (a)): slower, and a
  probe can miss a case that reading shows at once.
- **An exception for metric reference implementations only** (S15-Q1 (d)): leaves the same
  problem for benchmark evaluators in S2.
- **Depend on the official code** (S15-Q1 (b)): docularity would have no implementation of its
  own for corpora without an official evaluator.

## Field practice

Reading a reference implementation to reproduce a metric is the norm: GTE "modified the
original evaluation script" (arXiv 2005.00589), and PubTabNet's maintainers answer definition
questions by pointing at their code's options (issue #22 of github.com/ibm-aur-nlp/PubTabNet).
