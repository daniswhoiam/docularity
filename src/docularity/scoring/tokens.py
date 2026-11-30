"""The tokenizer: representation policy section 5, step 7.

    "Tokenize on whitespace and Unicode punctuation boundaries (exact tokenizer
    specified and versioned in code)."

Tokenizer version 1, exactly:

* The input is normalized text (:func:`docularity.scoring.normalize.normalize_text`).
* Whitespace separates tokens and is never part of one.
* Every Unicode punctuation character, meaning every character whose general
  category starts with ``P`` (Pc, Pd, Ps, Pe, Pi, Pf, Po), is a token of its own.
  ``"Hello, world!"`` gives ``Hello`` ``,`` ``world`` ``!`` and ``...`` gives
  three tokens.
* Everything else (letters, digits, marks, symbols, emoji) stays together: a
  maximal run of such characters between whitespace and punctuation is one
  token. ``C++`` is one token and so is an emoji glued to a word, because
  ``+`` and emoji are symbols (category ``S``), not punctuation.

Categories come from the interpreter's Unicode database, whose version is
recorded in the receipt.
"""

from __future__ import annotations

import unicodedata
from typing import Final

#: Bump when :func:`tokenize` would return different tokens for any input.
TOKENIZER_VERSION: Final = "1"


def is_punctuation(char: str) -> bool:
    return unicodedata.category(char).startswith("P")


def tokenize(normalized: str) -> list[str]:
    """Split normalized text into tokens. See the module docstring for the rules."""
    tokens: list[str] = []
    for chunk in normalized.split():
        start = 0
        for index, char in enumerate(chunk):
            if is_punctuation(char):
                if index > start:
                    tokens.append(chunk[start:index])
                tokens.append(char)
                start = index + 1
        if start < len(chunk):
            tokens.append(chunk[start:])
    return tokens
