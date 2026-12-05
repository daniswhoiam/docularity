# docularity report

Run `20261205T184722Z-e5220f18`: 6 engines, 400 documents in 8 categories, 1 repetition.

This report shows every engine of the run, every metric the run computed and every failure. It has no composite score and no ranking; engines are listed in the order of the run spec.

## Engines

Mean over all 400 documents. A failed attempt scores the worst value of every metric (0 where higher is better, 1 where lower is better) and stays in the mean, and so does an unscorable one: an output that exceeds a published output limit of the adapter contract (`docs/adapter-contract.md`). Square brackets hold the 95 % confidence interval of the mean (bootstrap over trees: the documents every producer rendered from one ground-truth tree are drawn together). `(n=...)` gives the number of documents a metric applies to where that is fewer than the group has.

The metrics are shown in two families that are never mixed: the docularity metrics read an output under the representation policy, the field-standard metrics as the field's own code computes them (`docs/metrics.md` lists every difference). An arrow beside a metric's name says which way it is better: ↑ higher, ↓ lower.

A metric shown with `tables` is scored per reference table, and its cell always gives the documents and the tables: the mean is taken over every table of the ground truths the metric applies to, a reference table the output does not have scores 0, and an output table without a partner is counted in the last column and not charged. An output table in a document whose ground truth has no table that holds text is not counted there: the metric does not apply to that document.

`teds_policy` is a secondary metric: it is shown next to the others, and nothing should be ranked by it.

**docularity metrics**

| Adapter (config) | Engine | Version | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|---|---|
| markitdown (default) | MarkItDown | 0.1.9 | 0.0% (0/400) | 0.0% (0/400) | 0.9996 [0.999, 1.000] | 0.0000 [0.000, 0.000] (n=100) | 1.0000 [1.000, 1.000] (n=100) | 0.8844 [0.844, 0.921] (n=362) | 0.9269 [0.895, 0.954] (n=150) | 0.9613 [0.950, 0.972] (n=150) |
| docling (default) | Docling | 2.155.0 | 0.0% (0/400) | 0.0% (0/400) | 0.9988 [0.998, 1.000] | 0.0000 [0.000, 0.000] (n=100) | 0.0000 [0.000, 0.000] (n=100) | 0.9603 [0.950, 0.970] (n=362) | 0.9964 [0.994, 0.999] (n=150) | 0.9991 [0.998, 1.000] (n=150) |
| tika (default) | Apache Tika | 4.2.0 | 0.0% (0/400) | 0.0% (0/400) | 0.9819 [0.977, 0.986] | 1.0000 [1.000, 1.000] (n=100) | 0.9944 [0.991, 0.997] (n=100) | 0.9230 [0.902, 0.942] (n=362) | 0.9865 [0.982, 0.991] (n=150) | 0.9846 [0.979, 0.990] (n=150) |
| xberg (default) | Xberg | 1.5.4 | 0.0% (0/400) | 0.0% (0/400) | 0.9992 [0.999, 1.000] | 0.0470 [0.008, 0.099] (n=100) | 0.9837 [0.978, 0.989] (n=100) | 0.9282 [0.907, 0.948] (n=362) | 0.9952 [0.992, 0.998] (n=150) | 0.9966 [0.995, 0.998] (n=150) |
| empty (default) | docularity empty baseline | 1.0.0 | 0.0% (0/400) | 0.0% (0/400) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] (n=100) | 0.0000 [0.000, 0.000] (n=100) | 0.0000 [0.000, 0.000] (n=362) | 0.0000 [0.000, 0.000] (n=150) | 0.0000 [0.000, 0.000] (n=150) |
| raw-text (default) | docularity raw-text baseline | 1.0.0 | 0.0% (0/400) | 0.0% (0/400) | 0.9996 [0.999, 1.000] | 1.0000 [1.000, 1.000] (n=100) | 1.0000 [1.000, 1.000] (n=100) | 0.0000 [0.000, 0.000] (n=362) | 0.0000 [0.000, 0.000] (n=150) | 0.0000 [0.000, 0.000] (n=150) |

**Field-standard metrics**

| Adapter (config) | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0000 [0.000, 0.000] | 0.8858 [0.864, 0.907] (n=150, 372 tables) | 0.8862 [0.864, 0.907] (n=150, 372 tables) | 0.8860 [0.862, 0.909] (n=150, 372 tables) | 0.9141 [0.896, 0.931] (n=150, 372 tables) | 0 |
| docling (default) | 0.0004 [0.000, 0.001] | 0.9077 [0.885, 0.929] (n=150, 372 tables) | 0.9080 [0.886, 0.929] (n=150, 372 tables) | 0.9997 [1.000, 1.000] (n=150, 372 tables) | 0.9262 [0.908, 0.943] (n=150, 372 tables) | 0 |
| tika (default) | 0.0102 [0.008, 0.013] | 0.9095 [0.889, 0.929] (n=150, 372 tables) | 0.9118 [0.891, 0.931] (n=150, 372 tables) | 0.9227 [0.905, 0.940] (n=150, 372 tables) | 0.9262 [0.908, 0.943] (n=150, 372 tables) | 0 |
| xberg (default) | 0.0003 [0.000, 0.001] | 0.9063 [0.884, 0.927] (n=150, 372 tables) | 0.9080 [0.886, 0.929] (n=150, 372 tables) | 0.9310 [0.914, 0.947] (n=150, 372 tables) | 0.9262 [0.908, 0.943] (n=150, 372 tables) | 0 |
| empty (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=150, 372 tables) | 0.0000 [0.000, 0.000] (n=150, 372 tables) | 0.0000 [0.000, 0.000] (n=150, 372 tables) | 0.0000 [0.000, 0.000] (n=150, 372 tables) | 0 |
| raw-text (default) | 0.0938 [0.065, 0.126] | 0.0000 [0.000, 0.000] (n=150, 372 tables) | 0.0000 [0.000, 0.000] (n=150, 372 tables) | 0.0000 [0.000, 0.000] (n=150, 372 tables) | 0.0000 [0.000, 0.000] (n=150, 372 tables) | 0 |

