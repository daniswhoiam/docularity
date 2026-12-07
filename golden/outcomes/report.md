# docularity report

Run `20261204T120000Z-638614f8`: 8 engines, 4 documents in 4 categories, 2 repetitions.

This report shows every engine of the run, every metric the run computed and every failure. It has no composite score and no ranking; engines are listed in the order of the run spec.

## Engines

Mean over all 4 documents. A failed attempt scores the worst value of every metric (0 where higher is better, 1 where lower is better) and stays in the mean, and so does an unscorable one: an output that exceeds a published output limit of the adapter contract (`docs/adapter-contract.md`). Square brackets hold the 95 % confidence interval of the mean (bootstrap over trees: the documents every producer rendered from one ground-truth tree are drawn together). `(n=...)` gives the number of documents a metric applies to where that is fewer than the group has.

The metrics are shown in two families that are never mixed: the docularity metrics read an output under the representation policy, the field-standard metrics as the field's own code computes them (`docs/metrics.md` lists every difference). An arrow beside a metric's name says which way it is better: ↑ higher, ↓ lower.

A metric shown with `tables` is scored per reference table, and its cell always gives the documents and the tables: the mean is taken over every table of the ground truths the metric applies to, a reference table the output does not have scores 0, and an output table without a partner is counted in the last column and not charged. An output table in a document whose ground truth has no table that holds text is not counted there: the metric does not apply to that document.

`teds_policy` is a secondary metric: it is shown next to the others, and nothing should be ranked by it.

**docularity metrics**

| Adapter (config) | Engine | Version | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|---|---|
| steady (default) | steady-engine | 1.0 | 0.0% (0/8) | 0.0% (0/8) | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=3) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) |
| erring (default) | erring-engine | 1.0 | 50.0% (4/8) | 0.0% (0/8) | 0.5000 [0.000, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 0.6667 [0.000, 1.000] (n=3) | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) |
| stalling (default) | stalling-engine | 1.0 | 25.0% (2/8) | 0.0% (0/8) | 0.7500 [0.250, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) | 0.6667 [0.000, 1.000] (n=3) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) |
| garbling (default) | garbling-engine | 1.0 | 50.0% (4/8) | 0.0% (0/8) | 0.5000 [0.000, 1.000] | 0.0000 [0.000, 0.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 0.6667 [0.000, 1.000] (n=3) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) |
| declining (default) | declining-engine | 1.0 | 25.0% (2/8) | 0.0% (0/8) | 0.7500 [0.250, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 0.6667 [0.000, 1.000] (n=3) | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) |
| sprawling (default) | sprawling-engine | 1.0 | 0.0% (0/8) | 25.0% (2/8) | 0.7500 [0.250, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) | 0.6667 [0.000, 1.000] (n=3) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) |
| empty (default) | empty-engine | 1.0 | 0.0% (0/8) | 0.0% (0/8) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=3) | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) |
| raw-text (default) | raw-text-engine | 1.0 | 0.0% (0/8) | 0.0% (0/8) | 0.9996 [0.999, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 0.0000 [0.000, 0.000] (n=3) | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) |

**Field-standard metrics**

