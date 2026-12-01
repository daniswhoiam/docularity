"""The shape of the outline vocabulary: what each language provides for each genre.

Documents built around their outline (manuals, specifications, house rules,
staff handbooks) need headings at every depth, and headings that belong
together: the sections of the chapter "Wartung" are about maintenance. So a
genre's chapters come in the order such documents put them in, each with the
sections that belong under it. Each language module
(:mod:`.outline_german`, :mod:`.outline_english`) fills one
:class:`OutlineVocabulary`; :mod:`.outline` draws from them. Both languages
cover the same genres with the same chapters in the same order, so a
mixed-language document can switch language between chapters without
switching subject.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal, NamedTuple

type Genre = Literal["manual", "specification", "rules", "handbook"]

GENRES: Final[tuple[Genre, ...]] = ("manual", "specification", "rules", "handbook")


class NounPhrase(NamedTuple):
    """A singular German noun phrase with its article, in all four cases.

    The genitive is what detail headings need ("Reinigung des Luftfilters");
    the other cases serve titles and sentences.
    """

    nom: str
    acc: str
    dat: str
    gen: str


type Phrase = str | NounPhrase
"""A slot value: an English phrase, or a German noun phrase in its cases."""


@dataclass(frozen=True, slots=True)
class Chapter:
    """A chapter heading, the section headings that belong under it, and the
    sentences that only fit under it.

    ``sentences`` are about the chapter's topic ("Halten Sie die Fluchtwege
    frei." belongs under safety, not under the technical data). They fit
    under every section of the chapter, so a paragraph anywhere in the
    chapter may use them; nowhere else does.
    """

    title: str
    sections: tuple[str, ...]
    sentences: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GenreVocabulary:
    """Headings and sentences of one genre in one language.

    Every text is a template in the slot syntax of
    :func:`docularity.corpus.content.fill`. ``parts`` are the things the genre
    is about (the parts of a device, the components of a system, the rooms of
    a building), used through the ``{part}`` slot.
    """

    titles: tuple[str, ...]
    chapters: tuple[Chapter, ...]
    """In the order a document of the genre puts them."""
    details: tuple[str, ...]
    long_headings: tuple[str, ...]
    """Headings of ten words or more, whatever their slots draw."""
    parts: tuple[Phrase, ...]
    sentences: tuple[str, ...]
    """Sentences that fit under every chapter of the genre."""

    @property
    def sections(self) -> tuple[str, ...]:
        return tuple(section for chapter in self.chapters for section in chapter.sections)


@dataclass(frozen=True, slots=True)
class OutlineVocabulary:
    """Everything one language provides for outline-driven documents."""

    genres: Mapping[Genre, GenreVocabulary]
    devices: tuple[Phrase, ...]
    """Devices a manual is written for (the ``{device}`` slot)."""
    systems: tuple[Phrase, ...]
    """IT systems a specification is written for (the ``{system}`` slot)."""
    details: tuple[str, ...]
    """Detail headings that fit under any genre ("Ausnahmen", "Fristen")."""
    long_headings: tuple[str, ...]
    """Headings of ten words or more that fit under any genre."""
    sentences: tuple[str, ...]
    """Sentences that fit under any genre."""
    continuation: str
    """The word that tells two otherwise equal headings apart ("Teil 2")."""
    section_word: str | None
    """The word before a typed section number ("Section 4:"), or None to use
    the section sign ("§ 4")."""
