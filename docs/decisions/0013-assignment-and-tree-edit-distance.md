# 0013 — Optimal assignment and tree edit distance

- **Status:** accepted for M1
- **Date:** 2026-11-30
- **Code:** `src/docularity/scoring/assignment.py`, `src/docularity/scoring/tree_edit.py`
- **Tests:** `tests/scoring/test_assignment.py`, `tests/scoring/test_tree_edit.py`
- **Sources** (definitions and results only; no implementation was read or adapted):
  - H. W. Kuhn, "The Hungarian method for the assignment problem", *Naval Research Logistics
    Quarterly* 2 (1955) 83–97.
  - J. Munkres, "Algorithms for the assignment and transportation problems", *Journal of the
    SIAM* 5 (1957) 32–38.
  - J. Edmonds and R. M. Karp, "Theoretical improvements in algorithmic efficiency for network
    flow problems", *Journal of the ACM* 19 (1972) 248–264 (shortest augmenting paths on reduced
    costs).
  - R. Burkard, M. Dell'Amico and S. Martello, *Assignment Problems*, SIAM 2009, ch. 4 (the
    linear program, its dual and complementary slackness).
  - L. Lovász and M. D. Plummer, *Matching Theory*, North-Holland 1986 (an edge lies in some
    perfect matching iff it is in a given one or on an alternating cycle with it).
  - K. Zhang and D. Shasha, "Simple fast algorithms for the editing distance between trees and
    related problems", *SIAM Journal on Computing* 18(6) (1989) 1245–1262.
  - K.-C. Tai, "The tree-to-tree correction problem", *Journal of the ACM* 26(3) (1979) 422–433
    (edit mappings).
  - R. A. Wagner and M. J. Fischer, "The string-to-string correction problem", *Journal of the
    ACM* 21(1) (1974) 168–173 (string edit distance).

## Context

SPEC §3.5 aligns ground-truth tables with output tables "by best matching (Hungarian algorithm on
content similarity)", and its secondary table metric is TEDS, "Tree Edit Distance-based
Similarity". ADR 0001 rules out numpy and scipy, so both algorithms are written here. They are
pure algorithm modules: they know matrices and labelled trees, not documents, tables or policy.
Scores must be byte-identical across runs and platforms, and a later port (SPEC §4 allows Rust)
must not change them.

## Decision

### Assignment (`assignment.py`)

**Problem.** For an `r × c` matrix, `min(r, c)` pairs `(row, column)`, each row and each column
used at most once, minimizing (`solve_assignment`) or maximizing (`max_similarity_assignment`)
the sum of the chosen entries. Returned sorted by row. An empty matrix (no rows or no columns)
gives `[]`; a ragged matrix or a NaN or infinite entry is a `ValueError`.

**Exact arithmetic.** Every finite float is a fraction with a power-of-two denominator. The matrix
is multiplied by the least common denominator of its entries and solved on Python integers, so
the optimum is exact, not "optimal up to rounding". Example from the tests: in `[[1e16, 1e16],
[0.5, 1.0]]` both assignments sum to `1e16` in floating point, but exactly the anti-diagonal is
cheaper by 0.5, and it is the one returned.

**Which optimum.** When several assignments are optimal, the one returned is the
lexicographically smallest list of pairs sorted by row. With `r ≤ c` this is the smallest
possible column for row 0, then for row 1, and so on. With `r > c` an earlier row is used whenever
some optimal assignment that agrees on the earlier rows uses it. The rule is a property of the
matrix, not of the algorithm: any correct implementation returns the same pairs. For callers this
means that if rows are ground-truth tables and columns are output tables, both in document
order, ties are resolved towards pairing in document order.

**Method.**
1. *Optimum and dual.* Orient the matrix so the short side `A` (size `s`) is matched into the
   long side `B` (size `l`). Add each `A` vertex by a Dijkstra shortest augmenting path over
   reduced costs `c[a][b] − u[a] − v[b]`, then shift the potentials so all reduced costs stay
   non-negative and the matching stays tight. This is the `O(s² l)` Kuhn–Munkres method with
   potentials. It ends with an optimal matching and an optimal dual of the linear program in
   which each `A` vertex is matched once and each `B` vertex at most once (hence `v ≤ 0`).
