"""Engine output -> parsed document -> visible text (policy section 5, steps 1 and 2)."""

from __future__ import annotations

import time

import pytest

from docularity.scoring.candidate import project_markdown
from docularity.scoring.html_dom import (
    MAX_HTML_NESTING,
    ProjectionError,
    parse_markdown,
    visible_text,
)


def tokens(markdown: str) -> list[str]:
    return list(project_markdown(markdown).text_tokens)


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        # Markdown syntax is parsed away, never left behind as text.
        ("# Title", ["Title"]),
        ("Title\n=====", ["Title"]),
        ("## Closed ##", ["Closed"]),
        (
            "**bold** and *italic* and __bold__ and _italic_",
            ["bold", "and", "italic", "and", "bold", "and", "italic"],
        ),
        ("~~struck~~ text", ["struck", "text"]),
        ("`code` span", ["code", "span"]),
        ("> quoted line", ["quoted", "line"]),
        ("- one\n- two\n  - three", ["one", "two", "three"]),
        ("1. one\n2. two", ["one", "two"]),
        ("* one\n+ two", ["one", "two"]),
        ("line one  \nline two", ["line", "one", "line", "two"]),
        ("a\n\n---\n\nb", ["a", "b"]),
        # Links: the text is kept, the URL is not.
        ("[link text](https://example.org/path?q=1)", ["link", "text"]),
        ("[ref link][r]\n\n[r]: https://example.org", ["ref", "link"]),
        ('[titled](https://example.org "a title")', ["titled"]),
        ("![alt text](image.png) caption", ["caption"]),
        # Escapes and entities are resolved.
        (r"\*not emphasis\*", ["*", "not", "emphasis", "*"]),
        (r"1\. not a list", ["1", ".", "not", "a", "list"]),
        ("A &amp; B &lt;tag&gt; &quot;q&quot;", ["A", "&", "B", "<tag>", '"', "q", '"']),
        ("10&nbsp;km", ["10", "km"]),
        ("&#252;ber &#x00DF;", ["über", "ß"]),
        # HTML is parsed too.
        ("<p>para <b>bold</b></p>", ["para", "bold"]),
        ("<div>one</div><div>two</div>", ["one", "two"]),
        ("a<br>b", ["a", "b"]),
        ("<!-- a comment -->visible", ["visible"]),
        ("<style>p { color: red }</style>\n\nshown", ["shown"]),
        ("<script>alert(1)</script>\n\nshown", ["shown"]),
    ],
)
def test_syntax_is_parsed_away(markdown: str, expected: list[str]) -> None:
    assert tokens(markdown) == expected


def test_inline_elements_do_not_split_words_but_blocks_do() -> None:
    assert tokens("un**believ**able") == ["unbelievable"]
    assert tokens("<span>un</span>believable") == ["unbelievable"]
    assert tokens("<p>one</p><p>two</p>") == ["one", "two"]
    assert tokens("<ul><li>one</li><li>two</li></ul>") == ["one", "two"]


def test_table_cells_are_separate_and_complete() -> None:
    pipe = "| a | b |\n|---|---|\n| c d | e |\n"
    html = "<table><tr><th>a</th><th>b</th></tr><tr><td>c d</td><td>e</td></tr></table>"
    assert tokens(pipe) == ["a", "b", "c", "d", "e"]
    assert tokens(html) == tokens(pipe)


def test_html_table_survives_blank_lines() -> None:
    html = "<table>\n<tr><td>a</td></tr>\n\n<tr><td>b</td></tr>\n</table>\n"
    body = parse_markdown(html)
    assert len(body.findall(".//table")) == 1
    assert tokens(html) == ["a", "b"]


def test_code_blocks_keep_their_text_literally() -> None:
    assert tokens("```\n**not bold**\n```") == ["*", "*", "not", "bold", "*", "*"]