## By category

### deep-headings (50 documents)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9999 [1.000, 1.000] | n/a | n/a | 0.9923 [0.986, 0.997] | n/a | n/a |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9997 [0.999, 1.000] | n/a | n/a | 0.9646 [0.935, 0.988] | n/a | n/a |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9929 [0.991, 0.995] | n/a | n/a | 0.9733 [0.962, 0.984] | n/a | n/a |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9998 [1.000, 1.000] | n/a | n/a | 0.9850 [0.973, 0.995] | n/a | n/a |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] | n/a | n/a |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9997 [0.999, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] | n/a | n/a |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| docling (default) | 0.0001 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| tika (default) | 0.0025 [0.002, 0.003] | n/a | n/a | n/a | n/a | n/a |
| xberg (default) | 0.0001 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| empty (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| raw-text (default) | 0.0001 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |

### footnotes (50 documents)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9998 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | 0.7979 [0.663, 0.909] | n/a | n/a |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9996 [0.999, 1.000] | n/a | 0.0000 [0.000, 0.000] | 0.9338 [0.897, 0.968] | n/a | n/a |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9925 [0.990, 0.994] | n/a | 0.9938 [0.988, 0.998] | 0.8676 [0.793, 0.935] | n/a | n/a |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9987 [0.998, 0.999] | n/a | 0.9831 [0.972, 0.992] | 0.8676 [0.793, 0.935] | n/a | n/a |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | n/a | n/a |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9994 [0.999, 1.000] | n/a | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] | n/a | n/a |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| docling (default) | 0.0001 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| tika (default) | 0.0035 [0.003, 0.004] | n/a | n/a | n/a | n/a | n/a |
| xberg (default) | 0.0017 [0.001, 0.003] | n/a | n/a | n/a | n/a | n/a |
| empty (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| raw-text (default) | 0.0003 [0.000, 0.001] | n/a | n/a | n/a | n/a | n/a |

### header-footer (50 documents)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9999 [1.000, 1.000] | 0.0000 [0.000, 0.000] | n/a | 0.7188 [0.463, 0.919] (n=30) | n/a | n/a |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9997 [0.999, 1.000] | 0.0000 [0.000, 0.000] | n/a | 0.9878 [0.976, 0.998] (n=30) | n/a | n/a |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9945 [0.992, 0.997] | 1.0000 [1.000, 1.000] | n/a | 0.9756 [0.952, 0.996] (n=30) | n/a | n/a |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9998 [1.000, 1.000] | 0.0000 [0.000, 0.000] | n/a | 0.9756 [0.952, 0.996] (n=30) | n/a | n/a |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | n/a | 0.0000 [0.000, 0.000] (n=30) | n/a | n/a |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9997 [0.999, 1.000] | 1.0000 [1.000, 1.000] | n/a | 0.0000 [0.000, 0.000] (n=30) | n/a | n/a |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| docling (default) | 0.0001 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| tika (default) | 0.0021 [0.001, 0.003] | n/a | n/a | n/a | n/a | n/a |
| xberg (default) | 0.0001 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| empty (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| raw-text (default) | 0.0001 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |

### mixed-long (50 documents)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9994 [0.999, 1.000] | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] | 0.9902 [0.986, 0.995] | 0.8839 [0.807, 0.946] | 0.9516 [0.932, 0.969] |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9993 [0.999, 1.000] | 0.0000 [0.000, 0.000] | 0.0001 [0.000, 0.000] | 0.9923 [0.988, 0.996] | 0.9968 [0.993, 1.000] | 0.9991 [0.998, 1.000] |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9869 [0.985, 0.989] | 1.0000 [1.000, 1.000] | 0.9951 [0.992, 0.998] | 0.9582 [0.941, 0.974] | 0.9797 [0.971, 0.987] | 0.9774 [0.967, 0.986] |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9991 [0.999, 0.999] | 0.0939 [0.020, 0.193] | 0.9843 [0.980, 0.989] | 0.9846 [0.977, 0.992] | 0.9911 [0.985, 0.996] | 0.9942 [0.991, 0.997] |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9994 [0.999, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0001 [0.000, 0.000] | 0.8788 [0.846, 0.907] (n=50, 148 tables) | 0.8795 [0.847, 0.907] (n=50, 148 tables) | 0.8713 [0.835, 0.903] (n=50, 148 tables) | 0.9082 [0.882, 0.931] (n=50, 148 tables) | 0 |
| docling (default) | 0.0002 [0.000, 0.000] | 0.9061 [0.876, 0.933] (n=50, 148 tables) | 0.9065 [0.877, 0.933] (n=50, 148 tables) | 0.9997 [0.999, 1.000] (n=50, 148 tables) | 0.9232 [0.898, 0.946] (n=50, 148 tables) | 0 |
| tika (default) | 0.0069 [0.006, 0.008] | 0.9012 [0.874, 0.925] (n=50, 148 tables) | 0.9063 [0.878, 0.931] (n=50, 148 tables) | 0.9128 [0.888, 0.935] (n=50, 148 tables) | 0.9232 [0.898, 0.946] (n=50, 148 tables) | 0 |
| xberg (default) | 0.0009 [0.001, 0.001] | 0.9040 [0.874, 0.931] (n=50, 148 tables) | 0.9065 [0.877, 0.933] (n=50, 148 tables) | 0.9270 [0.903, 0.948] (n=50, 148 tables) | 0.9232 [0.898, 0.946] (n=50, 148 tables) | 0 |
| empty (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=50, 148 tables) | 0.0000 [0.000, 0.000] (n=50, 148 tables) | 0.0000 [0.000, 0.000] (n=50, 148 tables) | 0.0000 [0.000, 0.000] (n=50, 148 tables) | 0 |
| raw-text (default) | 0.0341 [0.028, 0.040] | 0.0000 [0.000, 0.000] (n=50, 148 tables) | 0.0000 [0.000, 0.000] (n=50, 148 tables) | 0.0000 [0.000, 0.000] (n=50, 148 tables) | 0.0000 [0.000, 0.000] (n=50, 148 tables) | 0 |

### nested-lists (50 documents)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.9231 [0.818, 0.991] (n=44) | n/a | n/a |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9950 [0.986, 1.000] | n/a | n/a | 0.9744 [0.944, 0.997] (n=44) | n/a | n/a |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9005 [0.892, 0.909] | n/a | n/a | 0.9489 [0.888, 0.994] (n=44) | n/a | n/a |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.9489 [0.888, 0.994] (n=44) | n/a | n/a |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] (n=44) | n/a | n/a |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] (n=44) | n/a | n/a |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| docling (default) | 0.0028 [0.000, 0.008] | n/a | n/a | n/a | n/a | n/a |
| tika (default) | 0.0603 [0.055, 0.066] | n/a | n/a | n/a | n/a | n/a |
| xberg (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| empty (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| raw-text (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |

### prose (50 documents)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.8954 [0.832, 0.953] (n=38) | n/a | n/a |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9998 [0.999, 1.000] | n/a | n/a | 0.9180 [0.870, 0.962] (n=38) | n/a | n/a |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9958 [0.994, 0.997] | n/a | n/a | 0.8360 [0.740, 0.924] (n=38) | n/a | n/a |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.8360 [0.740, 0.924] (n=38) | n/a | n/a |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] (n=38) | n/a | n/a |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] (n=38) | n/a | n/a |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| docling (default) | 0.0001 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| tika (default) | 0.0016 [0.001, 0.002] | n/a | n/a | n/a | n/a | n/a |
| xberg (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| empty (default) | 1.0000 [1.000, 1.000] | n/a | n/a | n/a | n/a | n/a |
| raw-text (default) | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |

### tables-merged (50 documents)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9987 [0.996, 1.000] | n/a | n/a | 0.8057 [0.655, 0.935] | 0.9008 [0.854, 0.941] | 0.9330 [0.912, 0.953] |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9986 [0.996, 1.000] | n/a | n/a | 0.9714 [0.945, 0.993] | 0.9965 [0.991, 1.000] | 0.9992 [0.998, 1.000] |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9964 [0.994, 0.998] | n/a | n/a | 0.9428 [0.890, 0.985] | 0.9840 [0.973, 0.992] | 0.9774 [0.964, 0.989] |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9989 [0.997, 1.000] | n/a | n/a | 0.9428 [0.890, 0.985] | 0.9987 [0.997, 1.000] | 0.9990 [0.997, 1.000] |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9990 [0.997, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0000 [0.000, 0.000] | 0.8145 [0.782, 0.846] (n=50, 114 tables) | 0.8148 [0.782, 0.846] (n=50, 114 tables) | 0.8121 [0.776, 0.847] (n=50, 114 tables) | 0.8555 [0.829, 0.881] (n=50, 114 tables) | 0 |
| docling (default) | 0.0001 [0.000, 0.000] | 0.8210 [0.787, 0.852] (n=50, 114 tables) | 0.8212 [0.788, 0.852] (n=50, 114 tables) | 0.9998 [1.000, 1.000] (n=50, 114 tables) | 0.8590 [0.832, 0.884] (n=50, 114 tables) | 0 |
| tika (default) | 0.0027 [0.001, 0.005] | 0.8335 [0.806, 0.861] (n=50, 114 tables) | 0.8338 [0.806, 0.861] (n=50, 114 tables) | 0.8611 [0.834, 0.886] (n=50, 114 tables) | 0.8590 [0.832, 0.884] (n=50, 114 tables) | 0 |
| xberg (default) | 0.0000 [0.000, 0.000] | 0.8205 [0.787, 0.852] (n=50, 114 tables) | 0.8212 [0.788, 0.852] (n=50, 114 tables) | 0.8711 [0.845, 0.895] (n=50, 114 tables) | 0.8590 [0.832, 0.884] (n=50, 114 tables) | 0 |
| empty (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=50, 114 tables) | 0.0000 [0.000, 0.000] (n=50, 114 tables) | 0.0000 [0.000, 0.000] (n=50, 114 tables) | 0.0000 [0.000, 0.000] (n=50, 114 tables) | 0 |
| raw-text (default) | 0.3736 [0.254, 0.495] | 0.0000 [0.000, 0.000] (n=50, 114 tables) | 0.0000 [0.000, 0.000] (n=50, 114 tables) | 0.0000 [0.000, 0.000] (n=50, 114 tables) | 0.0000 [0.000, 0.000] (n=50, 114 tables) | 0 |

### tables-simple (50 documents)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9989 [0.998, 1.000] | n/a | n/a | 0.8927 [0.803, 0.954] | 0.9959 [0.991, 1.000] | 0.9991 [0.998, 1.000] |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9989 [0.998, 1.000] | n/a | n/a | 0.9423 [0.914, 0.968] | 0.9959 [0.991, 1.000] | 0.9991 [0.998, 1.000] |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9961 [0.994, 0.998] | n/a | n/a | 0.8846 [0.828, 0.935] | 0.9959 [0.991, 1.000] | 0.9991 [0.998, 1.000] |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9976 [0.993, 1.000] | n/a | n/a | 0.8846 [0.828, 0.935] | 0.9959 [0.989, 1.000] | 0.9966 [0.991, 1.000] |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9997 [0.999, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0000 [0.000, 0.000] | 0.9690 [0.947, 0.987] (n=50, 110 tables) | 0.9694 [0.948, 0.987] (n=50, 110 tables) | 0.9825 [0.970, 0.993] (n=50, 110 tables) | 0.9828 [0.971, 0.993] (n=50, 110 tables) | 0 |
| docling (default) | 0.0000 [0.000, 0.000] | 0.9996 [0.999, 1.000] (n=50, 110 tables) | 1.0000 [1.000, 1.000] (n=50, 110 tables) | 0.9997 [0.999, 1.000] (n=50, 110 tables) | 1.0000 [1.000, 1.000] (n=50, 110 tables) | 0 |
| tika (default) | 0.0019 [0.001, 0.004] | 0.9996 [0.999, 1.000] (n=50, 110 tables) | 1.0000 [1.000, 1.000] (n=50, 110 tables) | 0.9997 [0.999, 1.000] (n=50, 110 tables) | 1.0000 [1.000, 1.000] (n=50, 110 tables) | 0 |
| xberg (default) | 0.0000 [0.000, 0.000] | 0.9982 [0.995, 1.000] (n=50, 110 tables) | 1.0000 [1.000, 1.000] (n=50, 110 tables) | 0.9986 [0.996, 1.000] (n=50, 110 tables) | 1.0000 [1.000, 1.000] (n=50, 110 tables) | 0 |
| empty (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=50, 110 tables) | 0.0000 [0.000, 0.000] (n=50, 110 tables) | 0.0000 [0.000, 0.000] (n=50, 110 tables) | 0.0000 [0.000, 0.000] (n=50, 110 tables) | 0 |
| raw-text (default) | 0.3418 [0.231, 0.462] | 0.0000 [0.000, 0.000] (n=50, 110 tables) | 0.0000 [0.000, 0.000] (n=50, 110 tables) | 0.0000 [0.000, 0.000] (n=50, 110 tables) | 0.0000 [0.000, 0.000] (n=50, 110 tables) | 0 |

## By producer

Every ground-truth tree is rendered by each producer, so a producer's group holds one rendering of each tree, and two groups differ only in the software that wrote the DOCX file.

### libreoffice (200 documents)

LibreOffice writes every heading with outline numbering of format "none" (ADR 0025, question Q70). No label is visible, but an engine that reads any numbered paragraph as a list item can take these headings for list items. The corpus keeps it: it is how LibreOffice writes DOCX, and the difference a second producer is there to expose.

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9996 [0.999, 1.000] | 0.0000 [0.000, 0.000] (n=50) | 1.0000 [1.000, 1.000] (n=50) | 0.8843 [0.844, 0.921] (n=181) | 0.9268 [0.895, 0.954] (n=75) | 0.9612 [0.950, 0.972] (n=75) |
| docling (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9982 [0.996, 1.000] | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=50) | 0.9244 [0.904, 0.944] (n=181) | 0.9964 [0.994, 0.999] (n=75) | 0.9991 [0.998, 1.000] (n=75) |
| tika (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9819 [0.977, 0.986] | 1.0000 [1.000, 1.000] (n=50) | 0.9944 [0.991, 0.997] (n=50) | 0.9230 [0.902, 0.942] (n=181) | 0.9865 [0.982, 0.991] (n=75) | 0.9846 [0.979, 0.990] (n=75) |
| xberg (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9998 [1.000, 1.000] | 0.0292 [0.000, 0.078] (n=50) | 0.9944 [0.991, 0.997] (n=50) | 0.9282 [0.907, 0.948] (n=181) | 1.0000 [1.000, 1.000] (n=75) | 1.0000 [1.000, 1.000] (n=75) |
| empty (default) | 0.0% (0/200) | 0.0% (0/200) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=181) | 0.0000 [0.000, 0.000] (n=75) | 0.0000 [0.000, 0.000] (n=75) |
| raw-text (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9996 [0.999, 1.000] | 1.0000 [1.000, 1.000] (n=50) | 1.0000 [1.000, 1.000] (n=50) | 0.0000 [0.000, 0.000] (n=181) | 0.0000 [0.000, 0.000] (n=75) | 0.0000 [0.000, 0.000] (n=75) |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0000 [0.000, 0.000] | 0.8857 [0.864, 0.907] (n=75, 186 tables) | 0.8862 [0.864, 0.907] (n=75, 186 tables) | 0.8860 [0.862, 0.909] (n=75, 186 tables) | 0.9141 [0.896, 0.931] (n=75, 186 tables) | 0 |
| docling (default) | 0.0008 [0.000, 0.002] | 0.9077 [0.885, 0.929] (n=75, 186 tables) | 0.9080 [0.886, 0.929] (n=75, 186 tables) | 0.9997 [1.000, 1.000] (n=75, 186 tables) | 0.9262 [0.908, 0.943] (n=75, 186 tables) | 0 |
| tika (default) | 0.0102 [0.008, 0.013] | 0.9095 [0.889, 0.929] (n=75, 186 tables) | 0.9118 [0.891, 0.931] (n=75, 186 tables) | 0.9227 [0.905, 0.940] (n=75, 186 tables) | 0.9262 [0.908, 0.943] (n=75, 186 tables) | 0 |
| xberg (default) | 0.0001 [0.000, 0.000] | 0.9080 [0.886, 0.929] (n=75, 186 tables) | 0.9080 [0.886, 0.929] (n=75, 186 tables) | 0.9325 [0.916, 0.948] (n=75, 186 tables) | 0.9262 [0.908, 0.943] (n=75, 186 tables) | 0 |
| empty (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0 |
| raw-text (default) | 0.0938 [0.065, 0.126] | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0 |

### python-docx (200 documents)

**docularity metrics**

| Engine | Failure rate | Unscorable rate | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9996 [0.999, 1.000] | 0.0000 [0.000, 0.000] (n=50) | 1.0000 [1.000, 1.000] (n=50) | 0.8845 [0.844, 0.921] (n=181) | 0.9269 [0.895, 0.954] (n=75) | 0.9613 [0.950, 0.972] (n=75) |
| docling (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9994 [0.999, 1.000] | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=50) | 0.9961 [0.992, 0.999] (n=181) | 0.9964 [0.994, 0.999] (n=75) | 0.9991 [0.998, 1.000] (n=75) |
| tika (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9819 [0.977, 0.986] | 1.0000 [1.000, 1.000] (n=50) | 0.9944 [0.991, 0.997] (n=50) | 0.9230 [0.902, 0.942] (n=181) | 0.9865 [0.982, 0.991] (n=75) | 0.9846 [0.979, 0.990] (n=75) |
| xberg (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9987 [0.997, 0.999] | 0.0648 [0.014, 0.128] (n=50) | 0.9730 [0.963, 0.982] (n=50) | 0.9282 [0.907, 0.948] (n=181) | 0.9905 [0.985, 0.995] (n=75) | 0.9932 [0.989, 0.997] (n=75) |
| empty (default) | 0.0% (0/200) | 0.0% (0/200) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=181) | 0.0000 [0.000, 0.000] (n=75) | 0.0000 [0.000, 0.000] (n=75) |
| raw-text (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9996 [0.999, 1.000] | 1.0000 [1.000, 1.000] (n=50) | 1.0000 [1.000, 1.000] (n=50) | 0.0000 [0.000, 0.000] (n=181) | 0.0000 [0.000, 0.000] (n=75) | 0.0000 [0.000, 0.000] (n=75) |

**Field-standard metrics**

| Engine | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|
| markitdown (default) | 0.0000 [0.000, 0.000] | 0.8859 [0.864, 0.907] (n=75, 186 tables) | 0.8862 [0.864, 0.907] (n=75, 186 tables) | 0.8861 [0.862, 0.909] (n=75, 186 tables) | 0.9141 [0.896, 0.931] (n=75, 186 tables) | 0 |
| docling (default) | 0.0001 [0.000, 0.000] | 0.9077 [0.885, 0.929] (n=75, 186 tables) | 0.9080 [0.886, 0.929] (n=75, 186 tables) | 0.9997 [1.000, 1.000] (n=75, 186 tables) | 0.9262 [0.908, 0.943] (n=75, 186 tables) | 0 |
| tika (default) | 0.0102 [0.008, 0.013] | 0.9095 [0.889, 0.929] (n=75, 186 tables) | 0.9118 [0.891, 0.931] (n=75, 186 tables) | 0.9227 [0.905, 0.940] (n=75, 186 tables) | 0.9262 [0.908, 0.943] (n=75, 186 tables) | 0 |
| xberg (default) | 0.0006 [0.000, 0.001] | 0.9045 [0.882, 0.926] (n=75, 186 tables) | 0.9080 [0.886, 0.929] (n=75, 186 tables) | 0.9296 [0.913, 0.946] (n=75, 186 tables) | 0.9262 [0.908, 0.943] (n=75, 186 tables) | 0 |
| empty (default) | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0 |
| raw-text (default) | 0.0938 [0.065, 0.126] | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0.0000 [0.000, 0.000] (n=75, 186 tables) | 0 |

## Pairwise differences

Mean of the first engine minus mean of the second, over the documents a metric applies to (over their reference tables for a metric scored per table), with a paired 95 % confidence interval: in every resample both engines are judged on the same trees. An interval that contains 0 does not show a difference. A positive difference favours the first engine where higher is better (↑) and the second where lower is better (↓). Pairs are listed in the order of the run spec.

**docularity metrics**

| First - second | text_f1 ↑ | region_recall ↑ | footnote_recall ↑ | heading_f1 ↑ | table_cell_f1 ↑ | teds_policy ↑ |
|---|---|---|---|---|---|---|
| markitdown (default) - docling (default) | +0.0007 [+0.000, +0.002] | +0.0000 [+0.000, +0.000] | +1.0000 [+1.000, +1.000] | -0.0759 [-0.116, -0.040] | -0.0696 [-0.101, -0.043] | -0.0379 [-0.049, -0.027] |
| markitdown (default) - tika (default) | +0.0176 [+0.013, +0.022] | -1.0000 [-1.000, -1.000] | +0.0056 [+0.003, +0.009] | -0.0386 [-0.081, -0.001] | -0.0597 [-0.091, -0.033] | -0.0234 [-0.034, -0.013] |
| markitdown (default) - xberg (default) | +0.0003 [+0.000, +0.001] | -0.0470 [-0.099, -0.008] | +0.0163 [+0.011, +0.022] | -0.0438 [-0.086, -0.006] | -0.0684 [-0.101, -0.041] | -0.0353 [-0.047, -0.024] |
| markitdown (default) - empty (default) | +0.9996 [+0.999, +1.000] | +0.0000 [+0.000, +0.000] | +1.0000 [+1.000, +1.000] | +0.8844 [+0.844, +0.921] | +0.9269 [+0.895, +0.954] | +0.9613 [+0.950, +0.972] |
| markitdown (default) - raw-text (default) | +0.0000 [+0.000, +0.000] | -1.0000 [-1.000, -1.000] | +0.0000 [+0.000, +0.000] | +0.8844 [+0.844, +0.921] | +0.9269 [+0.895, +0.954] | +0.9613 [+0.950, +0.972] |
| docling (default) - tika (default) | +0.0169 [+0.013, +0.021] | -1.0000 [-1.000, -1.000] | -0.9944 [-0.997, -0.991] | +0.0373 [+0.027, +0.048] | +0.0099 [+0.006, +0.015] | +0.0145 [+0.009, +0.021] |
| docling (default) - xberg (default) | -0.0004 [-0.002, +0.001] | -0.0470 [-0.099, -0.008] | -0.9837 [-0.989, -0.978] | +0.0320 [+0.021, +0.043] | +0.0012 [-0.003, +0.005] | +0.0025 [+0.001, +0.005] |
| docling (default) - empty (default) | +0.9988 [+0.998, +1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.9603 [+0.950, +0.970] | +0.9964 [+0.994, +0.999] | +0.9991 [+0.998, +1.000] |
| docling (default) - raw-text (default) | -0.0008 [-0.002, +0.000] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | +0.9603 [+0.950, +0.970] | +0.9964 [+0.994, +0.999] | +0.9991 [+0.998, +1.000] |
| tika (default) - xberg (default) | -0.0173 [-0.022, -0.013] | +0.9530 [+0.901, +0.992] | +0.0107 [+0.007, +0.015] | -0.0053 [-0.008, -0.003] | -0.0087 [-0.014, -0.003] | -0.0120 [-0.018, -0.006] |
| tika (default) - empty (default) | +0.9819 [+0.977, +0.986] | +1.0000 [+1.000, +1.000] | +0.9944 [+0.991, +0.997] | +0.9230 [+0.902, +0.942] | +0.9865 [+0.982, +0.991] | +0.9846 [+0.979, +0.990] |
| tika (default) - raw-text (default) | -0.0177 [-0.022, -0.013] | +0.0000 [+0.000, +0.000] | -0.0056 [-0.009, -0.003] | +0.9230 [+0.902, +0.942] | +0.9865 [+0.982, +0.991] | +0.9846 [+0.979, +0.990] |
| xberg (default) - empty (default) | +0.9992 [+0.999, +1.000] | +0.0470 [+0.008, +0.099] | +0.9837 [+0.978, +0.989] | +0.9282 [+0.907, +0.948] | +0.9952 [+0.992, +0.998] | +0.9966 [+0.995, +0.998] |
| xberg (default) - raw-text (default) | -0.0004 [-0.001, +0.000] | -0.9530 [-0.992, -0.901] | -0.0163 [-0.022, -0.011] | +0.9282 [+0.907, +0.948] | +0.9952 [+0.992, +0.998] | +0.9966 [+0.995, +0.998] |
| empty (default) - raw-text (default) | -0.9996 [-1.000, -0.999] | -1.0000 [-1.000, -1.000] | -1.0000 [-1.000, -1.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |

**Field-standard metrics**

| First - second | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ |
|---|---|---|---|---|---|
| markitdown (default) - docling (default) | -0.0004 [-0.001, +0.000] | -0.0219 [-0.031, -0.014] | -0.0218 [-0.030, -0.014] | -0.1137 [-0.138, -0.091] | -0.0121 [-0.017, -0.007] |
| markitdown (default) - tika (default) | -0.0102 [-0.013, -0.007] | -0.0238 [-0.033, -0.015] | -0.0256 [-0.034, -0.017] | -0.0366 [-0.047, -0.027] | -0.0121 [-0.017, -0.007] |
| markitdown (default) - xberg (default) | -0.0003 [+0.000, +0.000] | -0.0205 [-0.029, -0.012] | -0.0218 [-0.030, -0.014] | -0.0450 [-0.057, -0.034] | -0.0121 [-0.017, -0.007] |
| markitdown (default) - empty (default) | -1.0000 [-1.000, -1.000] | +0.8858 [+0.864, +0.907] | +0.8862 [+0.864, +0.907] | +0.8860 [+0.862, +0.909] | +0.9141 [+0.896, +0.931] |
| markitdown (default) - raw-text (default) | -0.0937 [-0.126, -0.065] | +0.8858 [+0.864, +0.907] | +0.8862 [+0.864, +0.907] | +0.8860 [+0.862, +0.909] | +0.9141 [+0.896, +0.931] |
| docling (default) - tika (default) | -0.0098 [-0.012, -0.007] | -0.0019 [-0.007, +0.003] | -0.0038 [-0.008, +0.001] | +0.0771 [+0.060, +0.095] | +0.0000 [+0.000, +0.000] |
| docling (default) - xberg (default) | +0.0001 [+0.000, +0.001] | +0.0014 [+0.000, +0.003] | +0.0000 [+0.000, +0.000] | +0.0687 [+0.053, +0.086] | +0.0000 [+0.000, +0.000] |
| docling (default) - empty (default) | -0.9996 [-1.000, -0.999] | +0.9077 [+0.885, +0.929] | +0.9080 [+0.886, +0.929] | +0.9997 [+1.000, +1.000] | +0.9262 [+0.908, +0.943] |
| docling (default) - raw-text (default) | -0.0933 [-0.126, -0.064] | +0.9077 [+0.885, +0.929] | +0.9080 [+0.886, +0.929] | +0.9997 [+1.000, +1.000] | +0.9262 [+0.908, +0.943] |
| tika (default) - xberg (default) | +0.0098 [+0.007, +0.013] | +0.0033 [-0.002, +0.008] | +0.0038 [-0.001, +0.008] | -0.0084 [-0.013, -0.005] | +0.0000 [+0.000, +0.000] |
| tika (default) - empty (default) | -0.9898 [-0.992, -0.987] | +0.9095 [+0.889, +0.929] | +0.9118 [+0.891, +0.931] | +0.9227 [+0.905, +0.940] | +0.9262 [+0.908, +0.943] |
| tika (default) - raw-text (default) | -0.0836 [-0.116, -0.054] | +0.9095 [+0.889, +0.929] | +0.9118 [+0.891, +0.931] | +0.9227 [+0.905, +0.940] | +0.9262 [+0.908, +0.943] |
| xberg (default) - empty (default) | -0.9997 [-1.000, -0.999] | +0.9063 [+0.884, +0.927] | +0.9080 [+0.886, +0.929] | +0.9310 [+0.914, +0.947] | +0.9262 [+0.908, +0.943] |
| xberg (default) - raw-text (default) | -0.0934 [-0.126, -0.064] | +0.9063 [+0.884, +0.927] | +0.9080 [+0.886, +0.929] | +0.9310 [+0.914, +0.947] | +0.9262 [+0.908, +0.943] |
| empty (default) - raw-text (default) | +0.9062 [+0.874, +0.935] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] | +0.0000 [+0.000, +0.000] |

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
| all documents | 400 | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] (n=100) | 1.0000 [1.000, 1.000] (n=100) | 1.0000 [1.000, 1.000] (n=362) | 1.0000 [1.000, 1.000] (n=150) | 1.0000 [1.000, 1.000] (n=150) |
| category deep-headings | 50 | 1.0000 [1.000, 1.000] | n/a | n/a | 1.0000 [1.000, 1.000] | n/a | n/a |
| category footnotes | 50 | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | n/a |
| category header-footer | 50 | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] (n=30) | n/a | n/a |
| category mixed-long | 50 | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] |
| category nested-lists | 50 | 1.0000 [1.000, 1.000] | n/a | n/a | 1.0000 [1.000, 1.000] (n=44) | n/a | n/a |
| category prose | 50 | 1.0000 [1.000, 1.000] | n/a | n/a | 1.0000 [1.000, 1.000] (n=38) | n/a | n/a |
| category tables-merged | 50 | 1.0000 [1.000, 1.000] | n/a | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] |
| category tables-simple | 50 | 1.0000 [1.000, 1.000] | n/a | n/a | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] |
| producer libreoffice | 200 | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] (n=50) | 1.0000 [1.000, 1.000] (n=50) | 1.0000 [1.000, 1.000] (n=181) | 1.0000 [1.000, 1.000] (n=75) | 1.0000 [1.000, 1.000] (n=75) |
| producer python-docx | 200 | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] (n=50) | 1.0000 [1.000, 1.000] (n=50) | 1.0000 [1.000, 1.000] (n=181) | 1.0000 [1.000, 1.000] (n=75) | 1.0000 [1.000, 1.000] (n=75) |

**Field-standard metrics**

| Oracle | Documents | ned ↓ | teds ↑ | teds_s ↑ | grits_con ↑ | grits_top ↑ | Output tables without a partner |
|---|---|---|---|---|---|---|---|
| all documents | 400 | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=150, 372 tables) | 1.0000 [1.000, 1.000] (n=150, 372 tables) | 1.0000 [1.000, 1.000] (n=150, 372 tables) | 1.0000 [1.000, 1.000] (n=150, 372 tables) | 0 |
| category deep-headings | 50 | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| category footnotes | 50 | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| category header-footer | 50 | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| category mixed-long | 50 | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=50, 148 tables) | 1.0000 [1.000, 1.000] (n=50, 148 tables) | 1.0000 [1.000, 1.000] (n=50, 148 tables) | 1.0000 [1.000, 1.000] (n=50, 148 tables) | 0 |
| category nested-lists | 50 | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| category prose | 50 | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |
| category tables-merged | 50 | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=50, 114 tables) | 1.0000 [1.000, 1.000] (n=50, 114 tables) | 1.0000 [1.000, 1.000] (n=50, 114 tables) | 1.0000 [1.000, 1.000] (n=50, 114 tables) | 0 |
| category tables-simple | 50 | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=50, 110 tables) | 1.0000 [1.000, 1.000] (n=50, 110 tables) | 1.0000 [1.000, 1.000] (n=50, 110 tables) | 1.0000 [1.000, 1.000] (n=50, 110 tables) | 0 |
| producer libreoffice | 200 | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=75, 186 tables) | 1.0000 [1.000, 1.000] (n=75, 186 tables) | 1.0000 [1.000, 1.000] (n=75, 186 tables) | 1.0000 [1.000, 1.000] (n=75, 186 tables) | 0 |
| producer python-docx | 200 | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] (n=75, 186 tables) | 1.0000 [1.000, 1.000] (n=75, 186 tables) | 1.0000 [1.000, 1.000] (n=75, 186 tables) | 1.0000 [1.000, 1.000] (n=75, 186 tables) | 0 |

