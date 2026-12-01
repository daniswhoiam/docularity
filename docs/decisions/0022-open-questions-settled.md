# 0022 — The open questions of M0 to M2, settled against field practice

- **Status:** accepted by the maintainer on 2026-12-01
- **Date:** 2026-12-01
- **Supersedes:** the provisional answers in `docs/checkpoints/M1.md` §6 and `docs/checkpoints/M2.md` §6
- **Changes:** `docs/representation-policy.md` 0.1 → 0.2, `SPEC.md` v0.1 → v0.2, `ROADMAP.md` S1 and S1.5

## Context

When M1 and M2 stopped on 2026-11-30, about fifty questions were open, each applied provisionally
with a recommended option. Before development continues, the maintainer went through the
important ones. They also asked that every decision be checked against established practice in
the field first (VISION.md, principle 4: adopt standards, invent only for real gaps, document every
deviation).

Three independent research passes compared each decision with published practice. They used
papers, official documentation and benchmark READMEs only. No other harness's code was read
(CLAUDE.md). The sources are listed at the end, and the verdicts appear in the tables below.

## Decisions

### A. Representation policy (0.2)

| # | Question | Decision | Field practice | Verdict |
|---|---|---|---|---|
| A1 | Policy §3, heading levels (was PROPOSED) | **Confirmed:** relative levels, one global offset | No benchmark scores absolute levels. READoc scores a heading tree, which a consistent offset leaves unchanged; OmniDocBench and olmOCR-Bench have no level metric. | Aligned. A tree-based score would also tolerate a local skip (H1→H3); a single global offset does not. |
| A2 | Policy §4.1, merged cells (was PROPOSED) | **Confirmed:** three forms (spans, anchor-only, duplicated); a covered cell holding a different value is an error | GriTS and RD-TableBench expand a span by repeating its value in every covered cell, so spans and the duplicated form are equivalent there. Only Hassan (2010) gives credit for the anchor-only form; standard TEDS and GriTS-Con penalize it. | Spans and duplicated form: aligned. Anchor-only: **a deviation**, defended by policy §1 (the value appears once, and nothing visible is missing). |
| A3 | Q45, a horizontal merge written as one cell with the covered cells left out | Remains an error | TEDS, GriTS and ICDAR 2013 all count it as an error | Aligned |
| A4 | Q17, list labels an engine types into the item text | **Free at the start of a list item** (bullets, numbers, letters, roman numerals, multi-level numbers such as `1.1.`); the label shape is versioned in code | olmOCR-Bench ignores Markdown syntax. OmniParseBench (a vendor benchmark) keeps typed numbers as content. | No convention. Consistent with our ground truth, which holds no list numbers, so numbers are neither rewarded nor penalized. Deviates from OmniParseBench. |
| A5 | Headers, footers and footnotes (replaces the provisional answer to Q53) | **Still required, but scored separately.** `text_f1` scores the body only. New metrics `region_recall` (each distinct header and footer text, once) and `footnote_recall`. Output text that accounts for a header, footer or footnote is neither rewarded nor penalized in `text_f1`. | OmniDocBench leaves page headers, footers and footnotes out of every metric (paper §4.2). olmOCR-Bench *penalizes* header and footer text in the output (753 absence tests). Docling's documented Markdown export omits them. | **A deviation**, defended for DOCX, where headers, footers and footnotes are authored content. Separating them keeps `text_f1` comparable with the field and still shows what each engine drops. |
| A6 | Q53, a header whose text equals the title | **Both count:** the title in `heading_f1` and `text_f1`, the header in `region_recall`. One output occurrence does not serve both. | No precedent | No convention. The maintainer noted the trade-off between fidelity and usability and chose fidelity for now. |
| A7 | Policy §5, dashes | Map every hyphen and dash variant (U+2010 to U+2015) and the minus sign (U+2212) to `-` | olmOCR maps all hyphen variants; OmniParseBench also maps the minus sign | Aligned (previously only en and em dash) |
| A8 | Policy §5, invisible characters (supersedes Q11) | **Remove Unicode default-ignorable code points on both sides** (soft hyphen, zero-width space and the like) | OmniParseBench strips them; olmOCR does not say | Aligned with the only documented convention, and with policy §1: what nobody can see cannot be an error |

Kept as they are, with the field check recorded: case-sensitive comparison (aligned with olmOCR;
OmniParseBench folds case), formatting not scored (aligned), and the footnote reference marker
being free (aligned with OmniParseBench).

### B. Scoring