def test_urls_shown_as_text_are_text() -> None:
    assert tokens("<https://example.org>") == ["https", ":", "/", "/", "example", ".", "org"]


# ---------------------------------------------------------------------------
# Footnote reference markers: optional, neither rewarded nor penalized
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "markdown",
    [
        "Body text.[^1]\n\n[^1]: The note.",
        "Body text.[^note]\n\n[^note]: The note.",
        "Body text.<sup>1</sup>\n\nThe note.",
        "Body text.<sup>[1]</sup>\n\nThe note.",
        "Body text.<sup>(1)</sup>\n\nThe note.",
        "Body text.<sup>*</sup>\n\nThe note.",
        "Body text.<sup>†</sup>\n\nThe note.",
        'Body text.<sup><a href="#fn1">1</a></sup>\n\nThe note.',
        "Body text.[[1]](#footnote-1)\n\nThe note. [↑](#footnote-ref-1)",
        "Body text.[1](#fn1)\n\nThe note. [↩](#fnref1)",
        'Body text.<a href="#fn1">[1]</a>\n\nThe note. <a href="#fnref1">↩\ufe0e</a>',
        "Body text.[^1]\n\n[^1]: The note.\n\n",
        "Body text.\n\nThe note.",
    ],
)
def test_footnote_markers_in_any_recognized_form_leave_no_tokens(markdown: str) -> None:
    assert tokens(markdown) == ["Body", "text", ".", "The", "note", "."]


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        # Bare text is never guessed to be a marker.
        ("Body text.[1]", ["Body", "text", ".", "[", "1", "]"]),
        ("Body text 1", ["Body", "text", "1"]),
        ("Body text1", ["Body", "text1"]),
        ("Body text[1]", ["Body", "text", "[", "1", "]"]),
        # A superscript that is not a marker is content.
        ("x<sup>n+1</sup>", ["xn+1"]),
        ("1<sup>st</sup>", ["1st"]),
        ("E = mc<sup>2022</sup>", ["E", "=", "mc2022"]),
        # A fragment link with real words is content.
        ("See [the introduction](#intro).", ["See", "the", "introduction", "."]),
        # An external link is content whatever its text.
        ("[1](https://example.org)", ["1"]),
        # An undefined Markdown footnote reference is literal text.
        ("Body.[^x]", ["Body", ".", "[", "^x", "]"]),
    ],
)
def test_text_that_only_resembles_a_marker_is_kept(markdown: str, expected: list[str]) -> None:
    assert tokens(markdown) == expected


@pytest.mark.parametrize(
    ("markdown", "markers"),
    [
        # The renderer writes the arrow with U+FE0E, a default-ignorable code point
        # that normalization removes (ADR 0022 A8).
        ("Body.[^1]\n\n[^1]: Note.", ["[", "1", "]", "\u21a9"]),
        ("Body.<sup>1</sup>", ["1"]),
        ("Body.<sup>[12]</sup>", ["[", "12", "]"]),
        ("Body.[[1]](#footnote-1)\n\nNote. [\u2191](#footnote-ref-1)", ["[", "1", "]", "\u2191"]),
        ('Body.<sup><a href="#fn1">3</a></sup>', ["3"]),
        ("[7](#page-7)", ["7"]),
        ("Body.[1]", []),
        ("x<sup>n+1</sup>", []),
        ("[the introduction](#intro)", []),
        ("[1](https://example.org)", []),
    ],
)
def test_text_of_marker_shaped_elements_is_set_apart_not_thrown_away(
    markdown: str, markers: list[str]
) -> None:
    assert list(project_markdown(markdown).marker_tokens) == markers


def test_invisible_content_inside_a_marker_is_not_marker_text() -> None:
    candidate = project_markdown("Body.<sup><style>x{}</style>1<!-- c --></sup>")
    assert list(candidate.marker_tokens) == ["1"]


# ---------------------------------------------------------------------------
# Robustness
# ---------------------------------------------------------------------------


