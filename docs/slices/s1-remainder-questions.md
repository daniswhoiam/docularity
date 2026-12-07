# S1 remainder: questions for the maintainer

Every question raised while implementing `docs/slices/s1-remainder.md`, in one place, to be
gone through one by one. Numbering continues from the checkpoint notes (`docs/checkpoints/M1.md`
and `M2.md` end at Q62).

- **How to use it:** write the decision on the question's `Decision` line. A question is closed
  when that line is filled and the change, if any, is merged.
- **Kept up to date by** the orchestrating agent: a new question is added here when it is raised,
  not at the end of the slice.
- **Last updated:** 2026-12-04, during the maintainer's review of the S1 checkpoint, one question at a time: Q107 decided (all fifteen sentences applied, versions stay 0.2); Q130 decided (a), built in S1.5; Q131 decided (b), measured on real documents; Q115 decided (a) again, with the run's evidence, and returns in S1.5; no question open; the confirmations of the checkpoint's section 8b are settled, in their own table near the end of this log. **The S1 checkpoint is reviewed.** Before that, at the S1 checkpoint (`docs/checkpoints/S1.md`): the six questions kept "reviewed against the slice-1 run" were counted on the run, and Q115 goes back to the maintainer with what the run shows (note under Q115 to Q117). Open for the maintainer: Q107, Q130, Q131, and Q115 again. Earlier that day, for the checkpoint: the wording of Q107 is proposed, and Q130 (a rule index) and Q131 (when to revisit the allocation's design) are added, both open. Before that, the same day: the integrity audit (WP10) returned Q104 (d), Q114 and Q121 with evidence and added Q122 to Q126; Q122 decided (a), Q104 (d2), Q114 (b), Q121 (a), Q123 (c), Q124 (b) and Q127 (b) on 2026-12-04; open for the maintainer: Q107, at the checkpoint, where Q125, Q126, Q128 and Q129 (deferred or kept as today) are also put for confirmation. Before that, 2026-12-03: Decided, settled or deferred: Q63 to Q78, Q82, Q83, Q85, Q87 to Q104, Q108 to Q110. Q79, Q80, Q81, Q84 and Q86 are kept as today and reviewed against the slice-1 run. Q105 decided. Q111 to Q114 (WP3) and Q115 to Q117 (WP2 part one) added and handled under the deferral rule. Q118 and Q106 decided (b). Q119 to Q121 (WP5) added: Q119 decided (a) on 2026-12-04, Q120 settled by D4, Q121 deferred. Open: Q107, at the checkpoint. Before that, 2026-12-02: field practice added per question (my own checks for Q63 and
  Q64; a research agent's findings for the marker and table questions, marked as such and not
  yet verified by me). State of the work as of 2026-12-01: WP4a, WP4b and WP7 merged, WP6 built
  and waiting, WP1 through three review rounds and waiting on Q88.

## Overview

| # | From | Question | State | Blocks |
|---|---|---|---|---|
| Q63 | WP6 | What an adapter's build may see | **decided 2026-12-03: (a)** | — |
| Q64 | WP1 | 148 values score lower than with scorers 1.1.0 | **decided 2026-12-03: (a)** | — |
| Q65 | WP1 | Markers inside a sanctioned copy and the marker budget | **decided 2026-12-03: (b)**, built in WP2 | — |
| Q66 | baseline | Two version tests are red until the code implements 0.2 | **decided 2026-12-03: (b), applied** | — |
| Q67 | WP6 | The `source` label while there is no remote | **decided 2026-12-03: (a)** | — |
| Q68 | WP6 | Always building without the layer cache | **decided 2026-12-03: (a)** | — |
| Q69 | WP4b | The LibreOffice half of the corpus depends on the machine's architecture | **decided 2026-12-03: (a)** | — |
| Q70 | WP4b | LibreOffice headings carry outline numbering | **decided 2026-12-03: (a)** | — |
| Q71 | WP7 | Every Eval Ever: publisher and evaluator relationship | **deferred to the S2 spec, confirmed 2026-12-03** | — |
| Q72 | WP7 | Every Eval Ever: the engine's developer in the model id | **deferred to the S2 spec, confirmed 2026-12-03** | — |
| Q73 | WP7 | Every Eval Ever: baselines in the export | **deferred to the S2 spec, confirmed 2026-12-03** | — |
| Q74 | WP7 | Every Eval Ever: the corpus has no name | **deferred to the S2 spec, confirmed 2026-12-03** | — |
| Q75 | WP7 | Every Eval Ever: the oracle row | **deferred to the S2 spec, confirmed 2026-12-03** | — |
| Q76 | WP1 review | A long run of superscript digits is cut into marker-sized pieces | **decided 2026-12-03: (c)** | — |
| Q77 | WP1 review | A table of references only, written with the notes inline | **decided 2026-12-03: (a)** | — |
| Q78 | WP1 review | A row or column that holds only markers | **deferred 2026-12-03**: no slice-1 dependency | — |
| Q79 | WP1 review | A note written inline, but in parentheses or not exactly at its reference | **kept as today 2026-12-03**, reviewed against the slice-1 run | — |
| Q80 | WP1 review | Markers on headings and cells that have no reference | **kept as today 2026-12-03**, reviewed against the slice-1 run | — |
| Q81 | WP1 review | A wrong value in a merged area written anchor-only costs more than with spans | **kept as today 2026-12-03**, reviewed against the slice-1 run | — |
| Q82 | WP1 review | `teds`: text distance when markers are nested | **deferred 2026-12-03**: no slice-1 dependency | — |
| Q83 | WP1 review | A fragment of a repeated text is absorbed, which hides dropped content | **settled by Q89 (c) and ADR 0028: (a)** | — |
| Q84 | WP1 review | A copy of a merged cell's value outside its table is absorbed | **kept as today 2026-12-03**, reviewed against the slice-1 run | — |
| Q85 | WP1 review | A footnote's label can stand in for dropped content | **settled by Q96 and Q100: (b)** | — |
| Q86 | WP1 review | Which reading a nested marker-only word gets when none is faithful | **kept as today 2026-12-03**, reviewed against the slice-1 run | — |
| Q87 | WP1 review | A repeated text that also arises by accident across two texts of the document | **settled by ADR 0028: (a)** | — |
| Q88 | orchestrator | Keep repairing scorers 1.2.0, or settle the remaining `text_f1` placement in WP2 | **decided 2026-12-03: (c)** | — |
| Q89 | D1 draft | D1 breaks "deleting content never increases recall" (SPEC §3.6) | **decided 2026-12-03: (c)**; the restated SPEC property comes back for approval | Coding D1 waits on version 3 and its paper review |
| Q90 | D1 draft | Who has the first claim when a header or footnote text also occurs in the body | settled by Q89 (c) | — |
| Q91 | D1 draft | A tree's own rendering can lose its body text to a footer (a new limit) | withdrawn under Q89 (c) | — |
| Q92 | D1 draft | A header, footer or footnote with several paragraphs | **decided 2026-12-03: paragraph by paragraph** | — |
| Q93 | D1 draft | A footnote text written more than once | **decided 2026-12-03: costs precision** | — |
| Q94 | D1 draft | One line required by several headers, footers or footnotes | **decided 2026-12-03: each needs its own occurrence** | — |
| Q95 | D1 draft | Markers inside a found header, footer or footnote and the marker budget | **decided 2026-12-03: free** | — |
| Q104 | Q63 | A check that a pinned image still matches its adapter's files | **decided 2026-12-03: the run refuses; 2026-12-04: (d2)**, V11 compares the image's revision label with the adapter's files; the rebuild-and-compare form is left to a later slice | — |
| Q96–Q103 | D1 draft, version 2 | Eight further choices: plain-text labels, labels with punctuation, differently split headers, partial credit, a labelled sentence the body needs, three known limits | **all decided 2026-12-03** (table below) | — |
| Q105 | Q99 | The value of the partial-credit threshold | **decided 2026-12-03: the ANLS rule at 0.5** | — |
| Q106 | Q89 | The new wording of the property in SPEC §3.6 | **decided 2026-12-03: (b)** | — |
| Q107 | Q63, Q98 | Sentences owed to the SPEC and the policy | **decided 2026-12-04**, at the checkpoint review: all fifteen applied as worded; SPEC and policy stay 0.2 (a) | this commit |
| Q108 | paper round 3 | How to go on with ADR 0028 after version 3 failed on paper | **decided 2026-12-03: (b)** | Coding D1 waits on version 4 and its confirmation |
| Q111 | WP3 | Record in the score record which limit an unscorable attempt exceeded | **deferred 2026-12-03**: no slice-1 dependency | — |
| Q112 | WP3 | `unscorable` for the whole attempt or per metric | **deferred 2026-12-03**: no slice-1 dependency; **kept 2026-12-07** (the whole attempt) at the review of the S1.5 checkpoint; taken up in slice 2 with the pair limit's value | S2 |
| Q113 | WP3 | Repeated keys in `adapter.yaml` and the producer description | **deferred 2026-12-03**: no slice-1 dependency | — |
| Q114 | WP3 | V6 and an unscorable baseline attempt | **decided 2026-12-04: (b)**, V6 refuses it as it refuses a failed baseline attempt; built (`f80b867`) | — |
| Q115 | WP2 part one | A list written as paragraphs (`· item`): are its typed labels free | **kept as today 2026-12-03**; the S1 run shows the shape in all 130 documents with lists for one engine (2026-12-04); **decided (a), keep, at the checkpoint review 2026-12-04**; returned in S1.5 with normalized edit distance; **decided (a), keep, again on 2026-12-07** at the review of the S1.5 checkpoint; decided on real documents in slice 2 | S2 |
| Q116 | WP2 part one | Removing ignorable characters before or after NFC | **deferred 2026-12-03**: no slice-1 dependency; a sentence for policy §5 goes to Q107 | — |
| Q117 | WP2 part one | Word's private-use bullet characters as list labels | **settled within A4 2026-12-03**: yes, as built | — |
| Q118 | WP2 part two | Where the search for faithful outputs below 1.0 ends | **decided 2026-12-03: (b)** | — |
| Q119 | WP5 | Where the oracle's scores are stored | **decided 2026-12-04: (a)** | — |
| Q120 | WP5 | V4 recomputes intervals with trees as the unit | settled by D4, 2026-12-03 | — |
| Q121 | WP5 | V4 recomputing the producer groups and the oracle row | **decided 2026-12-04: (a)**, built (`ac48bc3`) | — |
| Q122 | WP10 audit | A corpus put together tree by tree passes `verify`; intervals depend on the manifest's order | **decided 2026-12-04: (a)**, built (`cfb8b83`) | — |
| Q123 | WP10 audit | The harness commit in the receipt is never looked up | **decided 2026-12-04: (c)**, left as it is and recorded as a limit | — |
| Q124 | WP10 audit | A run with a config other than `default` passes | **decided 2026-12-04: (b)**, left as it is; the config shows in the report and the receipt | — |
| Q125 | WP10 audit | Every Eval Ever export: no `verify` gate, `unscorable` left out of the failure rate | **deferred 2026-12-04** to the S2 spec; confirmed at the checkpoint review | — |
| Q126 | WP10 audit | A published limit on scoring work | **deferred 2026-12-04**: no slice-1 dependency; confirmed at the checkpoint review | — |
| Q127 | WP9 | The golden run's `evidence.jsonl` holds absolute paths of the machine that ran it | **decided 2026-12-04: (b)**, the frozen run is made from a clone at a neutral path | — |
| Q128 | WP9 audit | "The golden run changes only with a version bump" is a review rule, not a check | **kept as today 2026-12-04** (c); confirmed at the checkpoint review | — |
| Q129 | WP10 audit | V9 refusing control characters in the receipt's free-text values | **kept as today 2026-12-04** (b); confirmed at the checkpoint review | — |
| Q130 | maintainer's note | One place that lists every rule with its decision, its code and its check | **decided 2026-12-04**, at the checkpoint review: (a), a hand-kept `docs/rules.yaml` checked by a test, with the index of decision records generated from it; built as a parallel package at the start of S1.5 | S1.5 |
| Q131 | Q118, Q110, Q82 | When to revisit the design of the body and furniture allocation | **decided 2026-12-04**, at the checkpoint review: (b), measure on real documents first (S2, or a sample of real DOCX files before it) | S2 |
| Q109 | paper round 3 | A note written inline in every copy of a duplicated merged cell | **decided 2026-12-03: part of the copy** | — |
| Q110 | paper round 3 | Known limits found in round 3, for acceptance | **deferred 2026-12-03**: recorded in ADR 0028 version 4, no slice-1 dependency | — |

"Applied as recommended" means the recommended option is what the code does today, and that it
changes no schema, contract, metric definition or verify check. It stays open until decided.

## Blocking

### Q63. What an adapter's build may see (adapter contract)

- **From:** WP6, ADR 0026 §2 and "Open points for the maintainer" (on branch `s1-wp6`).
- **Question:** to make image digests reproducible, the build now runs from a staged copy of the
  adapter directory that leaves out `adapter.yaml`, `README.md` and `tests/`. A Dockerfile can no
  longer `COPY` those. No current adapter does. SPEC §3.3 lists what an adapter directory holds
  but not what its build sees, so this narrows the contract.
- **Options:**
  - (a) Keep the rule, and name it in SPEC §3.3 at its next revision.
  - (b) Leave out only `adapter.yaml`. Every README or test edit then changes the image digest
    and breaks the pin.
- **Field practice (checked 2026-12-02):** Docker's documentation defines the build context as
  "the set of files that your build can access" and gives `.dockerignore` "to exclude files or
  directories from the build context" (https://docs.docker.com/build/concepts/context/). So
  narrowing is standard; the usual mechanism is an ignore file written by the image's author,
  where here the harness fixes the exclusions. Two searches for a benchmark convention on
  per-engine build contexts found nothing usable. With the grain in substance.
