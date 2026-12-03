"""Typed list labels: the one versioned place that defines them.

Policy section 2 (Lists): "Markers (``-``, ``*``, ``1.``) are free, and so is a
label an engine types at the start of an item's text (a bullet, a number, a
letter, a roman numeral, or a multi-level number such as ``1.1.``; the exact
label shape is versioned in code)." Decided as ADR 0022 A4 (Q17). The ground
truth holds no list labels, so a typed one is neither rewarded nor penalized.

**Where a label can stand** (:mod:`docularity.scoring.html_dom` marks the
places, :mod:`docularity.scoring.pieces` reads them):

* the first word of a list item (``li``) of the output;
* the first word of a line in a table cell: at the start of the cell, after a
  ``<br>``, and at the start of any block inside the cell. A pipe table cannot
  hold a Markdown list, so ``Folgendes prüfen:<br>- Kabel<br>- Stecker`` is the
  way a list is written there (Q17, ADR 0030).

A heading never begins an item's text: a heading inside a list item or a cell
has no label. Paragraphs outside table cells are not list items, so a list
written as paragraphs (``· item``) keeps its typed bullets as text (ADR 0030
records this as a question for the maintainer).

**What a label is.** A whole word, made of running text only (no part of it in
a marker-shaped element), that is followed by more text on the same line and
whose normalized form matches :data:`LABEL` exactly:

* a bullet: one of :data:`BULLETS` (the dashes are ``-`` once normalized);
* a number, a letter or a roman numeral followed by ``.`` or ``)``, or in
  parentheses: ``1.``, ``12)``, ``2b)``, ``a)``, ``B.``, ``iv.``, ``(IV)``,
  ``(3)``;
* a multi-level number, with or without the last full stop: ``1.1``, ``1.2.``,
  ``2.3.1)``.

**What free means.** A label may be set apart from the text, at no cost and in
every document, or read as content where the ground truth holds that text (a
list item that really begins with "(1)" keeps it). How each metric decides is
in its own definition.
"""

from __future__ import annotations

import re
from typing import Final

#: Bump when :func:`is_label` would answer differently for any word, or when the
#: places a label can stand change.
LIST_LABEL_VERSION: Final = "1"

#: Bullet characters (ADR 0030): the three bullet list markers of CommonMark
#: (section 5.2), every character whose Unicode name calls it a bullet, the
#: middle dot (Q17's example), the geometric shapes, arrowheads and check marks
#: office documents use as bullets, and the two bullets of Word's default
#: Symbol and Wingdings fonts, which text extraction leaves in the private use
#: area (U+F0B7, U+F0A7).
BULLETS: Final = (
    "-*+"
    "\u2022\u2023\u2043\u204c\u204d\u2219\u25d8\u25e6\u2619\u2765\u2767\u29be\u29bf"
    "\u00b7"
    "\u25aa\u25ab\u25a0\u25a1\u25cf\u25cb\u25c6\u25c7\u25ba\u25b8\u25b9\u2756"
    "\u27a2\u27a4\u2713\u2714"
    "\uf0b7\uf0a7"
)

_NUMBER: Final = r"\d{1,3}[a-z]?"
_MULTI_LEVEL: Final = r"\d{1,3}(?:\.\d{1,3}){1,5}"
_LETTER: Final = r"[A-Za-z]"
#: Roman numerals up to 39, the range lists reach; a looser pattern would take
#: words such as "mild." for labels.
_ROMAN: Final = r"(?:x{0,3}(?:ix|iv|v?i{0,3})|X{0,3}(?:IX|IV|V?I{0,3}))"
_ENUMERATOR: Final = rf"(?:{_MULTI_LEVEL}|{_NUMBER}|{_LETTER}|(?=[ivxIVX]){_ROMAN})"

#: The label shape, matched against a whole normalized word.
LABEL: Final = re.compile(
    rf"[{re.escape(BULLETS)}]|{_ENUMERATOR}[.)]|\({_ENUMERATOR}\)|{_MULTI_LEVEL}"
)


def is_label(word: str) -> bool:
    """True if the normalized ``word`` has the shape of a typed list label."""
    return LABEL.fullmatch(word) is not None