def test_empty_and_whitespace_output() -> None:
    assert tokens("") == []
    assert tokens("   \n\n\t\n") == []


def test_full_html_document_is_read_from_its_body() -> None:
    document = (
        "<html><head><title>Hidden title</title><meta charset='utf-8'></head>"
        "<body><h1>Shown</h1><p>text</p></body></html>"
    )
    assert tokens(document) == ["Shown", "text"]


def test_malformed_html_still_yields_its_text() -> None:
    assert tokens("<p>unclosed <b>bold <i>both</p><p>next") == ["unclosed", "bold", "both", "next"]
    assert tokens("<table><tr><td>a<td>b<tr><td>c") == ["a", "b", "c"]


@pytest.mark.parametrize("depth", [50, 400])
def test_deeply_nested_html_does_not_exhaust_the_stack(depth: int) -> None:
    nested_html = "<div>" * depth + "deep" + "</div>" * depth
    assert tokens(nested_html) == ["deep"]
    assert tokens("<b>" * depth + "x" + "</b>" * depth) == ["x"]


def test_a_marker_is_recognized_through_a_few_wrappers_only() -> None:
    """A marker is a short text in little markup; a candidate is read only so far."""
    shallow = "<sup>" + "<span>" * 5 + "1" + "</span>" * 5 + "</sup>"
    assert tokens(f"word{shallow}") == ["word"]
    deep = "<sup>" + "<span>" * 50 + "1" + "</span>" * 50 + "</sup>"
    assert tokens(f"word{deep}") == ["word1"]


@pytest.mark.parametrize(
    "opening",
    ["<div>", "<blockquote>", "<ul>", "<span>", "<sup>", "<li><dd>", "<table><tr><td>", "<dl><dt>"],
)
def test_html_nested_past_the_limit_is_refused(opening: str) -> None:
    """Whatever the tags: the bound is on the elements the parser really has open."""
    with pytest.raises(ProjectionError, match="nest deeper"):
        tokens(opening * (MAX_HTML_NESTING + 1) + "word")
    assert tokens(opening * 5 + "word") == ["word"]