2. *Canonical choice.* By complementary slackness, the optimal assignments are exactly the
   matchings that use only zero-reduced-cost edges, match every `A` vertex, and match every `B`
   vertex with a negative potential. Padding `A` with interchangeable dummy vertices (one graph
   vertex stands for all of them) makes these the perfect matchings of one bipartite graph. In
   such a graph an edge lies in some perfect matching iff it is in the current one or on an
   alternating cycle with it. Rows are fixed in order: each row takes the smallest column it
   can have (or, when rows are the long side, stays unused only if it cannot be used), the
   matching is rotated along the cycle, and the pair is fixed. This needs one breadth-first
   search per row, `O(r · s · l)`.

Both phases are `O(n³)` for `n = max(r, c)`.

**Measured** (CPython 3.12, Apple silicon, single run each):

| Matrix | Time |
|---|---|
| 20×20 uniform floats | < 1 ms |
| 300×300 uniform floats | 0.11–0.13 s |
| 300×300 integers 0..3 (many ties) | 0.42 s |
| 300×300 all zeros | 0.38 s |
| 300×300 `−i·j` (slowest structured case found) | 0.72 s |
| 300×300 mixing 1e−300, 1e300 and ordinary floats (long integers) | 1.15 s |
| 5×300 and 300×5 | ~1 ms |

The canonical-choice phase never took more than 0.06 s in these cases. Mixed magnitudes only
make the integers longer: the result stays exact.

### Tree edit distance (`tree_edit.py`)

**Trees.** `Node(label: Hashable, children: tuple[Node, ...])` is a frozen dataclass. Equality,
hashing and `repr` are structural, as the generated ones would be, but written as loops: the
generated methods recurse once per level and failed at depth 1000 (equality, hashing) and 500
(`repr`) in a probe. `size(node)` counts nodes.

