# docularity report

Run `20261204T115022Z-bdd49e9e`: 6 engines, 400 documents in 8 categories, 1 repetition.

This report shows every engine of the run, every metric the run computed and every failure. It has no composite score and no ranking; engines are listed in the order of the run spec.

## Engines

Mean over all 400 documents. A failed attempt scores 0 on every metric and stays in the mean, and so does an unscorable one: an output that exceeds a published output limit of the adapter contract (`docs/adapter-contract.md`). Square brackets hold the 95 % confidence interval of the mean (bootstrap over trees: the documents every producer rendered from one ground-truth tree are drawn together). `(n=...)` appears where a metric applies to fewer documents than the group has.

`teds_policy` is a secondary metric: it is shown next to the others, and nothing should be ranked by it.

| Engine | Version | Adapter (config) | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|---|---|
| MarkItDown | 0.1.9 | markitdown (default) | 0.0% (0/400) | 0.0% (0/400) | 0.9996 [0.999, 1.000] | 0.0000 [0.000, 0.000] (n=100) | 1.0000 [1.000, 1.000] (n=100) | 0.8844 [0.844, 0.921] (n=362) | 0.9269 [0.895, 0.954] (n=150) | 0.9613 [0.950, 0.972] (n=150) |
| Docling | 2.155.0 | docling (default) | 0.0% (0/400) | 0.0% (0/400) | 0.9988 [0.998, 1.000] | 0.0000 [0.000, 0.000] (n=100) | 0.0000 [0.000, 0.000] (n=100) | 0.9603 [0.950, 0.970] (n=362) | 0.9964 [0.994, 0.999] (n=150) | 0.9991 [0.998, 1.000] (n=150) |
| Apache Tika | 4.2.0 | tika (default) | 0.0% (0/400) | 0.0% (0/400) | 0.9819 [0.977, 0.986] | 1.0000 [1.000, 1.000] (n=100) | 0.9944 [0.991, 0.997] (n=100) | 0.9230 [0.902, 0.942] (n=362) | 0.9865 [0.982, 0.991] (n=150) | 0.9846 [0.979, 0.990] (n=150) |
| Xberg | 1.5.4 | xberg (default) | 0.0% (0/400) | 0.0% (0/400) | 0.9992 [0.999, 1.000] | 0.0470 [0.008, 0.099] (n=100) | 0.9837 [0.978, 0.989] (n=100) | 0.9282 [0.907, 0.948] (n=362) | 0.9952 [0.992, 0.998] (n=150) | 0.9966 [0.995, 0.998] (n=150) |
| docularity empty baseline | 1.0.0 | empty (default) | 0.0% (0/400) | 0.0% (0/400) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] (n=100) | 0.0000 [0.000, 0.000] (n=100) | 0.0000 [0.000, 0.000] (n=362) | 0.0000 [0.000, 0.000] (n=150) | 0.0000 [0.000, 0.000] (n=150) |
| docularity raw-text baseline | 1.0.0 | raw-text (default) | 0.0% (0/400) | 0.0% (0/400) | 0.9996 [0.999, 1.000] | 1.0000 [1.000, 1.000] (n=100) | 1.0000 [1.000, 1.000] (n=100) | 0.0000 [0.000, 0.000] (n=362) | 0.0000 [0.000, 0.000] (n=150) | 0.0000 [0.000, 0.000] (n=150) |

## By category

### deep-headings (50 documents)

| Engine | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9999 [1.000, 1.000] | n/a | n/a | 0.9923 [0.986, 0.997] | n/a | n/a |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9997 [0.999, 1.000] | n/a | n/a | 0.9646 [0.935, 0.988] | n/a | n/a |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9929 [0.991, 0.995] | n/a | n/a | 0.9733 [0.962, 0.984] | n/a | n/a |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9998 [1.000, 1.000] | n/a | n/a | 0.9850 [0.973, 0.995] | n/a | n/a |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] | n/a | n/a |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9997 [0.999, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] | n/a | n/a |

