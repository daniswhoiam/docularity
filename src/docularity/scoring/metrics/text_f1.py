"""``text_f1``: token-level precision, recall and F1 over the multiset of tokens (SPEC 3.5).

Definition
----------
Let R be the multiset of reference tokens. The output's visible text arrives as
pieces (:class:`docularity.scoring.candidate.TextPiece`). A piece containing
marker-shaped elements (anything with the markup of a footnote marker) can be
read in more than one way; once a reading is fixed, the output is a multiset C
of running-text tokens and a multiset M of tokens set apart as markers.

**Scoring a reading.**

1. *Matching.* Running text is matched first, markers fill what is left::

       matched_text[t]   = min(C[t], R[t])
       matched_marker[t] = min(M[t], R[t] - matched_text[t])
       matched           = sum of both over all tokens t

2. *Markers that match nothing* (policy section 2: "The reference marker in the
   body is optional and neither rewarded nor penalized"). If the document has
   footnotes they are ignored. If it has none there is no marker they could
   be, and they count as added content like any other text.

3. *Sanctioned surplus* in the running text is absorbed: it counts neither as
   correct nor as wrong.

   * A merged cell covering k grid positions may have its value repeated in
     each of them (policy 4.1, "duplicated"), so each of its tokens may appear
     k - 1 extra times. This is the reference's ``optional`` budget.
   * A header or footer text may be repeated any number of times and still
     counts once (policy section 2). Every occurrence of such a text's token
     sequence in the running text beyond the number of its occurrences in the
     reference adds that sequence's tokens to the budget.

   ``absorbed = sum over t of min(C[t] - matched_text[t], budget[t])``.

4. With ``n_output = |C| - absorbed + counted markers``, where the counted
   markers are the matched ones plus, for a document without footnotes, the
   unmatched ones::

       precision = matched / n_output        recall = matched / |R|
       F1        = 2 * matched / (n_output + |R|)

   which is the harmonic mean of precision and recall. Precision is 0 when
   there is no output to judge.

**Choosing the reading.** Markup alone cannot tell a footnote marker from
content: a table of contents links its page numbers exactly the way footnote
markers are linked. So the output gets the benefit of the doubt, with the
ground truth in hand. Readings are ranked by their score: more matched tokens
first, then a smaller ``n_output``. Two local searches are run, each visiting
the marker-shaped elements once in output order:

* from "every element is a marker" (its text set apart from the word it is
  attached to), flipping an element to "content" (text kept in place) only if
  that ranks strictly higher;
* from "every element is content", flipping an element to "marker" only if that
  ranks strictly higher.

The better result is used; on a tie, the one from the marker start. What can be
forgiven this way is bounded by what the ground truth and the policy allow. The
search is deterministic and local, not exhaustive.

Forgiving never creates a match: absorption and ignored markers only shrink the
precision denominator. For a fixed reading, deleting output never raises recall
and adding output the reference lacks never raises precision.

The metric applies to every document that has at least one reference token.
Order does not matter: reading order is out of scope for slice 1.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from docularity.scoring.candidate import TextPiece
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import TextReference

NAME: Final = "text_f1"
#: Bump on any change to the definition above.
VERSION: Final = "1.0.0"


def find_occurrences(tokens: Sequence[str | None], pattern: Sequence[str]) -> list[int]:
    """Start indexes of the non-overlapping occurrences of ``pattern``, left to right.

    ``None`` entries in ``tokens`` are masked positions and match nothing.
    """
    size = len(pattern)
    if size == 0 or size > len(tokens):
        return []
    wanted = tuple(pattern)
    starts: list[int] = []
    index = 0
    last = len(tokens) - size
    while index <= last:
        if tuple(tokens[index : index + size]) == wanted:
            starts.append(index)
            index += size
        else:
            index += 1
    return starts


def repeat_budget(output_tokens: Sequence[str], reference: TextReference) -> Counter[str]:
    """Tokens of header and footer repetitions beyond what the reference contains.

    Longer texts are handled first and the positions of their surplus
    occurrences are masked, so a short header contained in a longer one is not
    budgeted twice.
    """
    budget: Counter[str] = Counter()
    if not reference.repeatable:
        return budget
    masked: list[str | None] = list(output_tokens)
    for pattern in sorted(reference.repeatable, key=len, reverse=True):
        allowed = len(find_occurrences(reference.tokens, pattern))
        for start in find_occurrences(masked, pattern)[allowed:]:
            budget.update(pattern)
            masked[start : start + len(pattern)] = [None] * len(pattern)
    return budget


@dataclass(frozen=True)
class _Tally:
    """The counts behind a score."""

    matched: int
    n_output: int
    """The precision denominator: running text minus absorbed surplus, plus counted markers."""
    absorbed: int
    markers_matched: int
    markers_ignored: int

    @property
    def rank(self) -> tuple[int, int]:
        """Orders readings: more matched first, then fewer counted output tokens."""
        return (self.matched, -self.n_output)


def _tally(
    reference: TextReference,
    wanted: Counter[str],
    output_tokens: Sequence[str],
    marker_tokens: Sequence[str],
) -> _Tally:
    produced = Counter(output_tokens)
    markers = Counter(marker_tokens)
    budget = repeat_budget(output_tokens, reference)
    budget.update(reference.optional)

    matched_text = 0
    absorbed = 0
    for token, count in produced.items():
        hit = min(count, wanted[token])
        matched_text += hit
        absorbed += min(count - hit, budget[token])

    matched_markers = 0
    for token, count in markers.items():
        open_demand = wanted[token] - min(produced[token], wanted[token])
        matched_markers += min(count, open_demand)
    unmatched_markers = len(marker_tokens) - matched_markers
    ignored_markers = unmatched_markers if reference.has_footnotes else 0

    return _Tally(
        matched=matched_text + matched_markers,
        n_output=len(output_tokens) - absorbed + len(marker_tokens) - ignored_markers,
        absorbed=absorbed,
        markers_matched=matched_markers,
        markers_ignored=ignored_markers,
    )


def applies(reference: TextReference) -> bool:
    return len(reference.tokens) > 0


type _Reading = tuple[tuple[str, ...], tuple[str, ...]]


def _flatten(readings: Sequence[_Reading]) -> tuple[list[str], list[str]]:
    text = [token for words, _ in readings for token in words]
    markers = [token for _, apart in readings for token in apart]
    return text, markers


def _search(
    reference: TextReference,
    wanted: Counter[str],
    pieces: Sequence[TextPiece],
    *,
    start_inline: bool,
) -> tuple[tuple[int, int], list[_Reading]]:
    """Local search over readings from one starting point.

    Every marker-shaped element starts out read the same way (all set apart, or
    all kept in place). Then each element in output order is flipped to the
    other reading, and the flip is kept only if the document scores strictly
    better with it.
    """
    masks = [[start_inline] * piece.n_markers for piece in pieces]
    readings: list[_Reading] = [piece.read(mask) for piece, mask in zip(pieces, masks, strict=True)]
    best = _tally(reference, wanted, *_flatten(readings)).rank
    for index, piece in enumerate(pieces):
        for marker in range(piece.n_markers):
            previous = readings[index]
            masks[index][marker] = not start_inline
            readings[index] = piece.read(masks[index])
            rank = _tally(reference, wanted, *_flatten(readings)).rank
            if rank > best:
                best = rank
            else:
                masks[index][marker] = start_inline
                readings[index] = previous
    return best, readings


def resolve_markers(
    reference: TextReference, pieces: Sequence[TextPiece]
) -> tuple[list[str], list[str]]:
    """Choose a reading for every marker-shaped element.

    Returns the running-text tokens in output order and the tokens set apart as
    markers. See "Choosing the reading" in the module docstring.
    """
    if not any(piece.n_markers for piece in pieces):
        return _flatten([piece.read(()) for piece in pieces])
    wanted = Counter(reference.tokens)
    apart_rank, apart_readings = _search(reference, wanted, pieces, start_inline=False)
    inline_rank, inline_readings = _search(reference, wanted, pieces, start_inline=True)
    return _flatten(inline_readings if inline_rank > apart_rank else apart_readings)


def score_tokens(
    reference: TextReference,
    output_tokens: Sequence[str],
    marker_tokens: Sequence[str] = (),
) -> MetricScore:
    """Score one reading: running-text tokens and marker tokens against a reference."""
    if not applies(reference):
        return MetricScore(value=None)

    tally = _tally(reference, Counter(reference.tokens), output_tokens, marker_tokens)
    n_reference = len(reference.tokens)
    precision = tally.matched / tally.n_output if tally.n_output else 0.0
    recall = tally.matched / n_reference
    # The harmonic mean of precision and recall, computed from integers with a
    # single division: exactly 1.0 for a perfect output, and never outside
    # [min(P, R), max(P, R)] through rounding.
    f1 = 2 * tally.matched / (tally.n_output + n_reference)

    return MetricScore(
        value=f1,
        precision=precision,
        recall=recall,
        counts={
            "matched": tally.matched,
            "reference": n_reference,
            "output": len(output_tokens),
            "absorbed": tally.absorbed,
            "markers": len(marker_tokens),
            "markers_matched": tally.markers_matched,
            "markers_ignored": tally.markers_ignored,
        },
    )


def score(reference: TextReference, pieces: Sequence[TextPiece]) -> MetricScore:
    """Score the text view of an engine output against a reference."""
    if not applies(reference):
        return MetricScore(value=None)
    text_tokens, marker_tokens = resolve_markers(reference, pieces)
    return score_tokens(reference, text_tokens, marker_tokens)