def test_the_bound_counts_open_elements_not_tags() -> None:
    """The parser closes paragraphs, list items and cells by itself, and opens
    elements nobody wrote (a table gets a tbody). Counting tags would get both wrong."""
    count = 5 * MAX_HTML_NESTING
    assert len(tokens("<p>word" * count)) == count
    assert len(tokens("<ul>" + "<li>item" * count + "</ul>")) == count
    assert len(tokens("<div>word</div>" * count)) == count
    assert len(tokens("a<br>" * count)) == count
    assert tokens("<table>" * count + "word") == ["word"]  # a table closes the one before
    per_level = 4  # table, tbody, tr, td
    chain = "<table><tr><td>" * (MAX_HTML_NESTING // per_level + 1) + "word"
    with pytest.raises(ProjectionError, match="nest deeper"):
        tokens(chain)


def test_much_content_at_great_depth_is_refused() -> None:
    """Depth alone is bounded, and so is the work it causes for everything inside."""
    inside = "<p>x</p>" * 100_000
    deep = "<div>" * 400 + inside + "</div>" * 400
    with pytest.raises(ProjectionError, match="too many elements too deeply"):
        tokens(deep)
    assert len(tokens("<div><div>" + inside + "</div></div>")) == 100_000


@pytest.mark.parametrize("depth", [1, 9, 60, 99])
def test_nested_markdown_blocks_keep_all_their_text(depth: int) -> None:
    assert tokens("> " * (2 * depth) + "quoted") == ["quoted"]
    nested_list = "\n".join("  " * level + f"- item{level}" for level in range(depth))
    assert tokens(nested_list) == [f"item{level}" for level in range(depth)]


@pytest.mark.parametrize("depth", [200, 5000])
def test_markdown_nested_past_the_parser_limit_is_refused_not_truncated(depth: int) -> None:
    # The Markdown parser drops text beyond its nesting limit without a word.
    # Scoring whatever is left would be wrong, so the projection refuses.
    with pytest.raises(ProjectionError):
        tokens("> " * depth + "quoted")
    with pytest.raises(ProjectionError):
        tokens("\n".join("  " * level + f"- item{level}" for level in range(depth)))


def test_visible_text_separates_blocks_with_newlines() -> None:
    body = parse_markdown("# A\n\nB *c*d\n")
    assert visible_text(body).split() == ["A", "B", "cd"]


# ---------------------------------------------------------------------------
# Text a stock renderer would drop, although the output contains it
# ---------------------------------------------------------------------------


def test_pipe_table_cells_beyond_the_header_width_are_kept() -> None:
    """GFM drops them; "strip ... pipes" (policy section 5) keeps what stands between."""
    table = "| Region |\n|---|\n| North | 10 | 20 |\n| South | 30 |\n"
    assert tokens(table) == ["Region", "North", "10", "20", "South", "30"]
    body = parse_markdown(table)
    assert [len(row.findall("td")) for row in body.findall(".//tbody/tr")] == [3, 2]


def test_overflow_cells_are_kept_inside_quotes_and_lists_too() -> None:
    quoted = "> | a |\n> |---|\n> | 1 | 2 |\n"
    assert tokens(quoted) == ["a", "1", "2"]
    listed = "- item\n\n  | a |\n  |---|\n  | 1 | 2 | 3 |\n"
    assert tokens(listed) == ["item", "a", "1", "2", "3"]


def test_well_formed_and_short_rows_are_unchanged() -> None:
    table = "| a | b |\n|---|---|\n| 1 | 2 |\n| 3 |\n"
    body = parse_markdown(table)
    assert [len(row.findall("td")) for row in body.findall(".//tbody/tr")] == [2, 2]
    assert tokens(table) == ["a", "b", "1", "2", "3"]


def test_escaped_pipes_do_not_create_cells() -> None:
    table = "| a |\n|---|\n| x \\| y |\n"
    assert tokens(table) == ["a", "x", "|", "y"]
    assert len(parse_markdown(table).findall(".//tbody/tr/td")) == 1


def test_footnote_definitions_are_kept_without_references() -> None:
    """The reference marker is optional (policy section 2), so a definition that
    nothing refers to is still the footnote's text."""
    assert tokens("Body.\n\n[^1]: First note.\n[^2]: Second note.") == [
        "Body", ".", "First", "note", ".", "Second", "note", ".",
    ]  # fmt: skip


def test_footnote_definitions_are_kept_when_only_some_are_referenced() -> None:
    output = "Body.[^1]\n\n[^1]: First note.\n[^2]: Second note."
    assert tokens(output) == ["Body", ".", "First", "note", ".", "Second", "note", "."]


def test_footnote_definitions_sharing_a_label_are_all_kept() -> None:
    output = "Body.[^1]\n\n[^1]: One.\n\n[^1]: Two."
    assert tokens(output) == ["Body", ".", "One", ".", "Two", "."]


def test_multi_paragraph_footnote_definitions_are_kept_whole() -> None:
    output = "Body.\n\n[^n]: First paragraph.\n\n    Second paragraph.\n"
    assert tokens(output) == ["Body", ".", "First", "paragraph", ".", "Second", "paragraph", "."]


def test_a_leading_byte_order_mark_is_not_content() -> None:
    bom = "\ufeff"
    assert tokens(bom + "# Title\n\ntext") == ["Title", "text"]
    assert parse_markdown(bom + "# Title").find("h1") is not None
    # Elsewhere it is a default-ignorable code point, which normalization removes
    # (ADR 0022 A8); before policy 0.2 it stayed in the token.
    assert tokens("a" + bom + "b") == ["ab"]


# ---------------------------------------------------------------------------
# What a browser does not show is not visible
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "hidden",
    [
        "<div hidden>secret words</div>",
        '<p hidden="hidden">secret words</p>',
        "<noscript>secret words</noscript>",
        "<iframe>secret words</iframe>",
        "<canvas>secret words</canvas>",
        "<datalist><option>secret words</option></datalist>",
        "<dialog>secret words</dialog>",
        "<template>secret words</template>",
        "<span hidden>secret words</span>",
        '<span hidden="until-found">secret words</span>',
        "<div><video>secret words</video></div>",
        "<div><audio controls>secret words</audio></div>",
        '<div><object data="figure.svg">secret words</object></div>',
        "<ruby><rp>(secret words)</rp></ruby>",
        "<details><summary></summary>secret words</details>",
        # Widgets that draw a gauge or a bar instead of their content (WHATWG 15.5).
        '<p><meter value="0.4">secret words</meter></p>',
        '<p><progress value="4" max="10">secret words</progress></p>',
    ],
)
def test_content_a_browser_hides_is_not_text(hidden: str) -> None:
    assert tokens(f"shown\n\n{hidden}\n\nalso shown") == ["shown", "also", "shown"]


