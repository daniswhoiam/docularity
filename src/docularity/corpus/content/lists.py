"""Vocabulary for list documents, and the rule that keeps item text free of markers.

Lists come in five kinds, each with the words office documents use for it:

* ``checklist``: tasks to tick off ("Kartons bestellen", "Order boxes");
* ``procedure``: the steps of a manual, with notes under them;
* ``agenda``: the items of a meeting, with points and decisions under them;
* ``requirements``: requirement statements with criteria under them;
* ``packing``: things to bring or buy, optionally grouped ("Technik").

Item texts are templates with the slots of the language pools (``{person}``,
``{date}``, ``{obj.acc}``), filled by :func:`~docularity.corpus.content.fill`.
Everything here was written for docularity and is MIT-licensed like the rest
of the generator.

The marker rule: a list's bullets and numbers come from the list, never from
its text. An item whose text began with "1." or "a)" or a dash would show a
second marker in every faithful rendering and, in Markdown, could not be told
apart from a nested list. :func:`starts_like_marker` names what an item may not
start with, and the vocabulary is written so that none does.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal

from docularity.corpus.content import POOLS, Language, fill, lists_english, lists_german
from docularity.rng import Rng

type ListKind = Literal["checklist", "procedure", "agenda", "requirements", "packing"]

LIST_KINDS: Final[tuple[ListKind, ...]] = (
    "checklist",
    "procedure",
    "agenda",
    "requirements",
    "packing",
)

#: Characters an item may start with besides letters and digits: opening
#: quotes (the ASCII ones too, which plain typography puts in their place)
#: and the section sign. Anything else (dashes, bullets, asterisks, brackets,
#: emoji used as check marks) reads as a marker.
_ITEM_OPENERS: Final = frozenset("„“‘»\"'§")

#: Numbering labels: "1.", "12)", "2b)", "a)", "B.", "iv.", "IV)", "(a)", "(12)".
#: A full stop or parenthesis right after digits always counts ("3.5 kg" too);
#: after a letter or a roman numeral only when a space or the end follows, so
#: "Dr." and "Mi." stay ordinary words.
_NUMBERING_LABEL: Final = re.compile(
    r"\d+[a-z]?[.)]|(?:[A-Za-z]|[ivxlc]+|[IVXLC]+)[.)](?:\s|$)|\(\w{1,4}\)"
)


@dataclass(frozen=True, slots=True)
class KindVocabulary:
    """The words of one list kind in one language."""

    titles: tuple[str, ...]
    """Document titles."""
    sections: tuple[str, ...]
    """Section headings; no two are equal across the kinds of a language."""
    purposes: tuple[str, ...]
    """Opening sentences that say what the document is for."""
    lead_ins: tuple[str, ...]
    """Sentences that announce a list and end with a colon."""
    remarks: tuple[str, ...]
    """Sentences around the lists: reminders, practicalities, how things go on."""
    heads: tuple[str, ...]
    """Top-level items. For ``packing``: the group names of a grouped list."""
    details: tuple[str, ...]
    """Items one level down. For ``packing``: every thing, the items of a flat list."""
    deep: tuple[str, ...]
    """Items two levels down and deeper: the fine print under a detail (a
    figure, a condition, who or when). Empty for ``packing``, which nests
    two levels at most."""
    notes: tuple[tuple[str, str], ...]
    """(label, body template) of labelled notes among the nested items:
    "Hinweis: ...", "Owner: ..."."""


@dataclass(frozen=True, slots=True)
class ListVocabulary:
    """Everything list documents need in one language."""

    code: Language
    kinds: Mapping[ListKind, KindVocabulary]
    packing_groups: Mapping[str, tuple[str, ...]]
    """The things of each packing group, by group name (the packing ``heads``)."""
    explanations: tuple[str, ...]
    """Sentences that elaborate an item: a reason, a condition, a reminder."""
    markdown_details: tuple[str, ...]
    """Nested items with Markdown-significant characters as literal text,
    drawn as rarely as the sentence pool's stress sentences."""


type _ByKind[T] = Mapping[ListKind, tuple[T, ...]]


def _kinds(
    titles: _ByKind[str],
    sections: _ByKind[str],
    purposes: _ByKind[str],
    lead_ins: _ByKind[str],
    remarks: _ByKind[str],
    heads: _ByKind[str],
    details: _ByKind[str],
    deep: _ByKind[str],
    notes: _ByKind[tuple[str, str]],
) -> Mapping[ListKind, KindVocabulary]:
    return MappingProxyType(
        {
            kind: KindVocabulary(
                titles=titles[kind],
                sections=sections[kind],
                purposes=purposes[kind],
                lead_ins=lead_ins[kind],
                remarks=remarks[kind],
                heads=heads[kind],
                details=details[kind],
                deep=deep[kind],
                notes=notes[kind],
            )
            for kind in LIST_KINDS
        }
    )


LIST_VOCABULARIES: Final[Mapping[Language, ListVocabulary]] = MappingProxyType(
    {
        "de": ListVocabulary(
            code="de",
            kinds=_kinds(
                lists_german.TITLES,
                lists_german.SECTIONS,
                lists_german.PURPOSES,
                lists_german.LEAD_INS,
                lists_german.REMARKS,
                lists_german.HEADS,
                lists_german.DETAILS,
                lists_german.DEEP,
                lists_german.NOTES,
            ),
            packing_groups=MappingProxyType(dict(lists_german.PACKING_GROUPS)),
            explanations=lists_german.EXPLANATIONS,
            markdown_details=lists_german.MARKDOWN_DETAILS,
        ),
        "en": ListVocabulary(
            code="en",
            kinds=_kinds(
                lists_english.TITLES,
                lists_english.SECTIONS,
                lists_english.PURPOSES,
                lists_english.LEAD_INS,
                lists_english.REMARKS,
                lists_english.HEADS,
                lists_english.DETAILS,
                lists_english.DEEP,
                lists_english.NOTES,
            ),
            packing_groups=MappingProxyType(dict(lists_english.PACKING_GROUPS)),
            explanations=lists_english.EXPLANATIONS,
            markdown_details=lists_english.MARKDOWN_DETAILS,
        ),
    }
)


def starts_like_marker(text: str) -> bool:
    """Whether ``text`` begins with something a reader would take for a list marker.

    That is anything but a letter, a digit, an opening quote or a section
    sign as the first character (dashes, bullets, asterisks, brackets, emoji,
    whitespace), and numbering labels such as "1.", "a)", "iv." or "(2)".
    Empty text counts too: an item without text shows nothing but its marker.
    """
    if not text or not (text[0].isalnum() or text[0] in _ITEM_OPENERS):
        return True
    return _NUMBERING_LABEL.match(text) is not None


def capitalize_first(text: str) -> str:
    """``text`` with its first character upper-cased if it is a lower-case letter."""
    if text and text[0].islower():
        return text[0].upper() + text[1:]
    return text


def phrase(rng: Rng, language: Language, templates: Sequence[str]) -> str:
    """One of ``templates``, filled from the language pool and capitalised."""
    return capitalize_first(fill(rng.choice(templates), POOLS[language], rng))
