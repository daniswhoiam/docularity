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


#: Code points whose default presentation is an emoji picture: the
#: ``Emoji_Presentation`` property of Unicode's emoji-data.txt (UTS #51, emoji
#: version 15.1), as ranges. Everything else shows as text unless an emoji
#: presentation selector (U+FE0F) follows it.
EMOJI_PRESENTATION: Final[tuple[tuple[int, int], ...]] = (
    (0x231A, 0x231B),
    (0x23E9, 0x23EC),
    (0x23F0, 0x23F0),
    (0x23F3, 0x23F3),
    (0x25FD, 0x25FE),
    (0x2614, 0x2615),
    (0x2648, 0x2653),
    (0x267F, 0x267F),
    (0x2693, 0x2693),
    (0x26A1, 0x26A1),
    (0x26AA, 0x26AB),
    (0x26BD, 0x26BE),
    (0x26C4, 0x26C5),
    (0x26CE, 0x26CE),
    (0x26D4, 0x26D4),
    (0x26EA, 0x26EA),
    (0x26F2, 0x26F3),
    (0x26F5, 0x26F5),
    (0x26FA, 0x26FA),
    (0x26FD, 0x26FD),
    (0x2705, 0x2705),
    (0x270A, 0x270B),
    (0x2728, 0x2728),
    (0x274C, 0x274C),
    (0x274E, 0x274E),
    (0x2753, 0x2755),
    (0x2757, 0x2757),
    (0x2795, 0x2797),
    (0x27B0, 0x27B0),
    (0x27BF, 0x27BF),
    (0x2B1B, 0x2B1C),
    (0x2B50, 0x2B50),
    (0x2B55, 0x2B55),
    (0x1F004, 0x1F004),
    (0x1F0CF, 0x1F0CF),
    (0x1F18E, 0x1F18E),
    (0x1F191, 0x1F19A),
    (0x1F1E6, 0x1F1FF),
    (0x1F201, 0x1F201),
    (0x1F21A, 0x1F21A),
    (0x1F22F, 0x1F22F),
    (0x1F232, 0x1F236),
    (0x1F238, 0x1F23A),
    (0x1F250, 0x1F251),
    (0x1F300, 0x1F320),
    (0x1F32D, 0x1F335),
    (0x1F337, 0x1F37C),
    (0x1F37E, 0x1F393),
    (0x1F3A0, 0x1F3CA),
    (0x1F3CF, 0x1F3D3),
    (0x1F3E0, 0x1F3F0),
    (0x1F3F4, 0x1F3F4),
    (0x1F3F8, 0x1F43E),
    (0x1F440, 0x1F440),
    (0x1F442, 0x1F4FC),
    (0x1F4FF, 0x1F53D),
    (0x1F54B, 0x1F54E),
    (0x1F550, 0x1F567),
    (0x1F57A, 0x1F57A),
    (0x1F595, 0x1F596),
    (0x1F5A4, 0x1F5A4),
    (0x1F5FB, 0x1F64F),
    (0x1F680, 0x1F6C5),
    (0x1F6CC, 0x1F6CC),
    (0x1F6D0, 0x1F6D2),
    (0x1F6D5, 0x1F6D7),
    (0x1F6DC, 0x1F6DF),
    (0x1F6EB, 0x1F6EC),
    (0x1F6F4, 0x1F6FC),
    (0x1F7E0, 0x1F7EB),
    (0x1F7F0, 0x1F7F0),
    (0x1F90C, 0x1F93A),
    (0x1F93C, 0x1F945),
    (0x1F947, 0x1F9FF),
    (0x1FA70, 0x1FA7C),
    (0x1FA80, 0x1FA88),
    (0x1FA90, 0x1FABD),
    (0x1FABF, 0x1FAC5),
    (0x1FACE, 0x1FADB),
    (0x1FAE0, 0x1FAE8),
    (0x1FAF0, 0x1FAF8),
)

_EMOJI_PRESENTATION_SELECTOR: Final = "\ufe0f"


def _default_emoji(code: int) -> bool:
    return any(low <= code <= high for low, high in EMOJI_PRESENTATION)


def contains_pictograph(text: str) -> bool:
    """Whether ``text`` shows an emoji picture (what ``feature:emoji`` means).

    Following UTS #51, a character shows as a picture when its default
    presentation is emoji (:data:`EMOJI_PRESENTATION`: thumbs up, a flag's
    regional indicators, the white heavy check mark) or when the emoji
    presentation selector U+FE0F follows it (a heart, a keycap). Symbols that
    show as text, such as the check marks and crosses of a yes/no column
    (U+2713, U+2714, U+2717, U+2718), do not count (Q57).
    """
    for index, char in enumerate(text):
        if _default_emoji(ord(char)):
            return True
        if text[index + 1 : index + 2] == _EMOJI_PRESENTATION_SELECTOR and not char.isspace():
            return True
    return False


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