def test_an_open_dialog_is_shown() -> None:
    assert tokens("<dialog open>visible words</dialog>") == ["visible", "words"]


@pytest.mark.parametrize(
    "document",
    [
        "<frameset>",
        "<html><frameset>",
        "<head><title>T</title></head><frameset></frameset>",
        "<frameset>\n\nHallo Welt\n",
    ],
)
def test_a_frameset_document_shows_no_text_and_does_not_crash(document: str) -> None:
    assert tokens(document) == []


# ---------------------------------------------------------------------------
# Marker shape comes from markup and text, never from a class attribute
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("markup", "expected"),
    [
        (
            '<sup class="footnote-ref">free made-up text</sup>',
            ["wordfree", "made", "-", "up", "text"],
        ),
        ('<a class="footnote-backref" href="#x">more free text</a>', ["wordmore", "free", "text"]),
        ('<a class="footnote-backref" href="https://example.org">1</a>', ["word1"]),
        ('<span class="footnote-ref">1</span>', ["word1"]),
    ],
)
def test_a_class_attribute_does_not_make_text_a_marker(markup: str, expected: list[str]) -> None:
    candidate = project_markdown(f"word{markup}")
    assert list(candidate.text_tokens) == expected
    assert candidate.marker_tokens == ()


@pytest.mark.parametrize(
    "marker",
    [
        "1", "12", "[1]", "(1)", "[1:1]", "*", "**", "a", "B", "iv", "XII", "[a]", "(iv)",
        # Several footnotes referred to at one place.
        "1,2", "1, 2", "1-3", "1\u20133", "[1,2]", "a;b", "*,\u2020", "\u00b9", "\u00b9\u00b2",
    ],
)  # fmt: skip
def test_marker_texts(marker: str) -> None:
    for markup in (f"<sup>{marker}</sup>", f'<a href="#fn">{marker}</a>'):
        candidate = project_markdown(f"word{markup}")
        assert list(candidate.text_tokens) == ["word"], markup


@pytest.mark.parametrize(
    "text",
    ["1234", "st", "nd", "TM", "n+1", "1.", "note", "ab", "1.2", "1,", "1,,2", "1 2", "1/2"],
)
def test_texts_that_are_not_markers(text: str) -> None:
    candidate = project_markdown(f"word<sup>{text}</sup>")
    assert candidate.marker_tokens == ()


def test_a_repeated_markdown_reference_is_a_marker_each_time() -> None:
    candidate = project_markdown("First[^1] and again[^1].\n\n[^1]: Note.")
    assert list(candidate.text_tokens) == ["First", "and", "again", ".", "Note", "."]


