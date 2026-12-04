# docularity — Vision

> **Benchmark any document-processing engine on your documents or on any benchmark, with built-in quality assurance and standardization.**

## Why this exists

Choosing a document-processing engine (a parser, OCR system, extraction API or VLM pipeline) means trusting benchmark numbers. Today those numbers are hard to trust:

- **Vendors benchmark themselves.** An audit of 33 commercial vendor benchmarks found the publisher ranked #1 on 29. That doesn't take fraud. The usual causes are corpus selection, metric choice, tuned-vs-default configurations, failures left out of denominators, mixed run dates and tiny samples.
- **Public benchmarks are saturated, narrow or brittle.** They mostly cover PDFs and images. Scores depend on representation conventions (Markdown style, reading order, table encoding) as much as on extraction quality. Ground truth contains errors.
- **Results don't travel.** Different harnesses produce different numbers for nominally the same evaluation, and they record metadata inconsistently. Most benchmarks report no statistical significance, and their results are hard to replicate.
- **Your own documents are rarely tested.** The question that matters is "which engine is best *on my documents*?" Answering it rigorously currently means building a bespoke harness every time.

docularity is the neutral instrument for answering that question, and for running existing benchmarks faithfully.

## The three promises

### 1. Any engine
Every engine, open source or commercial, local or remote, the maintainers' own included, runs through the same versioned adapter contract. Adding an engine means writing an adapter, never changing the core. Adapters are pinned, isolated and conformance-tested, and engine maintainers can own their own adapter.

### 2. Your documents, or any benchmark
- **Your documents:** bring a private corpus that never leaves your machine. Build ground truth with an annotation workflow that has quality control built in (double annotation, a step that resolves disagreements, agreement statistics, and automatic flags for suspected ground-truth errors).
- **Generated corpora:** source-traceable documents rendered from known content, so the ground truth is exact by construction.
- **Any benchmark:** import established benchmarks (OmniDocBench, olmOCR-Bench and others) and run them **exactly according to their official protocol**, proven by parity experiments against the original evaluation code.

### 3. Built-in quality assurance and standardization
- **Integrity rules are code.** `docularity verify` checks every run: completeness, failures counted, pinned versions, isolation, ground-truth provenance, scorer correctness, neutrality. Every check has a test that proves it fires.
- **Statistics by default.** Confidence intervals, paired comparisons and failure rates in every report.
- **Field standards, not invented ones.** Croissant metadata for corpora, Every Eval Ever records for results, official metrics for imported benchmarks, and standard metrics (NED, TEDS, TEDS-S) alongside docularity's own.
- **Receipts.** Every result can be traced back to exactly what produced it, and reproduced from that record.

## Principles

1. **Neutral by construction.** No engine is special-cased in the core. Governance is open, and engine maintainers can review and own their adapters.
2. **Every attempt counts.** Crashes, timeouts and refusals stay in the denominator and are reported.
3. **Faithful before clever.** Imported benchmarks are run exactly as their authors defined them. docularity's own views (policy-tolerant rescoring, ground-truth error flags, confidence intervals) are added alongside, clearly labeled, and never replace or blend into official numbers.
4. **Adopt standards; invent only for real gaps.** Where docularity deviates from a field convention, it documents why.
5. **Full disclosure.** All engines, all metrics, all failures, the configs used and known limitations. No composite "winner" headlines.
6. **Reproducible from receipts.** The same inputs give the same attempts and a byte-identical report.

## Who it's for

- **Teams choosing an engine.** They want a defensible answer on their own documents, not a vendor's marketing chart.
- **Engine builders.** They want regression testing and honest comparison against alternatives in CI, and a credible way to publish results.
- **Benchmark authors and researchers.** They want a harness that runs their benchmark faithfully across many engines and exports results in standard formats.

## What docularity is not

- **Not a leaderboard operator.** It produces evidence. Anyone can host results, but docularity itself doesn't crown winners.
- **Not a new metric zoo.** It prefers established metrics and adds its own only where conventions fail, such as tolerating valid alternative representations.
- **Not a vendor's marketing tool.** Its credibility depends on the fact that its rules bind the people who run it, including its maintainers.

## What success looks like

- A team can answer "which engine is best for *our* documents, at what cost and with what failure rate?" in days, with a report they can defend.
- Engine maintainers contribute and own their adapters, because the harness treats them fairly.
- Imported benchmark results match their official numbers, and docularity runs get cited in papers.
- Its result records flow into shared eval repositories next to results from Inspect, HELM and lm-eval-harness.
