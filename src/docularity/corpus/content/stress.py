"""Unicode and Markdown stress features of the generated text.

Typographic punctuation, no-break spaces and emoji are what real documents
contain and what conversion engines most often mangle. They are used
deliberately and sparingly by the language pools; this module names them, so
that the pools, the tag computation and the tests agree on what each feature
is.

All text here is original and MIT-licensed like the rest of the generator.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

from docularity.rng import Rng

NBSP: Final = "\u00a0"
"""No-break space: between a number and its unit, after a section sign, inside
titles with names (``Dr.\u00a0Weiß``)."""

NNBSP: Final = "\u202f"
"""Narrow no-break space: German abbreviations (``z.\u202fB.``) and thousands
separators (``12\u202f500``)."""

NO_BREAK_SPACES: Final = (NBSP, NNBSP)

ELLIPSIS: Final = "…"
EN_DASH: Final = "–"
EM_DASH: Final = "—"
APOSTROPHE: Final = "’"
SECTION_SIGN: Final = "§"

#: (opening, closing) quote pairs per convention.
EN_DOUBLE_QUOTES: Final = ("“", "”")
EN_SINGLE_QUOTES: Final = ("‘", "’")
DE_LOW_HIGH_QUOTES: Final = ("„", "“")
DE_GUILLEMETS: Final = ("»", "«")

#: Every typographic quote character, the apostrophe (U+2019) included: it is
#: the same code point as the English closing single quote and normalizes the
#: same way (policy §5.4).
TYPOGRAPHIC_QUOTE_CHARS: Final = frozenset("“”‘’„‚»«‹›")

#: Emoji used in the corpus: single code points, a skin-tone modifier, ZWJ
#: sequences, flags, a keycap and variation-selector forms.
EMOJI: Final = (
    "👍",
    "🎉",
    "📦",
    "🚲",
    "✅",
    "👍\U0001f3fd",
    "👋\U0001f3fb",
    "👩\u200d💻",
    "🧑\u200d🍳",
    "👨\u200d👩\u200d👧",
    "🇩🇪",
    "🇬🇧",
    "🇪🇺",
    "☕\ufe0f",
    "❤\ufe0f",
    "🌧\ufe0f",
    "1\ufe0f\u20e3",
)

#: Characters with Markdown or HTML meaning when they appear as literal text.
#: The pools keep them out of ordinary sentences; they appear only in the
#: rare stress sentences (about one sentence in forty).
MARKDOWN_CHARS: Final = frozenset("*_#&<>\\[]`~%|")

_ZERO_WIDTH_AND_JOINERS: Final = frozenset("\u200b\u200c\u200d\u2060\ufeff")
_VARIATION_SELECTORS: Final = frozenset("\ufe0e\ufe0f")
_EMOJI_COMPONENTS: Final = frozenset("\u20e3") | frozenset(
    chr(code) for code in range(0x1F3FB, 0x1F400)
)
_SUPERSCRIPT_DIGITS: Final = frozenset("⁰¹²³⁴⁵⁶⁷⁸⁹")
_FOOTNOTE_LIKE: Final = re.compile(r"\[\d+\]|\(\d+\)|\^\d")


_PLAIN_TYPOGRAPHY: Final = str.maketrans(
    {
        NBSP: " ",
        NNBSP: " ",
        "“": '"',
        "”": '"',
        "„": '"',
        "»": '"',
        "«": '"',
        "‘": "'",
        "’": "'",
        EN_DASH: "-",
        EM_DASH: "-",
        ELLIPSIS: "...",
    }
)


def plain_typography(text: str) -> str:
    """``text`` as typed on a plain keyboard: ASCII quotes, dashes and spaces.

    Some documents are written this way so that the typographic features
    stay a contrast rather than a constant.
    """
    return text.translate(_PLAIN_TYPOGRAPHY)


def number_unit_space(rng: Rng) -> str:
    """The space between a number and its unit: often no-break, sometimes narrow."""
    return rng.weighted_choice([(NBSP, 5), (NNBSP, 1), (" ", 4)])


def is_emoji_code_point(char: str) -> bool:
    """Whether ``char`` belongs to an emoji (pictograph, flag letter, modifier)."""
    code = ord(char)
    return 0x1F000 <= code <= 0x1FAFF or 0x2600 <= code <= 0x27BF or char in _EMOJI_COMPONENTS


def contains_emoji(text: str) -> bool:
    return any(is_emoji_code_point(char) for char in text)


def contains_no_break_space(text: str) -> bool:
    return any(space in text for space in NO_BREAK_SPACES)


def contains_typographic_quote(text: str) -> bool:
    return any(char in TYPOGRAPHIC_QUOTE_CHARS for char in text)


def contains_markdown_char(text: str) -> bool:
    return any(char in MARKDOWN_CHARS for char in text)


def text_problems(text: str) -> list[str]:
    """Reasons why ``text`` is not acceptable as generated corpus text.

    Generated text must not contain control characters (tabs and newlines
    included), soft hyphens, zero-width characters outside an emoji sequence,
    or anything a reader could take for a footnote marker. An empty list
    means the text is acceptable.
    """
    problems: list[str] = []
    for char in text:
        category = unicodedata.category(char)
        if category in {"Cc", "Cs", "Zl", "Zp", "Co", "Cn"}:
            problems.append(f"U+{ord(char):04X} has category {category}")
        elif char == "\u00ad":
            problems.append("soft hyphen U+00AD")
        elif char in _SUPERSCRIPT_DIGITS:
            problems.append(f"superscript digit {char!r} looks like a footnote marker")
    remainder = text
    for emoji in sorted(EMOJI, key=len, reverse=True):
        remainder = remainder.replace(emoji, " ")
    for char in remainder:
        if char in _ZERO_WIDTH_AND_JOINERS:
            problems.append(f"zero-width character U+{ord(char):04X} outside an emoji")
        elif char in _VARIATION_SELECTORS or char in _EMOJI_COMPONENTS:
            problems.append(f"emoji component U+{ord(char):04X} outside an emoji")
    for match in _FOOTNOTE_LIKE.finditer(text):
        problems.append(f"{match.group()!r} looks like a footnote marker")
    return problems