### footnotes (50 documents)

| Engine | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9998 [1.000, 1.000] | n/a | 1.0000 [1.000, 1.000] | 0.7979 [0.663, 0.909] | n/a | n/a |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9996 [0.999, 1.000] | n/a | 0.0000 [0.000, 0.000] | 0.9338 [0.897, 0.968] | n/a | n/a |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9925 [0.990, 0.994] | n/a | 0.9938 [0.988, 0.998] | 0.8676 [0.793, 0.935] | n/a | n/a |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9987 [0.998, 0.999] | n/a | 0.9831 [0.972, 0.992] | 0.8676 [0.793, 0.935] | n/a | n/a |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | n/a | n/a |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9994 [0.999, 1.000] | n/a | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] | n/a | n/a |

### header-footer (50 documents)

| Engine | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9999 [1.000, 1.000] | 0.0000 [0.000, 0.000] | n/a | 0.7188 [0.463, 0.919] (n=30) | n/a | n/a |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9997 [0.999, 1.000] | 0.0000 [0.000, 0.000] | n/a | 0.9878 [0.976, 0.998] (n=30) | n/a | n/a |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9945 [0.992, 0.997] | 1.0000 [1.000, 1.000] | n/a | 0.9756 [0.952, 0.996] (n=30) | n/a | n/a |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9998 [1.000, 1.000] | 0.0000 [0.000, 0.000] | n/a | 0.9756 [0.952, 0.996] (n=30) | n/a | n/a |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | n/a | 0.0000 [0.000, 0.000] (n=30) | n/a | n/a |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9997 [0.999, 1.000] | 1.0000 [1.000, 1.000] | n/a | 0.0000 [0.000, 0.000] (n=30) | n/a | n/a |

### mixed-long (50 documents)

| Engine | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9994 [0.999, 1.000] | 0.0000 [0.000, 0.000] | 1.0000 [1.000, 1.000] | 0.9902 [0.986, 0.995] | 0.8839 [0.807, 0.946] | 0.9516 [0.932, 0.969] |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9993 [0.999, 1.000] | 0.0000 [0.000, 0.000] | 0.0001 [0.000, 0.000] | 0.9923 [0.988, 0.996] | 0.9968 [0.993, 1.000] | 0.9991 [0.998, 1.000] |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9869 [0.985, 0.989] | 1.0000 [1.000, 1.000] | 0.9951 [0.992, 0.998] | 0.9582 [0.941, 0.974] | 0.9797 [0.971, 0.987] | 0.9774 [0.967, 0.986] |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9991 [0.999, 0.999] | 0.0939 [0.020, 0.193] | 0.9843 [0.980, 0.989] | 0.9846 [0.977, 0.992] | 0.9911 [0.985, 0.996] | 0.9942 [0.991, 0.997] |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9994 [0.999, 1.000] | 1.0000 [1.000, 1.000] | 1.0000 [1.000, 1.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |

### nested-lists (50 documents)

| Engine | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.9231 [0.818, 0.991] (n=44) | n/a | n/a |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9950 [0.986, 1.000] | n/a | n/a | 0.9744 [0.944, 0.997] (n=44) | n/a | n/a |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9005 [0.892, 0.909] | n/a | n/a | 0.9489 [0.888, 0.994] (n=44) | n/a | n/a |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.9489 [0.888, 0.994] (n=44) | n/a | n/a |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] (n=44) | n/a | n/a |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] (n=44) | n/a | n/a |

### prose (50 documents)

| Engine | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.8954 [0.832, 0.953] (n=38) | n/a | n/a |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9998 [0.999, 1.000] | n/a | n/a | 0.9180 [0.870, 0.962] (n=38) | n/a | n/a |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9958 [0.994, 0.997] | n/a | n/a | 0.8360 [0.740, 0.924] (n=38) | n/a | n/a |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.8360 [0.740, 0.924] (n=38) | n/a | n/a |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] (n=38) | n/a | n/a |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 1.0000 [1.000, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] (n=38) | n/a | n/a |