| # | Question | Decision | Field practice | Verdict |
|---|---|---|---|---|
| B1 | Name of our TEDS | **Rename `teds` → `teds_policy` now, and keep it.** In S1.5, `teds` and `teds_s` arrive exactly as the paper defines them, as a mean per table. | Ours drops `thead`/`tbody`, which makes it what the GriTS paper calls TEDS-Con. It also compares tokens rather than characters, accepts the policy's merged-cell forms, and averages over max(reference tables, output tables). | Avoids one name meaning two numbers (VISION, principle 3). Metrics stay selectable per run in `run.yaml`. |
| B2 | `table_cell_f1` compares fixed positions | **Kept for S1** as the strict variant SPEC §3.5 defines. **GriTS-Con and GriTS-Top are added in S1.5**, implemented from the paper. | GriTS aligns rows and columns, gives partial text credit, and explicitly rejects comparison at fixed positions | A documented deviation for S1; the field standard arrives in S1.5 |
| B3 | Q23, table pairs with nothing in common | **Left unpaired when they share no content:** the reference table counts as missed and the output table as extra | OmniDocBench and ICDAR-style matching pair only above a threshold | Aligned in spirit, with the smallest threshold, so there is no tuning knob |
| B4 | Q24, output the scorers cannot process within their limits | **A new status, `unscorable`, scored 0, with its own rate column.** The limits are published in the adapter contract, alongside the cap on result size, so exceeding them is a property of the engine's output. | Inspect leaves scorer errors out of metrics and counts them; nobody charges them to the model | A deviation, defended only because the limits are part of the contract (SPEC §3.3) |
| B5 | Q59, a sanctioned repetition whose text holds a marker (blocks scorers 1.2.0) | **Option (a):** before the remaining words are read, find whole occurrences of every repeatable text on all readings of the output, and read each surplus occurrence the way that spells it | Internal | Build it, have it reviewed, then merge `m1-scorer-rework-2` |
| B6 | Q58, a marker-shaped element inside another | **Option (c):** set the outer element apart as a whole or keep it; if it is kept, judge its inner elements on their own | Internal | — |
| B7 | Q60, Q61, Q62 | As recommended: a table holding only markers is no table; visibility follows the HTML rendering rules; the remaining costs are accepted for slice 1 | — | — |

### C. Corpus, engines and reproducibility

| # | Question | Decision | Field practice | Verdict |
|---|---|---|---|---|
| C1 | Second DOCX producer (replaces the answer to Q14) | **LibreOffice is added in S1.** Every ground-truth tree is rendered by both producers: 200 trees, 400 documents, each tagged by producer | Not researched | Pairing isolates the producer effect exactly |
| C2 | Q39, third engine | **Tika 4.2.0 with its default Markdown output** | OmniDocBench and olmOCR-Bench use defaults; olmOCR also selects a tool's documented output mode | Aligned |
| C3 | Q16, adapter images | **Builds made reproducible now:** `SOURCE_DATE_EPOCH`, no timestamped attestation, pinned base images, OCI license annotations. **Before any result is shared:** a license review, then images pushed to a registry and pinned by its digest. Until then, reports state that pins are local. | Publish and pin registry digests; reproducible builds as a second line of defense. Docker's default provenance attestation carries build timestamps. Redistributing images that include model weights needs a license check. | Aligned by launch; local pins are disclosed until then |
| C4 | The golden run (ROADMAP S1 exit) | **Small files in git, outputs outside.** `run.yaml`, `run.json`, receipt, attempts, evidence, scores, report and `verify.json` go under `golden/`. Engine outputs go in one archive (a release asset) pinned by its sha256, so re-scoring can be checked. | inspect_evals commits report and log headers; HELM and Every Eval Ever keep per-instance outputs in an external store; Git LFS is not the norm | Aligned |
| C5 | Q35, how the run spec is read | **Strict** (previously lenient) | No convention; lenient parsing lets two spec hashes describe the same run | Changed |

### D. Additions from the research, taken into S1

1. **An oracle ceiling row.** The reference rendering of every ground truth must score 1.0 on
   every metric that applies, shown in the report next to the baselines (BetterBench asks for floors
   and ceilings; Harbor requires an oracle at 100 %). The adapter contract hands an adapter only
   the DOCX, so the S1 remainder spec decides whether the oracle is an adapter or a scorer row.
2. **No retries, stated.** The adapter contract says docularity never retries an attempt. An
   infrastructure failure is fixed and the attempt re-run (ADR 0004), never retried silently.
   This follows OmniParseBench's finding that a second chance for one system is unfair.
3. **A per-instance log format.** Attempts and scores are mapped onto Every Eval Ever's per-sample
   JSONL now, so that the S2 export is a mapping and not a redesign.

Not taken into S1, and recorded for later: a power statement (minimum detectable difference per
category and overall, as in Miller 2024) with score correlations between engines, a canary for
contamination, a policy on multiple comparisons, and versioning for comparability (the `N-X`
scheme of inspect_evals).

### E. Everything else

Every other question in `docs/checkpoints/M1.md` and `M2.md` is accepted as applied: Q6 to Q10,
Q12, Q15, Q18 to Q22, Q25 to Q34, Q36, Q40 to Q44, Q46 to Q52 and Q54 to Q57. Q11 is replaced by
A8, Q14 by C1, Q35 by C5 and Q53 by A5 and A6. The research covered several of them:

- **Defensible deviations:**
  - Q2, blank rows and columns ignored. This matches the ICDAR 2013 adjacency metric, but not TEDS or GriTS; standard TEDS in S1.5 must keep them.
  - Q4, heading order ignored. Reading order becomes its own metric later.
  - Q15, `verify` fails on a dirty tree. This is stricter than Inspect, which records the flag.
- **Aligned:**
  - Q1, header rows. Matches GriTS; `teds_policy` matches TEDS-Con.
  - Q22, the order of tables. Matches OmniDocBench.
  - Q36, the bootstrap. Percentile intervals, paired, over documents, with a fixed seed.
  - Q37 and Q40, engine defaults and the documented output mode.
- **No convention:**
  - Q6, how `teds_policy` averages over several tables. S1.5's standard `teds` reports the per-table mean beside it.
  - Q8, whether symbols are token boundaries.
  - Q9, the exit code.
  - Q25, the size limit, now covered by B4.
  - Q50, V11's sample. With 5 sampled documents, nondeterminism that affects 10 % of documents is caught about 41 % of the time; the full mode should come before runs are shared.

Q12 needs the maintainer: copy `docs/agents/*.md` to `.claude/agents/`, which the agent cannot
write.

ROADMAP §5 (the order of S3 and S4, an earlier S5, how Every Eval Ever fits, hosting results) is
taken up when the S2 spec is written.

## Consequences

- **Scorer and policy versions:**
  - `text_f1` changes its definition (body only, the new normalization, typed list labels), so its version and the tokenizer's version are bumped.
  - `teds_policy` replaces `teds`.
  - `region_recall` and `footnote_recall` are new and need fixtures written by the implementer and by an independent reviewer (CLAUDE.md).
- **Baseline bounds** for the two new metrics are not set yet. Under SPEC §3.7, `empty` stays at ≤ 0.01 on every metric; `raw-text`'s bounds on the new metrics are an ask-first question for the S1 remainder spec.
- **The corpus** grows to 400 documents, the generator needs a pinned LibreOffice container, and the corpus hash is pinned only after the ADR 0021 findings are repaired.
- **SPEC §3.3** gains the status `unscorable`, the published limits on output, and the statement that there are no retries.
- **Order of the remaining S1 work:**
  1. Write the S1 remainder spec (ROADMAP: spec first).
  2. Apply the policy 0.2 and naming changes to the scorers, together with B5, B6 and A4.
  3. Repair the corpus and add the second producer.
  4. Add the new metrics and the oracle.
  5. Make the image builds reproducible.
  6. Make the M2 run and the golden run.
  7. Run the integrity audit.

## Sources

Papers, documentation and READMEs only, read on 2026-12-01:

- OmniDocBench: paper https://arxiv.org/abs/2412.07626 (§4, §4.2) and README https://github.com/opendatalab/OmniDocBench
- olmOCR and olmOCR-Bench: https://arxiv.org/abs/2502.18443 and https://arxiv.org/abs/2510.19817, and the bench README at https://github.com/allenai/olmocr/blob/main/olmocr/bench/README.md
- READoc: https://arxiv.org/abs/2409.05137
- OmniParseBench, vendor-built, given less weight: https://github.com/datalab-to/omni_parse_bench (README, `docs/design.md`, `docs/scoring/internals.md`)
- Docling, supported formats and export: https://docling-project.github.io/docling/usage/supported_formats/
- TEDS: Zhong et al., ECCV 2020, https://arxiv.org/abs/1911.10683 (§III, §V). ICDAR 2021 restatement: https://arxiv.org/abs/2106.14616
- TEDS-S as used by TFLOP: https://arxiv.org/abs/2501.11800
- GriTS: Smock et al., https://arxiv.org/abs/2203.12555 (§2 to §4)
- RD-TableBench: https://github.com/reductoai/RD-TableBench
- Hassan, PRIP-TR-125 (2010): https://www.prip.tuwien.ac.at/pripfiles/trs/tr125.pdf
- Miller, "Adding Error Bars to Evals": https://arxiv.org/abs/2411.00640
- BetterBench: Reuel et al., NeurIPS 2024
- Inspect, on setting limits, the scoring policy, error handling and the log reference: https://inspect.aisi.org.uk/
- Every Eval Ever: https://github.com/evaleval/every_eval_ever
- Harbor's guide to adapters and parity: https://github.com/harbor-framework/harbor
- Docker on attestations and SLSA provenance: https://docs.docker.com/build/metadata/attestations/
- BuildKit on reproducible builds: https://github.com/moby/buildkit/blob/master/docs/build-repro.md
- GitHub on large files: https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github

Uncertain points the research flagged:

- whether OmniParseBench requires header text;
- whether READoc's vocabulary F1 counts a set or a multiset;
- OmniDocBench's normalization and its aggregation of TEDS, which are documented only in code and were not read.
