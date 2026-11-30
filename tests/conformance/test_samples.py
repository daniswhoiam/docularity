"""The conformance samples: small, deterministic, generated, and of two kinds."""

from __future__ import annotations

import io
import zipfile

import docx

from docularity.adapters.samples import conformance_samples
from docularity.corpus.producers import get_producer


def test_two_named_docx_samples() -> None:
    samples = conformance_samples()
    assert [sample.name for sample in samples] == ["prose-plain", "prose-headings"]
    assert {sample.format for sample in samples} == {get_producer("python-docx").format}


def test_samples_are_identical_on_every_call() -> None:
    first = conformance_samples()
    conformance_samples.cache_clear()
    second = conformance_samples()
    assert first is not second
    assert first == second


def test_samples_are_valid_word_documents_of_the_two_kinds() -> None:
    styles: dict[str, set[str]] = {}
    for sample in conformance_samples():
        assert zipfile.is_zipfile(io.BytesIO(sample.data))
        document = docx.Document(io.BytesIO(sample.data))
        words = sum(len(paragraph.text.split()) for paragraph in document.paragraphs)
        assert 0 < words < 900, "a sample is a short document"
        styles[sample.name] = {
            paragraph.style.name or "" for paragraph in document.paragraphs if paragraph.style
        }
    assert not any(name.startswith(("Heading", "Title")) for name in styles["prose-plain"])
    assert any(name.startswith(("Heading", "Title")) for name in styles["prose-headings"])