### tables-merged (50 documents)

| Engine | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9987 [0.996, 1.000] | n/a | n/a | 0.8057 [0.655, 0.935] | 0.9008 [0.854, 0.941] | 0.9330 [0.912, 0.953] |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9986 [0.996, 1.000] | n/a | n/a | 0.9714 [0.945, 0.993] | 0.9965 [0.991, 1.000] | 0.9992 [0.998, 1.000] |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9964 [0.994, 0.998] | n/a | n/a | 0.9428 [0.890, 0.985] | 0.9840 [0.973, 0.992] | 0.9774 [0.964, 0.989] |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9989 [0.997, 1.000] | n/a | n/a | 0.9428 [0.890, 0.985] | 0.9987 [0.997, 1.000] | 0.9990 [0.997, 1.000] |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9990 [0.997, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |

### tables-simple (50 documents)

| Engine | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9989 [0.998, 1.000] | n/a | n/a | 0.8927 [0.803, 0.954] | 0.9959 [0.991, 1.000] | 0.9991 [0.998, 1.000] |
| docling (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9989 [0.998, 1.000] | n/a | n/a | 0.9423 [0.914, 0.968] | 0.9959 [0.991, 1.000] | 0.9991 [0.998, 1.000] |
| tika (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9961 [0.994, 0.998] | n/a | n/a | 0.8846 [0.828, 0.935] | 0.9959 [0.991, 1.000] | 0.9991 [0.998, 1.000] |
| xberg (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9976 [0.993, 1.000] | n/a | n/a | 0.8846 [0.828, 0.935] | 0.9959 [0.989, 1.000] | 0.9966 [0.991, 1.000] |
| empty (default) | 0.0% (0/50) | 0.0% (0/50) | 0.0000 [0.000, 0.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |
| raw-text (default) | 0.0% (0/50) | 0.0% (0/50) | 0.9997 [0.999, 1.000] | n/a | n/a | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] |

## By producer

Every ground-truth tree is rendered by each producer, so a producer's group holds one rendering of each tree, and two groups differ only in the software that wrote the DOCX file.

### libreoffice (200 documents)

LibreOffice writes every heading with outline numbering of format "none" (ADR 0025, question Q70). No label is visible, but an engine that reads any numbered paragraph as a list item can take these headings for list items. The corpus keeps it: it is how LibreOffice writes DOCX, and the difference a second producer is there to expose.

| Engine | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9996 [0.999, 1.000] | 0.0000 [0.000, 0.000] (n=50) | 1.0000 [1.000, 1.000] (n=50) | 0.8843 [0.844, 0.921] (n=181) | 0.9268 [0.895, 0.954] (n=75) | 0.9612 [0.950, 0.972] (n=75) |
| docling (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9982 [0.996, 1.000] | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=50) | 0.9244 [0.904, 0.944] (n=181) | 0.9964 [0.994, 0.999] (n=75) | 0.9991 [0.998, 1.000] (n=75) |
| tika (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9819 [0.977, 0.986] | 1.0000 [1.000, 1.000] (n=50) | 0.9944 [0.991, 0.997] (n=50) | 0.9230 [0.902, 0.942] (n=181) | 0.9865 [0.982, 0.991] (n=75) | 0.9846 [0.979, 0.990] (n=75) |
| xberg (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9998 [1.000, 1.000] | 0.0292 [0.000, 0.078] (n=50) | 0.9944 [0.991, 0.997] (n=50) | 0.9282 [0.907, 0.948] (n=181) | 1.0000 [1.000, 1.000] (n=75) | 1.0000 [1.000, 1.000] (n=75) |
| empty (default) | 0.0% (0/200) | 0.0% (0/200) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=181) | 0.0000 [0.000, 0.000] (n=75) | 0.0000 [0.000, 0.000] (n=75) |
| raw-text (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9996 [0.999, 1.000] | 1.0000 [1.000, 1.000] (n=50) | 1.0000 [1.000, 1.000] (n=50) | 0.0000 [0.000, 0.000] (n=181) | 0.0000 [0.000, 0.000] (n=75) | 0.0000 [0.000, 0.000] (n=75) |

### python-docx (200 documents)

| Engine | Failure rate | Unscorable rate | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
|---|---|---|---|---|---|---|---|---|
| markitdown (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9996 [0.999, 1.000] | 0.0000 [0.000, 0.000] (n=50) | 1.0000 [1.000, 1.000] (n=50) | 0.8845 [0.844, 0.921] (n=181) | 0.9269 [0.895, 0.954] (n=75) | 0.9613 [0.950, 0.972] (n=75) |
| docling (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9994 [0.999, 1.000] | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=50) | 0.9961 [0.992, 0.999] (n=181) | 0.9964 [0.994, 0.999] (n=75) | 0.9991 [0.998, 1.000] (n=75) |
| tika (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9819 [0.977, 0.986] | 1.0000 [1.000, 1.000] (n=50) | 0.9944 [0.991, 0.997] (n=50) | 0.9230 [0.902, 0.942] (n=181) | 0.9865 [0.982, 0.991] (n=75) | 0.9846 [0.979, 0.990] (n=75) |
| xberg (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9987 [0.997, 0.999] | 0.0648 [0.014, 0.128] (n=50) | 0.9730 [0.963, 0.982] (n=50) | 0.9282 [0.907, 0.948] (n=181) | 0.9905 [0.985, 0.995] (n=75) | 0.9932 [0.989, 0.997] (n=75) |
| empty (default) | 0.0% (0/200) | 0.0% (0/200) | 0.0000 [0.000, 0.000] | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=50) | 0.0000 [0.000, 0.000] (n=181) | 0.0000 [0.000, 0.000] (n=75) | 0.0000 [0.000, 0.000] (n=75) |
| raw-text (default) | 0.0% (0/200) | 0.0% (0/200) | 0.9996 [0.999, 1.000] | 1.0000 [1.000, 1.000] (n=50) | 1.0000 [1.000, 1.000] (n=50) | 0.0000 [0.000, 0.000] (n=181) | 0.0000 [0.000, 0.000] (n=75) | 0.0000 [0.000, 0.000] (n=75) |

## Pairwise differences

Mean of the first engine minus mean of the second, over the documents a metric applies to, with a paired 95 % confidence interval: in every resample both engines are judged on the same trees. An interval that contains 0 does not show a difference. Pairs are listed in the order of the run spec.

| First - second | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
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

## Baselines

Two adapters are not engines under test but checks on the scorers: `empty` outputs nothing and `raw-text` dumps the text without any structure. Their scores must stay within fixed bounds. If one leaves its bounds, the scorers are suspect. The oracle (see below) is the ceiling beside these floors, and its bounds are listed with theirs.

| Baseline or oracle | Metric | Bound | Observed | Within bounds |
|---|---|---|---|---|
| empty (default) | text_f1 | at most 0.01 | 0.0000 | yes |
| empty (default) | region_recall | at most 0.01 | 0.0000 | yes |
| empty (default) | footnote_recall | at most 0.01 | 0.0000 | yes |
| empty (default) | heading_f1 | at most 0.01 | 0.0000 | yes |
| empty (default) | table_cell_f1 | at most 0.01 | 0.0000 | yes |
| empty (default) | teds_policy | at most 0.01 | 0.0000 | yes |
| raw-text (default) | text_f1 | at least 0.9 | 0.9996 | yes |
| raw-text (default) | region_recall | at least 0.9 | 1.0000 | yes |
| raw-text (default) | footnote_recall | at least 0.9 | 1.0000 | yes |
| raw-text (default) | heading_f1 | at most 0.1 | 0.0000 | yes |
| raw-text (default) | table_cell_f1 | at most 0 | 0.0000 | yes |
| oracle (reference rendering) | text_f1 | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | region_recall | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | footnote_recall | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | heading_f1 | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | table_cell_f1 | at least 0.99 | 1.0000 | yes |
| oracle (reference rendering) | teds_policy | at least 0.99 | 1.0000 | yes |

## Oracle

The oracle is the reference rendering of every document's ground-truth tree, written into a `result.json`, read by the runner's own parser and scored like an engine's output. It is not an engine and never ran in a container. It must score at least 0.99 on every metric that applies (expected: 1.0); if it does not, the scorers are suspect. Its bounds are in the table of the baselines.

| Oracle | Documents | text_f1 | region_recall | footnote_recall | heading_f1 | table_cell_f1 | teds_policy |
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

## Attempt outcomes

Every attempt is counted. `timeout` and `malformed` are assigned by the harness when it runs the attempt, and every status the run recorded except `ok` is a failure. `unscorable` is assigned when the run is scored, to an `ok` output that exceeds a published output limit; it is not counted as a failure and has a rate of its own. Failed and unscorable attempts both score 0.

| Engine | Attempts | ok | error | unsupported | timeout | malformed | unscorable |
|---|---|---|---|---|---|---|---|
| markitdown (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |
| docling (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |
| tika (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |
| xberg (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |
| empty (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |
| raw-text (default) | 400 | 400 | 0 | 0 | 0 | 0 | 0 |

## Receipt

- Run: `20261204T115022Z-bdd49e9e`, started 2026-12-04T11:50:22.390Z, finished 2026-12-04T12:06:32.326Z
- Run spec SHA-256: `bdd49e9e6bf2af4a1bd27446cd9fef355d463b8e53bff7697ad280a02c4907ec`
- Corpus manifest SHA-256: `c9799d2f236bff069cbb911d417dd6c1bc0f633f78fe2aec9aeebafdb66b18fb`
- Spec version 0.2, policy version 0.2
- Repetitions: 1, timeout: 60 s per document
- Harness (run): docularity 0.1.0, 44378fb427d0fb5daedf80d70d32b27cb09feffb
- Harness (scoring): docularity 0.1.0, 44378fb427d0fb5daedf80d70d32b27cb09feffb
- Scorers: footnote_recall 1.0.0, heading_f1 1.2.0, region_recall 1.0.0, table_cell_f1 1.3.0, teds_policy 1.3.0, text_f1 2.0.0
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
- `table_cell_f1` compares cells at fixed positions: a row or column an engine drops or adds shifts every cell after it.
- `teds_policy` measures tables by edit distance. It is a secondary metric and nothing should be ranked by it.
- Scope is DOCX input and Markdown output. Other formats, scanned documents and OCR are not covered.
- Generated documents only. Results say how engines handle documents built from the generator's templates, not how they handle documents found in the wild.
- One language pair: the documents mix German and English text, and no other language.
- No field-standard metric yet. `teds_policy` is not the TEDS of the literature, `table_cell_f1` is not GriTS, and there is no NED; standard TEDS, TEDS-S, GriTS and NED come in slice 1.5. Scores here are not comparable with the published results of other benchmarks.
- The scorers have named limits: shapes of output, listed in ADR 0028 section 8, on which a faithful rendering scores below 1.0. None of them occurs in the slice-1 corpus (generator 0.3.0, seed 2026, 200 trees), where every tree's reference rendering scores 1.0 in every accepted form (question Q118). A corpus of other documents can hold them.
- Quality only: latency, throughput and memory are not measured. Wall times in the attempt log are informational.
- Confidence intervals describe one thing: how a mean would vary if other trees were drawn from the same generator, each with its renderings by every producer. They say nothing about documents of another kind, and they do not include run-to-run variation of an engine.
- Reading order is not scored. Text is compared as a multiset of tokens.
- Adapter images are built locally and pinned to the digest of that local build. They are not published, so another machine has to rebuild and re-pin them, which yields different digests.