| Adapter (config) | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| steady (default) | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| erring (default) | 0.5000 [0.000, 1.000] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |
| stalling (default) | 0.2500 [0.000, 0.750] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| garbling (default) | 0.5000 [0.000, 1.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| declining (default) | 0.2500 [0.000, 0.750] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |
| sprawling (default) | 0.2500 [0.000, 0.750] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| empty (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |
| raw-text (default) | 0.0430 [0.000, 0.129] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |

## By category

### footnotes (1 document)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| steady (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | n/a |
| erring (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | n/a |
| stalling (default) | 100.0% (2/2) | 0.0% (0/2) | 0.0000 [0.000, 0.000] | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | n/a | n/a |
| garbling (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | n/a |
| declining (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | n/a |
| sprawling (default) | 0.0% (0/2) | 100.0% (2/2) | 0.0000 [0.000, 0.000] | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | n/a | n/a |
| empty (default) | 0.0% (0/2) | 0.0% (0/2) | 0.0000 [0.000, 0.000] | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | n/a | n/a |
| raw-text (default) | 0.0% (0/2) | 0.0% (0/2) | 0.9985 [0.998, 0.998] | n/a | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] | n/a | n/a |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| steady (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| erring (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| stalling (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| garbling (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| declining (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| sprawling (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| empty (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| raw-text (default) | 0.0006 [0.001, 0.001] | n/a | n/a | n/a | n/a | n/a |

### header-footer (1 document)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| steady (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | n/a | n/a |
| erring (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | n/a | n/a |
| stalling (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | n/a | n/a |
| garbling (default) | 100.0% (2/2) | 0.0% (0/2) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | n/a | 0.0000 [0.000, 0.000] | n/a | n/a |
| declining (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | n/a | n/a |
| sprawling (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | n/a | n/a |
| empty (default) | 0.0% (0/2) | 0.0% (0/2) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | n/a | 0.0000 [0.000, 0.000] | n/a | n/a |
| raw-text (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | 0.0000 [0.000, 0.000] | n/a | n/a |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| steady (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| erring (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| stalling (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| garbling (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| declining (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| sprawling (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| empty (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| raw-text (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |

### prose (1 document)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| steady (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| erring (default) | 100.0% (2/2) | 0.0% (0/2) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| stalling (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| garbling (default) | 100.0% (2/2) | 0.0% (0/2) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| declining (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| sprawling (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| empty (default) | 0.0% (0/2) | 0.0% (0/2) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| raw-text (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| steady (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| erring (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| stalling (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| garbling (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| declining (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| sprawling (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| empty (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| raw-text (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |

### tables-simple (1 document)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| steady (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] |
| erring (default) | 100.0% (2/2) | 0.0% (0/2) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |
| stalling (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] |
| garbling (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] |
| declining (default) | 100.0% (2/2) | 0.0% (0/2) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |
| sprawling (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] |
| empty (default) | 0.0% (0/2) | 0.0% (0/2) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |
| raw-text (default) | 0.0% (0/2) | 0.0% (0/2) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| steady (default) | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| erring (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |
| stalling (default) | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| garbling (default) | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| declining (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |
| sprawling (default) | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| empty (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |
| raw-text (default) | 0.1714 [0.171, 0.171] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |

## By producer

Every ground-truth tree is rendered by each producer, so a producer's group holds one rendering of each tree, and two groups differ only in the software that wrote the DOCX file.

### python-docx (4 documents)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| steady (default) | 0.0% (0/8) | 0.0% (0/8) | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=3) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) |
| erring (default) | 50.0% (4/8) | 0.0% (0/8) | 0.5000 [0.000, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 0.6667 [0.000, 1.000] (n=3) | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) |
| stalling (default) | 25.0% (2/8) | 0.0% (0/8) | 0.7500 [0.250, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) | 0.6667 [0.000, 1.000] (n=3) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) |
| garbling (default) | 50.0% (4/8) | 0.0% (0/8) | 0.5000 [0.000, 1.000] | 0.0000 [0.000, 0.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 0.6667 [0.000, 1.000] (n=3) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) |
| declining (default) | 25.0% (2/8) | 0.0% (0/8) | 0.7500 [0.250, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 0.6667 [0.000, 1.000] (n=3) | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) |
| sprawling (default) | 0.0% (0/8) | 25.0% (2/8) | 0.7500 [0.250, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) | 0.6667 [0.000, 1.000] (n=3) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) |
| empty (default) | 0.0% (0/8) | 0.0% (0/8) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=3) | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) |
| raw-text (default) | 0.0% (0/8) | 0.0% (0/8) | 0.9996 [0.999, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 0.0000 [0.000, 0.000] (n=3) | 0.0000 [0.000, 0.000] (n=1) | 0.0000 [0.000, 0.000] (n=1) |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| steady (default) | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| erring (default) | 0.5000 [0.000, 1.000] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |
| stalling (default) | 0.2500 [0.000, 0.750] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| garbling (default) | 0.5000 [0.000, 1.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| declining (default) | 0.2500 [0.000, 0.750] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |
| sprawling (default) | 0.2500 [0.000, 0.750] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| empty (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |
| raw-text (default) | 0.0430 [0.000, 0.129] | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0.0000 [0.000, 0.000] (n=1, 3 tables) | 0 |

## Pairwise differences

Mean of the first engine minus mean of the second, over the documents a metric applies to (over their reference tables for a metric scored per table), with a paired 95 % confidence interval: in every resample both engines are judged on the same trees. An interval that contains 0 does not show a difference. A positive difference favours the first engine where higher is better (↑) and the second where lower is better (↓). Pairs are listed in the order of the run spec.

**docularity metrics**

| First - second | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|
| steady (default) - erring (default) | +0.5000 [+0.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.3333 [+0.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| steady (default) - stalling (default) | +0.2500 [+0.000, +0.750] | +0.0000 [+0.000, +0.000] | +1.0000 [+1.000, +1.000] | +0.3333 [+0.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| steady (default) - garbling (default) | +0.5000 [+0.000, +1.000] | +1.0000 [+1.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.3333 [+0.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| steady (default) - declining (default) | +0.2500 [+0.000, +0.750] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.3333 [+0.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| steady (default) - sprawling (default) | +0.2500 [+0.000, +0.750] | +0.0000 [+0.000, +0.000] | +1.0000 [+1.000, +1.000] | +0.3333 [+0.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| steady (default) - empty (default) | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| steady (default) - raw-text (default) | +0.0004 [+0.000, +0.001] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| erring (default) - stalling (default) | -0.2500 [-1.000, +0.500] | +0.0000 [+0.000, +0.000] | +1.0000 [+1.000, +1.000] | +0.0000 [-1.000, +1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] |
| erring (default) - garbling (default) | +0.0000 [-0.750, +0.750] | +1.0000 [+1.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [-1.000, +1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] |
| erring (default) - declining (default) | -0.2500 [-0.750, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| erring (default) - sprawling (default) | -0.2500 [-1.000, +0.500] | +0.0000 [+0.000, +0.000] | +1.0000 [+1.000, +1.000] | +0.0000 [-1.000, +1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] |
| erring (default) - empty (default) | +0.5000 [+0.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +0.6667 [+0.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| erring (default) - raw-text (default) | -0.4996 [-1.000, +0.001] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.6667 [+0.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| stalling (default) - garbling (default) | +0.2500 [-0.500, +1.000] | +1.0000 [+1.000, +1.000] | -1.0000 [-1.000, -1.000] | +0.0000 [-1.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| stalling (default) - declining (default) | +0.0000 [-0.750, +0.750] | +0.0000 [+0.000, +0.000] | -1.0000 [-1.000, -1.000] | +0.0000 [-1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| stalling (default) - sprawling (default) | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| stalling (default) - empty (default) | +0.7500 [+0.250, +1.000] | +1.0000 [+1.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.6667 [+0.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| stalling (default) - raw-text (default) | -0.2496 [-0.749, +0.000] | +0.0000 [+0.000, +0.000] | -1.0000 [-1.000, -1.000] | +0.6667 [+0.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| garbling (default) - declining (default) | -0.2500 [-1.000, +0.500] | -1.0000 [-1.000, -1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [-1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| garbling (default) - sprawling (default) | -0.2500 [-1.000, +0.500] | -1.0000 [-1.000, -1.000] | +1.0000 [+1.000, +1.000] | +0.0000 [-1.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| garbling (default) - empty (default) | +0.5000 [+0.000, +1.000] | +0.0000 [+0.000, +0.000] | +1.0000 [+1.000, +1.000] | +0.6667 [+0.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| garbling (default) - raw-text (default) | -0.4996 [-1.000, +0.001] | -1.0000 [-1.000, -1.000] | +0.0000 [+0.000, +0.000] | +0.6667 [+0.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| declining (default) - sprawling (default) | +0.0000 [-0.750, +0.750] | +0.0000 [+0.000, +0.000] | +1.0000 [+1.000, +1.000] | +0.0000 [-1.000, +1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] |
| declining (default) - empty (default) | +0.7500 [+0.250, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +0.6667 [+0.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| declining (default) - raw-text (default) | -0.2496 [-0.750, +0.001] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.6667 [+0.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| sprawling (default) - empty (default) | +0.7500 [+0.250, +1.000] | +1.0000 [+1.000, +1.000] | +0.0000 [+0.000, +0.000] | +0.6667 [+0.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| sprawling (default) - raw-text (default) | -0.2496 [-0.749, +0.000] | +0.0000 [+0.000, +0.000] | -1.0000 [-1.000, -1.000] | +0.6667 [+0.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| empty (default) - raw-text (default) | -0.9996 [-1.000, -0.999] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |

**Field-standard metrics**

| First - second | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ |
|---|---|---|---|---|---|
| steady (default) - erring (default) | -0.5000 [-1.000, +0.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| steady (default) - stalling (default) | -0.2500 [-0.750, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| steady (default) - garbling (default) | -0.5000 [-1.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| steady (default) - declining (default) | -0.2500 [-0.750, +0.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| steady (default) - sprawling (default) | -0.2500 [-0.750, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| steady (default) - empty (default) | -1.0000 [-1.000, -1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| steady (default) - raw-text (default) | -0.0430 [-0.129, +0.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| erring (default) - stalling (default) | +0.2500 [-0.500, +1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] |
| erring (default) - garbling (default) | +0.0000 [-0.750, +0.750] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] |
| erring (default) - declining (default) | +0.2500 [+0.000, +0.750] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| erring (default) - sprawling (default) | +0.2500 [-0.500, +1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] |
| erring (default) - empty (default) | -0.5000 [-1.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| erring (default) - raw-text (default) | +0.4570 [+0.000, +0.914] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| stalling (default) - garbling (default) | -0.2500 [-1.000, +0.500] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| stalling (default) - declining (default) | +0.0000 [-0.750, +0.750] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| stalling (default) - sprawling (default) | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| stalling (default) - empty (default) | -0.7500 [-1.000, -0.250] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| stalling (default) - raw-text (default) | +0.2070 [-0.129, +0.750] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| garbling (default) - declining (default) | +0.2500 [-0.500, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| garbling (default) - sprawling (default) | +0.2500 [-0.500, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| garbling (default) - empty (default) | -0.5000 [-1.000, +0.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| garbling (default) - raw-text (default) | +0.4570 [-0.086, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| declining (default) - sprawling (default) | +0.0000 [-0.750, +0.750] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] |
| declining (default) - empty (default) | -0.7500 [-1.000, -0.250] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| declining (default) - raw-text (default) | +0.2070 [+0.000, +0.621] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |
| sprawling (default) - empty (default) | -0.7500 [-1.000, -0.250] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| sprawling (default) - raw-text (default) | +0.2070 [-0.129, +0.750] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] | +1.0000 [+1.000, +1.000] |
| empty (default) - raw-text (default) | +0.9570 [+0.871, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |

## Baselines

Two adapters are not engines under test but checks on the scorers: `empty` outputs nothing and `raw-text` dumps the text without any structure. Their scores must stay within fixed bounds. If one leaves its bounds, the scorers are suspect. The oracle (see below) is the ceiling beside these floors, and its bounds are listed with theirs.

**docularity metrics**

| Baseline or oracle | Metric | Bound | Observed | Within bounds |
|---|---|---|---|---|
| empty (default) | text_f1 ↑ | at most 0.01 | 0.0000 | yes |
| empty (default) | region_recall ↑ | at most 0.01 | 0.0000 | yes |
| empty (default) | footnote_recall ↑ | at most 0.01 | 0.0000 | yes |
| empty (default) | heading_f1 ↑ | at most 0.01 | 0.0000 | yes |
| empty (default) | table_cell_f1 ↑ | at most 0.01 | 0.0000 | yes |
| empty (default) | teds_policy ↑ | at most 0.01 | 0.0000 | yes |
| raw-text (default) | text_f1 ↑ | at least 0.9 | 0.9996 | yes |
| raw-text (default) | region_recall ↑ | at least 0.9 | 1.0000 | yes |
| raw-text (default) | footnote_recall ↑ | at least 0.9 | 1.0000 | yes |
| raw-text (default) | heading_f1 ↑ | at most 0.1 | 0.0000 | yes |
| raw-text (default) | table_cell_f1 ↑ | at most 0 | 0.0000 | yes |
| oracle (reference rendering) | text_f1 ↑ | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | region_recall ↑ | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | footnote_recall ↑ | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | heading_f1 ↑ | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | table_cell_f1 ↑ | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | teds_policy ↑ | at least 0.99 | 1.0000 | yes |

**Field-standard metrics**

| Baseline or oracle | Metric | Bound | Observed | Within bounds |
|---|---|---|---|---|
| empty (default) | ned ↓ | at least 0.99 | 1.0000 | yes |
| empty (default) | teds ↑ | at most 0.01 | 0.0000 | yes |
| empty (default) | teds_s ↑ | at most 0.01 | 0.0000 | yes |
| empty (default) | grits_con ↑ | at most 0.01 | 0.0000 | yes |
| empty (default) | grits_top ↑ | at most 0.01 | 0.0000 | yes |
| raw-text (default) | teds ↑ | at most 0.01 | 0.0000 | yes |
| raw-text (default) | teds_s ↑ | at most 0.01 | 0.0000 | yes |
| raw-text (default) | grits_con ↑ | at most 0.01 | 0.0000 | yes |
| raw-text (default) | grits_top ↑ | at most 0.01 | 0.0000 | yes |
| oracle (reference rendering) | ned ↓ | at most 0.01 | 0.0000 | yes |
| oracle (reference rendering) | teds ↑ | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | teds_s ↑ | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | grits_con ↑ | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | grits_top ↑ | at least 0.99 | 1.0000 | yes |

`raw-text` has no bound on `ned`: its dump holds the text of the tables as plain text, which the reference text leaves out, so its distance depends on how much of a document is table. Its value is shown with the engines.

## Oracle

The oracle is the reference rendering of every document's ground-truth tree, written into a `result.json`, read by the runner's own parser and scored like an engine's output. It is not an engine and never ran in a container. It must score within 0.01 of the best value of every metric that applies: at least 0.99 where higher is better, at most 0.01 where lower is better (expected: the best value itself). If it does not, the scorers are suspect. Its bounds are in the table of the baselines.

**docularity metrics**

| Oracle | Documents | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|
| all documents | 4 | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=3) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) |
| category footnotes | 1 | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | n/a |
| category header-footer | 1 | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | n/a | n/a |
| category prose | 1 | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| category tables-simple | 1 | 1.0000 [1.000, 1.000] | n/a | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] |
| producer python-docx | 4 | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=3) | 1.0000 [1.000, 1.000] (n=1) | 1.0000 [1.000, 1.000] (n=1) |

**Field-standard metrics**

| Oracle | Documents | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|---|
| all documents | 4 | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| category footnotes | 1 | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| category header-footer | 1 | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| category prose | 1 | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| category tables-simple | 1 | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |
| producer python-docx | 4 | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 1.0000 [1.000, 1.000] (n=1, 3 tables) | 0 |

## Attempt outcomes

Every attempt is counted. `timeout` and `malformed` are assigned by the harness when it runs the attempt, and every status the run recorded except `ok` is a failure. `unscorable` is assigned when the run is scored, to an `ok` output that exceeds a published output limit; it is not counted as a failure and has a rate of its own. Failed and unscorable attempts both score the worst value of every metric.

| Engine | Attempts | ok | error | unsupported | timeout | malformed | unscorable |
|---|---|---|---|---|---|---|---|
| steady (default) | 8 | 8 | 0 | 0 | 0 | 0 | 0 |
| erring (default) | 8 | 4 | 4 | 0 | 0 | 0 | 0 |
| stalling (default) | 8 | 6 | 0 | 0 | 2 | 0 | 0 |
| garbling (default) | 8 | 4 | 0 | 0 | 0 | 4 | 0 |
| declining (default) | 8 | 6 | 0 | 2 | 0 | 0 | 0 |
| sprawling (default) | 8 | 6 | 0 | 0 | 0 | 0 | 2 |
| empty (default) | 8 | 8 | 0 | 0 | 0 | 0 | 0 |
| raw-text (default) | 8 | 8 | 0 | 0 | 0 | 0 | 0 |

## Receipt

- Run: `20261204T120000Z-638614f8`, started 2026-12-04T12:00:00.000Z, finished 2026-12-04T12:00:00.000Z
- Run spec SHA-256: `638614f89c0012c8fcb56ce865572598831d2232d83c4259af4bae53f5bd84d9`
- Corpus manifest SHA-256: `9508709ec728310565387e71b6bf747374ff323902668394c5d03f7c728e54d5`
- Spec version 0.3, policy version 0.2
- Repetitions: 2, timeout: 60 s per document
- Harness (run): docularity 0.1.0, bd7eaf270b683263dff00854d9b869b52523a16b
- Harness (scoring): docularity 0.1.0, bd7eaf270b683263dff00854d9b869b52523a16b
- Scorers: footnote_recall 1.0.0, grits_con 1.0.0, grits_top 1.0.0, heading_f1 1.2.0, ned 1.0.0, region_recall 1.0.0, table_cell_f1 1.3.0, teds 1.0.0, teds_policy 1.3.0, teds_s 1.0.0, text_f1 2.0.0
- Scoring components: bootstrap 2, list_labels 1, markdown_projection 5, normalizer 2, output_limits 2, reference_projection 6, table_projection 3, tokenizer 2
- Confidence intervals: percentile bootstrap, 10000 resamples of trees, seed 20260101, 95 % (bootstrap version 2)
- Host: macOS-26.6.2-arm64-arm-64bit, Apple M2 Pro (10 logical CPUs), 32.0 GiB RAM, Python 3.12.12, Unicode 15.0.0
- Container runtime: fake 0.0.0-fake (client 0.0.0-fake), FakeOS, fake64, 4 CPUs, 8.0 GiB

| Adapter (config) | Engine | Version | License | Deterministic | Image digest |
|---|---|---|---|---|---|
| steady (default) | steady-engine | 1.0 | MIT | yes | `sha256:729ae4f9f8287f835fed19ddeab3b00e42e02b75ebbbf2b3a5970144e0646967` |
| erring (default) | erring-engine | 1.0 | MIT | yes | `sha256:6b1f916e3e43722841844c621e4903ee442879d61fc4ca6922aa6970ef5c2451` |
| stalling (default) | stalling-engine | 1.0 | MIT | yes | `sha256:5bf3972adc1951c95d3fc0c8dd72a129a2ffaf6f6609348ffbc4c8e533b2fe6d` |
| garbling (default) | garbling-engine | 1.0 | MIT | yes | `sha256:1a3e67004d72a61828c555eb6bad3832c10d8d0fa00b73e160167bb9a5a9f360` |
| declining (default) | declining-engine | 1.0 | MIT | yes | `sha256:1e4668c02e4f74b15ababcd258dd688d92b6c31301c474a37d1123d050e4c4a6` |
| sprawling (default) | sprawling-engine | 1.0 | MIT | yes | `sha256:3f9bfb5efc16f5abdcbbfc0c7181fed7945befcd5715ebc1344db75fd33f2e9d` |
| empty (default) | empty-engine | 1.0 | MIT | yes | `sha256:fdd45ed1148a01b504402b2ce36e45eeee7fa05697d55963fd565cea7912ac04` |
| raw-text (default) | raw-text-engine | 1.0 | MIT | yes | `sha256:3918028cd1373e8009b3ece8df8e44b58ce6f6af749b3e0147776151d0f4dff9` |

## Known limitations

- Every document was written by a single producer (python-docx). Engines can behave differently on DOCX files written by other software; that is not covered by this run.
- Engines run with their documented default configuration only. No engine was tuned.
- The field-standard metrics (`ned`, `teds`, `teds_s`, `grits_con`, `grits_top`) follow the field's definitions, and they are computed on docularity's own reading of a document: which text is body, which tables there are and which output table belongs to which. Their values are comparable with published ones in definition only: this corpus is generated, and no other benchmark has scored it. `docs/metrics.md` states every definition, its source and each difference from the docularity metrics.
- The field-standard metrics do not accept the forms the representation policy accepts. A merged cell written without spans, or the empty header row a pipe table gives a table that has none, costs there and not in the docularity metrics; one form is free in both, a footnote marker in a table cell of a document that has footnotes. They do not score headings, headers, footers or footnotes.
- `teds`, `teds_s`, `grits_con`, `grits_top` are averaged over reference tables, not over documents: a document with many tables weighs more. A reference table the output does not have scores 0; an output table without a partner is counted and costs nothing, so an engine that adds tables is not charged for them here.
- `ned` compares the body text as one sequence of characters, tables left out on both sides, so it is the one metric here that scores reading order: a moved block costs up to twice its length. Which text is body is decided by the same allocation the docularity metrics use (ADR 0028), with its named limits. An output that writes a list as paragraphs with a typed bullet or number keeps those labels as text, which costs in `ned` and in the precision of `text_f1` (question Q115).
- `table_cell_f1` compares cells at fixed positions: a row or column an engine drops or adds shifts every cell after it.
- `teds_policy` measures tables by edit distance. It is a secondary metric and nothing should be ranked by it.
- Scope is DOCX input and Markdown output. Other formats, scanned documents and OCR are not covered.
- Generated documents only. Results say how engines handle documents built from the generator's templates, not how they handle documents found in the wild.
- One language pair: the documents mix German and English text, and no other language.
- The scorers have named limits: shapes of output, listed in ADR 0028 section 8, on which a faithful rendering does not score a metric's best value. None of them occurs in the slice-1 corpus (generator 0.3.0, seed 2026, 200 trees), where every tree's reference rendering scores the best value of every docularity metric in every accepted form (question Q118), and of every field-standard metric as the oracle row shows. A corpus of other documents can hold them.
- The order of tables is not scored. Every table metric pairs reference and output tables by their content, and the text metrics leave tables out or compare tokens, so a table written in another place costs nothing.
- Quality only: latency, throughput and memory are not measured. Wall times in the attempt log are informational.
- Confidence intervals describe one thing: how a mean would vary if other trees were drawn from the same generator, each with its renderings by every producer. They say nothing about documents of another kind, and they do not include run-to-run variation of an engine.
- Adapter images are built locally and pinned to the digest of that local build. They are not published, so another machine has to rebuild and re-pin them, which yields different digests.
