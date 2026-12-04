"""Text normalization: representation policy section 5, steps 3 to 6.

Steps 1 and 2 (stripping Markdown and HTML syntax, unescaping) are not string
operations here. Engine output is parsed as Markdown with embedded HTML and the
text is read off the parsed document (see :mod:`docularity.scoring.html_dom`),
so syntax never reaches this module. Ground-truth text has no syntax to strip.

Step 7 (comparisons are case-sensitive) means: nothing here changes case.
Step 8 (tokenization) lives in :mod:`docularity.scoring.tokens`.
"""

from __future__ import annotations

import unicodedata
from typing import Final

#: Bump when :func:`normalize_text` would return a different string for any input.
#: Version 2 (policy 0.2, ADR 0022 A7 and A8): default-ignorable code points are
#: removed, and every hyphen and dash variant and the minus sign map to ``-``.
NORMALIZER_VERSION: Final = "2"

#: Typographic double quotes, including the German low quote and guillemets.
_DOUBLE_QUOTES = "“”„‟«»"
#: Typographic single quotes and apostrophes, including single guillemets.
_SINGLE_QUOTES = "‘’‚‛‹›ʼ"
#: Every hyphen and dash variant, U+2010 to U+2015, and the minus sign U+2212
#: (policy section 5 step 5, ADR 0022 A7).
_DASHES = "".join(chr(code) for code in range(0x2010, 0x2016)) + "−"

#: The Unicode property Default_Ignorable_Code_Point, Unicode 15.0.0, as listed in
#: https://www.unicode.org/Public/15.0.0/ucd/DerivedCoreProperties.txt (4,174 code
#: points). Fixed here rather than read from the interpreter, which has no such
#: property, so the set does not move with the Python version. None of them is
#: whitespace to :meth:`str.split` (``tests/scoring/test_normalize.py``).
DEFAULT_IGNORABLE_RANGES: Final[tuple[tuple[int, int], ...]] = (
    (0x00AD, 0x00AD),  # soft hyphen
    (0x034F, 0x034F),  # combining grapheme joiner
    (0x061C, 0x061C),  # Arabic letter mark
    (0x115F, 0x1160),  # Hangul choseong and jungseong fillers
    (0x17B4, 0x17B5),  # Khmer inherent vowels
    (0x180B, 0x180F),  # Mongolian free variation selectors and vowel separator
    (0x200B, 0x200F),  # zero width space, non-joiner, joiner; LRM, RLM
    (0x202A, 0x202E),  # bidirectional embeddings and overrides
    (0x2060, 0x206F),  # word joiner, invisible operators, isolates, deprecated formats
    (0x3164, 0x3164),  # Hangul filler
    (0xFE00, 0xFE0F),  # variation selectors 1 to 16
    (0xFEFF, 0xFEFF),  # zero width no-break space (byte order mark)
    (0xFFA0, 0xFFA0),  # halfwidth Hangul filler
    (0xFFF0, 0xFFF8),  # reserved
    (0x1BCA0, 0x1BCA3),  # shorthand format controls
    (0x1D173, 0x1D17A),  # musical symbol format controls
    (0xE0000, 0xE0FFF),  # tags, variation selectors 17 to 256, reserved
)

_CHARACTER_MAP: Final = str.maketrans(
    {
        **dict.fromkeys(_DOUBLE_QUOTES, '"'),
        **dict.fromkeys(_SINGLE_QUOTES, "'"),
        **dict.fromkeys(_DASHES, "-"),
    }
)

_REMOVE: Final = str.maketrans(
    dict.fromkeys(
        (code for first, last in DEFAULT_IGNORABLE_RANGES for code in range(first, last + 1)),
        None,
    )
)


def is_default_ignorable(char: str) -> bool:
    """True if ``char`` is a default-ignorable code point (removed by step 4)."""
    return ord(char) in _REMOVE


def normalize_text(text: str) -> str:
    """Normalize text for comparison.

    1. Default-ignorable code points are removed (policy step 4, ADR 0022 A8),
       and the rest is put into Unicode NFC (step 3). Removing first and composing
       after is the order that keeps step 4's reason true: an invisible character
       between a letter and its accent would otherwise keep the two from
       composing, and its presence would be an error after all (ADR 0030).
    2. Typographic quotes and apostrophes to ``"`` and ``'``; every hyphen and
       dash variant (U+2010 to U+2015) and the minus sign (U+2212) to ``-``
       (ADR 0022 A7); every Unicode whitespace character, the no-break spaces
       included, to a regular space (step 5).
    3. Runs of spaces collapse to one; leading and trailing space is dropped
       (step 6).
    """
    # str.split() with no argument splits on every Unicode whitespace character,
    # which is exactly the set step 5 maps to a regular space.
    return " ".join(compose_text(text).split())


def compose_text(text: str) -> str:
    """Steps 1 and 2 of :func:`normalize_text` without the whitespace: default-ignorable code
    points removed, NFC, typographic quotes and dashes mapped. ``normalize_text`` collapses
    the whitespace of this text, so the tokens of a text depend on it only through this one."""
    return unicodedata.normalize("NFC", text.translate(_REMOVE)).translate(_CHARACTER_MAP)