## Attempt outcomes

Every attempt is counted. `timeout` and `malformed` are assigned by the harness when it runs the attempt, and every status the run recorded except `ok` is a failure. `unscorable` is assigned when the run is scored, to an `ok` output that exceeds a published output limit; it is not counted as a failure and has a rate of its own. Failed and unscorable attempts both score the worst value of every metric.

| Engine | Attempts | ok | error | unsupported | timeout | malformed | unscorable |
|---|---|---|---|---|---|---|---|
| markitdown (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |
| docling (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |
| tika (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |
| xberg (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |
| empty (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |
| raw-text (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |

## Receipt

- Run: `20261205T184722Z-e5220f18`, started 2026-12-05T18:47:22.691Z, finished 2026-12-05T19:07:11.980Z
- Run spec SHA-256: `e5220f189d4a505b079b8a53f40c41348790b4df79bfee10dfdd17a015719436`
- Corpus manifest SHA-256: `c9799d2f236bff069cbb911d417dd6c1bc0f633f78fe2aec9aeebafdb66b18fb`
- Spec version 0.3, policy version 0.2
- Repetitions: 1, timeout: 60 s per document
- Harness (run): docularity 0.1.0, 5d42402f454e80f2b5f73de29b070bb429927189
- Harness (scoring): docularity 0.1.0, 2de5dcb9ad51916f3d12b9ee1b1e7be619789ec3
- Scorers: footnote_recall 1.0.0, grits_con 1.0.0, grits_top 1.0.0, heading_f1 1.2.0, ned 1.0.0, region_recall 1.0.0, table_cell_f1 1.3.0, teds 1.0.0, teds_policy 1.3.0, teds_s 1.0.0, text_f1 2.0.0
- Scoring components: bootstrap 2, list_labels 1, markdown_projection 5, normalizer 2, output_limits 1, reference_projection 6, table_projection 3, tokenizer 2
- Confidence intervals: percentile bootstrap, 10000 resamples of trees, seed 20260101, 95 % (bootstrap version 2)
- Host: macOS-26.6.2-arm64-arm-64bit, Apple M2 Pro (10 logical CPUs), 32.0 GiB RAM, Python 3.12.12, Unicode 15.0.0
- Container runtime: docker 29.8.0 (client 29.8.0), Docker Desktop, aarch64, 10 CPUs, 17.5 GiB

| Adapter (config) | Engine | Version | License | Deterministic | Image digest |
|---|---|---|---|---|---|
| markitdown (default) | MarkItDown | 0.1.9 | MIT | yes | `sha256:a26f8ef7b7f53bc94dc870fb1fb5290ad9329b48016725425889024d143e8911` |
| docling (default) | Docling | 2.155.0 | MIT | yes | `sha256:bb942730cf86d8aa265a95c02305893d9d563472eab98c2b750747919ce805ac` |
| tika (default) | Apache Tika | 4.2.0 | Apache-2.0 | yes | `sha256:34216c244cc646f8c2839ed10f76d330e59a5b35f03ce244ef6e21bb82935f1e` |
| xberg (default) | Xberg | 1.5.4 | MIT | yes | `sha256:d48e42c29ee2e98db3568aff59dd88cafbf48f3c3bb35ba9f49a54c8df08a79a` |
| empty (default) | docularity empty baseline | 1.0.0 | MIT | yes | `sha256:cda20cedebf9b336919f3e3168d5464fce4f01349cdcb49a1cafa93c3b4eb832` |
| raw-text (default) | docularity raw-text baseline | 1.0.0 | MIT | yes | `sha256:da5707812a4e164f72c312bbc37a33368a2749a8d51691e35c6d582675b6ec30` |

## Known limitations

- The documents LibreOffice wrote depend on the architecture of the machine that generated the corpus: the producer image is built for one architecture, and LibreOffice writes the platform into every document (ADR 0025, question Q69). The slice-1 corpus manifest hash is the one of the arm64 documents, so a slice-1 run cannot be reproduced byte for byte on amd64.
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
