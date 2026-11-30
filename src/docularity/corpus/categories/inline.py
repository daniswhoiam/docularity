"""Inline formatting for generated running text.

Real documents put emphasis, bold and links on arbitrary stretches of text,
and the edges of those stretches are where conversions go wrong. So the
formatted runs here deliberately vary their boundaries:

* ``word``: the run ends right before trailing punctuation, which therefore
  touches the formatting from outside (a bold word directly followed by a
  comma);
* ``punct``: the trailing punctuation is inside the run;
* ``lead`` / ``trail``: the run includes the space before or after it.

Links only use the first two: link text is always visible words.
Nesting is drawn as well: strong inside a link, emphasis inside strong.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from docularity.corpus.build import Part, em, inlines, link, strong
from docularity.corpus.tree import Inline
from docularity.rng import Rng

type SpanKind = Literal["emphasis", "strong", "strong-emphasis", "link", "link-strong"]
type Boundary = Literal["word", "punct", "lead", "trail"]

LINK_KINDS: Final[frozenset[SpanKind]] = frozenset({"link", "link-strong"})

#: Characters treated as punctuation when they end a word.
_TRAILING_PUNCTUATION: Final = frozenset(",.;:!?…)»«“”‘’\"'")
_NON_SPACE: Final = re.compile(r"[^ ]+")
_SPAN_LENGTHS: Final = ((1, 5), (2, 4), (3, 2), (4, 1))
_END_AT_PUNCTUATION: Final = 0.35
_LINK_BOUNDARIES: Final[tuple[tuple[Boundary, int], ...]] = (("word", 5), ("punct", 2))
_BOUNDARIES: Final[tuple[tuple[Boundary, int], ...]] = (
    *_LINK_BOUNDARIES,
    ("lead", 2),
    ("trail", 2),
)


@dataclass(frozen=True, slots=True)
class _Word:
    start: int
    end: int
    core_end: int
    """End without trailing punctuation."""
    has_letters: bool


def _words(text: str) -> list[_Word]:
    words: list[_Word] = []
    for match in _NON_SPACE.finditer(text):
        start, end = match.span()
        core_end = end
        while core_end > start and text[core_end - 1] in _TRAILING_PUNCTUATION:
            core_end -= 1
        has_letters = any(char.isalpha() for char in text[start:core_end])
        words.append(_Word(start, end, core_end, has_letters))
    return words


def _choose_spans(rng: Rng, words: Sequence[_Word], count: int) -> list[tuple[int, int]]:
    """Up to ``count`` word ranges (first, last), at least one word apart."""
    blocked = [False] * len(words)
    spans: list[tuple[int, int]] = []
    for _ in range(count):
        candidates = [i for i, word in enumerate(words) if word.has_letters and not blocked[i]]
        if not candidates:
            break
        first = rng.choice(candidates)
        last = first
        reach = range(first, min(first + 4, len(words)))
        if rng.chance(_END_AT_PUNCTUATION):
            for k in reach:
                if blocked[k]:
                    break
                if words[k].has_letters and words[k].core_end < words[k].end:
                    last = k
                    break
        else:
            length = rng.weighted_choice(_SPAN_LENGTHS)
            for k in reach[:length]:
                if blocked[k]:
                    break
                if words[k].has_letters:
                    last = k
        spans.append((first, last))
        for k in range(max(0, first - 1), min(len(words), last + 2)):
            blocked[k] = True
    return sorted(spans)


def _boundaries(
    rng: Rng, words: Sequence[_Word], first: int, last: int, kind: SpanKind
) -> tuple[int, int]:
    boundary = rng.weighted_choice(_LINK_BOUNDARIES if kind in LINK_KINDS else _BOUNDARIES)
    start, end = words[first].start, words[last].core_end
    if boundary == "punct":
        end = words[last].end
    elif boundary == "lead" and first > 0:
        start -= 1
    elif boundary == "trail" and last < len(words) - 1:
        end = words[last].end + 1
    return start, end


def _nest(rng: Rng, value: str, wrap: Callable[[str], Inline]) -> list[Part]:
    """Wrap one inner word of ``value``, or all of it if it is a single word."""
    inner = [word for word in _words(value) if word.has_letters]
    if len(inner) < 2:
        return [wrap(value)]
    word = rng.choice(inner)
    return [value[: word.start], wrap(value[word.start : word.core_end]), value[word.core_end :]]


def _formatted(rng: Rng, kind: SpanKind, value: str, href: Callable[[Rng], str]) -> Inline:
    if kind == "emphasis":
        return em(value)
    if kind == "strong":
        return strong(value)
    if kind == "strong-emphasis":
        return strong(*_nest(rng, value, em))
    if kind == "link":
        return link(href(rng), value)
    return link(href(rng), *_nest(rng, value, strong))


def format_text(
    rng: Rng,
    text: str,
    *,
    span_count: int,
    kinds: Sequence[tuple[SpanKind, int]],
    href: Callable[[Rng], str],
) -> tuple[Inline, ...]:
    """Turn ``text`` into inlines with up to ``span_count`` formatted runs.

    The visible text is unchanged: concatenating the result's text gives back
    ``text`` exactly.
    """
    if span_count < 0:
        raise ValueError(f"span_count must be >= 0, got {span_count}")
    words = _words(text)
    parts: list[Part] = []
    cursor = 0
    for first, last in _choose_spans(rng, words, span_count):
        kind = rng.weighted_choice(kinds)
        start, end = _boundaries(rng, words, first, last, kind)
        parts.append(text[cursor:start])
        parts.append(_formatted(rng, kind, text[start:end], href))
        cursor = end
    parts.append(text[cursor:])
    return inlines(parts)
