"""Text normalization: representation policy section 5, steps 3 to 5.

Steps 1 and 2 (stripping Markdown and HTML syntax, unescaping) are not string
operations here. Engine output is parsed as Markdown with embedded HTML and the
text is read off the parsed document (see :mod:`docularity.scoring.html_dom`),
so syntax never reaches this module. Ground-truth text has no syntax to strip.

Step 6 (comparisons are case-sensitive) means: nothing here changes case.
Step 7 (tokenization) lives in :mod:`docularity.scoring.tokens`.
"""

from __future__ import annotations

import unicodedata
from typing import Final

#: Bump when :func:`normalize_text` would return a different string for any input.
NORMALIZER_VERSION: Final = "1"

#: Typographic double quotes, including the German low quote and guillemets.
_DOUBLE_QUOTES = "“”„‟«»"
#: Typographic single quotes and apostrophes, including single guillemets.
_SINGLE_QUOTES = "‘’‚‛‹›ʼ"
#: The policy names exactly two dashes: the en dash and the em dash.
_DASHES = "–—"

_CHARACTER_MAP: Final = str.maketrans(
    {
        **dict.fromkeys(_DOUBLE_QUOTES, '"'),
        **dict.fromkeys(_SINGLE_QUOTES, "'"),
        **dict.fromkeys(_DASHES, "-"),
    }
)


def normalize_text(text: str) -> str:
    """Normalize text for comparison.

    1. Unicode NFC (policy step 3).
    2. Typographic quotes and apostrophes to ``"`` and ``'``; en and em dashes
       to ``-``; every Unicode whitespace character, the no-break spaces
       included, to a regular space (step 4).
    3. Runs of spaces collapse to one; leading and trailing space is dropped
       (step 5).
    """
    composed = unicodedata.normalize("NFC", text).translate(_CHARACTER_MAP)
    # str.split() with no argument splits on every Unicode whitespace character,
    # which is exactly the set step 4 maps to a regular space.
    return " ".join(composed.split())