def test_a_long_superscript_is_not_scanned_as_a_marker() -> None:
    long_text = "x" * 200_000
    candidate = project_markdown(f"word<sup>{long_text}</sup>")
    assert candidate.marker_tokens == ()
    assert list(candidate.text_tokens) == ["word" + long_text]


def test_a_footnote_definition_at_the_nesting_limit_is_refused() -> None:
    """Its content would be parsed one level past the limit and dropped."""
    output = "x[^1]\n\n" + ">" * 199 + " [^1]: secret words here\n"
    with pytest.raises(ProjectionError):
        tokens(output)
    shallow = "x[^1]\n\n" + ">" * 20 + " [^1]: secret words here\n"
    assert tokens(shallow) == ["x", "secret", "words", "here"]


# ---------------------------------------------------------------------------
# Superscript digits are the plain-text way of writing a marker
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("markdown", "text", "markers"),
    [
        ("Aufbau\u00b9", ["Aufbau"], ["\u00b9"]),
        ("Aufbau \u00b9 und", ["Aufbau", "und"], ["\u00b9"]),
        ("Wert\u00b9\u00b2.", ["Wert", "."], ["\u00b9\u00b2"]),
        ("Wert\u207d\u00b3\u207e", ["Wert"], ["\u207d", "\u00b3", "\u207e"]),
        ("10 m\u00b2 Fl\u00e4che", ["10", "m", "Fl\u00e4che"], ["\u00b2"]),
        ("a\u2074b", ["ab"], ["\u2074"]),
    ],
)
def test_runs_of_superscript_digits_are_marker_shaped(
    markdown: str, text: list[str], markers: list[str]
) -> None:
    candidate = project_markdown(markdown)
    assert list(candidate.text_tokens) == text
    assert list(candidate.marker_tokens) == markers


def test_a_superscript_digit_kept_in_place_is_part_of_its_word() -> None:
    """Marker-shaped is not "is a marker": the reading that keeps it is "m" + superscript two."""
    (piece,) = project_markdown("m\u00b2").text
    assert piece.read([True]) == (("m\u00b2",), ())
    assert piece.read([False]) == (("m",), (("\u00b2",),))


def test_ordinary_digits_are_never_guessed_to_be_markers() -> None:
    candidate = project_markdown("Aufbau1 und Aufbau[2] und x^3^")
    assert candidate.marker_tokens == ()


# ---------------------------------------------------------------------------
# More of what a browser does not show
# ---------------------------------------------------------------------------


def test_noscript_content_is_not_shown_wherever_it_stands() -> None:
    """Parsed as a browser with scripting does: the content is text nobody sees,
    so a heading written inside cannot escape into the document."""
    body = parse_markdown("<p>davor <noscript><h2>Geheim</h2></noscript> danach</p>")
    assert body.find(".//h2") is None
    assert tokens("<p>davor <noscript><h2>Geheim</h2></noscript> danach</p>") == [
        "davor",
        "danach",
    ]
    assert tokens("<table><noscript><tr><td>x</td></tr></noscript><tr><td>y</td></tr></table>") == [
        "y"
    ]


def test_a_collapsed_details_element_shows_only_its_summary() -> None:
    collapsed = "<details>lose<summary>Mehr</summary><p>versteckt</p><h2>auch</h2></details>"
    assert tokens(collapsed) == ["Mehr"]
    assert project_markdown(collapsed).headings == ()
    opened = "<details open><summary>Mehr</summary><p>sichtbar</p></details>"
    assert tokens(opened) == ["Mehr", "sichtbar"]


def test_a_superscript_over_much_empty_markup_is_not_scanned_whole() -> None:
    """The scan for a marker stops after a few nodes, so nesting cannot multiply it."""
    filler = "<i></i>" * 20_000
    nested = "<sup>" * 300 + filler + "</sup>" * 300
    started = time.perf_counter()
    assert tokens(f"Kapitel{nested}") == ["Kapitel"]
    assert time.perf_counter() - started < 5.0