**Edit operations** on a single node: *delete* `x` (its children take its place, in order, among
its parent's children), *insert* `y` (the inverse), and *rename* `x` to `y` (in place). The caller
supplies `insert(node)`, `delete(node)` and `rename(x, y)`. They receive nodes, so a cost can
depend on the label (for TEDS, on cell content).

**Distance.** The least cost of a mapping (Tai): a one-to-one correspondence between some nodes
of `a` and some nodes of `b` that preserves ancestorship and sibling order. Mapped pairs cost
`rename`, unmapped nodes of `a` cost `delete`, and unmapped nodes of `b` cost `insert`. Any
mapping can be carried out by edit operations at that cost. When the costs obey the triangle
inequality (unit costs do), no sequence of edit operations is cheaper. Roots need not map to each
other. Costs must be finite and non-negative; anything else is a `ValueError`, because a NaN
would silently lose every comparison and a negative cost would make an edit a reward. Each
callable is called exactly once per node (`insert`, `delete`) or once per node pair (`rename`).

`unit_cost_distance(a, b)` uses insert = delete = 1, and rename = 0 for equal labels, 1
otherwise. It returns an `int`. `levenshtein(a, b)` is the classic unit-cost string edit distance
over any sequences of hashable items.

**Algorithm.** This is Zhang–Shasha: forest distances along the leftmost paths of the keyroots
(the root and every node with a left sibling) in increasing post-order. Every subtree distance
a keyroot needs is computed before it. Time is `O(|a| |b| · min(depth_a, leaves_a) ·
min(depth_b, leaves_b))` and space `O(|a| |b|)`. The cost is the product of the two trees'
sums of keyroot subtree sizes. All traversals are explicit loops, so deep chains are safe;
a test runs chains 500 deep and deeper than the interpreter's recursion limit.

**Measured** (unit costs; a custom `rename` callable is within 10%):

| Trees (nodes each) | Time |
|---|---|
| table → 20 rows × 14 cells (301) | 0.15 s |
| table → tbody → 10 rows × 14 cells → text (292) | 0.10 s |
| random recursive trees (300) | 0.13 s |
| complete binary trees (300) | 0.20 s |
| chain (300 / 500) | 0.02 s / 0.06 s |
| table → tbody → 30 × 20 cells (632) | 0.73 s |
| table → tbody → 50 × 20 cells (1052) | 2.2 s |
| worst case, right-leaning caterpillar (41 / 61 / 81 / 101) | 0.03 / 0.14 / 0.29 / 0.66 s |

The worst case for this algorithm is a tree where depth and leaf count are both about `n/2`, such
as a caterpillar whose spine runs through right children. There the cost grows as `n⁴`;
extrapolated from the measurements, two 301-node caterpillars take close to a minute. Table
trees are shallow (depth 3 to 5), so TEDS stays at roughly `9 · |a| · |b|` cell updates.

### Validation

- **Assignment:** compared with the lexicographically first optimum found by enumerating every
  assignment, for every shape from 1×1 to 5×5. Matrices come from hypothesis and include ties,
  zeros of both signs, negatives, repeated rows and rounding traps such as 0.1, 0.2, 0.3 and
  1e16. A dynamic program over column subsets covers shapes up to 9×9. Mostly-tied matrices
  (entries 0, 1 and 2) are checked separately, by enumeration up to 5×5 and by the dynamic
  program on tall shapes up to 14×6: mixed values almost never reach two tie-breaking branches
  (a row left unused when its turn comes, and a search that runs into fixed rows), which the
  independent review found untested. Two 4×3 cases are pinned. Cost alone is checked
  against a brute force that breaks ties the other way. Further tests cover hand-checked
  examples, tie examples, exactness, determinism (repeated calls, tuples, `int` versus `float`,
  `-0.0`), invariance under shifting a row or column of a square matrix, transposition,
  maximization as negation, and invalid input.
- **Tree edit distance:** compared with two references written in the test module from the
  definitions: enumeration of all valid mappings (up to 5 nodes per tree), and the recursive
  forest distance by rightmost roots (up to 6 and up to 14 nodes). Both are checked with unit
  costs, label- and arity-dependent weighted costs, and renames dearer than delete plus insert.
  Further tests cover the worked example from Zhang and Shasha (distance 2), identity,
  distance to a single node, symmetry, the triangle inequality, size bounds, flat trees against
  Levenshtein, cost-callable arguments and call counts, invalid costs, deep chains, and
  wide and table-shaped trees.
- Deliberately broken variants were run against the suites during development: skipping the
  canonical choice, computing in floating point, dropping the dummy vertex, swapping insert and
  delete, losing leaf renames, dropping keyroots. Each one failed the suites. The independent
  review added variants that never make an unused row used, and that let the searches enter
  fixed rows; they passed the original suites and fail the strengthened ones.

## Alternatives considered

- *Floating-point potentials.* IEEE arithmetic is deterministic, but the optimum would hold only
  up to rounding, and among near-ties the winner would depend on rounding noise. Rejected in
  favour of exact integers.
- *Whatever optimum the algorithm happens to find.* Deterministic, but it depends on
  implementation details such as scan order and tie handling in Dijkstra, so a refactor or a port
  could change scores without any change in definition. Rejected.
- *A lexicographic perturbation of the costs* (adding `column · base^(r − 1 − row)`). Exact and
  simple, but the perturbation needs about `n log n` bits per entry, and every operation slows
  with `n`. Rejected in favour of the alternating-cycle pass on the zero-reduced-cost graph.
- *Padding to a square matrix.* Simpler, but `O(max(r, c)³)` even for 3×300, and its dummy rows
  can end up with different potentials. Rejected.
- *Faster tree edit distance algorithms* (Demaine, Mozes, Rossman and Weimann 2009,
  `O(n³)` worst case; the RTED/APTED strategies of Pawlik and Augsten). Better worst cases,
  much more code. Not needed for shallow table trees. Revisit if TEDS ever scores deep trees.
- *Recursion with a raised recursion limit.* Rejected: the interpreter's C stack can still
  overflow, and the limit is global state.

## Known limits

- With non-integer costs, tree distances are float sums in a fixed order. They are deterministic
  but not exactly rounded. The assignment is exact; the tree edit distance is not.
- The worst-case tree shapes above are slow, and very large tables (over about 1000 cells) take
  seconds per pair.