- **Recommendation:** (a).
- **Applied now:** (a), on the unmerged branch.
- **Considered on 2026-12-03:**
  - Pinning by a version number instead of the digest. Rejected: `engine_version` does not
    change when the Dockerfile, the entrypoint, the base image or a locked dependency changes,
    and V2 exists to catch exactly that. Docker's build guide: "Image tags are mutable … By
    pinning your images to a digest, you're guaranteed to always use the same image version"
    (https://docs.docker.com/build/building/best-practices/). Any identifier computed from the
    content (the `revision` label is one) raises the same question of which files are inputs.
  - (c) An adapter declares what its build sees with its own `.dockerignore`, and the three
    exclusions apply when it declares nothing. Not needed by any adapter today; it can be added
    later without breaking a pin made under (a).
- **Decision:** (a), 2026-12-03. The rule is to be named in SPEC §3.3 at its next revision.
  The stale-pin check that came up here is Q104.

### Q64. 148 values score lower than with scorers 1.1.0

- **From:** WP1, the regression comparison (`tests/scoring/compare_scorer_versions.py` on
  `m1-scorer-rework-2`); spec WP1, evidence line 2.
- **Question:** the spec asks that "no case scores lower than it does with 1.1.0". Over 6,348
  cases, 148 values do. All 148 are inherited from the already reviewed 1.2.0 (`e332ef3`); the
  Q58 and Q59 work lowers nothing.
  - Group A, 6 values: deliberate fixes of confirmed second-review findings, where 1.1.0 gave
    1.0 to an output it should not have (hidden content read as visible, a split marker
    element).
  - Group B, 142 values, all `text_f1`: defective outputs (a block dropped, foreign text
    appended). In the cases traced, 1.1.0 let a footnote marker stand in for a missing token.
    Median drop 0.009, largest 0.774 → 0.643.
- **Options:**
  - (a) Accept them, and read the evidence line as "no faithful output scores lower than with
    1.1.0".
  - (b) Bring back 1.1.0's search over readings, and with it the leniency the second review
    rejected.
- **Field practice (checked 2026-12-02):** no benchmark promises that a new version of its
  evaluation never lowers a score. The practice is to version the evaluation and keep the old
  one runnable: OmniDocBench changed its matching in v1.5 and again in v1.6 and notes "if you
  still want to evaluate your model in v1.0, please checkout to branch v1_0"
  (https://github.com/opendatalab/OmniDocBench); Post (2018) shows that BLEU scores computed
  with different settings "cannot be directly compared" and has the tool print a version
  signature (https://aclanthology.org/W18-6319/). Scorer versions are already in every receipt
  here. (a) is with the grain.
- **Recommendation:** (a).
- **Applied now:** nothing is merged.
- **Added after the `text_f1` review:** the comparison missed one family. Four faithful outputs
  (a repeated footer whose text holds a marker-shaped link, with the footnote's label before or
  between the copies) score 1.0 with 1.1.0 and 0.889 with the WP1 code. That is a defect, not
  part of this question: it is being fixed, and the family is being added to the comparison.
  Reading (a) only holds once that fix is in and the comparison is rerun.
- **Decision:** (a), 2026-12-03. The evidence line of WP1 reads "no faithful output scores lower
  than with 1.1.0". The code does not meet it yet in the `text_f1` corners of Q88 (three
  faithful outputs at `a5eeb24`, plus one accidental-occurrence case); Q88 decides when it must.
  **Scope set by Q118 (b), 2026-12-03:** the line holds for the fixtures, both reviewers' sets
  and every corpus tree in every accepted form. Outside them, the limits named in ADR 0028
  apply (120 of 3,218 hostile property cases score lower than with 1.1.0).

### Q88. Keep repairing scorers 1.2.0, or settle the remaining `text_f1` placement in WP2

- **From:** the orchestrator, after three review rounds of WP1. A change to the order of the
  work packages, so it is the maintainer's.
- **Question:** Q58 and Q59 are built and hold in `heading_f1`, `table_cell_f1` and `teds`. In
  `text_f1`, each repair of the placement of marker-shaped words against copies of headers,
  footers and merged values has closed the reviewer's cases and opened a neighbouring one:

  | Code | Reviewer cases met, of those written by then | Faithful outputs that score 1.0 with 1.1.0 and lower here |
  |---|---|---|
  | `53671f9`, first build | 77 of 94 | label before a footer copy (4); shared header and footer text (5) |
  | `73f0308`, first repair | 133 of 152 | shared header and footer text (5); one accidental-occurrence case |
  | `a5eeb24`, second repair | 164 of 185 | two adjacent references against a footer "Page 12" (3); the same accidental-occurrence case |

  Of the 21 cases failing on `a5eeb24`, 12 are Q65 and Q83 (also failing on 1.1.0), 5 are Q87
  (4 of them also on 1.1.0) and 4 come from the last repair. Every corpus tree's own rendering
  scores 1.0 on all four metrics with both 1.1.0 and `a5eeb24` (200 trees, 531 applicable
  scores), so no S1 score depends on these corners today.
  WP2 rebuilds exactly this part: under decision D1, whole header, footer and footnote texts
  are found first and taken out, and `text_f1` reads only the body. The competition between a
  footnote's markers and a footer's copy then no longer runs through one shared placement.
- **Options:**
  - (a) Keep repairing 1.2.0 until the `text_f1` review passes, then merge, then start WP2.
    Unknown number of further rounds; part of the repaired logic is replaced in WP2.
  - (b) Stop repairing. Merge `a5eeb24` as the base for WP2 with the failing reviewer cases
    recorded as open disputes, and make all 185 reviewer cases part of WP2's exit: WP2 is not
    done until they pass or are decided. WP3 can start at once. No run is ever made with 1.2.0.
  - (c) As (b), and in addition write D1's allocation as a precise definition first and have
    it reviewed on paper against the 185 cases before any of it is coded.
- **Field practice:** OmniDocBench's furniture "participates in matching but is excluded from
  metric calculations" (ADR 0022), which is the whole-texts-first shape of D1.
- **Field practice on the way of working (checked 2026-12-03):** ParseBench-2 (LlamaIndex,
  https://arxiv.org/abs/2611.17400) builds its metrics against test scenarios whose expected
  score changes are fixed first: "with the targets fixed and the implementation free to
  change", each revision is tested "against the same policy targets to decide which changes to
  keep". It also checks "that each page's annotations receive a perfect score when used as both
  the expected content and the parser output". Options (b) and (c) work that way (the 185
  hand-derived cases are the fixed targets); (a) also does, but on logic WP2 replaces. No
  source found on reviewing a definition on paper before coding it; that part of (c) is ours.
- **Recommendation:** (c).
- **Applied now:** nothing merged; no fourth repair ordered. The definition draft of (c) has
  been started, because WP2 needs it under every option.
- **Decision:** (c), 2026-12-03. `a5eeb24` is merged as WP2's base and no run is made with
  1.2.0. WP2 is not done until all 185 `text_f1` reviewer cases pass or are decided, and until
  every faithful output scores at least what 1.1.0 gives it (Q64). D1's allocation is defined
  and reviewed on paper before it is coded.

## From the draft definition of D1 (ADR 0028)

`docs/decisions/0028-body-and-furniture-allocation.md` is a definition on paper of decision D1,
status "draft for review", with no code behind it. Two independent paper reviews are running.
Its section 7 holds these questions in full (as N1 to N7), each with options, field practice and
a recommendation; the draft is written under the recommended option of each. "Open, in the
draft" means exactly that.

### Q89. D1 breaks "deleting content never increases recall" (SPEC §3.6)

- **From:** ADR 0028 draft, property P2 and question N2. **A property of SPEC §3.6, so the
  maintainer's**, and the spec asks for "the property tests of SPEC §3.6 for the new metrics".
- **Question:** under "whole texts first", an occurrence of a header or footer is taken out
  before the body is read. When body and furniture share words, deleting output can then raise
  a recall. Body "a b", footer "b c": the output `a` | `b c` credits the footer and leaves the
  body one word short (`text_f1` recall 1/2); delete the "c" and the "b" returns to the body
  (recall 1). The mirror case exists for `region_recall`.
- **Options:**
  - (a) Accept it and restate the property: deleting a whole output block never raises any
    recall, and adding a block of tokens found in no reference text never raises precision.
  - (b) Reverse D1 to "body first": match the body, then take whole header, footer and footnote
    copies out of what is left. The property holds as written. A number lost from the body while
    the footer that holds it is repeated then costs precision instead of showing as lost recall.
- **Field practice:** no benchmark states such properties. OmniDocBench matches all blocks in
  one matching and then drops the furniture pairs (ADR 0022).
- **What two paper reviews of the draft found (2026-12-01):**
  - The idea of finding whole furniture texts and footnote labels works: every faithful case of
    the 185 that was re-derived by hand reaches 1.0 on all three metrics.
  - Removing those occurrences before the body is read is what fails, and not only for this
    property. `Rev.<sup>1</sup>` in the body reads as "Rev. 1"; in a document with the footer
    "Rev. 1" the body loses those words and a tree's own rendering scores `text_f1` 0. Right
    after a period is the commonest place for a reference. The duplicated form of a merged cell
    (policy §4.1) and a footnote written inline (policy §2) fail the same way when a header
    shares words with them.
  - The restricted property of option (a) is false as worded, and so is the weaker form I
    proposed (the total of matched tokens over the three metrics).
  - A tree's own rendering is faithful, so the policy requires 1.0 for it; accepting a limit
    there would be a deviation from SPEC §3.6 and from verify check V6 (the oracle row).
- **What the second paper round found, on version 2 (body first):** the findings are in
  `docs/reviews/0028-paper-review-round-2.md`.
  - It works as designed: every re-derived faithful case reaches 1.0, `Rev.¹` included, and
    with readings fixed the matched body tokens and the total furniture credit depend on the
    output's tokens alone, so no deletion can raise them.
  - Its price is higher than the draft said. The body takes any token it lacks from anywhere,
    also from inside a header, footer or footnote. "Results hold" with the full stop lost, next
    to an intact note "Checked twice.", scores body 1.0 and `footnote_recall` 2/3: the body's
    loss is charged to the note. With a repeated footer each lost token breaks one copy, whose
    other tokens then count as extra: a 100-token body with five lost full stops and a 12-token
    footer on ten pages scores `text_f1` 0.78 where the loss is worth 0.97. This holds for any
    token the furniture shares with the body: full stops, common words, numbers.
  - Two shapes still break "a tree's own rendering scores 1.0", both with small fixes proposed.
- **The trade-off.** When the body lacks a token that an intact header, footer or footnote
  holds, no definition has all three of these:
  1. a tree's own rendering always scores 1.0 (the policy and V6 require it);
  2. a loss shows in the metric where it happened;
  3. deleting output never raises a recall (SPEC §3.6).
- **Options, as they stand now:**
  - (a) Whole texts first, as D1 says (version 1). Has 2. Fails 1 widely (`Rev.¹` scores 0)
    and fails 3.
  - (b) Body first (version 2). Has 1, with two fixes still to make, and 3. Fails 2 as above.
  - (c) Body first, but an intact header, footer or footnote is shielded: the body may use an
    identified whole occurrence only when it needs all of it, as when the body's own words
    spell a footer (`Rev.¹`). Otherwise the body takes the loss. Aims at 1 and 2. Fails 3 in
    constructed cases: cutting a word out of an intact footer hands the rest to the body.
    **Not written or reviewed yet.**
- **Field practice:** OmniDocBench matches whole blocks and then drops the furniture pairs
  (ADR 0022), which is nearest to (c): an intact block is not taken apart to fill another.
- **Field practice (research agent, 2026-12-02, not yet verified):**
  - No benchmark found splits individual tokens between body and furniture. They work on whole
    blocks or spans (OmniDocBench, Granite-Docling V2), on whole strings in pass/fail tests
    (olmOCR-Bench, OmniParseBench), or without separation (ParseBench-2: one token F1 per page,
    running heads counted as content; READoc: the whole document concatenated).
  - Property 1 (a tree's own rendering scores 1.0) is the only one found enforced. ParseBench-2
    (arXiv 2611.17400): "We check that each page's annotations receive a perfect score when used
    as both the expected content and the parser output." ROUGE-L "is 1 when X = Y".
  - Property 2 (a loss is charged where it happened) holds by construction in block-matching
    benchmarks, though none states it (an inference): a token missing from a body block counts
    against that block.
  - Property 3 (deletion never raises recall) is stated by no parsing benchmark. The axiomatic
    literature (Amigó et al. 2009; Moffat 2013) treats violations of such constraints as
    documented trade-offs.
  - Verdict: (c) is with the grain; (b)'s borrowing of tokens from an intact block has no
    precedent. Caveat: OmniDocBench does split and merge blocks on the prediction side, but only
    to match whole reference units.
- **Recommendation:** (c), written as version 3 of ADR 0028 and reviewed on paper before any
  code, with the property of SPEC §3.6 restated to what version 3 can prove. Reason: 2 affects
  the meaning of every score an engine gets, while 3 is a sanity property whose known violations
  need an output that damages a header in a particular way. I have stopped the paper rounds
  here, because (b) and (c) lead to different definitions and the choice gives up a SPEC
  property either way.
- **Applied now:** nothing is coded.
- **Verified on 2026-12-03:** the ParseBench-2 quote on property 1, and that it counts running
  headers and footers as content ("olmOCR-bench requires their omission, while OmniDocBench
  ignores them"), in https://arxiv.org/abs/2611.17400. The Amigó and Granite-Docling points
  above are still the research agent's reading.
- **Decision:** (c), 2026-12-03: body first, with an intact header, footer or footnote
  shielded. To be written as version 3 of ADR 0028 and reviewed on paper before any code. The
  property of SPEC §3.6 is restated to what version 3 can prove, and that wording comes back to
  the maintainer for approval. If version 3 fails on paper as well, the question returns to the
  maintainer before a fourth version is started.

### Q90 to Q95. Further choices the draft had to make

| # | ADR 0028 | Question | The draft's reading (recommended) | Alternative |
|---|---|---|---|---|
| Q90 | N1 | A header, footer or footnote text also occurs in the body. D1 says to remove whole occurrences, A6 that one occurrence serves one requirement; neither says who claims first. | The body's own count comes first; further occurrences are furniture | Every whole occurrence is furniture: a dropped running header would then cost the title in `text_f1` |
| Q91 | N6 | A cell "Page " followed by a footnote reference, in a document with the footer "Page 1": the rendered reference reads as the footer, and the tree's own rendering gets `text_f1` 0. New with D1; scorers 1.2.0 give 1.0. **The reviews found it much wider** (`Rev.<sup>1</sup>` against a footer "Rev. 1") and that the alternative does not hold as written. It disappears under Q89 (b). | Accept as a known limit for S1, measure with a generator check | Reserve such occurrences for the body, at the price that a loss can move between metrics in defective outputs |
| Q92 | N3 | A header, footer or footnote with several paragraphs | Matched paragraph by paragraph | Matched as one sequence, which brings back the accidental occurrences of Q87 |
| Q93 | N4 | A footnote text written more than once | Further copies cost precision; the policy sanctions repetition for headers and footers only | Neutral, like header copies |
| Q94 | N5 | One line required by several furniture texts (two regions sharing a paragraph; a note equal to a header line) | Each requirement needs its own occurrence (A6 carried over) | One occurrence serves all |
| Q95 | N7 | Markers inside a found header, footer or footnote, and labels | They count toward the marker budget with all others | They are free |

**Version 2 of the draft (2026-12-01)** is written around Q89 (b). Under it Q90 is answered by
the amendment itself (the body claims first) and Q91 is withdrawn (a tree's own rendering
scores 1.0 again). Both stay listed until Q89 is decided. Version 2 adds eight choices, N8 to
N15 in its section 10:

| # | ADR 0028 | Question | The draft's reading (recommended) | Alternative |
|---|---|---|---|---|
| Q96 | N8 | A footnote label typed as plain text ("1 Checked twice.", "(1) …") | Content, like every typed marker so far: it costs precision. Measure in the S1 run. | A first word shaped like a marker, directly before a footnote's first line, is a label |
| Q97 | N9 | A label with punctuation outside its element (`<sup>1</sup>.`, "¹)") | A label; the punctuation is its typography | Not a label: the punctuation costs precision |
| Q98 | N10 | Header and footer with the same words but split into paragraphs differently | One required text; the other region's lines count as copies | Both required (an output writing the words once loses half); or the first region's lines only (the rendering scores 0.5) |
| Q99 | N11 | Partial credit for a header, footer or footnote found nowhere whole | From any token the body did not need (D1's words). A duplicated full stop then earns a dropped note 1/3. | Only from runs of at least two consecutive tokens of the text; stricter, but deleting a separator can then create credit |
| Q100 | N12 | The body needs a sentence whose only occurrence in the output carries a footnote label | The body takes it (the body claims first): body 1.0, footnote 0 | A labelled occurrence is never released to the body: body 2/3, footnote 1.0 |
| Q101 | N13 | A duplicated merged value stands in for a missing header with the same text | Accept as a known limit of counting tokens | An occurrence inside a table cell never credits a header or footer; engines that write headers as tables would lose them |
| Q102 | N14 | A one-token footer ("1") credited from a footnote's reference marker | A marker-only occurrence counts only if it fills its block | Accept (benefit of the doubt) |
| Q103 | N15 | A body text dropped while the identical header is written twice goes unnoticed | Accept as a known limit; `heading_f1` catches it when the text is a heading | Use the output's structure (a heading cannot be a header copy) |

Field practice for the marker rows, from the research agent (2026-12-02):

| # | Finding | Verdict on the draft's reading |
|---|---|---|
| Q95 | No benchmark has a marker budget. OmniDocBench leaves page footnotes, headers and footers out of the metrics entirely, so markers inside them cost nothing there. | No practice found; stricter than anything found, the field leans towards "free" |
| Q96 | Nothing on note labels typed as plain text. Omni Parse Bench keeps a bracketed marker as a number ("Smith[1] → smith 1"). | No practice found |
| Q97 | Pandoc and GitHub number the notes themselves ("footnotes will be numbered sequentially"), so a label's look belongs to the renderer. | No practice found; supports the draft's reading by analogy |
| Q102 | olmOCR-bench looks for "simple page numbers appearing in the first or last few characters of a page" (an absence test: that benchmark penalizes furniture). | With the grain, by analogy only |

Field practice for the other rows, from the second research agent (2026-12-02, not yet
verified):

| # | Finding | Verdict on the draft's reading |
|---|---|---|
| Q90 | "One occurrence serves one requirement" matches the one-to-one matching every benchmark uses. On who claims first: matching in the field is blind to the category, and no tie-break is published. | With the grain for one-to-one; no practice found for the order |
| Q91 | ParseBench-2 checks that "each page's annotations receive a perfect score when used as both the expected content and the parser output"; ROUGE-L is 1 when both sides are equal. | **Against the grain**: accepting a tree's own rendering below 1.0 contradicts this |
| Q92 | The units are reference paragraphs (OmniDocBench "aligning with reading order annotation units"; Granite-Docling "one per paragraph"), with tolerance for merged or split blocks. | With the grain |
| Q93 | Repeated sentences and paragraphs count as errors (ParseBench, ParseBench-2; olmOCR fails long repeated n-grams). | With the grain |
| Q94 | Matching is one to one (READoc "maximum bipartite matching", ParseBench-2 "Hungarian assignment"). In unit-test benchmarks one occurrence can pass several tests. | With the grain for a recall metric |
| Q98 | Nothing: OmniDocBench ignores furniture, ParseBench groups it by position, not by text. | No practice found |
| Q99 | Block-level benchmarks give partial credit only to one matched span and only above a threshold (OmniDocBench: "pairs whose similarity exceeds a specific threshold"; ParseBench: token F1 ≥ 0.80). Credit from scattered tokens exists only in bag-of-words metrics over the whole document. | **Against the grain.** Neither listed option has a precedent. Established: credit is the similarity of the best single output span, zero below a fixed threshold |
| Q100 | No benchmark gives the body the first claim; all categories are matched together on content. | No practice found; matching on content would tend towards the alternative (an inference) |
| Q101 | OmniDocBench takes tables out first and treats "the remaining content" as text, so text inside a table never meets a text unit. | **Against the grain, by analogy** (that benchmark ignores headers anyway) |
| Q103 | Matching on content alone, "independent of their labels and positions" (Granite-Docling), has the same blind spot. | With the grain |

Naming, checked against ADR 0022: "OmniParseBench" is Datalab's `omni_parse_bench`, as the ADR
says (also Marker's benchmark now). LlamaIndex's benchmark is a different one, ParseBench
(arXiv 2604.08538), which ADR 0022 did not consult. The research brief had mixed the two up; the
ADR needs no correction.

Decisions: none is applied in code.

| # | Decision |
|---|---|
| Q90 | Settled by Q89 (c), 2026-12-03: the body's own count comes first; further occurrences are furniture. |
| Q91 | Withdrawn, 2026-12-03: under Q89 (c) a tree's own rendering scores 1.0. |
| Q92 | The draft's reading, 2026-12-03: matched paragraph by paragraph. |
| Q93 | The draft's reading, 2026-12-03: further copies of a footnote text cost precision. Checked: ParseBench-2 lists "Paragraph repeated" and "One sentence repeated" as error scenarios. |
| Q94 | The draft's reading, 2026-12-03: each requirement needs its own occurrence (A6 carried over). |
| Q95 | **The alternative**, 2026-12-03: markers inside a found header, footer or footnote, and labels, are free and do not count toward the marker allowance. Closer to the field, where markers are free and furniture is outside the metrics. The draft read it the other way; version 3 of ADR 0028 is written under this decision. |
| Q96 | **The alternative**, 2026-12-03: a first word of a block that has the shape of a marker, directly before a footnote's first line, is that note's label; it is free and never read as content. Reason: the same argument as ADR 0022 A4 for typed list labels (the ground truth holds no labels, and the position tells a label from content), and no penalty for one spelling of the same note. Engine outputs were not consulted. ADR 0006's rule for typed markers in running text is unchanged. |
| Q97 | The draft's reading, 2026-12-03: a word made only of a marker and punctuation, directly before a footnote's first line, is a label as a whole; the punctuation costs nothing. Follows from Q96. |
| Q98 | The draft's reading, 2026-12-03: a header and a footer with the same words are one required text, however the words are split into paragraphs; the other region's paragraphs count as sanctioned copies. To be recorded in ADR 0028; one clarifying sentence for policy §2 is proposed at the policy's next revision. |
| Q99 | **A third option from the field check**, 2026-12-03: partial credit comes from the best single stretch of output only; it is the share of the text that stretch holds, and zero below a fixed threshold. Neither listed reading has a precedent; this one has (checked: OmniDocBench matches whole paragraphs, and only "pairs whose similarity exceeds a specific threshold are considered as successful match", https://arxiv.org/abs/2412.07626 §4.2, no value given). **Open:** the threshold's value, to come back to the maintainer with version 3 of ADR 0028 and the candidate values the field offers. Accepted cost: removing text between two fragments can raise a recall. |
| Q100 | **The alternative**, 2026-12-03: a labelled occurrence belongs to its footnote and is never given to the body (body 2/3, footnote 1.0 in the example). Follows Q89 (a loss shows where it happened) and Q96 (a label identifies the note). Accepted cost: deleting the label can raise `text_f1` recall. The author of ADR 0028 version 3 recommends the same; it removes exception X4 there. |
| Q101 | **The alternative**, 2026-12-03: an occurrence inside a table cell never credits a header or footer. Footnotes are not affected (a note may be written inline in a cell). Checked: OmniDocBench takes tables out first and treats only "the remaining content" as text (https://arxiv.org/abs/2412.07626 §4.1), an analogy, since it does not score headers. Condition to record in ADR 0028: every header of this corpus is plain paragraphs; when a corpus has headers that contain tables, the rule is revisited. |
| Q102 | The draft's reading, 2026-12-03: a marker-shaped occurrence of a one-token header or footer counts only if it fills its block; a reference attached to a word does not. |
| Q103 | The draft's reading, 2026-12-03: accepted as a known limit; `heading_f1` reports the loss when the dropped text is a heading. Using the output's markup would contradict policy §3 (a heading written as a paragraph still counts in `text_f1`). |

## Follow-ups from decisions

### Q105. The value of the partial-credit threshold

- **From:** Q99, decided (c) on 2026-12-03.
- **Question:** partial credit for a header, footer or footnote found nowhere whole comes from
  the best single stretch of output and is zero below a fixed threshold. Which value?
- **Candidates:** 0.5, 0.8 and 0.85, with their consequences worked out in ADR 0028 version 3,
  §7. Sources named there: ANLS 0.5 and FinTOC 0.85 as ParseBench-2 reports them (verified by
  the ADR's author), ParseBench's token F1 ≥ 0.80 (not verified).
- **The reviewer's view (2026-12-03, `docs/reviews/0028-paper-review-round-3.md`):** 0.5 with
  at least two tokens in common. Header, footer and footnote lines have 2 to 6 tokens; at 0.8
  or 0.85 any single-token damage zeroes the line, and its remaining tokens are then also
  charged to `text_f1` as extra. At a bare 0.5 one stray token earns credit; the two-token floor
  removes that. If one of the three values must be taken as it stands: 0.8.
- **A further candidate (the orchestrator's, 2026-12-03):** the ANLS rule as published, at token
  level: credit is 1 minus the normalised edit distance when that distance is below 0.5, and
  zero otherwise (Biten et al. 2019, "(1 − NL) if NL < τ, 0 if NL ⩾ τ", τ = 0.5;
  https://arxiv.org/abs/1905.13648, read from the paper's text in a search result). By my own
  arithmetic, not yet checked by the author or a reviewer: a stray "." for the 3-token note
  "Checked twice." has distance 2/3 and earns nothing, a stray "Annual" for "Annual Report" has
  1/2 and earns nothing, a note with one wrong token of three has 1/3 and is credited, and a
  note cut exactly in half earns nothing. It would need no two-token floor.
- **Version 4 of ADR 0028 (`fc485c7`) worked four rules through** (credit for the text; the
  ANLS formula and τ = 0.5 were verified by the author in the paper; applying it to tokens
  instead of characters is our adaptation):

  | Rule | Note with a typo | Note cut in half | Header with one word lost | A stray "." | A stray "Annual" | "Annual hold Report" |
  |---|---|---|---|---|---|---|
  | Share of tokens matched, threshold 0.5 | 2/3 | 1/2 | 2/3 | 1/3 | 1/2 | 1 |
  | The same with at least two tokens in common | 2/3 | 1/2 | 2/3 | 0 | 0 | 1 |
  | Share of tokens matched, threshold 0.8 | 0 | 0 | 2/3 | 0 | 0 | 1 |
  | ANLS at token level, 0.5 | 2/3 | 0 | 2/3 | 0 | 0 | 2/3 |

  The author recommends the ANLS rule, with "0.5 and two tokens in common" as the runner-up.
- **The second reviewer (2026-12-03)** checked the table and now chooses the ANLS rule too: "a
  published rule and threshold, no invented floor, and it charges padding". Truncated notes are
  rare in DOCX output.
- **Decision:** the ANLS rule at token level with threshold 0.5, 2026-12-03. A header, footer
  or footnote found nowhere whole is credited from its best single stretch of output with 1
  minus the normalised edit distance, when that distance is below 0.5, and with nothing
  otherwise (Biten et al. 2019, https://arxiv.org/abs/1905.13648; applying it to tokens instead
  of characters is our adaptation). Accepted cost: a note cut exactly in half earns nothing and
  its tokens count as extra in `text_f1`.
- **As written into the final ADR 0028 (`afd0ba7`):** the distance is the token-level edit
  distance divided by the longer of the two lengths. Neither the paper nor the implementation
  README checked on 2026-12-03 (https://github.com/shunk031/ANLS) says what it is divided by, so
  that divisor is our choice. Ties go to the shortest stretch, then to the earliest. The credit
  is the similarity itself, capped by the stretch's tokens that are still unused.

### Q106. The new wording of the property in SPEC §3.6

- **From:** Q89, decided (c) on 2026-12-03. The SPEC is the maintainer's.
- **Question:** "deleting content never increases recall" no longer holds as written. ADR 0028
  version 3 proposes: "Deleting output never raises `text_f1` recall, `region_recall` or
  `footnote_recall`, with the reading of every output word held fixed, unless the deletion
  creates, breaks or exposes a complete copy of a header, footer, footnote or merged-cell text,
  changes which complete copies the body takes, changes how many count as sanctioned
  repetitions, or lifts a fragment of a text found nowhere whole past the partial-credit
  threshold. For a document without headers, footers, footnotes or merged cells, deleting
  output never raises `text_f1` recall."
- **State, 2026-12-03:** the wording is final in ADR 0028 §3.7 and covers both sentences of
  SPEC §3.6 ("Deleting content never increases recall", "Adding content never increases
  precision"). It has a conditional part (four clauses, each with a counterexample, testable
  only through the allocation the scorer reports) and a part without exception: in a document
  without headers, footers, footnotes or merged cells both sentences hold; in any document,
  adding or deleting a whole block whose tokens no header, footer, footnote or merged-cell text
  contains leaves both furniture recalls unchanged and changes `text_f1` only as counting those
  tokens against the body does.
- **Options:**
  - (a) The SPEC states the full wording of ADR 0028 §3.7, clauses included. The ADR's author
    recommends this.
  - (b) The SPEC states only the part without exception and points to ADR 0028 for the
    conditional form and its tests.
  - (c) The SPEC states the part without exception as the property, and the four clauses as a
    note under it.
- **Added by Q118 (b):** the first property line of SPEC §3.6, "Projecting a tree's own
  reference rendering scores 1.0", now holds outside the limits ADR 0028 names. Under every
  option the line gets that qualifier and the pointer to the ADR's §8.
- **Field practice (checked 2026-12-03):** ParseBench-2 keeps "targets fixed and the
  implementation free to change" and states the self-score check as a check on its own data
  (https://arxiv.org/abs/2611.17400). Two web searches found no document-parsing benchmark
  that states monotonicity properties of its metrics at all. Where the wider literature states
  such properties, it states them as axioms without exceptions and says which measures fail
  them: Polyvyanyy et al., "Monotone Precision and Recall Measures for Comparing Executions
  and Specifications of Dynamic Systems", whose abstract says earlier measures do not "fulfil
  essential properties, such as monotonicity" (read from the search result only, not the
  paper). That is the shape of (b): the SPEC states what holds without exception.
- **Recommendation:** (b). The SPEC then states what any implementation can be checked against
  without internals, and the ADR, which is versioned with the allocation, carries the clauses
  that depend on it.
- **Decision:** (b), 2026-12-03. SPEC §3.6 now states the part without exception, the
  qualifier on the reference rendering, and a pointer to ADR 0028 (P3, P3b, §3.7, §8). "Tokens
  the body does not lack" is defined in the ADR's §3.7.

### Q118. Where the search for faithful outputs below 1.0 ends

- **From:** the implementer of WP2 part two, 2026-12-03, and the orchestrator. It concerns the
  exit the maintainer set for WP2 in Q108 (b): "a property test that every generated tree's own
  rendering, in every accepted form, scores 1.0, over trees built to make the texts overlap".
- **Where things stand.**
  - The implementation of ADR 0028 meets every independent reviewer expectation: 504 of 504
    for the two recall metrics and 720 of 720 for the re-derived `text_f1` cases.
  - Every corpus tree scores 1.0 on its own rendering in the 1,200 tree-and-form pairs tried;
    the run of all 84 accepted forms over the 200 trees is in progress.
  - The ADR went from version 4.1 to 4.7 while being coded. Each version closed gaps found by
    the property test or by a reviewer deriving cases by hand.
  - The property test builds trees from a very small vocabulary so that body, header, footer,
    footnote and merged-cell texts collide. Over its widest set of shapes it still fails: 40 of
    3,600 tree-and-form pairs in one sweep, from about ten distinct trees. The families:
    notes written inline whose text runs together with body text that has the same words
    (finding 11); a typed number on a body paragraph and on a header line before the same
    note text (finding 12); a linked number in a table cell beside a header "1", where the two
    orders that each fix one case break the other (finding 13). Findings 9 and 10 were
    recorded as limits L10 and L11.
- **Options:**
  - (a) Keep fixing the definition until the widest set runs clean. Open-ended: each of the
    last three versions fixed two or three shapes and the next sweep found two or three more,
    and some of what is left has no local rule that separates the two readings.
  - (b) Fix what "a tree's own rendering scores 1.0" is guaranteed for, and stop there: every
    corpus tree in all 84 accepted forms; both reviewers' sets; and the property test over the
    set of shapes that runs clean (up to version 4.4), which stays in the regular suite. One
    more revision of the ADR for findings 12 and 13, only if the author finds a local rule that
    moves no reviewer expectation. Everything else the wider search finds is recorded as a
    limit with its smallest tree, listed by an opt-in script, and put to the maintainer at the
    slice's checkpoint with Q110.
  - (c) Stop and reconsider the design: the field matches whole blocks and does not allocate
    single tokens between body, headers, footers and notes (Q89). Not a slice-1 option.
- **Field practice (checked 2026-12-03):** ParseBench-2 checks "that each page's annotations
  receive a perfect score when used as both the expected content and the parser output"
  (https://arxiv.org/abs/2611.17400): the self-score check runs on the benchmark's own
  documents, not on documents built to break it. Option (b) keeps exactly that check for the
  corpus and adds more.
- **Recommendation:** (b), provided the run of all 84 forms over the corpus is clean. If a
  corpus tree fails in an accepted form, that shape is fixed whatever is decided here.
- **Applied now:** the implementation is committed with the property test over the clean set
  of shapes, and the wider search in an opt-in script, so nothing is lost either way.
- **The corpus run, reported by the implementer on 2026-12-03:** generator 0.3.0, seed 2026,
  200 trees, 252 forms (the 84 accepted forms times the three placements of a text shared by
  header and footer): 50,400 of 50,400 tree-and-form pairs score 1.0 on every applicable
  metric, with no limit or open finding needed to explain any pair. The script is
  `tests/scoring/p1_corpus_all_forms.py` on the implementer's branch (opt-in). The condition of
  the recommendation is met. Re-run by the orchestrator at `1c227f3` on 2026-12-03 with the
  same result. The 50,400 pairs are 2,300 distinct renderings: most forms change nothing on a
  tree that lacks what the form varies, and equal renderings are scored once.
- **The residue, measured by the implementer on 2026-12-03** (script
  `tests/scoring/p1_widened_strategy.py`, opt-in, repeatable):
  - The widest search: 3,600 tree-and-form pairs; 1,397 fall under a named limit or open
    finding; 22 pairs from 6 trees fail outside them.
  - A correction: the narrower set of shapes is not entirely clean at volume either. The
    suite's own test (400 examples, fixed) passes; a sweep of 3,600 pairs finds 3 failing pairs
    from one tree of the L6 family.
  - Three families remain: a linked number in a table cell beside a header or footer equal to
    its text (finding 13; fixable in principle, but the obvious rule breaks a reviewer case); a
    content link glued to a body word beside header and footer texts split differently
    (inherent: the output cannot tell such a link from a reference); a heading that starts
    with a short number and a reference, with two notes of equal text (inherent: two notes
    with equal text are the same text).
  - Occurrence in the 200 corpus trees: none holds the shape of L1, L6, L7, L10, L11 or of
    findings 12 to 14; none holds any marker-shaped link into the document, any superscript
    digit in text, a heading or list item starting with a label-shaped word plus a reference,
    or two notes with equal first lines. One tree falls under finding 11's broad description
    and scores 1.0 in all 252 forms.
  - Finding 14, from two older property tests: a body paragraph "0" plus a link, beside a
    header "0": the reference rendering scores 2/5. The mirror of L11 on a body paragraph.
    Those two tests now skip trees with a marker-shaped link into the document or a
    superscript digit in text, pending this question.
- **The implementer's final report, 2026-12-03** (branch `s1-wp2b` at `1c227f3`, not merged):
  - Reviewer expectations: 504 of 504 and 720 of 720. The implementer's own allocation
    fixtures: 451 of 451. Full suite before the last fix: 7,479 passed, 1 failed (a list of
    metric names in an export test, fixed afterwards), 4 expected failures (findings 11 to 13
    and the SPEC version mark). The orchestrator re-runs the full check and the corpus script.
  - **Q64 does not hold outside the corpus.** Compared with scorers 1.1.0: of 338 faithful
    fixture cases none scores lower. Of 3,218 faithful outputs drawn by the older property
    tests' hostile strategy, 120 score lower on some metric: 25 in L11, 15 in finding 14, and
    80 in a wider family around them (a marker-shaped link into the document, or a superscript
    digit in text, beside a text equal to a header, footer or note line). No corpus tree holds
    any of these shapes, and every corpus pair scores 1.0, so within the corpus Q64 holds.
  - **Two existing property tests were narrowed.** `test_metric_properties` and
    `test_repeated_texts` now skip every tree with a marker-shaped link into the document or a
    superscript digit in text. That is wider than any named limit. It stands only until this
    question is answered.
  - Six files of earlier reviewers were re-derived for D1 by the implementer (26 cases, each
    marked `re-derived-by: implementer, pending reviewer check`). They go to a reviewer.
    **Checked on 2026-12-03:** the independent `text_f1` reviewer derived all 26 by hand from
    ADR 0028 version 4.7 and policy 0.2, with the expectations hidden, and agrees with every
    value; it found no case the ADR leaves open. The marks are changed to say so when the
    branch is merged.
  - **Full check by the orchestrator at `1c227f3`:** `ruff` and `pyright --strict` clean;
    `pytest` without the Docker tests: 7,480 passed, 102 skipped, 4 expected failures
    (findings 11 to 13 and the SPEC version mark), no failure. Of the skips, 101 are two
    allocation property tests on fixtures that lack a header, footer or a note text of their
    own. The reasons on the marks for findings 11 and 12 say "sent to the ADR's author"; they
    are held pending this question, and the wording is corrected at the merge.
  - **Re-run by the orchestrator at `1c227f3`:** both reviewer sets, 504 of 504 and 720 of 720,
    with the reviewer files unchanged from `s1`. Of the earlier `wp1` review set, the cases
    for the three other metrics stand as on `s1` (4 not met, the open disputes); its `text_f1`
    cases were written for policy 0.1 and are superseded by the 720 re-derived expectations.
- **What each option means for Q64 and for the narrowed tests** (added with the final report):
  - (a): Q64 stays as decided, for every faithful output. WP2 is not done until the 120 cases
    and the residue are gone, and the two tests run unnarrowed again.
  - (b): Q64's line is read with the same scope as P1: no faithful output among the fixtures,
    and no rendering of a corpus tree in an accepted form, scores lower than with 1.1.0. The
    wider family gets a name and a number in ADR 0028's list of limits, with its smallest
    trees pinned as limit tests, and the two tests skip exactly the named limits and nothing
    wider. The 120 cases are listed by the opt-in script.
  - The orchestrator's reading, not a measured fact: the shape matters for real documents
    (numbered citations that link to a bibliography entry are marker-shaped links into the
    document). The slice-1 corpus holds none (Q82), so slice 1 does not depend on it; a corpus
    of real documents would. Under (b) it goes to the checkpoint with Q82 and Q110 as an
    argument for the block-matching design question.
- **Decision:** (b), 2026-12-03. The maintainer's reason: "the corpus is synthetical at this
  point anyways and I don't want to keep solving hypothetical problems, and rather move faster
  towards the point where we can run real benchmarks and compare our results to other results."
  - The guarantee that a tree's own rendering scores 1.0, and Q64's line that no faithful
    output scores lower than with 1.1.0, hold for: every corpus tree in every accepted form,
    both reviewers' sets, the agreed fixtures and the suite's fixed property test.
  - Findings 11 to 14, the wider family around L11 and the two inherent residue families are
    written into ADR 0028's list of limits, each with its scope and smallest tree, and pinned
    as limit tests. No rule of the ADR changes. The orchestrator's reading of the reason given:
    the further revision for findings 12 and 13 that the option allowed is not attempted; if
    the ADR's author knows a candidate rule, it is noted in the limit's entry.
  - The two narrowed property tests skip exactly the named limits.
  - The limits come back at the slice's checkpoint with Q82 and Q110. Which of them occur in
    real documents is measured then, not argued now.

### Q111 to Q114. From WP3 (ADR 0029)

Raised by the WP3 agent on 2026-12-03. Under the maintainer's rule of that day (defer what
slice 1 does not depend on), none is put now; each keeps today's behaviour and comes back at the
slice's checkpoint, Q114 through the integrity audit.

| # | Question | Today's behaviour, kept | Alternative | Field practice (the agent's reading) | Why slice 1 does not depend on it |
|---|---|---|---|---|---|
| Q111 | Record in the score record which published limit an unscorable attempt exceeded | Not recorded; `docularity score` prints it | An optional reason field (a schema change). The agent recommends it, later | Inspect keeps a reason with every unscored score | No corpus document comes near a limit |
| Q112 | Past the `teds_policy` pair limit the whole attempt scores 0 | The status belongs to the attempt, as SPEC §3.3 says | `unscorable` per metric (a schema change) | Inspect keeps counts per scorer | No corpus document comes near the limit |
| Q113 | A mapping that repeats a key is refused in the run spec; in `adapter.yaml` and the producer description it is not | Left as it is | Refuse them there too (touches the adapter's descriptor). The agent recommends it | The YAML specification requires unique keys | No adapter or producer description repeats a key |
| Q114 | V6 treats an unscorable baseline attempt as a clean success | Left as it is | V6 refuses it, as it refuses a failed baseline attempt (a change to a verify check, so the maintainer's). The agent recommends it | — | A baseline's output cannot exceed a limit on this corpus. The integrity auditor (WP10) tries to pass `verify` with such a run; if it can, the change comes back with that evidence |

- **Q112, decision (maintainer, 2026-12-07, at the review of the S1.5 checkpoint):** (a), keep
  the status on the whole attempt for this slice, and take the question up in slice 2 together
  with the value of the pair limit ("going with your rec"). Put with it: since S15-Q15, five
  metrics apply the pair limit; no attempt of the S1.5 run is `unscorable`, so neither option
  moves a number today. Field practice: OmniDocBench is per metric (a table whose TEDS runs
  out of time scores 0 on the two TEDS values only; `src/metrics/cal_metric.py` at commit
  `3b9b0bb6c778fff2a28c9123e2616443f1888296`), and Inspect keeps unscored counts per scorer
  (the WP3 agent's reading). The cost of keeping it, on real documents: one long table that
  an engine does not reproduce exactly (beyond about 280 rows of 6 columns) gives its document
  the worst value on every metric, text included, and only in a run that computes a table
  metric. Both this and the limit's value are settled by the table sizes of real documents;
  if they reach the limit, the orchestrator expects to recommend "per metric" then.

### Q115 to Q117. From the first part of WP2 (ADR 0030)

Raised by the implementer on 2026-12-03 and handled under the maintainer's rule of that day.

| # | Question | Outcome | Reason |
|---|---|---|---|
| Q115 | An engine writes a list as plain paragraphs with a typed bullet or number (`· item`). ADR 0022 A4 makes typed labels free "at the start of a list item". Does that extend to such paragraphs? | No for slice 1: A4 is kept as decided. The slice-1 run counts how often engines write lists this way; reviewed with Q79, Q80, Q81, Q84 and Q86 | It could affect slice-1 scores only through what engines write, and the recommendation is to keep the decided rule and measure |
| Q116 | Policy §5 lists "apply NFC" before "remove default-ignorable code points". Removing them first lets a base letter and a combining mark that are separated by a zero-width character compose. | As built: removed first, then NFC. The result equals "NFC, remove, NFC again", which follows the listed order and its stated reason ("their presence or absence cannot be an error"). A clarifying sentence for §5 is added to Q107 | No corpus document is known to hold such a sequence |
| Q117 | Word writes some bullets as private-use characters (U+F0B7, U+F0A7). Do they count as list labels? | Yes, as built | A4 already says "the label shape is versioned in code"; this is inside that |

**Reviewed against the slice-1 run, 2026-12-04** (`docs/checkpoints/S1-shape-counts.md`). Of the
six questions kept "reviewed against the slice-1 run" (Q79, Q80, Q81, Q84, Q86, Q115), four
shapes occur in no output (Q79, Q80, Q84, Q86), and the form Q81 compares is written by no
engine. Q115's shape is written by one engine in all 130 documents that have lists: 10,166
label-led paragraphs, against 10,166 list items in the ground truth; the labels are 14,564
tokens that count as text under the rule kept today. Q115 therefore goes back to the maintainer
at the checkpoint with options (S1.md, section 8b); nothing was changed.

- **Q115, decision (maintainer, 2026-12-04, at the review of the S1 checkpoint, with the run's
  evidence):** (a), keep. A typed label is free only where the output marks a list item; in a
  plain paragraph it is text. The cost is known: one engine writes all 10,166 list items of
  the corpus this way, and the labels are 14,564 tokens, up to 73% of its 20,054 extra tokens
  in the 130 documents with lists. The question returns in S1.5 with what normalized edit
  distance gives for the same outputs, and the report's known limitations state the effect
  when S1.5 regenerates the report. Field practice checked for this answer: olmOCR-Bench,
  "Markdown syntax is allowed, but ignored" (README of `olmocr/bench`, read 2026-12-04), which
  says nothing about a label typed into a paragraph; no convention was found for (b).
- **Q115, decision (maintainer, 2026-12-07, at the review of the S1.5 checkpoint, with the
  `ned` evidence):** (a), keep, and decide it on real documents in slice 2 ("sounds good", to
  that recommendation). Evidence shown: one engine writes all 10,166 list items this way; its
  `ned` is 0.0102 overall and 0.0603 in `nested-lists`, 0.002 to 0.007 in the other seven
  categories, against 0.0000 to 0.0004 overall for the other three engines; its `text_f1` is
  0.9819. The 0.06 is an upper bound on what the rule costs in that category: `ned` was not
  computed with the labels freed. The report's known limitations state the effect.

### Q107. Two sentences owed to SPEC §3.3 and policy §2

- **From:** Q63 and Q98.
- **Question:** two decisions settle points the documents do not state. Both documents are the
  maintainer's, so the wording needs approval.
  - SPEC §3.3: an adapter's image is built from its directory without `adapter.yaml`,
    `README.md` and `tests/` (Q63).
  - Policy §2: a header and a footer with the same words are the same text, however the words
    are split into paragraphs (Q98).
- **Added 2026-12-03, from WP3 (ADR 0029, at its end):** five more sentences proposed for the
  SPEC: where the output limits are defined and published (§3.3); that each attempt identity
  runs once (§3.3); that the run refuses a stale adapter pin (§3.3, Q104); that a mapping
  repeating a key is an error (§3.4); "failure rate and unscorable rate" (§3.9).
- **Added 2026-12-03, from the first part of WP2 (Q116):** one sentence for policy §5, that
  NFC is applied again after the ignorable characters are removed.
- **State:** all wording is put to the maintainer together at the slice's checkpoint, when
  SPEC v0.2 is closed.
- **The wording proposed, 2026-12-04.** Every sentence states a decision already taken or what
  the code already does; none changes behaviour. Nothing is applied until approved.

  | # | Where | Proposed text | States |
  |---|---|---|---|
  | 1 | SPEC §3.3, Packaging, after the list | "The image is built from the files of the adapter's directory without `adapter.yaml`, `README.md` and `tests/`." | Q63, ADR 0026 |
  | 2 | SPEC §3.3, Output limits, added | "They are defined in `src/docularity/adapters/limits.py` and published in `docs/adapter-contract.md`; their version is recorded in every scoring receipt." | ADR 0029 |
  | 3 | SPEC §3.3, No retries, added | "The runner runs each attempt identity once; only running the same run spec again on the run directory, after an infrastructure failure, executes an attempt that has no record." | ADR 0029 |
  | 4 | SPEC §3.3, after the outcome rules | "`docularity run` refuses to start when an adapter's pinned image does not carry the revision of the adapter's current build inputs." | Q104 |
  | 5 | SPEC §3.4, run spec, added | "A mapping that repeats a key is an error." | ADR 0029 |
  | 6 | SPEC §3.5, Aggregation, second item | "resample trees (a tree brings every document rendered from it)" in place of "resample documents" | D4, ADR 0031 |
  | 7 | SPEC §3.7, row `raw-text`, added | "`region_recall` ≥ 0.9; `footnote_recall` ≥ 0.9" | D2 |
  | 8 | SPEC §3.7, below the table, added | "The oracle row (§3.9) must score at least 0.99 on every metric that applies. A baseline attempt that failed or is unscorable fails the check as well: the bounds were not judged." | D3, Q114 |
  | 9 | SPEC §3.8, V4 | "…reproduces the report, failures included, for every group the report shows: engines, categories, producers and the oracle row." | Q121 |
  | 10 | SPEC §3.8, V10, added | "The manifest is exactly what the generator writes for one seed, one size and its producers." | Q122 |
  | 11 | SPEC §3.8, V11, added | "The revision label of each image equals the hash of its adapter's build inputs in the verifying checkout." | Q104 (d2) |
  | 12 | SPEC §3.9, per-engine table | "failure rate and unscorable rate" in place of "failure rate" | D8, ADR 0029 |
  | 13 | Policy §2, row "Headers / footers", added | "A header and a footer with the same words are the same text, however the words are split into paragraphs." | Q98 |
  | 14 | Policy §5, step 4, added | "NFC is then applied once more, so that a letter and a combining mark that such a character separated compose." | Q116 |
  | 15 | Policy §2, layout only | The rows "Images" and "Comments / tracked changes" stand below §2.1 and no longer belong to a table; they move back into the table of §2. No word changes. | found 2026-12-04 |

- **Versions.** Options: (a) SPEC and policy stay 0.2, with a dated line in the policy's
  changelog ("0.2, clarified 2026-12-04: …"); (b) policy 0.3 and SPEC 0.3. The policy version
  is part of every tree's provenance and of the receipt, so (b) changes the corpus manifest
  hash and needs the S1 run and the golden run to be made again, for sentences that change no
  score. Recommendation: (a).
- **Field practice (for the version question):** Semantic Versioning asks for a new version
  for any change to a released version's contents ("Once a versioned package has been released,
  the contents of that version MUST NOT be modified", https://semver.org, item 3). Nothing of
  docularity is released yet (no remote, no published run), which is why (a) is open at all;
  after the first published run the same change would be a new version.
- **Decision (maintainer, 2026-12-04, at the review of the S1 checkpoint):** all fifteen
  sentences are approved as worded, with (a): SPEC and policy stay 0.2. Applied to `SPEC.md`
  (items 1 to 12, and a dated note in its status line) and to
  `docs/representation-policy.md` (items 13 to 15, and a dated entry in its changelog). No
  code, test, corpus or run changed. Items 9 and 11 state what was decided; the two places
  where the code is stricter (V4 without `oracle.jsonl`, V11 on an image it cannot resolve)
  are put for confirmation later in the same review, and a clause is added if confirmed.

### Q108. How to go on with ADR 0028 after version 3 failed on paper

- **From:** the third paper round, 2026-12-03 (`docs/reviews/0028-paper-review-round-3.md`). At
  Q89 the maintainer was promised this question before a fourth version is started.
- **What the round found:** both reviewers say "not ready to code", and both say the design of
  Q89 (c) stands and the fixes are local. Every re-derived faithful case of the 185 reviewer
  cases reaches 1.0. The failures are new variants:
  - a tree's own rendering below 1.0 in three shapes (a reference directly after a full stop
    with overlapping note and header texts; a body paragraph that starts with a label-shaped
    word and then repeats a note's text, which follows from Q96 and Q100; a claim that splits
    the body's own copy of a repeated header);
  - a one-word body loss multiplied when a header equal to the title is repeated;
  - one step that can be read two ways, and two smaller ones;
  - gaps in the proposed SPEC §3.6 wording;
  - two leniencies to record as limits (Q110) and one policy edge (Q109).
  Two of the three main causes were found by both reviewers independently, and by the author.
- **Options:**
  - (a) A version 4 on paper with these fixes, then a full fourth paper round by both
    reviewers, before any code. Each round so far has found new shapes by hand; nothing says
    the fourth is the last.
  - (b) A version 4 on paper with these fixes, confirmed by both reviewers on their own
    findings only. Then WP2 is coded test-first against it, with the search for further shapes
    done by machine: a property test that every generated tree's own rendering, in every form
    the policy accepts, scores 1.0 on every applicable metric, run over trees built to make
    body, header, footer, footnote and merged-cell texts overlap; the reviewers' 185 cases and
    every counterexample of the three paper rounds as fixtures; the tests that need no
    internals which the second reviewer proposed; and the independent scorer review afterwards.
    WP2's exit criteria stay as decided in Q64 and Q88.
  - (c) Stop and simplify the rule set first, for example by taking back Q96 (typed labels),
    which caused one of the three failures.
- **Field practice (checked 2026-12-03):** ParseBench-2 develops its metrics by testing each
  revision of the implementation against fixed targets ("with the targets fixed and the
  implementation free to change") and checks by machine that annotations score perfectly
  against themselves (https://arxiv.org/abs/2611.17400). No source was found for certifying a
  metric definition on paper.
- **Recommendation:** (b).
- **Decision:** (b), 2026-12-03. Version 4 is written with the fixes of round 3 and confirmed by
  both reviewers on their own findings only. WP2 is then coded test-first against it, with a
  property test that every generated tree's own rendering, in every accepted form, scores 1.0
  (over trees built to make the texts overlap), the 185 reviewer cases and every counterexample
  of the three rounds as fixtures, and the independent scorer review afterwards. This replaces
  "a clean paper round before any code" of Q88 (c); WP2's exit criteria stay as decided.

### Q109. A note written inline in every copy of a duplicated merged cell

- **From:** the second reviewer of paper round 3.
- **Question:** the policy accepts a merged cell written with its value repeated in every
  covered cell (§4.1), and a footnote written inline at its reference (§2). Together: cell "a"
  plus reference plus " b" over two rows, note "c", written `a c b` in both cells. Is the
  second inline "c" part of the sanctioned copy, or a repeated footnote text that costs
  precision (Q93)?
- **Options:** (a) part of the copy, free, as Q65 (b) makes its marker; (b) it costs precision
  (0.8 in the example).
- **Field practice:** GriTS and RD-TableBench repeat a spanning cell's whole value into every
  cell it covers (ADR 0022); no benchmark combines that with inline notes. (a) is with the
  grain by analogy.
- **Recommendation:** (a); the reviewer recommends the same.
- **Decision:** (a), 2026-12-03. A note written inline in a sanctioned copy of a merged value is
  part of that copy and free. A note's text written twice anywhere else still costs precision
  (Q93).

### Q110. Known limits found in round 3, for acceptance

- **From:** both reviewers of paper round 3.
- **Deferred, 2026-12-03:** none of the shapes occurs in the corpus. Version 4 of ADR 0028
  records the limits that remain, each with its smallest example; they are put to the
  maintainer at the slice's checkpoint with the other deferred questions.
- **The limits version 4 records (its §8):**
  - L1: a footnote reference written apart from its word (with a space before it) can be read
    as text where a header, footer or note line fits, and a tree's own rendering can then lose
    a body occurrence. Not fixable locally. The slice-1 generator never puts a space before a
    reference.
  - L2: a lost body word is hidden when a footer holding a linked number is written twice.
  - L3: a body sentence that loses its first words and is left equal to a header text, with an
    inline note, is read as a header copy (0, 1, 0).
  - L4: a dropped header whose words are written scrambled elsewhere is credited.
  - L5: a label released to the body can be taken from a note that was kept (the slice-1
    generator never produces the shape).
  - X3: the body may claim a short footer or note that holds a linked number when it needs all
    of its plain tokens.
  - L6, added in the final revision: a heading or list item that is a short number plus a
    footnote reference, where the output types the note's label with the same number: the
    number is read as the label (2/3, –, 1), and a lost number goes unnoticed in that shape.
    Table cells are not affected; that case (a cell "12" plus reference, written with the note
    inline) failed in version 4 and is fixed.
  - L7, added in the final revision: a label-shaped first word directly before an accidental
    occurrence of a note's first line.
  - L8, added in version 4.2 (2026-12-03): a footer line that is a label-shaped word plus a
    note's exact text; if the note is missing and the footer is written twice, one footer copy
    stands in for the note (1, 1, 1 where the policy gives 1, 1, 0). It is the price of closing
    a hole in which the tree's own rendering lost that footer.
  - L9, added in version 4.3 (2026-12-03): a damaged copy of a header or footer line can hide
    what the body lacks, in defective outputs only (0.5 where the policy gives 2/3).
  - L5 is widened in version 4.3: a lone "(1) Tax included." is both a body unit and the typed
    note; when the body unit is lost, the note is taken for it (1, –, 0 where the policy gives
    4/7, –, 1).
  - L10, added in version 4.6 (2026-12-03): a footnote whose whole text is a marker-shaped
    element (a superscript digit), written inline at its reference, is not found (1, –, 0 where
    the policy gives 1, –, 1). Written with its label at the end it is found.
    **Widened on 2026-12-03 by the orchestrator, under the deferral rule** (finding 9 of the
    implementation): the limit covers every footnote whose first line is made only of
    marker-shaped content. With notes "²" and "² ²" on one paragraph, the tree's own rendering
    with Markdown references and notes at the end scores `text_f1` 2/3 and `footnote_recall`
    1/3. The alternative was a change to the cover rule that limit L1 depends on. The generator
    never writes such a note.
  - L11, recorded on 2026-12-03 by the orchestrator, under the deferral rule (finding 10 of the
    implementation; not yet in the ADR's text): a header or footer line with a linked number
    before punctuation, beside another line that equals it with the link left out. Header
    "Annual [1](#p1)." and footer "Annual.": the tree's own rendering scores `region_recall`
    2/5, because the header block is read as the footer's text. It is the other side of L1: the
    output cannot tell a reference glued before punctuation from a content link. The
    alternative, a change to the order of the cover criteria, was not tested. No corpus tree is
    known to hold a link into the document; the run of all accepted forms over the corpus
    trees is the check.
- **Candidates:**
  - A dropped header whose words are written scrambled elsewhere is credited, when the body's
    own text holds a similar stretch (the partial-credit rule picks a stretch by position but
    draws credit by token type).
  - A lost body word is hidden when a footer holding a linked number is written twice (the
    analogue of Q103).
  - A body sentence that loses its first words and is left equal to a header text, with an
    inline note, is read as a header copy: body 0, footnote 0, where the loss is two words.
- **Decision:**

## Open, not applied

- **Limits added under Q118 (b), 2026-12-03** (ADR 0028 version 4.8, §8.1, merged at
  `1ecd880`; no rule changed). All affect faithful outputs; none occurs in the corpus.
  - L6 is widened (it takes in the heading residue family) and L10 and L11 are written into the
    ADR as recorded above.
  - L12 (finding 11), L13 (finding 12), L14 (finding 13), L15 (finding 14, the mirror of L11 on
    a body unit), L16 (marker-shaped content anywhere beside a header, footer or note; the
    family the older property tests skip), L17 (equal header and footer text split
    differently; needs no link), L18 (a merged cell with a reference, and a cell of the same
    words after its first copy, in forms with inline notes and duplicated merged cells).
  - **L16 is wide, and that matters beyond slice 1** (the orchestrator's note): its scope is
    any tree whose text holds a superscript digit or a marker-shaped link and which has a
    header, footer or footnote. A real document with "m²" and a page header is inside it. Many
    trees inside it score 1.0; the author could not state a narrower scope with confidence.
    Inside L16 the deletion property can fail as well (112 of 4,500 hostile trees). No corpus
    tree is inside it. It goes to the checkpoint first among the limits.
  - **Part one's re-derived cases, 2026-12-04:** ten cases the implementer re-derived in WP2
    part one (eight for normalization, two for `teds_policy`) had never been checked. The
    `text_f1` and `teds_policy` reviewers derived them by hand and agree with all ten. No case
    in `tests/fixtures` is marked as pending any more.
  - **Merged, 2026-12-04:** WP2 part two is in `s1` at `fda08aa`. The tests exclude exactly the
    named limits; the widest search (3,600 pairs) has no failing pair outside them; the corpus
    run is unchanged (50,400 of 50,400 at 1.0); the scorer is byte-identical to the reviewed
    `1c227f3`. The three expected failures for findings 11 to 13 are now limit tests.
  - The author rates L12, L13, L14, L17 and L18 fixable, and L6 inherent; L10, L11, L15 and L16
    "inherent so far". Candidate rules are noted, not applied, for L13 (step A2' spends a body
    unit's releases first on blocks that equal no header or footer line) and L14 (in B2, an
    occurrence whose kept element is the unit's own content link is not demoted).
### Q104. A check that a pinned image still matches its adapter's files

- **From:** the discussion of Q63, 2026-12-03.
- **Question:** every image the harness builds carries a `revision` label, the hash of exactly
  the files it was built from (ADR 0026 §4). Nothing compares that label with the adapter's
  files as they are now. After an edit to `entrypoint.py` without a rebuild, the pin in
  `adapter.yaml` names an image built from older files, and nothing says so.
- **Options:**
  - (a) No check; whoever edits an adapter rebuilds it.
  - (b) A warning, in `docularity adapter test` and at the start of `docularity run`, when the
    hash of the current build inputs differs from the pinned image's `revision` label. No
    rebuild is needed to compute it.
  - (c) The same comparison as part of `docularity verify` (a new check, or part of V2), so a
    run made with a stale pin fails verification. Adding or changing a verify check is the
    maintainer's decision.
- **Field practice (checked 2026-12-03):** package managers treat a pin that no longer matches
  its source as an error where builds must be reproducible. npm: "If dependencies in the
  package lock do not match those in package.json, npm ci will exit with an error, instead of
  updating the package lock" (https://docs.npmjs.com/cli/v11/commands/npm-ci). Cargo's
  `--locked` "will exit with an error" if the lock file would change, for "environments where
  deterministic builds are desired, such as in CI pipelines"
  (https://doc.rust-lang.org/cargo/commands/cargo-build.html). A warning is weaker than that.
  The run already refuses to start when the corpus manifest differs from its pin.
- **Options as put to the maintainer:** (a) no check; (b) a warning; (c) `docularity run`
  refuses to start and names the rebuild command, and `adapter test` reports the same; (d) as
  (c), plus a check in `docularity verify` from a new receipt field.
- **Applied now:** (a) in effect, until WP3 lands.
- **Decision:** (c), 2026-12-03, built with WP3. Whether `verify` must check it too (d) is
  judged at the integrity audit (WP10): the auditor tries to pass `verify` with a run made on a
  stale pin; if it can, the change to the check comes back to the maintainer with that
  evidence.

### Q65. Markers inside a sanctioned copy and the marker budget (metric definition)

- **From:** WP1.
- **Question:** a marker set apart inside a repeated merged-cell value counts against the
  existing budget of three markers per footnote, as in 1.1.0 and 1.2.0. A value spanning three
  rows, written with its marker in every cell, is four marker elements, and the fourth costs
  precision. Policy §4.1 sanctions the duplicated form, so such an output arguably deserves 1.0.
- **Confirmed by the `text_f1` review, and larger than first thought.** Five reviewer cases
  fail on it, on 1.1.0, the reviewed 1.2.0 and the WP1 code alike. With Markdown footnote
  syntax, two copies are already too many: `| Wert[^1] | a |` over `| Wert[^1] | b |` renders
  to two references and two back-links, four marker elements, and scores 0.909. That is the
  very number Q59 was raised for; the Q59 work passes the `<sup>` spelling only because it has
  exactly three elements.
- **Options:**
  - (a) Keep the budget as it is.
  - (b) Markers set apart inside absorbed surplus copies are free.
  - (c) Raise the budget by two elements (the reference and its back-link) for each footnote
    reference a surplus copy carries. Only merged cells can carry one.
- **Field practice:** GriTS and RD-TableBench repeat a span's value into every covered cell;
  OmniParseBench treats markers as free; no benchmark has a marker budget.
- **Field practice (research agent, 2026-12-02):** confirmed that no benchmark has a marker
  budget. Datalab's Omni Parse Bench frees markers without counting them: a present test
  "retries with a footnote marker, written in brackets or set as a superscript, dropped where
  it falls inside a phrase" (its `docs/design.md`). No practice found for the question itself;
  (c) is stricter than that benchmark, which sits nearer to (b).
- **Recommendation:** (c), built in WP2. It is the narrowest change that makes every sanctioned
  form score 1.0; (b) frees more than the copies need. The `text_f1` reviewer recommends (c),
  the implementer (b).
- **Applied now:** (a), unchanged behaviour. No corpus tree has a merged cell with a reference.
- **Decision:** (b), 2026-12-03: markers set apart inside an absorbed surplus copy are free.
  Chosen over (c) for consistency with Q95 (markers inside a found header, footer or footnote
  are free) and because it is nearer to the field, where markers are not counted. Built in WP2.
- **Reading recorded on 2026-12-03 (ADR 0028 version 4):** in Markdown footnote syntax every
  reference produces a back-link in the notes section, outside the copy. The back-link of a
  freed reference is free as well. Without that, the duplicated form with Markdown references
  (the reviewer case `pipe-dup-md-all-four`) scores 18/19, and this question was raised to make
  that form score 1.0. No corpus tree has a merged cell with a reference.

## Applied as recommended

### Q66. Two version tests are red until the code implements 0.2

- **From:** the baseline check at the start of this work.
- **Question:** the documents were bumped to policy 0.2 and SPEC v0.2 in `d8dbfd5`, while
  `versions.py` still says 0.1 for both. `tests/test_versions.py` compares them, so two tests
  have failed since then. "Green on every commit" cannot hold literally until the code catches
  up: the policy version with WP2, the spec version when the rest of the slice lands.
- **Options:**
  - (a) Leave them red, and treat "everything passes except exactly these two" as green.
  - (b) Mark them as strict expected failures, so the suite reports green and turns red the
    moment a constant is bumped.
  - (c) Bump the constants now. Rejected: receipts would claim a version the code does not
    implement.
- **Field practice (checked 2026-12-03):** pytest documents this mechanism: "An xfail means
  that you expect a test to fail for some reason", and with `strict` an unexpected pass "will
  … fail the test suite" (https://docs.pytest.org/en/stable/how-to/skipping.html).
- **Recommendation:** first (a); changed to (b) on 2026-12-03, because "all green except two"
  had to be repeated in every brief and read by eye in every result.
- **Applied now:** (b).
- **Decision:** (b), 2026-12-03. Both tests carry a strict expected-failure mark that names this
  question. "Green" is literal again: no failures, 2 expected failures. Each mark is removed in
  the commit that bumps its constant (the policy version with WP2, the SPEC version when the
  slice lands).

### Q67. The `source` label while there is no remote

- **From:** WP6, ADR 0026 §6.
- **Question:** the OCI `source` label names where an image's source can be found. The
  repository has no remote.
- **Options:** (a) leave the label out until `[project.urls] Source` exists in `pyproject.toml`;
  (b) write an empty value.
- **Field practice:** the OCI annotation spec allows both; registries read the key once images
  are pushed.
- **Checked 2026-12-03:** every annotation is optional, and "While the value MUST be present, it
  MAY be an empty string" (https://github.com/opencontainers/image-spec/blob/main/annotations.md).
  Neither option goes against the specification.
- **Recommendation:** (a).
- **Applied now:** (a), merged.
- **Decision:** (a), 2026-12-03. The label is left out until `[project.urls] Source` exists in
  `pyproject.toml`.

### Q68. Always building without the layer cache

- **From:** WP6, ADR 0026 §1.
- **Question:** a cached build produced a different digest (a copied file keeps its time, and
  the cache key ignores it), so `docularity adapter build` always builds without the cache. A
  docling build then takes about 3.5 minutes and downloads about 1.5 GB.
- **Options:** (a) keep it; (b) add a cached development build that is never pinned.
- **Checked 2026-12-03:** Docker's build guide gives `--no-cache` as the way to rebuild "all
  layers from scratch" (https://docs.docker.com/build/building/best-practices/); the cache is
  the everyday default. Neither option goes against the grain.
- **Recommendation:** (a) for slice 1, since builds are rare.
- **Applied now:** (a), merged.
- **Decision:** (a), 2026-12-03. One build path, always without the cache. A cached development
  build can be added later without touching a pin.

### Q69. The LibreOffice half of the corpus depends on the machine's architecture

- **From:** WP4b, ADR 0025 "Questions for the maintainer".
- **Question:** the producer image digest differs between arm64 and amd64, and LibreOffice
  writes the platform into `docProps/app.xml`, so the LibreOffice documents differ between
  architectures. The python-docx half is the same everywhere.
- **Options:**
  - (a) Accept it for S1 and disclose it with the local image pins, as for adapters.
  - (b) Replace the platform token during repacking.
  - (c) Build and run the image for one platform only.
- **Field practice:** publish images and pin them by registry digest (ADR 0022, C3).
- **Checked 2026-12-03:** fixing one platform is a real practice: EvalScope's documentation for
  SWE-bench says that for one dataset it "always uses `x86_64`" and otherwise auto-detects the
  host architecture (https://evalscope.readthedocs.io/en/latest/third_party/swe_bench.html). So
  (c) has a precedent; (a) is the usual state before images are published. Whether the platform
  token is the only difference between architectures has not been tested.
- **Recommendation:** (a) now; (b) plus a multi-platform image pinned by its index digest when
  images are published.
- **Applied now:** (a).
- **Decision:** (a), 2026-12-03, for slice 1. The manifest hash `12f95fd9…56d3` is the arm64
  one; the report discloses that a slice-1 run cannot be reproduced byte for byte on amd64.
  (b) or (c) is settled when images are published.
  **The pinned hash changed on 2026-12-04, the corpus did not:** each manifest entry records
  the policy version its ground truth was written under, and that went from 0.1 to 0.2 with
  WP2. Regenerated with the same generator and seed, all 400 entries equal the frozen ones in
  every other field (document hash, ground-truth hash, tags, producer versions), and
  `corpus validate` passes. The S1 run spec pins the new manifest hash `c9799d2f…18fb`
  (arm64).

### Q70. LibreOffice headings carry outline numbering

- **From:** WP4b, ADR 0025 "Questions for the maintainer".
- **Question:** LibreOffice writes every DOCX heading with its outline numbering (format
  "none", no visible label). An engine that treats any numbered paragraph as a list item could
  misread headings. The fidelity check accepts it, because nothing visible differs.
- **Options:**
  - (a) Keep it: it is the real-world difference a second producer is meant to expose.
  - (b) Avoid it with non-built-in heading styles, which also hides the headings from readers
    that look for "heading N".
- **Recommendation:** (a), named in the report's breakdown by producer (WP5).
- **Applied now:** (a).
- **Decision:** (a), 2026-12-03. Kept as LibreOffice writes it; the corpus is not shaped around
  what an engine can read. The report's breakdown by producer names the difference. No field
  practice was found to check this against.

### Q71 to Q75. Every Eval Ever export

All five are written out with options and field practice in ADR 0027, "Questions for the
maintainer", which also says where each choice lives in `src/docularity/export/eee.py` and what
a change touches. They are meant to be decided with the S2 spec.

| # | ADR 0027 | Question | Applied now | Alternative | Decision |
|---|---|---|---|---|---|
| Q71 | 1 | Publisher and evaluator relationship, both required by the schema | `unknown` / `other` | Export-time options in S2; or fields in the run spec or receipt (a schema change) | |
| Q72 | 2 | The engine's developer in the model id | `<adapter>/<adapter>-<version>` | A `developer` field in `adapter.yaml` (a contract change); or their registry (network) | |
| Q73 | 3 | Baselines in the export | Exported, marked `role: baseline` | Leave them out | |
| Q74 | 4 | The corpus has no name | `docularity-corpus` plus the manifest hash | `name` and `version` in the manifest (a schema change) | |
| Q75 | 5 | The oracle row | Not exported | Export it as an evaluation | |

**Decision for all five, 2026-12-03:** the deferral to the S2 spec is confirmed; each stays as
applied. One note for that decision: Q73 as applied goes against the format's own guide, which
treats a published random baseline as an exclusion, not an evaluation. The S2 decision starts
from "leave baselines out of what is submitted"; the local export keeps them, so that its counts
equal `attempts.jsonl`.

## From the independent review of WP1

All four reviews are in: `heading_f1` 99 of 100 hand-derived cases met, `table_cell_f1` 92 of
93, `teds` 105 of 110, and `text_f1` over three rounds, 164 of 185 on the latest code. The
fixtures are staged in `/tmp/claude-501/wp1-review/` until they are merged.

- **Q58 (c) and Q59 hold in `heading_f1`, `table_cell_f1` and `teds`:** every sanctioned
  marker spelling, nesting and merged-cell form scores 1.0, and every leniency probe costs what
  the reviewer derived. None of their seven failing cases comes from the Q58 or Q59 work; they
  are behaviour the scorers already had in 1.1.0 or the reviewed 1.2.0.
- **`text_f1` does not pass yet.** Two defects are in the WP1 code and are being fixed (see
  "Needing no decision"); the other failures predate it and are Q65 and Q83.
- **None of the disputed shapes occurs in the corpus** (generator 0.3.0, seed 2026, 200 trees,
  186 tables): no table of references only, no cell holding only a reference, no merged cell
  with a reference. 33 headings and 23 cells hold a reference next to text.
- **All are metric definitions, so none is applied.** The recommended answers are proposed for
  WP2, where every metric's version is bumped anyway.

### Q76. A long run of superscript digits is cut into marker-sized pieces

- **From:** the `heading_f1` review; the projection is shared by all four metrics.
- **Question:** the marker grammar allows a number of 1 to 3 digits, but a longer run of
  Unicode superscript digits is cut into pieces of at most three, and each piece may be set
  apart. In a document with footnotes, `# Report¹²³⁴` therefore scores 1.0, while
  `# Report<sup>1234</sup>` scores 0.0. The written definition says "a number" and gives no
  length.
- **Options:**
  - (a) A maximal run is one element, marker-shaped only with 1 to 3 digits, as for `<sup>`.
  - (b) Any length is a marker everywhere, which makes `Results <sup>2024</sup>` droppable.
  - (c) Keep the cutting and document it.
- **Field practice (research agent, 2026-12-02):** no benchmark documents a rule on the length
  of a superscript run. Omni Parse Bench turns `<sup>` into a space and folds Unicode
  superscripts by NFKC ("m² → m2") without counting digits. No practice found.
- **Recommendation:** (a). It makes the spellings agree and is the stricter reading.
- **Applied now:** (c) in effect, undocumented. The generator puts no superscript digits into
  content.
- **Decision:** (c), 2026-12-03: keep the cutting and write it into the definition (WP2). The
  recommendation changed from (a): under (a) two adjacent references to notes 10 and 11 in
  Unicode superscripts (`¹⁰¹¹`, one run of four digits) would count as content and cost
  precision, although the same references written with `<sup>` are two free elements. `<sup>`
  marks where a reference ends; Unicode digits cannot. Each piece counts against the marker
  allowance, and a run that matches content is still read as content. This rests on a reading
  of the definition, not on a test run; WP2 adds the fixture.

### Q77. A table of references only, written with the notes inline

- **From:** the `table_cell_f1` and `teds` reviews (the same root cause).
- **Question:** a ground-truth table whose cells hold only footnote references "is no table"
  (ADR 0015, Q60). If an engine writes it with the notes inline, which policy §2 accepts, the
  output table has no partner and its cells count as wrong: `table_cell_f1` 2/3 and `teds` 0.5
  in the minimal case. Writing the markers, or leaving the table out, scores 1.0. `heading_f1`
  already treats the analogous heading as not added.
- **Options:**
  - (a) Treat it like a soft line: it may be paired, holds no units, and its cells accept a
    marker or the inline note.
  - (b) Do not count an unpaired output table whose text is footnote text. More lenient: any
    table could absorb a note.
  - (c) Keep the behaviour and record it as a known limit.
- **Field practice (research agent, 2026-12-02):** nothing found. OmniDocBench leaves out
  `table_footnote`, but those are notes below a table, not a table of references.
- **Recommendation:** (a), for both table metrics.
- **Applied now:** (c) in effect. No corpus tree has such a table.
- **Decision:** (a), 2026-12-03, for both table metrics. No slice-1 score depends on it, so it
  is built with WP2 only if the pairing work there (B3) makes it cheap, and otherwise after the
  slice.

### Q78. A row or column that holds only markers

- **From:** the `teds` review; the `table_cell_f1` review read the definition the other way.
- **Question:** an output column that holds only a footnote marker (`| Revenue | ¹ | 100 |`)
  counts as structure. It costs 3/16 in `teds`, and in `table_cell_f1` it shifts every column
  to its right (1/3 in the reviewer's case). The same column left empty scores 1.0. Policy §2
  says the marker is "neither rewarded nor penalized"; the grid's definition says a line is
  empty when "no position holds anything", and a marker is something held.
- **Options:**
  - (a) Keep: a marker-only line is structure.
  - (b) A line with no content, markers taken as markers, is treated like an empty line.
- **Field practice (research agent, 2026-12-02):** **(b) goes against TEDS and GriTS.** TEDS
  was built to count empty cells (the adjacency metric "cannot detect errors caused by empty
  cells", https://arxiv.org/abs/1911.10683 §II), and its cell content treats HTML tags as
  tokens, so a `<sup>` marker makes a cell non-empty. GriTS: "DAR mostly ignores the insertion
  of contiguous blank cells into a table, while TEDS does not" (https://arxiv.org/abs/2203.12555).
  (b) agrees with the ICDAR 2013 adjacency metric and extends the deviation ADR 0022 §E
  already accepted (blank lines ignored).
- **Recommendation:** (b), for both table metrics alike. It is more lenient, so an inserted
  marker-only row would no longer shift a table. **To be reconsidered against the finding
  above when the question is decided.**
- **Applied now:** (a).
- **Decision:** deferred, 2026-12-03 (the maintainer: "defer any questions where slice-1 has no
  dependency/impact"). No ground-truth cell of the corpus holds only a reference, so no
  faithful output has a marker-only row or column. The behaviour stays (a), which is also the
  reading of TEDS and GriTS.

### Q79. A note written inline, but in parentheses or not exactly at its reference

- **From:** the `table_cell_f1` and `teds` reviews. It would apply to `heading_f1` and
  `text_f1` as well. **Touches policy §2**, which says only "Inline placement of the footnote
  text is also accepted."
- **Question:** an inline note is accepted only as its exact text at the reference's position.
  `Revenue (Audited.)` scores 63/65 in `teds`; a note at the end of the cell, or in parentheses,
  makes a `table_cell_f1` cell wrong.
- **Options:**
  - (a) Exact placement only, as now, and say so in policy §2.
  - (b) Also accept brackets or parentheses around the note at its reference.
  - (c) Accept the note anywhere in the cell.
- **Field practice (research agent, 2026-12-02):** the Markdown specifications define an inline
  note as a note in brackets at its reference, rendered as an ordinary footnote: Pandoc `^[…]`
  ("Inline and regular footnotes may be mixed freely", https://pandoc.org/MANUAL.html#footnotes),
  MultiMarkdown `[^text of the note]`. The scorers' Markdown reader already turns Pandoc's
  form into an ordinary footnote; MultiMarkdown's stays literal text. No source supports
  parentheses, and no benchmark covers notes in cells. Presence tests in olmOCR-bench and Omni
  Parse Bench are position-free, so (a) is stricter than those. The two reviewers differ: one
  recommends (b), one (a).
- **Recommendation:** (a) for slice 1, and count in the S1 run how often engines write notes
  this way before changing the policy.
- **Applied now:** (a).
- **Decision:** (a) for slice 1, 2026-12-03, confirmed in a batch with Q80, Q81, Q84 and Q86:
  today's behaviour is kept, and the question is reviewed against the slice-1 run, which counts
  how often engines write a note in parentheses or away from its reference. No sentence is
  added to policy §2 before that review.

### Q80. Markers on headings and cells that have no reference

- **From:** the `heading_f1` and `table_cell_f1` reviews. It extends the open question in
  ADR 0014 ("a heading budget for markers").
- **Question:** in a document that has footnotes, a marker-shaped element is free on any
  heading or cell, also one without a reference: `## Methods<sup>4</sup>` scores 1.0, and so
  does a marker moved to a neighbouring cell. Related: a marker-shaped *different value* in a
  covered cell of a merged area (`<sup>5</sup>` under the value "50") is free, although policy
  §4.1 calls a different value there an error.
- **Options:**
  - (a) Keep: markers are free anywhere, stated in the definitions.
  - (b) A reading with elements set apart may pair only with a ground-truth unit that holds a
    reference.
- **Field practice (research agent, 2026-12-02):** mixed. Omni Parse Bench drops markers only
  in present-text tests ("order, repeat and table_cell do not"). ParseBench
  (arXiv 2604.08538) penalizes superscript where there should be none, in a separate formatting
  score. (a) is with the grain for headings and running text and **against it for cells**: no
  benchmark frees markers there.
- **Recommendation:** (a) for slice 1, the same in every metric, and written into the
  definitions. The heading reviewer recommends (b), which costs a faithful output nothing; it
  would have to be built for cells and running text too.
- **Applied now:** (a).
- **Decision:** (a) for slice 1, 2026-12-03 (batch): kept and written into the definitions.
  Reviewed against the slice-1 run, with the research finding in mind that no benchmark frees
  markers in table cells.

### Q81. A wrong value in a merged area written anchor-only costs more than with spans

- **From:** the `teds` review.
- **Question:** when the anchor of a merged area holds a wrong value, the anchor-only form is
  not recognized as a merged area, so it costs a span rename plus an insert, where the HTML
  span form costs one rename (0.875 against 14/15 in the reviewer's case). The policy does not
  say what a wrong value should cost. ADR 0015's "Known limits" says the forms score the same,
  which is not true here.
- **Options:**
  - (a) Keep, and correct ADR 0015.
  - (b) Recognize an anchor-only area by its shape alone and price the anchor's text by
    distance.
- **Field practice (research agent, 2026-12-02):** no metric makes a wrong value cost the same
  across forms. Standard TEDS charges a full substitution when a span differs; GriTS and
  RD-TableBench repeat a span's value into every covered cell. Omni Parse Bench's `table_cell`
  tests accept a label "merged (`colspan`, `rowspan`), repeated in each, or written once beside
  … empty cells", which corrects ADR 0022 A2 (Hassan 2010 is not the only source that credits
  anchor-only). (a) goes against nothing.
- **Recommendation:** (a) for slice 1. The metric is secondary and the output is defective
  either way.
- **Applied now:** (a); ADR 0015 carries the correction since 2026-12-03.
- **Decision:** (a) for slice 1, 2026-12-03 (batch): kept. Reviewed against the slice-1 run.

### Q82. `teds`: text distance when markers are nested

- **From:** the `teds` review. A consequence of Q58 (c).
- **Question:** the distance between two cell texts uses two readings, "every marker-shaped
  element set apart" and "all kept". With nesting, the first removes the outer element whole.
  `Section <a href="#s2">2<sup>2</sup></a> extra` then costs 0.5, where the same text without
  the link costs 1/3.
- **Options:**
  - (a) Keep.
  - (b) Add a third reading: outer elements kept, innermost elements set apart.
- **Field practice (research agent, 2026-12-02):** nothing found. Standard TEDS keeps markup
  in the cell text as tokens; other benchmarks strip it. None scores alternative readings of
  one cell.
- **Recommendation:** (b). Small, and in line with Q58 (c). No corpus tree has a link into the
  document, so no score of the S1 run depends on it.
- **Applied now:** (a).
- **Decision:** deferred, 2026-12-03: no slice-1 dependency. The behaviour stays (a).

### Q83. A fragment of a repeated text is absorbed, which hides dropped content

- **From:** the `text_f1` review (7 failing cases). The behaviour is in 1.1.0 already: all
  seven fail there too.
- **Question:** surplus copies of a repeatable text are absorbed token by token
  (`min(C − matched, budget)`). One token of a surplus copy can match content that is missing
  elsewhere, and the rest of that copy is still absorbed. Tree: paragraph "See page 2.", footer
  "Page 2 of 5". The output "See page." followed by the footer three times scores 1.0, although
  the body lost its "2". The definition's own prose says "a fragment of such a text is not a
  repetition of it".
- **Options:**
  - (a) Match the multiset first, then absorb only whole copies from what is left over (the
    reviewer's fixtures: 16/19 in the example). Recall stays monotone.
  - (b) Set copies aside before matching. The three merged-cell forms then score alike for the
    same defect, but a tree's own rendering can lose recall, which breaks the property of SPEC
    §3.6.
  - (c) Keep the per-token formula.
- **Field practice:** none for repeated copies. For furniture, OmniDocBench's rule is that it
  "participates in matching but is excluded from metric calculations" (ADR 0022).
- **Field practice (research agent, 2026-12-02, not yet verified):** (a) is with the grain.
  BLEU clips repeated tokens: "a reference word should be considered exhausted after a matching
  candidate word is identified" (https://aclanthology.org/P02-1040). OmniParseBench has
  whole-unit rules for repetition ("this line appears exactly N times").
- **Recommendation:** (a), built in WP2. It is the rule decision D1 of the spec already sets
  for headers and footers ("whole texts first"), applied to merged-cell copies as well.
- **Applied now:** (c).
- **Decision:** settled by Q89 (c), 2026-12-03, as (a): under ADR 0028 only whole copies are
  absorbed, for headers, footers and merged-cell values alike. In the example the lost "2"
  shows as lost recall (the footer family scores 24/25 in version 3). Built in WP2.

### Q84. A copy of a merged cell's value outside its table is absorbed

- **From:** the `text_f1` review (no fixture).
- **Question:** `text_f1` compares multisets of tokens, so a surplus copy of a merged cell's
  value is absorbed wherever it stands, also as a stray paragraph outside the table.
- **Options:** (a) accept as a known limit of a multiset metric; (b) tie absorption to the
  table the value belongs to.
- **Field practice (research agent, 2026-12-02, not yet verified):** (a) is with the grain:
  multiset metrics have no positions (READoc's vocabulary F1, CC-OCR's "Word F1 (multiset)").
- **Recommendation:** (a) for slice 1. The table metrics see the stray paragraph as no part of
  the table, and `text_f1` has no positions.
- **Applied now:** (a).
- **Decision:** (a) for slice 1, 2026-12-03 (batch): accepted as a limit of counting tokens.
  Reviewed against the slice-1 run.

### Q85. A footnote's label can stand in for dropped content

- **From:** both rounds of the `text_f1` review (observations, no fixture). The values are the
  same on 1.1.0.
- **Question:** the label a note is written with (`<sup>1</sup> Note text`) is a marker-shaped
  word like any other, and the definition gives such words the benefit of the doubt. If the
  body lost a content "1", the label is read as that "1": the output scores 1.0 with a number
  missing. Whether it happens depends on the order of the output.
- **Options:**
  - (a) Keep: the benefit of the doubt, by design.
  - (b) A marker-only word directly before a footnote's text is that footnote's label and
    never content.
- **Field practice:** OmniParseBench treats the footnote marker as free (ADR 0022); nothing on
  labels standing in for content.
- **Field practice (research agent, 2026-12-02):** Omni Parse Bench counts a number "without
  the digits a footnote mark or a list adds" (its `repeat` tests), so a mark never stands in
  for content there. (b) is with the grain.
- **Recommendation:** (b), built in WP2. Decision D1 already has every footnote text found
  whole and taken out for `footnote_recall`; the label can go with it.
- **Applied now:** (a).
- **Decision:** settled by Q96 and Q100, 2026-12-03, as (b): a label directly before a
  footnote's first line is that note's label and never content. Built in WP2.

### Q86. Which reading a nested marker-only word gets when none is faithful

- **From:** the second round of the `text_f1` review.
- **Question:** `Chapter <a href="#c">9-<sup>1</sup></a> ends.` against "Chapter 1 ends" is
  not faithful under any reading. The definition picks the reading that matches the most
  reference tokens ("9-1", F1 12/14). Setting the whole element apart would score higher
  (10/11).
- **Options:** (a) most matched tokens, then fewest tokens, as words with text of their own
  have always been read; (b) the reading with the best F1.
- **Field practice (research agent, 2026-12-02):** **(a) goes mildly against the grain.** Where
  the field chooses among alternatives, the rule is the best score under the metric itself:
  SQuAD takes "the maximum F1 over all of the ground truth answers"
  (https://aclanthology.org/D16-1264.pdf §6.1); OmniDocBench "merges and splits paragraphs in
  both GTs and Preds to achieve the best possible match" (https://arxiv.org/abs/2412.07626 §4).
  Only Omni Parse Bench's case is about readings of one output; the others choose among
  references or splits. No source uses "most matched tokens, then fewest tokens".
- **Recommendation:** (a). The policy does not choose between two readings of an output that
  is wrong either way, and (a) keeps one rule for all words. **To be reconsidered against the
  finding above when the question is decided.**
- **Applied now:** (a).
- **Decision:** (a) for slice 1, 2026-12-03 (batch): kept. It only decides between two readings
  of an output that is wrong under both. Reviewed against the slice-1 run, with the research
  finding in mind that the field picks the best score.

### Q87. A repeated text that also arises by accident across two texts of the document

- **From:** the third round of the `text_f1` review; first seen by the implementer's property
  test. Four of the five failing cases score the same on 1.1.0.
- **Question:** the scorer counts how often the document's own tokens hold a header, footer or
  merged-cell text, and counts across the boundary of two texts. Heading "First Draft" followed
  by the footnote "Report due." spells the header "Draft Report" a second time by accident. An
  output that writes the header twice then gets no copy absorbed. The tree's **own reference
  rendering scores 0.875**, against the property of SPEC §3.6. Without any footnote: heading
  "First Draft", paragraph "Report due in May.", header "Draft Report" written again at a page
  break between the two scores 0.9.
- **Options:**
  - (a) Count the document's own occurrences inside single units only (a paragraph, heading,
    list item, cell, footnote or region), never across two.
  - (b) Keep counting across units, and have the corpus generator reject trees in which a
    repeated text arises across units. The metric stays wrong for real documents of that shape.
  - (c) Accept and document.
- **Field practice (research agent, 2026-12-02, not yet verified):** (a) is with the grain by
  analogy only (an inference): BLEU counts "n-gram matches sentence by sentence", never across
  two sentences.
- **Recommendation:** (a), built in WP2, plus the generator check of (b) used as a
  measurement only. Every tree of today's corpus scores 1.0 on its own rendering, so none has
  this shape in a way that costs it.
- **Applied now:** (c) in effect; the implementer's new property test leaves such trees out,
  which has to end with (a).
- **Decision:** settled by ADR 0028, 2026-12-03, as (a): the document's own occurrences are
  counted inside single units. The reviewer's accidental-occurrence rendering scores 1, 1, 1
  in version 3. Built in WP2; the property test then stops leaving such trees out.

### Needing no decision

- **Third round of the `text_f1` review (on `a5eeb24`): the shared-text repair holds, the
  reordered placement criteria open a new regression.** Two adjacent footnote references
  written as `<sup>1</sup><sup>2</sup>` spell "12" keeping two elements and win the reference
  word over a footer copy "Page [12](#p12)": three faithful outputs go from 1.0 to 0.968. No
  repair is ordered until Q88 is decided.
- **Second round of the `text_f1` review (on `73f0308`): both repairs hold, one area is still
  wrong.** 52 new hand-derived cases on labels against copies and nested markers meet their
  values, and no leniency from the new tie-break was found. A document whose header and footer
  share a text that holds a marker-shaped word still loses: five faithful outputs score 1.0
  with 1.1.0 and 0.96 with the WP1 code. Two defects, both back with the implementer:
  - the code skips the definition's own fourth criterion when the output holds exactly as many
    occurrences as the document carries;
  - the spare room for a text the document carries twice is open to any word, so a footnote's
    label takes it.
- **The version stays 1.2.0** through these repairs: it was never merged or recorded in a run,
  and WP2 bumps every metric.
- **Two defects in the WP1 code, found by the first `text_f1` review, repaired in `73f0308`.**
  WP1 is not merged until everything above is fixed and reviewed again.
  - A footnote's label takes the reference word away from a later copy of a repeated text, so
    a faithful output scores 0.889 where 1.1.0 gives 1.0 (five reviewer cases).
  - In `text_f1`, an inner marker-shaped element can be kept while the outer element's own
    text is set apart, against Q58 (c): `Chapter <a href="#c">9-<sup>1</sup></a> ends.` scores
    1.0 against "Chapter 1 ends".
- **Where each `text_f1` failure comes from.** The reviewer's 94 cases were run on three code
  trees: 1.1.0 meets 73, the reviewed 1.2.0 meets 43, the WP1 code meets 77. Of the 17 that
  fail on the WP1 code, 12 fail on 1.1.0 too (Q65 and Q83), 4 are the regression above, and 1
  fails on all three.
- **A merged cell that holds only a reference, written anchor-only or duplicated with the note
  inline, scores 5/6 in `teds`** where the span form and `table_cell_f1` give 1.0. Policy §2 and
  §4.1 decide this: all three forms are equal and the inline note is accepted. It is a scorer
  defect, to be fixed in WP2. The reviewer's two cases stay failing until then.
- **A marker-only table paired with a missing table** scores 9/14 where the reviewer derives
  0.5. Decision B3 (tables that share no content stay unpaired), already settled and part of
  WP2, gives 0.5. The case is kept with the disputes until B3 is built.
- **Definitions to tighten in WP2** (wording only): what "marker-shaped" means, stated once in
  the docstrings and ADR 0006 as the code has it; the two senses of "empty" in the table
  metrics; that "the document has footnotes" refers to the ground truth; the nesting rule
  named in each metric's definition.
- **Housekeeping:** `tests/fixtures/scorer-disputes/merged-cells-under-a-row-offset.yaml` was
  decided as Q18 (ADR 0022, section E) and moves into the scorer fixtures.
- **Reviewer process note:** the `heading_f1` reviewer read the metric's implementation, not
  only its docstring, before writing expectations. It did not read the implementer's fixtures
  or tests first.

## Decided during this work

For the record; none of these is open.

| Date | Decision |
|---|---|
| 2026-12-01 | WP3 stays one package and starts after WP1 is merged (not split). |
| 2026-12-01 | `docker builder prune` (build cache only) is allowed when disk space gets tight. Volumes stay off limits. |
| 2026-12-01 | `.claude/agents/*.md` is committed, for now. |
| 2026-12-03 | "Defer any questions where slice-1 has no dependency/impact." A deferred question keeps today's behaviour, is marked "deferred" with the reason, and comes back at the slice's checkpoint. |

### Q119 to Q121. From WP5 (oracle, statistics, report)

Raised by the WP5 agent on 2026-12-03.

#### Q119. Where the oracle's scores are stored

- **Question:** D3 says the oracle is "a row computed by `score`" that "never enters
  `attempts.jsonl`". It does not say where its per-document scores live. That touches the run
  directory and the report schema, so it is the maintainer's.
- **Options:**
  - (a) A new file `oracle.jsonl` in the run directory, written by `docularity score` next to
    `scores.jsonl`. One record per document in the existing score-record schema, with no new
    field (engine `oracle`, config `default`, repetition 0, status `ok`, the run's id).
    `scores.jsonl`, aggregation, V3, V4 and the Every Eval Ever export stay as they are. The
    report reads it into a new `oracle` row (report schema 4, which also adds the breakdown by
    producer). V6 recomputes the oracle from the pinned ground truth with the installed scorers
    and requires the file to be present with exactly one record per document, equal to the
    recomputation, with a mean of at least 0.99 on every applicable metric. V9 regenerates the
    report from it.
  - (b) No stored scores. `report` computes the row from the pinned ground truth; `score` only
    computes it as a check. No change to the run directory, but the row is then not "computed
    by `score`" as D3 says.
  - (c) Oracle records inside `scores.jsonl` under a reserved name. Every reader (aggregation,
    V4, V6, the export) must skip them, `oracle` becomes a reserved adapter name in the
    contract, and V12 flags any branch on that name.
- **Field practice (checked 2026-12-03):** Harbor runs its oracle as an agent (`harbor run …
  -a oracle`, https://docs.harborframework.com/tasks/solution) and writes its results where
  every agent's go, one directory per trial with a `result.json` (read from a third-party
  walkthrough, https://laminar.sh/article/terminal-bench-harbor, not from Harbor's own
  documentation). That is the shape of (c). D3 already left that shape for a stated reason:
  here the ground truth must never reach a container, so the oracle has no attempt. Of the
  remaining options (a) is the nearest to the field: the same record schema, kept apart.
- **Recommendation:** (a).
- **Applied now:** the agent builds (a) on its unmerged branch in commits of its own, so that
  another answer removes them cleanly.
- **Decision:** (a), 2026-12-04. `oracle.jsonl` in the run directory, in the existing
  score-record schema; report schema 4.

#### Q120. V4 recomputes intervals with trees as the unit

- **Question:** V4 recomputes every interval with the bootstrap module, whose docstring says
  its definitions are "used as they are". With D4 the unit is the tree, so V4 has to pass each
  document's tree to it, or V4 fails every honest run with two producers.
- **Settled by the orchestrator, 2026-12-03, under D4:** V4 passes the trees (from the
  manifest, as aggregation does) and changes in nothing else. What V4 checks is unchanged:
  that the reported numbers equal an independent recomputation with the published definitions.
  D4, decided by the maintainer on 2026-12-01, changed the definition. Told to the maintainer.
- **How trees are found:** the generator's `tree_id` (ADR 0025 §5); the two renderings of a
  tree must have equal ground-truth hashes or the run is refused; a document whose id the
  generator did not assign is a tree of its own. With one rendering per tree the intervals
  equal those of bootstrap version 1.

#### Q121. V4 recomputing the producer groups and the oracle row

- **Question:** the breakdown by producer and the oracle row are new numbers in `report.json`.
  V4 does not recompute them; V9 covers them by regenerating the report with the report's own
  code.
- **Options:** (a) extend V4 to both, which the agent recommends; (b) leave them to V9.
- **Deferred, 2026-12-03, under the maintainer's rule of that day:** slice 1's exit criteria do
  not depend on it, and extending a verify check beyond the spec's §4 is the maintainer's.
  Today's behaviour (b) is kept. The integrity auditor (WP10) tries to pass `verify` with wrong
  producer or oracle aggregates; if it can, the change comes back with that evidence, as Q114
  does.

## From the integrity audit (WP10)

The `integrity-auditor` ran on `s1` at `97301fb` on 2026-12-04. It built twelve findings, each
with a script that reproduces it; the orchestrator re-ran the control and findings 1 to 3. The
scripts are in `/tmp/claude-501/audit/findings/` until they become tests. What held is listed in
the checkpoint.

| Finding | What passes `verify` although it should not, or what else is wrong | Handled as |
|---|---|---|
| 1 | A corpus put together tree by tree from several seeds | **Q122** |
| 2 | Forged Markdown in `report.md` through a free-text field of the receipt | **fixed** (`886b28b`, merged `59eda1a`): the renderer writes every value from a run's files as text that adds no structure; no check or schema changed; the S1 report regenerates byte for byte. A further check in V9 is **Q129** |
| 3 | V10 reads the LibreOffice producer pin from the working directory | **fixed** (`2ddaeed`, merged `59eda1a`): V10 reads it from the harness's own checkout, with mutation tests for a planted directory and for `DOCULARITY_ROOT` |
| 4 | Scoring time has no bound on some outputs inside every published limit (not a bypass: `verify` does not pass anything wrongly) | exact speed-ups under way (ADR 0034); a published limit on scoring work is **Q126**, deferred |
| 5 | Two executions in the same path at the same clock reading share a run token, so the better outcome of each attempt can be kept without editing a byte | **fixed** (`9f6e115`, merged `59eda1a`): the token is drawn at random when a run starts; V3 now catches the auditor's run. Deleting a failed attempt's records and resuming still passes; that is the limit ADR 0019 records |
| 6 | A run made on a stale adapter pin, or adapter files edited after the run | **Q104 (d)**, returned |
| 7 | The harness commit in the receipt is never looked up | **Q123** |
| 8 | Bootstrap intervals depend on the order of the manifest's entries | part of **Q122** |
| 9 | An unscorable baseline attempt hides a bound violation | **Q114**, returned |
| 10 | A defect in the report's own aggregation of the producer groups and the oracle row | **Q121**, returned |
| 11 | A run with a config other than `default` | **Q124** |
| 12 | The Every Eval Ever export has no `verify` gate and leaves `unscorable` out of its failure rate | **Q125**, deferred to the S2 spec |

Findings 2, 3 and 5 are defects in code that already claimed to cover the case; WP10 asks for a
fix and a mutation test for each, and none of them changes a schema or what a check covers. The
rest change what a check covers, add a check or change a schema, so they are the maintainer's.

### Q122. A corpus put together tree by tree passes `verify`; intervals depend on the manifest's order

- **From:** audit findings 1 and 8.
- **Question:** V1 and V10 judge every manifest entry by itself: the document comes from its
  tree, and the tree from the generator with the seed its entry names. Nothing requires the
  entries to be one corpus.
  - A manifest whose trees come from seeds 1 to 8, each chosen because an engine converts it,
    passes all twelve checks. In the auditor's example the engine's failure rate falls from
    0.625 to 0 and its `text_f1` rises from 0.375 to 1.0, with no file forged. Neither the
    report nor the receipt shows a seed.
  - The order of the entries is free too. The bootstrap numbers trees by first appearance, so
    another order gives other intervals from the same scores. On the S1 run, the upper bound of
    markitdown minus tika on `heading_f1` lies between −0.0023 and +0.0007 over 150 orders,
    against −0.0010 reported; in 3 of 150 orders the interval contains 0.
  - The S1 run itself is not in doubt: its run spec pins the manifest hash `c9799d2f…`, and the
    manifest is the generator's output for seed 2026 and size 200. The gap is that a run on
    another corpus also verifies.
- **Options:**
  - (a) V10 requires the manifest to be exactly what the generator writes for one seed, one
    size and its producers: one seed for all entries, every category's indexes complete, every
    tree rendered by every listed producer, entries in the generator's order. No schema changes.
    Both S1 runs pass unchanged. It closes both findings.
  - (b) As (a), and the report states the corpus's seed and size (a change to the report, schema
    version 5).
  - (c) Leave V10 as it is and record a limit: `verify` shows that a run is consistent with its
    corpus, and that the corpus is the published one is shown by comparing the corpus hash with
    the published run spec. For the order alone, the bootstrap sorts trees by their key
    (bootstrap version 3; every interval changes slightly).
- **Field practice (checked 2026-12-04):** a generated benchmark names its instances by a seed
  range, not one by one. Procgen: "'start_level' and 'num_levels' fully specify the set of
  possible levels" (https://github.com/openai/procgen, README). Harnesses over fixed datasets pin
  a dataset revision or hash and check nothing further, which is what the run spec's corpus pin
  already does.
- **Recommendation:** (a). The seed and size are in every entry's provenance, so with (a) they
  determine the corpus and the report line of (b) adds little. A corpus of real documents (S2)
  has no generator and will need its own provenance rule; that is S2's question.
- **Applied now:** nothing; V10 is as it was.
- **Decision:** (a), 2026-12-04. V10 requires the manifest to be exactly what the generator
  writes for one seed, one size and its producers, entries in the generator's order. Built
  with mutation tests from the auditor's scripts for findings 1 and 8 (`cfb8b83`, merged
  `532fa4d`).

### Q104 (d), returned. A stale adapter pin and `verify`

- **From:** Q104, decided (c) on 2026-12-03 with (d) left to the audit; audit finding 6.
- **Evidence:** two runs pass all twelve checks. In the first, an adapter's build input is
  edited after the run (for example a tuned entrypoint put back to the documented default), so
  the checkout no longer shows what ran. In the second, the runner's refusal is patched out and
  the run is made on a stale pin.
- **Options:**
  - (d1) A new receipt field per engine, `image_revision`: the image's revision label (the hash
    of the files it was built from, ADR 0026) as the runner saw it. V2 compares it with the hash
    of the adapter's files in the verifying checkout. Needs no Docker at verification. A receipt
    schema change, and the S1 runs have to be made again to carry the field.
  - (d2) No new field. V11, which already resolves every image, compares the image's revision
    label with the hash of the adapter's files in the verifying checkout. No schema changes;
    both S1 runs pass unchanged. It says nothing where the image cannot be resolved.
  - (d3) Leave `verify` as it is; the run refuses a stale pin, and the rest is a recorded limit.
- **What none of them shows:** the label is metadata that whoever builds an image can set. All
  three stop the mistake and the cheap cheat, not a forger who builds the image by hand. The
  strong form is to rebuild the image from the files and compare digests, which the reproducible
  builds of WP6 make possible; it belongs to the slice that publishes images.
- **Field practice:** as under Q104 (npm `ci` and Cargo `--locked` treat a pin that no longer
  matches its source as an error).
- **Recommendation:** (d2).
- **Decision:** (d2), 2026-12-04, "with the stronger form delayed to a later slice": V11 compares
  each image's revision label with the adapter's files in the verifying checkout. Rebuilding
  the image from its files and comparing digests is not built now; it is noted in the ROADMAP
  where images are published (launch). Built (`cbb541b`, merged `9feaf02`). As built, an image
  that cannot be resolved is a finding for every engine, also one declared nondeterministic,
  where the option's wording was that the check "says nothing" then; listed at the checkpoint
  (ADR 0035, finding 6).

### Q114, returned. V6 and an unscorable baseline attempt

- **From:** Q114 (WP3), handed to the audit; audit finding 9.
- **Evidence:** a `raw-text` baseline that writes headings on 2 of 10 documents has
  `heading_f1` 0.2 and fails V6. With one of those outputs made unscorable (tables nested nine
  deep) it has 0.1 and the run passes all twelve checks. The same document as an `error` fails
  V6. On the S1 numbers about 39 unscorable documents fit under the text and recall floors,
  which would hide a heading leniency of up to about 0.112 against the bound of 0.1. No
  baseline output of the S1 corpus can exceed a limit, so this needs forged outputs there; on
  other corpora it can happen honestly.
- **Options:** (a) leave it; (b) V6 treats an unscorable attempt of a baseline as it treats a
  failed one: the baseline did not do its job, the bounds were not judged, the run is refused.
- **Field practice:** none found; baselines as scorer checks are this harness's own device.
- **Recommendation:** (b). Both S1 runs have no unscorable attempt and pass unchanged.
- **Decision:** (b), 2026-12-04. V6 treats an unscorable attempt of a baseline as it treats a
  failed one. Built with a mutation test from the auditor's script for finding 9 (`f80b867`,
  merged `9feaf02`).

### Q121, returned. V4 recomputing the producer groups and the oracle row

- **From:** Q121 (WP5), deferred to the audit; audit finding 10.
- **Evidence:** numbers of `by_producer` or of the oracle row edited in `report.json` are
  caught, by V9 alone (it regenerates the report). A defect in the report's own aggregation of
  those groups is not: with the aggregation patched to drop failures from the producer and
  oracle groups, all twelve checks pass, while the same defect in the category groups fails V4,
  which recomputes them independently.
- **Options:** (a) V4 recomputes `by_producer` and the oracle's aggregates with its own
  aggregation, as it does for the engines and categories; (b) leave them to V9.
- **Recommendation:** (a). It is the same recomputation with another grouping key, and it is an
  independent check of numbers that are new in this slice.
- **Decision:** (a), 2026-12-04. V4 recomputes the producer groups and the oracle's aggregates
  with its own aggregation. Built with a mutation test from the auditor's script for
  finding 10 (`ac48bc3`, merged `9feaf02`). As built, V4 also fails when `oracle.jsonl` is
  missing; listed at the checkpoint.

### Q123. The harness commit in the receipt is never looked up

- **From:** audit finding 7.
- **Question:** `run.json` and `receipt.json` can name a commit that exists nowhere, and all
  twelve checks pass. V9 checks the form of the id only, and says so in its docstring.
- **Options:**
  - (a) V9 requires the commit to exist in the harness checkout that verifies. A copy of the
    harness without git history then cannot verify a run.
  - (b) As (a), and the commit must be an ancestor of the checkout's HEAD. An honest run
    verified from an older checkout or another branch then fails.
  - (c) Leave it and record the limit: the commit id is what the runner said, and nothing in a
    run directory can show it is true.
- **Field practice (2026-12-04):** harnesses record the commit of the code that ran and do not
  verify it. For lm-evaluation-harness I found this only in third-party descriptions of its
  results file (a `git_hash` field), not in its own documentation.
- **Recommendation:** (c). A forger names a commit that exists; (a) catches only a typo, and
  costs verification from a source archive.
- **Decision:** (c), 2026-12-04. V9 stays as it is. The limit is recorded: the commit id in a
  receipt is what the runner said, and nothing in a run directory can show it is true. It goes
  into the checkpoint's list of accepted limits.

### Q124. A run with a config other than `default` passes

- **From:** audit finding 11.
- **Question:** SPEC §3.3 says "Slice 1 runs only `default` configs". V6 checks that for the
  baselines only. A run of an engine with config `tuned` passes all twelve checks; the report
  shows the config in every row.
- **Options:** (a) V3 requires config `default` for every engine of a run, until the SPEC allows
  more; (b) leave it: the config is visible in the report and the receipt.
- **Recommendation:** (a). It is one comparison, and both S1 runs pass unchanged.
- **Decision:** (b), 2026-12-04. `verify` stays as it is: a config other than `default` is
  visible in every row of the report and in the receipt, and that is where a reader sees it.
  Recorded in the checkpoint's list of accepted limits.

### Q125. Every Eval Ever export: no `verify` gate, and `unscorable` left out of the failure rate

- **From:** audit finding 12.
- **Question:** `docularity export eee` exports a run whose scores were doctored (V4, V6 and V9
  fail on it), and the records carry no verify outcome. An engine whose every attempt is
  unscorable exports a failure rate of 0.0 while each of its per-sample rows says `unscorable`.
- **Deferred, 2026-12-04, under the maintainer's rule of 2026-12-03:** the export beyond
  validation is S2 (spec §5), and Q71 to Q75 on the same mapping wait there. To be confirmed at
  the checkpoint.

### Q126. A published limit on scoring work

- **From:** audit finding 4.
- **Question:** some outputs inside every published limit take hours to score (one word of
  64 KiB with six markers: about 3.7 hours by the auditor's extrapolation). Should an output
  whose scoring exceeds a published amount of work become `unscorable`?
- **Deferred, 2026-12-04:** the shapes the auditor found are being made fast without changing a
  score (ADR 0034), which is within the orchestrator's remit. A limit would change the adapter
  contract and a metric's domain; nothing in slice 1 needs it. To be confirmed at the checkpoint.

### Q127. The golden run's `evidence.jsonl` holds absolute paths of the machine that ran it

- **From:** WP9 (the golden run agent), 2026-12-04.
- **Question:** every evidence record names the directories that were mounted into its
  container, as the container runtime reported them: absolute paths of this machine, with the
  account's name in them (`/Users/<account>/Projects/docularity/runs/…`), 4,800 times. V8 reads
  them as facts about the container and compares them with each other, never with where the run
  is now (ADR 0020). WP9 puts `evidence.jsonl` into git. Once the repository has a remote, those
  paths are public and stay in the history.
- **Options:**
  - (a) Accept it: the paths are what ran, and the receipt already names the host.
  - (b) Make the run that is frozen from a clone at a neutral path (for example
    `/Users/Shared/docularity`), so that the evidence names that path. No code changes; the
    evidence stays what the runtime reported. It costs one more run of about 40 minutes and the
    disk space of a second checkout with its corpus.
  - (c) Leave `evidence.jsonl` out of the golden files, against WP9's list.
  - (d) The runner records mount sources relative to the run directory. It changes the evidence
    record and what V8 can check, and needs a new run.
- **Field practice (checked 2026-12-04):** reproducible-builds.org lists the build path among
  the things that leak into outputs and says that "post-processing is required to either remove
  the build path or to normalize it to a predefined value", or the path is defined "as part of
  the build environment" (https://reproducible-builds.org/docs/build-path/). (b) is the second
  of those.
- **Recommendation:** (b), together with the final run that the audit's fixes need anyway.
- **Applied now:** the branch `s1-wp9` is built and tested but not merged, so nothing with these
  paths is in `s1` yet. The freeze is made again from the final run.
- **Decision:** (b), 2026-12-04. The run that is frozen is made from a clone at a neutral path
  (`/Users/Shared/docularity`), after the audit's check changes are merged.

### Q129. V9 refusing control characters in the receipt's free-text values

- **From:** the fix of audit finding 2.
- **Question:** the renderer now writes every free-text value of the receipt (host facts,
  versions, an engine's name, version and licence) on one line and escaped, so a forged value
  can no longer add a heading, a table or a comment to `report.md`. `verify` still passes a
  receipt that holds such a value: the report follows from it, and the value is shown as it is.
  The runner never writes a line break, a control character or a bidirectional control into
  these fields, so one is evidence of editing.
- **Options:** (a) V9 refuses a receipt whose free-text values hold a line break, a control
  character or a bidirectional control; (b) leave V9 as it is and rely on the renderer.
- **Field practice:** not checked.
- **Recommendation:** (b) for slice 1. The harm is closed where it arose; (a) is a second line
  of defence that can come with the next change to V9.
- **Applied now:** (b). No slice-1 dependency; to be confirmed at the checkpoint.
- **Decision:**

### The audit of the golden run (WP9), 2026-12-04

The auditor went over the unmerged branch `s1-wp9`. The archive reader held (twelve crafted
archives and 4,000 random byte flips refused or accepted only in the exact form). Seven
findings, scripts `g*.py` beside the others:

| Finding | What is wrong | Handled as |
|---|---|---|
| G1 | A success relabelled as a failure in the golden directory, with scores and report re-derived, passes the golden test with the real archive in place | being fixed: the test runs `verify`'s Docker-free checks on the rebuilt run directory |
| G2 | The freeze trusts `verify.json`: a run edited after `verify` is accepted, and without the archive nothing notices | being fixed: the freeze runs the same checks; the archive-free test rebuilds the report from the committed scores; a switch makes an absent archive a failure |
| G3 | The S1 golden run has no failed or unscorable attempt and one repetition, so a regression in how failures count passes it | being fixed: a second, small golden run with every outcome and two repetitions, archive committed |
| G4 | Baseline and oracle bounds and the wording of `report.md` have no version, and a re-freeze under equal versions is accepted | **Q128** |
| G5 | An archive swapped together with its hash, the attempt records and everything derived passes | recorded as a limit in ADR 0033: the same class as `verify`'s known limit; the anchor is the git history |
| G6 | The archive reader needs five times the archive in memory | being fixed (a lower size limit) |
| G7 | A dangling symbolic link at the archive's path counts as "absent" | being fixed |

### Q128. "The golden run changes only with a version bump" is a review rule, not a check

- **From:** the audit of the golden run, finding G4.
- **Question:** WP9 says the golden files "may change only with a scorer, policy or contract
  version bump". The golden test fails when the harness's behaviour differs from the frozen
  files, and it reports a stale golden run when a recorded version differs. Two things have no
  version: the baseline and oracle bounds, and the wording of `report.md` (limitations, notes).
  The freeze also accepts a new freeze under equal versions. So someone can change a bound,
  freeze again, and the test passes; only the diff of the golden files shows it.
- **Options:**
  - (a) Give the bounds and the report's wording a version (or count them under the report
    schema version), so that the receipt records them and a change without a bump is refused.
  - (b) A check in CI that fails when files under `golden/` change while every recorded version
    is equal. There is no CI and no remote yet.
  - (c) Keep it a review rule: a change to `golden/` is visible in the diff, and a change to a
    bound is ask-first already.
- **Field practice:** not checked; this is about this repository's own test.
- **Recommendation:** (c) for slice 1, and (b) when CI exists.
- **Applied now:** (c), which is what the code does. No slice-1 dependency; to be confirmed at
  the checkpoint.
- **Decision:**

## For the checkpoint

### Q130. One place that lists every rule with its decision, its code and its check

- **From:** the maintainer's note of 2026-12-03 (below): the rules and decision records "should
  be easy to inspect and verify all across the codebase". Not to be built unasked; this is the
  proposal.
- **Today:** a rule is found by reading. The policy and SPEC state it, one of 32 decision
  records and this log say why, and code and tests name the record in comments (165 mentions of
  a record under `src/docularity/`, 474 under `tests/`). Nothing lists the rules, and nothing
  fails when a comment names a record or a rule that no longer exists.
- **Options:**
  - (a) **A rule index kept by hand and checked by a test.** One file, `docs/rules.yaml`, with
    one entry per rule: an id, the rule in one sentence, where it was decided (SPEC or policy
    section, decision record, question), the code that implements it (module and function), and
    what holds it (fixture file, test, or verify check). A test fails when an entry names a
    file, function, test or record that does not exist, when a verify check, a metric, a
    published limit or a decision record has no entry, and when the readable copy
    (`docs/rules.md`, generated) is out of date. About 150 entries to start with: policy §2 to
    §5, the outcome rules, V1 to V12, the bounds, ADR 0022's decisions, ADR 0028's rules and
    limits, D1 to D11, and the questions of this log that changed behaviour.
  - (b) **Tags in the code and tests, and the index generated from them.** A comment such as
    `# rule: policy-4.1` at the implementing function and at each test; a tool collects them
    and reports rules without code or without a test. The list cannot go stale, but several
    hundred files get tags, and a tag says less than a sentence does.
  - (c) **An index of the decision records only** (`docs/decisions/README.md`: number, title,
    status, what it replaces), and no link to code.
- **Field practice (checked 2026-12-04):**
  - Requirements tracing is the established form of this. Doorstop stores "each linkable item
    (requirement, test case, etc.) … as a YAML file" in version control and provides
    "validating item traceability" (https://github.com/doorstop-dev/doorstop, README): the
    shape of (a). OpenFastTrace "keeps track of whether you actually implemented everything
    you planned to in your specifications" (https://github.com/itsallcode/openfasttrace,
    README); that it does so through tags in source files is my recollection of its user
    guide, which I could not read today: the shape of (b).
  - Decision records by themselves stop at (c): "The collection of ADRs created and maintained
    in a project constitute its decision log" (https://adr.github.io/); the page says nothing
    about links to code.
  - No document benchmark I have read keeps such an index.
- **Recommendation:** (a), as its own small package at the start of S1.5, with the index of
  decision records of (c) generated from the same file. It gives one page to read, costs no
  change to the code, and the test keeps it true. A tool such as Doorstop is not needed for
  150 entries.
- **Decision (maintainer, 2026-12-04, at the review of the S1 checkpoint):** (a), as
  recommended: `docs/rules.yaml` kept by hand and checked by a test, the readable copy and the
  index of decision records generated from it. It is built at the start of S1.5 as a package
  that runs beside the first work on the metrics and does not hold it up. Nothing of it is
  built in slice 1.

### Q131. When to revisit the design of the body and furniture allocation

- **From:** Q118 (b), Q110 and Q82: the limits L1 to L18 of ADR 0028 §8 "come back at the
  slice's checkpoint"; which of them occur in real documents "is measured then, not argued
  now".
- **Where it stands:** no corpus tree is inside any limit (all 50,400 pairs of tree and accepted
  form score 1.0), and the S1 report's oracle row is 1.0 everywhere. The widest limit is L16:
  any document whose text holds a superscript digit or a marker-shaped link and which has a
  header, footer or footnote. A real document with "m²" and a page header is inside its scope,
  and so is one with numbered citation links; most trees inside the scope still score 1.0. The
  limits share one cause: the output is matched as tokens, and a token cannot tell a reference
  from content. Matching whole output blocks to tree blocks first (the "block-matching" design)
  would remove that cause and bring its own limits; it is a new definition of three metrics.
- **Options:**
  - (a) Redesign now, before S1.5.
  - (b) Measure first. When the first real documents are scored (S2's corpus, or a sample
    before it), count how many are inside each limit's scope and how many of those score below
    what the policy gives; decide on a redesign from those counts.
  - (c) Keep the design and the list of limits; do not revisit.
- **Field practice:** OmniDocBench matches output blocks to annotated blocks before scoring
  and leaves headers and footers out of the metrics (ADR 0022's research, cited under D1); no
  benchmark I have read scores furniture apart from the body as this policy does, so there is
  no practice for the allocation itself.
- **Recommendation:** (b). It follows the reasoning the maintainer gave for Q118, and S1.5's
  comparison with the field uses the body metric on documents chosen by others, which is where
  a real effect would first show.
- **Correction, 2026-12-04:** S1.5 scores the same generated corpus (ROADMAP, S1.5); documents
  chosen by others first arrive in S2. Under (b) the counts are therefore taken in S2, or
  earlier on a small sample of real DOCX files.
- **Decision (maintainer, 2026-12-04, at the review of the S1 checkpoint):** (b). The design and
  the limits L1 to L18 stay as they are. When the first real documents are scored, count per
  limit how many documents are inside its scope and how many of those score below what the
  policy gives, and bring those counts back as a question.

## Confirmations at the review of the S1 checkpoint (2026-12-04)

The items of `docs/checkpoints/S1.md`, section 8b, put to the maintainer one at a time after the
numbered questions. Q115 and Q116 were settled by the answers to Q115 and Q107 (item 14). Q71 to
Q75 need no answer: their deferral to the S2 spec was confirmed on 2026-12-03.

| # | Item | Answer | What changed |
|---|---|---|---|
| 1 | Q104 (d2) as built: V11 reports an image it cannot resolve, for every engine | **(a), keep the stricter form.** Field practice: GNU `sha256sum --check` fails on a file it cannot read unless `--ignore-missing` is given ("don't fail or report status for missing files", coreutils manual) | SPEC §3.8, V11: "An image that cannot be resolved fails the check." No code |
| 2 | Q121 (a) as built: V4 fails when `oracle.jsonl` is missing | **Kept**, by the rule confirmed in row 1 | SPEC §3.8, V4: "A group whose records are missing fails the check." No code |
| 3 | Q77: a table of references only, written with the notes inline | Decided (a) on 2026-12-03; **built in S1.5**; the reviewer's two cases stay listed as not met until then | Goes into the S1.5 plan |
| 4 | Q78: a row or column that holds only markers | **Kept** (a): structure | — |
| 5 | Q79: a note written inline in parentheses or away from its reference | **Kept** (a); the shape occurs in no output of the S1 run | — |
| 6 | Q80: markers on headings and cells that have no reference | **Kept** (a); the shape occurs in no output | — |
| 7 | Q81: a wrong value in a merged area written anchor-only | **Kept** (a); no engine writes the compared form | — |
| 8 | Q82: `teds_policy`, text distance when markers are nested | **Kept** (a); comes back with the limits (Q131) | — |
| 9 | Q84: a copy of a merged value outside its table | **Kept** (a); the shape occurs in no output | — |
| 10 | Q86: which reading a nested marker-only word gets | **Kept** (a); the shape occurs in no output | — |
| 11 | Q110: the allocation's limits L1 to L18 and X3 | **Accepted** as the limits of slice 1; revisited as Q131 (b) says | — |
| 12 | Q111: record which limit made an attempt `unscorable` | **Kept**: not recorded; a schema change for later | — |
| 13 | Q112: `unscorable` for the whole attempt or per metric | **Kept**: the whole attempt; looked at again with the standard TEDS in S1.5. **Kept again on 2026-12-07** (note under Q111 to Q114) | Goes into the S1.5 plan; then slice 2 |
| 14 | Q113: repeated keys in `adapter.yaml` and the producer description | **Kept** for slice 1 | — |
| 15 | Q125 and Q126: the export's `verify` gate and failure rate; a published limit on scoring work | **Deferred**, Q125 to the S2 spec with Q71 to Q75, Q126 until something needs it | — |
| 16 | Q128 and Q129: how "the golden run changes only with a version bump" is held; V9 and control characters in the receipt | **Kept**: Q128 (c), a review rule, with a CI check once CI exists; Q129 (b), with (a) at the next change to V9 | — |
| 17 | ADR 0033, the points the orchestrator decided for the golden run | **Kept as built**: V5 runs at the freeze and not in the golden test; V1, V10 and V11 do not run on a golden directory; V4 has a public entry point for the golden code; `golden/outcomes` commits its small archive, the one exception to the letter of D7 | — |

Rows 2 to 17 were not walked one by one. The maintainer's answer of 2026-12-04: "I think we
don't need to go through the confirmations one by one, if I already approved it somewhere else
then just apply things in line with these approvals". Each row follows a decision recorded in
this log, the deferral rule of 2026-12-03, or the rule of row 1. Four items had been handled by
the orchestrator under the deferral rule without the maintainer seeing them one by one (Q125,
Q126, Q128, Q129), and row 17 was decided by the orchestrator within its remit; they were named
to the maintainer as such in the same answer.

## Notes from the maintainer, not yet acted on

| Date | Note | Where it is taken up |
|---|---|---|
| 2026-12-03 | "All these rules that we set up, together with the ADRs, should be easy to inspect and verify all across the codebase, ideally." Not to be acted on immediately. | Decided as **Q130** (a) on 2026-12-04, built in S1.5; proposed for the checkpoint as: one place that lists each rule with its decision record, the code that implements it and the fixture or test that checks it, and a test that keeps that list true. |
