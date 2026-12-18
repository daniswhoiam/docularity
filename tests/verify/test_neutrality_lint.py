"""The neutrality lint of V12, function by function, on small directories written here.

The last test lints the core of this checkout against the adapters of this
checkout: it is what keeps the repository neutral from now on.

Every name used here is invented; none is the name of a real engine.
"""

from __future__ import annotations

import ast
import os
import textwrap
import threading
from collections.abc import Callable
from pathlib import Path

import pytest

from docularity.verify.neutrality import (
    COMPARISON,
    LOOKUP,
    MATCH,
    Branch,
    NameSearch,
    Place,
    Spelling,
    branches,
    lint_core,
    read_adapter_names,
    search_key,
    words,
)
from support.factories import write_adapter

SENTINEL = "SENTINEL-1c2d3e4f5a6b"

#: An invented engine whose display name has two words.
OWL = search_key("Paper Owl")

CHECKOUT = Path(__file__).resolve().parents[2]

needs_permissions = pytest.mark.skipif(
    os.geteuid() == 0, reason="permission bits do not stop root from reading"
)


def write(root: Path, relative: str, content: str | bytes) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def places(root: Path, *names: str) -> list[str]:
    return [place.where for place in lint_core(root, [search_key(name) for name in names]).names]


# ---------------------------------------------------------------------------
# Words and names
# ---------------------------------------------------------------------------


def test_text_is_cut_into_lowercased_words_at_every_other_character_and_at_camel_case() -> None:
    assert words("PaperOwl paper_owl paper-owl PAPEROWL Paper Owl") == [
        "paper",
        "owl",
        "paper",
        "owl",
        "paper",
        "owl",
        "paperowl",
        "paper",
        "owl",
    ]


def test_digits_do_not_cut_a_run() -> None:
    """A letter followed by a digit is not a cut, and neither is a digit followed by a letter."""
    assert words("v12Check abc123 a1B 2Fast") == ["v12check", "abc123", "a1b", "2fast"]


def test_a_run_of_capitals_is_cut_before_the_capitalized_word_it_runs_into() -> None:
    """``OWLServer`` is OWL and Server. All capitals with nothing to tell words apart stay one."""
    assert words("OWLServer PAPEROwlConfig XMLHttpRequest OWLSERVER aB ABc AB") == [
        "owl",
        "server",
        "paper",
        "owl",
        "config",
        "xml",
        "http",
        "request",
        "owlserver",
        "a",
        "b",
        "a",
        "bc",
        "ab",
    ]


def test_words_are_letters_and_digits_of_any_script() -> None:
    assert words("Grüße, straßeNummer 東京") == ["grüße", "straße", "nummer", "東京"]


def test_a_name_is_searched_as_its_words_squeezed_together() -> None:
    assert search_key("Paper Owl") == "paperowl"
    assert search_key("paper-owl") == "paperowl"
    assert search_key("PaperOwl Converter 2") == "paperowlconverter2"
    assert search_key("--- / ---") == ""


@pytest.mark.parametrize(
    "spelling",
    [
        "PaperOwl",
        "paperOwl",
        "paperowl",
        "PAPEROWL",
        "paper_owl",
        "PAPER_OWL",
        "paper-owl",
        "Paper Owl",
        "paper owl",
        "paper.owl",
        "paper/owl",
        "x = PaperOwl()",
        "use_paper_owl_here",
        "see (paper owl).",
        "PaperOwlAdapter",
        "PAPEROwlAdapter",
        "PaperOWLAdapter",
        '"paper-owl": 1,',
    ],
)
def test_every_way_of_writing_a_name_is_found(tmp_path: Path, spelling: str) -> None:
    write(tmp_path, "notes.txt", f"before\n{spelling}\nafter\n")
    assert places(tmp_path, "Paper Owl") == ["notes.txt:2"]


@pytest.mark.parametrize(
    "near_miss",
    [
        "paperowls",
        "PaperOwls",
        "Paperowlish",
        "newspaperowl",
        "newspaper owl",
        "paper2owl",
        "paperX owl",
        "paper the owl",
        "owl paper",
        "paper",
        "owl",
        "paper\nowl",
    ],
)
def test_a_longer_word_or_words_that_are_not_consecutive_are_not_the_name(
    tmp_path: Path, near_miss: str
) -> None:
    write(tmp_path, "notes.txt", f"{near_miss}\n")
    assert places(tmp_path, "Paper Owl") == []


def test_names_from_name_and_engine_with_several_words_are_both_found(tmp_path: Path) -> None:
    """``paper-owl`` and ``Paper Owl Converter``: the longer name starts with the shorter."""
    write(tmp_path, "a.py", "value = PaperOwlConverter()\nother = paper_owl\n")
    found = lint_core(tmp_path, [search_key("paper-owl"), search_key("Paper Owl Converter")])
    assert [(place.where, place.what) for place in found.names] == [
        ("a.py:1", "paperowl"),
        ("a.py:1", "paperowlconverter"),
        ("a.py:2", "paperowl"),
    ]


def test_one_line_is_reported_once_per_name() -> None:
    search = NameSearch(["owl", "paperowl"])
    assert search.find("PaperOwl, paper owl and an owl") == ["owl", "paperowl"]
    assert search.find("nothing here") == []


def test_an_empty_key_is_never_searched() -> None:
    assert NameSearch(["", "owl"]).keys == frozenset({"owl"})


def test_a_name_is_found_in_comments_docstrings_strings_identifiers_and_data(
    tmp_path: Path,
) -> None:
    write(
        tmp_path,
        "pkg/module.py",
        textwrap.dedent(
            '''\
            """Rounds numbers the way PaperOwl does."""

            # a workaround for paper owl
            LABEL = "paper-owl"
            paper_owl_mode = True
            '''
        ),
    )
    write(tmp_path, "pkg/data/defaults.json", '{\n  "preferred": "Paper Owl"\n}\n')
    assert places(tmp_path, "Paper Owl") == [
        "pkg/data/defaults.json:2",
        "pkg/module.py:1",
        "pkg/module.py:3",
        "pkg/module.py:4",
        "pkg/module.py:5",
    ]


def test_a_name_in_the_path_of_a_file_is_found(tmp_path: Path) -> None:
    write(tmp_path, "paper_owl/support.py", "value = 1\n")
    write(tmp_path, "PaperOwlQuirks.txt", "nothing\n")
    assert places(tmp_path, "Paper Owl") == [
        "PaperOwlQuirks.txt (in its path)",
        "paper_owl/support.py (in its path)",
    ]


def test_a_place_never_holds_the_content_of_the_line(tmp_path: Path) -> None:
    write(tmp_path, "notes.txt", f"{SENTINEL} PaperOwl {SENTINEL}\n")
    (place,) = lint_core(tmp_path, [OWL]).names
    assert place == Place("notes.txt", 1, OWL)
    assert SENTINEL not in place.where


def test_files_lines_and_modules_are_counted(tmp_path: Path) -> None:
    write(tmp_path, "a.py", "first = 1\nsecond = 2\n")
    write(tmp_path, "b.txt", "one\r\ntwo\rthree")
    write(tmp_path, "c/py.typed", "")
    found = lint_core(tmp_path, [OWL])
    assert (found.files, found.lines, found.modules) == (3, 5, 1)


def test_the_same_directory_gives_the_same_result_in_order(tmp_path: Path) -> None:
    for name in ("zeta.py", "alpha/beta.py", "alpha/aleph.txt", "mid.txt"):
        write(tmp_path, name, 'paper_owl = 1\nif engine == "x":\n    pass\n')
    first = lint_core(tmp_path, [OWL])
    assert first == lint_core(tmp_path, [OWL])
    assert [place.path for place in first.names] == [
        "alpha/aleph.txt",
        "alpha/beta.py",
        "mid.txt",
        "zeta.py",
    ]
    assert first.branches == sorted(first.branches)
    assert len(first.branches) == 2


# ---------------------------------------------------------------------------
# Rule 2: branches on which engine or adapter something is
# ---------------------------------------------------------------------------


def found(source: str) -> list[Branch]:
    return branches(ast.parse(textwrap.dedent(source)))


COMPARISONS = {
    "equals": 'if engine == "lark": pass',
    "reversed": 'if "lark" == engine: pass',
    "not-equal": 'if adapter != "lark": pass',
    "is": 'if image is "lark": pass',
    "is-not": 'if image is not "lark": pass',
    "ordering": 'if engine < "lark": pass',
    "in-tuple": 'if engine in ("lark", "wren"): pass',
    "in-list": 'if engine in ["lark"]: pass',
    "in-set": 'if engine in {"lark"}: pass',
    "not-in-dict": 'if engine not in {"lark": 1}: pass',
    "in-a-dict-call": "if engine in dict(lark=1): pass",
    "substring": 'if "lark" in engine: pass',
    "in-a-string": 'if engine in "lark wren": pass',
    "chained": 'if first <= engine == "lark": pass',
    "attribute": 'if spec.engine == "lark": pass',
    "adapter-attribute": 'if entry.adapter == "lark": pass',
    "image-attribute": 'if self.image == "lark": pass',
    "suffix": 'if default_engine == "lark": pass',
    "upper-case": 'if ENGINE == "lark": pass',
    "engine-name": 'if engine_name == "lark": pass',
    "adapter-name": 'if adapter_name == "lark": pass',
    "image-suffix": 'if base_image == "lark": pass',
    "name-of-an-adapter": 'if adapter.name == "lark": pass',
    "name-of-a-nested-engine": 'if result.engine.name == "lark": pass',
    "string-key": 'if record["engine"] == "lark": pass',
    "get-with-a-key": 'if labels.get("run.engine") == "lark": pass',
    "getattr": 'if getattr(spec, "adapter") == "lark": pass',
    "method": 'if engine.lower() == "lark": pass',
    "split-and-index": 'if image.split("@")[0] == "lark": pass',
    "slice": 'if engine[:4] == "lark": pass',
    "negative-index": 'if engine[-1] == "k": pass',
    "str-call": 'if str(adapter) == "lark": pass',
    "tuple": 'if (adapter, config) == ("lark", "default"): pass',
    "startswith": 'if engine.startswith("la"): pass',
    "endswith-a-tuple": 'if adapter.endswith(("rk", "en")): pass',
    "dunder-eq": 'if "lark".__eq__(engine): pass',
    "dunder-contains": 'if ("lark",).__contains__(engine): pass',
    "bytes": 'if engine == b"lark": pass',
    "f-string-without-placeholder": 'if engine == f"lark": pass',
    "concatenation": 'if engine == "la" + "rk": pass',
    "repetition": 'if engine == "la" * 2: pass',
    "bound-name": 'SPECIAL = "lark"\nif engine == SPECIAL: pass',
    "bound-annotated": 'SPECIAL: Final = ("lark", "wren")\nif engine in SPECIAL: pass',
    "bound-frozenset": 'SPECIAL = frozenset({"lark"})\nif engine in SPECIAL: pass',
    "bound-through-names": 'FIRST = "lark"\nBOTH = (FIRST,)\nif engine in BOTH: pass',
    "a-baseline-name-written-as-a-literal": 'if adapter == "empty": pass',
    "assert": 'assert engine != "lark"',
    "comprehension": 'chosen = [item for item in items if item.engine == "lark"]',
    "lambda": 'pick = lambda adapter: adapter == "lark"',
    "conditional-expression": 'value = 1 if engine == "lark" else 2',
    # Identities in the plural, and collections of identities.
    "plural": 'if "lark" in engines: pass',
    "plural-attribute": 'if "lark" in spec.adapters: pass',
    "plural-names": 'if "lark" in adapter_names: pass',
    "list-comprehension": 'if "lark" in [spec.adapter for spec in specs]: pass',
    "set-comprehension": 'if "lark" in {spec.engine for spec in specs}: pass',
    "dict-comprehension-keys": 'if "lark" in {spec.engine: spec for spec in specs}: pass',
    "sorted-identities": 'if "lark" in sorted(engines): pass',
    "keys-of-identities": 'if "lark" in by_engine.keys(): pass',
    "or-expression": 'if (engine or default) == "lark": pass',
    "conditional-identity": 'if (engine if flag else adapter) == "lark": pass',
    "walrus-identity": 'if (chosen := engine) == "lark": pass',
    # Literals computed from literals only.
    "method-of-a-literal": 'if engine == "LARK".lower(): pass',
    "casefold-on-both-sides": 'if engine.casefold() == "Lark".casefold(): pass',
    "join-of-literals": 'if engine == "".join(("la", "rk")): pass',
    "format-of-literals": 'if engine == "{}rk".format("la"): pass',
    "decoded-bytes": 'if engine == b"lark".decode(): pass',
    "str-of-a-literal": 'if engine == str("lark"): pass',
    "conditional-literal": 'if engine == ("lark" if flag else "wren"): pass',
    "walrus-literal": 'if engine == (chosen := "lark"): pass',
    "starred-literals": 'if engine in {*("lark", "wren")}: pass',
    "keys-of-a-literal-mapping": 'if engine in {"lark": 1}.keys(): pass',
    "f-string-of-bound-literals": 'FIRST = "la"\nif engine == f"{FIRST}rk": pass',
    "a-baseline-constant-made-into-another-string": (
        'EMPTY = "empty"\nSPECIAL = EMPTY + "-lark"\nif engine == SPECIAL: pass'
    ),
    "a-baseline-name-made-into-another-string": (
        'SPECIAL = "empty" + "-lark"\nif engine == SPECIAL: pass'
    ),
    "a-baseline-constant-changed-by-a-method": 'EMPTY = "empty"\nif adapter == EMPTY.title(): pass',
    "two-baseline-constants-joined": (
        'EMPTY = "empty"\nRAW_TEXT = "raw-text"\nif adapter == EMPTY + RAW_TEXT: pass'
    ),
    "a-display-with-something-computed": 'if engine in ("lark", other): pass',
    "an-operator-with-a-negative-number": 'if engine == "lark" * -1: pass',
    "the-baseline-constants-and-one-more": (
        'EMPTY = "empty"\nBASELINES = (EMPTY,)\nKNOWN = BASELINES + ("lark",)\n'
        "if adapter in KNOWN: pass"
    ),
    # More ways of binding a name.
    "bound-by-unpacking": 'FIRST, SECOND = "lark", "wren"\nif engine == SECOND: pass',
    "bound-by-augmented-assignment": (
        'SPECIAL = ()\nSPECIAL += ("lark",)\nif engine in SPECIAL: pass'
    ),
    "bound-in-a-block": (
        'try:\n    SPECIAL = "lark"\nexcept ImportError:\n    pass\nif engine == SPECIAL: pass'
    ),
    "bound-in-the-function": (
        'def pick(engine):\n    special = ("lark", "wren")\n    return engine in special'
    ),
    "bound-in-an-enclosing-function": (
        'def outer():\n    special = "lark"\n'
        "    def inner(engine):\n        return engine == special"
    ),
    "bound-in-the-class-body": 'class Rules:\n    SPECIAL = "lark"\n    chosen = engine == SPECIAL',
    "a-parameter-default": 'def pick(engine, special="lark"):\n    return engine == special',
    "a-loop-over-literals": 'for special in ("lark", "wren"):\n    if engine == special: pass',
    "a-comprehension-over-literals": 'hits = [engine == name for name in ("lark", "wren")]',
    "bound-through-itself": (
        'SPECIAL = ("lark",)\nSPECIAL = SPECIAL + ("wren",)\nif engine in SPECIAL: pass'
    ),
    # Comparing through methods and functions.
    "find": 'if engine.find("la") >= 0: pass',
    "rfind": 'if adapter.rfind("rk") > 0: pass',
    "index-of-an-identity-among-literals": 'position = ("lark", "wren").index(adapter)',
    "count": 'if engines.count("lark"): pass',
    "re-match": 'import re\nif re.match("la", engine): pass',
    "re-search": 'import re\nif re.search(r"l.rk", spec.engine): pass',
    "re-fullmatch": 'import re\nif re.fullmatch("lark", adapter): pass',
    "a-compiled-pattern": 'import re\nPATTERN = re.compile("la")\nif PATTERN.match(engine): pass',
    "fnmatch": 'import fnmatch\nif fnmatch.fnmatch(adapter, "la*"): pass',
    "fnmatch-by-name": 'from fnmatch import fnmatch\nif fnmatch(adapter, "la*"): pass',
    "operator-eq": 'import operator\nif operator.eq(engine, "lark"): pass',
    "operator-contains": 'import operator\nif operator.contains(("lark",), engine): pass',
}


@pytest.mark.parametrize("source", COMPARISONS.values(), ids=COMPARISONS.keys())
def test_comparing_an_identity_with_a_literal_is_a_branch(source: str) -> None:
    assert {branch.form for branch in found(source)} == {COMPARISON}


MATCHES = {
    "value": 'match engine:\n    case "lark":\n        pass',
    "alternatives": 'match engine:\n    case "lark" | "wren":\n        pass',
    "captured": 'match engine:\n    case ("lark" as chosen):\n        pass',
    "sequence": 'match (adapter, config):\n    case ("lark", _):\n        pass',
    "attribute-subject": 'match spec.engine:\n    case "lark":\n        pass',
    "class-keyword": 'match spec:\n    case Spec(engine="lark"):\n        pass',
    "mapping-key": 'match record:\n    case {"engine": "lark"}:\n        pass',
    "nested": 'match specs:\n    case [Spec(adapter="lark"), *_]:\n        pass',
}


@pytest.mark.parametrize("source", MATCHES.values(), ids=MATCHES.keys())
def test_matching_an_identity_against_a_literal_is_a_branch(source: str) -> None:
    assert found(source) == [Branch(2, MATCH)]


LOOKUPS = {
    "dict-display": 'value = {"lark": 1}[engine]',
    "dict-display-get": 'value = {"lark": 1}.get(engine)',
    "bound-table": 'TABLE = {"lark": 1}\nvalue = TABLE[adapter]',
    "bound-table-get": 'TABLE = {"lark": 1}\nvalue = TABLE.get(adapter, 0)',
    "pop": 'TABLE = {"lark": 1}\nvalue = TABLE.pop(engine)',
    "setdefault": 'TABLE = {"lark": 1}\nvalue = TABLE.setdefault(engine, 2)',
    "dict-call": "value = dict(lark=1)[engine]",
    "tuple-keys": 'TABLE = {("lark", "default"): 1}\nvalue = TABLE[(adapter, config)]',
    "spread": 'BASE = {"lark": 1}\nTABLE = {**BASE}\nvalue = TABLE[engine]',
    "getitem": 'TABLE = {"lark": 1}\nvalue = TABLE.__getitem__(engine)',
    "pairs": 'TABLE = dict([("lark", 1)])\nvalue = TABLE[engine]',
    "fromkeys": 'TABLE = dict.fromkeys(("lark",), 1)\nvalue = TABLE[adapter]',
    "ordered-dict": (
        "import collections\nTABLE = collections.OrderedDict(lark=1)\nvalue = TABLE[engine]"
    ),
    "mapping-proxy": 'TABLE = MappingProxyType({"lark": 1})\nvalue = TABLE[engine]',
    "union": 'TABLE = BASE | {"lark": 1}\nvalue = TABLE.get(engine)',
    "bound-through-itself": ('TABLE = {}\nTABLE = TABLE | {"lark": 1}\nvalue = TABLE[engine]'),
    "a-table-in-the-function": (
        'def pick(engine):\n    table = {"lark": 1}\n    return table[engine]'
    ),
}


@pytest.mark.parametrize("source", LOOKUPS.values(), ids=LOOKUPS.keys())
def test_looking_an_identity_up_among_literal_keys_is_a_branch(source: str) -> None:
    assert {branch.form for branch in found(source)} == {LOOKUP}


NOT_BRANCHES = {
    "two-variables": "if engine == other_engine: pass",
    "an-identity-and-an-attribute": "if adapter == spec.adapter: pass",
    "a-status": 'if status == "ok": pass',
    "a-status-attribute": 'if attempt.status != "timeout": pass',
    "a-status-looked-up-per-engine": 'if status_by_engine[engine] == "ok": pass',
    "a-table-of-metrics": 'METRICS = {"text_f1": 1}\nvalue = METRICS[metric]',
    "a-table-of-metrics-get": 'value = {"text_f1": 1}.get(metric)',
    "a-baseline-constant": 'EMPTY = "empty"\nif adapter == EMPTY: pass',
    "the-baseline-constants": (
        'EMPTY = "empty"\nRAW_TEXT = "raw-text"\nBASELINES = (EMPTY, RAW_TEXT)\n'
        "if adapter in BASELINES: pass"
    ),
    "a-table-of-baselines": 'BOUNDS = {"empty": 0.01}\nvalue = BOUNDS.get(adapter)',
    "an-imported-constant": "from docularity.baselines import EMPTY\nif adapter == EMPTY: pass",
    "none": "if engine is None: pass",
    "a-digest": "if adapter.image_digest is None: pass",
    "an-f-string-with-a-placeholder": 'if engine == f"{prefix}-x": pass',
    "a-partial-literal": 'if engine == prefix + "x": pass',
    "a-docstring": '"""if engine == "lark": pass"""',
    "another-word": 'if "lark" in message: pass',
    "a-method-without-comparison": 'repository = image.split("@", 1)[0]',
    "a-match-on-a-status": 'match status:\n    case "ok":\n        pass',
    "a-match-capturing-an-identity": "match engine:\n    case other:\n        pass",
    "a-lookup-by-identity-in-a-computed-table": "value = pinned.get(engine)",
    "a-loop-over-the-engines": (
        'for engine in spec.engines:\n    if engine.config != "default": pass'
    ),
    "a-method-of-something-computed": "if engine == prefix.lower(): pass",
    "a-format-with-something-computed": 'if engine == "{}-x".format(prefix): pass',
    "a-pattern-that-is-not-a-literal": "import re\nif re.match(pattern, engine): pass",
    "a-model-method-named-dict": 'if adapter in spec.dict(exclude={"x"}): pass',
    "the-baseline-constants-concatenated": (
        'EMPTY = "empty"\nRAW_TEXT = "raw-text"\nBASELINES = (EMPTY,) + (RAW_TEXT,)\n'
        "if adapter in BASELINES: pass"
    ),
    "a-table-of-baselines-by-keyword": "BOUNDS = dict(empty=0.01)\nvalue = BOUNDS.get(adapter)",
    "a-baseline-constant-as-a-default": (
        'EMPTY = "empty"\ndef pick(adapter, kind=EMPTY):\n    return adapter == kind'
    ),
    "a-loop-over-the-baselines": (
        'def pick(adapter):\n    for name in ("empty", "raw-text"):\n'
        "        if adapter == name: pass"
    ),
    "a-parameter-hides-a-module-literal": (
        'label = "lark"\ndef pick(engine, label):\n    return engine == label'
    ),
    "a-loop-variable-hides-a-module-literal": (
        'label = "lark"\ndef pick(engine, labels):\n    for label in labels:\n'
        "        if engine == label: pass"
    ),
    "an-import-hides-a-module-literal": (
        'label = "lark"\ndef pick(engine):\n'
        "    from elsewhere import label\n    return engine == label"
    ),
    "a-with-target-hides-a-module-literal": (
        'label = "lark"\ndef pick(engine):\n'
        "    with opened() as label:\n        return engine == label"
    ),
    "an-exception-hides-a-module-literal": (
        'label = "lark"\ndef pick(engine):\n    try:\n        pass\n'
        "    except Exception as label:\n        return engine == label"
    ),
    "a-comprehension-variable-stays-in-the-comprehension": (
        'def pick(engine, labels):\n    upper = [name.upper() for name in ("a", "b")]\n'
        "    for name in labels:\n        if engine == name: pass"
    ),
    "a-method-does-not-see-the-class-body": (
        'class Rules:\n    label = "lark"\n'
        "    def pick(self, engine):\n        return engine == label"
    ),
    "a-name-bound-to-an-identity-is-not-one": (
        'name = spec.image.split("@", 1)[0]\nif ":" in name.rsplit("/", 1)[-1]: pass'
    ),
}


@pytest.mark.parametrize("source", NOT_BRANCHES.values(), ids=NOT_BRANCHES.keys())
def test_what_is_not_a_branch_on_identity(source: str) -> None:
    assert found(source) == []


def test_names_bound_through_each_other_are_worked_out_once() -> None:
    """Each name doubles the uses of the one before it: following every use would never end."""
    source = "\n".join(
        [
            "LEVEL0 = 0",
            *(f"LEVEL{n} = (LEVEL{n - 1}, LEVEL{n - 1})" for n in range(1, 65)),
            "TABLE0 = {1: 1}",
            *(f"TABLE{n} = {{**TABLE{n - 1}, **TABLE{n - 1}}}" for n in range(1, 65)),
            "if engine == LEVEL64: pass",
            "value = TABLE64[engine]",
            'if engine == "lark": pass',
        ]
    )
    result: list[list[Branch]] = []
    worker = threading.Thread(target=lambda: result.append(found(source)), daemon=True)
    worker.start()
    worker.join(timeout=10)
    assert result == [[Branch(133, COMPARISON)]], "rule 2 did not finish"


def test_a_branch_is_reported_at_its_line() -> None:
    source = """\
        def pick(engine: str) -> int:
            value = 1
            if engine == "lark":
                value = 2
            match engine:
                case "wren":
                    value = 3
            return {"lark": value}[engine]
        """
    assert found(source) == [Branch(3, COMPARISON), Branch(6, MATCH), Branch(8, LOOKUP)]


def test_branches_are_found_only_in_python_modules(tmp_path: Path) -> None:
    write(tmp_path, "notes.txt", 'if engine == "lark": pass\n')
    write(tmp_path, "stub.pyi", 'if engine == "lark": pass\n')
    write(tmp_path, "module.py", '\n\nif engine == "lark": pass\n')
    result = lint_core(tmp_path, [])
    assert [place.where for place in result.branches] == ["module.py:3", "stub.pyi:1"]
    assert {place.what for place in result.branches} == {COMPARISON}


# ---------------------------------------------------------------------------
# Files that cannot be linted
# ---------------------------------------------------------------------------


def unlintable(root: Path) -> dict[str, str]:
    result = lint_core(root, [OWL])
    reasons = {item.path: item.reason for item in result.unlintable}
    assert SENTINEL not in " ".join(reasons.values())
    return reasons


def test_an_undecodable_file_cannot_be_linted(tmp_path: Path) -> None:
    write(tmp_path, "data.bin", b"ok\n" + SENTINEL.encode() + b"\xff\xfe")
    assert unlintable(tmp_path) == {"data.bin": f"not valid UTF-8 (byte {3 + len(SENTINEL)})"}


def test_a_module_that_does_not_parse_cannot_be_linted(tmp_path: Path) -> None:
    write(tmp_path, "broken.py", f"value = 1\ndef broken(: {SENTINEL} €\n")
    result = lint_core(tmp_path, [OWL])
    assert {item.path: item.reason for item in result.unlintable} == {
        "broken.py": "does not parse as Python (line 2)"
    }
    assert (result.files, result.modules) == (1, 0)


@pytest.mark.parametrize("encoding", ["unicode_escape", "raw_unicode_escape", "latin-1"])
def test_a_module_in_another_encoding_than_utf_8_cannot_be_linted(
    tmp_path: Path, encoding: str
) -> None:
    """Python would run other text than the lint read: here a name written in escapes."""
    write(tmp_path, "hidden.py", f"# -*- coding: {encoding} -*-\nLABEL = '\\x50aperOwl'\n")
    result = lint_core(tmp_path, [OWL])
    assert {item.path: item.reason for item in result.unlintable} == {
        "hidden.py": "declares a source encoding other than UTF-8, which the lint does not read"
    }
    assert (result.files, result.modules) == (1, 0)


@pytest.mark.parametrize(
    "start", ["# -*- coding: utf-8 -*-\n", "# vim: set fileencoding=UTF8 :\n", "\ufeff", ""]
)
def test_a_module_in_utf_8_is_linted_however_it_says_so(tmp_path: Path, start: str) -> None:
    write(tmp_path, "module.py", f'{start}if engine == "x": pass\n')
    result = lint_core(tmp_path, [OWL])
    assert (result.modules, result.unlintable, len(result.branches)) == (1, [], 1)


def test_a_module_nested_too_deeply_cannot_be_linted(tmp_path: Path) -> None:
    write(tmp_path, "deep.py", "value = " + " + ".join(["'a'"] * 100_000) + "\n")
    assert unlintable(tmp_path) == {"deep.py": "is nested too deeply to be analysed"}


@pytest.mark.parametrize("name", ["module.pyc", "module.PYC", "module.pyo", "ext.so", "ext.pyd"])
def test_compiled_code_outside_the_cache_cannot_be_linted_even_if_it_is_text(
    tmp_path: Path, name: str
) -> None:
    write(tmp_path, f"pkg/{name}", f"{SENTINEL} PaperOwl\n")
    assert unlintable(tmp_path) == {f"pkg/{name}": "compiled code, which the lint cannot read"}


def test_compiled_caches_are_skipped(tmp_path: Path) -> None:
    write(tmp_path, "module.py", "value = 1\n")
    write(tmp_path, "__pycache__/module.cpython-312.pyc", b"\xcb\r\r\n" + SENTINEL.encode())
    write(tmp_path, "sub/__pycache__/notes.txt", 'PaperOwl\nif engine == "x": pass\n')
    result = lint_core(tmp_path, [OWL])
    assert (result.files, result.names, result.branches, result.unlintable) == (1, [], [], [])


def test_a_fifo_is_not_read(tmp_path: Path) -> None:
    os.mkfifo(tmp_path / "pipe.py")
    assert unlintable(tmp_path) == {"pipe.py": "is not a regular file"}


def test_a_huge_file_is_not_read(tmp_path: Path) -> None:
    with (tmp_path / "huge.txt").open("wb") as handle:
        handle.truncate(1 << 43)
    assert unlintable(tmp_path) == {"huge.txt": "is larger than 4194304 bytes"}


@needs_permissions
def test_an_unreadable_file_cannot_be_linted(tmp_path: Path) -> None:
    secret = write(tmp_path, "secret.py", f"{SENTINEL}\n")
    secret.chmod(0)
    try:
        assert unlintable(tmp_path) == {"secret.py": "cannot be read (Permission denied)"}
    finally:
        secret.chmod(0o644)


@needs_permissions
def test_a_directory_that_cannot_be_listed_cannot_be_linted(tmp_path: Path) -> None:
    closed = tmp_path / "closed"
    write(tmp_path, "closed/module.py", f"{SENTINEL}\n")
    closed.chmod(0)
    try:
        assert unlintable(tmp_path) == {"closed": "cannot be listed (Permission denied)"}
    finally:
        closed.chmod(0o755)


def test_a_link_to_a_directory_is_not_followed(tmp_path: Path) -> None:
    core = tmp_path / "core"
    outside = write(tmp_path, "outside/module.py", 'if engine == "x": pass\n').parent
    write(core, "module.py", "value = 1\n")
    (core / "paper_owl").symlink_to(outside, target_is_directory=True)
    result = lint_core(core, [OWL])
    assert [(item.path, item.reason) for item in result.unlintable] == [
        ("paper_owl", "a symbolic link to a directory, which the lint does not follow")
    ]
    assert [place.where for place in result.names] == ["paper_owl (in its path)"]
    assert result.branches == []


def test_a_link_to_a_file_is_linted_as_that_file(tmp_path: Path) -> None:
    core = tmp_path / "core"
    target = write(tmp_path, "outside/real.py", 'PaperOwl\nif engine == "x": pass\n')
    core.mkdir()
    (core / "alias.py").symlink_to(target)
    result = lint_core(core, [OWL])
    assert [place.where for place in result.names] == ["alias.py:1"]
    assert [place.where for place in result.branches] == ["alias.py:2"]


def test_a_link_to_nothing_cannot_be_linted(tmp_path: Path) -> None:
    (tmp_path / "gone.py").symlink_to(tmp_path / "missing.py")
    assert unlintable(tmp_path) == {
        "gone.py": "cannot be opened: it vanished or is a link to nothing"
    }


def test_a_core_that_is_missing_or_not_a_directory_cannot_be_linted(tmp_path: Path) -> None:
    assert lint_core(tmp_path / "nowhere", [OWL]).root_problem == "it does not exist"
    write(tmp_path, "file.py", "value = 1\n")
    assert lint_core(tmp_path / "file.py", [OWL]).root_problem == "it is not a directory"


@needs_permissions
def test_a_core_that_cannot_be_listed_cannot_be_linted(tmp_path: Path) -> None:
    core = tmp_path / "core"
    write(core, "module.py", "value = 1\n")
    core.chmod(0)
    try:
        assert lint_core(core, [OWL]).root_problem == "cannot be listed (Permission denied)"
    finally:
        core.chmod(0o755)


def test_an_empty_core_has_nothing_in_it(tmp_path: Path) -> None:
    result = lint_core(tmp_path, [OWL])
    assert (result.files, result.root_problem, result.unlintable) == (0, None, [])


# ---------------------------------------------------------------------------
# Names from an adapters directory
# ---------------------------------------------------------------------------


def test_each_adapter_gives_its_name_and_its_engine(tmp_path: Path) -> None:
    write_adapter(tmp_path, "steady")
    write_adapter(tmp_path, "shaky")
    names = read_adapter_names(tmp_path)
    assert (names.adapters, names.problems) == (2, [])
    assert names.spellings == [
        Spelling("shaky", "the adapter description in 'shaky'"),
        Spelling("shaky-engine", "the adapter description in 'shaky'"),
        Spelling("steady", "the adapter description in 'steady'"),
        Spelling("steady-engine", "the adapter description in 'steady'"),
    ]


def test_of_a_baseline_only_what_it_calls_its_engine_is_a_name(tmp_path: Path) -> None:
    """The adapter names ``empty`` and ``raw-text`` are the specification's. What stands in
    the description's ``engine`` field is whatever its author wrote there."""
    for name in ("empty", "raw-text", "steady"):
        write_adapter(tmp_path, name)
    names = read_adapter_names(tmp_path)
    assert (names.adapters, names.problems) == (3, [])
    assert [spelling.text for spelling in names.spellings] == [
        "empty-engine",
        "raw-text-engine",
        "steady",
        "steady-engine",
    ]


def test_a_baseline_description_that_cannot_be_loaded_is_a_problem_and_gives_no_name(
    tmp_path: Path,
) -> None:
    """Its directory name is not linted instead: that name is exempt."""
    write(tmp_path, "empty/adapter.yaml", f"{SENTINEL}: [")
    names = read_adapter_names(tmp_path)
    assert names.spellings == []
    (problem,) = names.problems
    assert "the adapter description in 'empty' cannot be loaded" in problem
    assert "linted instead" not in problem
    assert SENTINEL not in problem


def test_what_is_not_an_adapter_is_ignored(tmp_path: Path) -> None:
    write_adapter(tmp_path, "steady")
    write(tmp_path, "_shared/adapter.yaml", f"{SENTINEL}: [")
    write(tmp_path, ".cache/adapter.yaml", f"{SENTINEL}: [")
    write(tmp_path, "README.md", "PaperOwl\n")
    names = read_adapter_names(tmp_path)
    assert (names.adapters, names.problems) == (1, [])


def test_a_missing_adapters_directory_is_a_problem(tmp_path: Path) -> None:
    names = read_adapter_names(tmp_path / "nowhere")
    assert names.problems == [
        f"cannot list the adapters directory {tmp_path / 'nowhere'}: No such file or directory"
    ]
    assert names.spellings == []


def test_a_file_in_place_of_the_adapters_directory_is_a_problem(tmp_path: Path) -> None:
    write(tmp_path, "adapters", SENTINEL)
    (problem,) = read_adapter_names(tmp_path / "adapters").problems
    assert problem.endswith(": Not a directory")


def test_an_adapters_directory_without_adapters_is_a_problem(tmp_path: Path) -> None:
    write(tmp_path, "README.md", "nothing\n")
    assert read_adapter_names(tmp_path).problems == [
        f"the adapters directory {tmp_path} holds no adapter"
    ]


def _no_description(directory: Path) -> None:
    directory.mkdir(parents=True)


def _description_is_a_directory(directory: Path) -> None:
    (directory / "adapter.yaml").mkdir(parents=True)


def _garbage(directory: Path) -> None:
    write(directory, "adapter.yaml", f"name: [{SENTINEL}\n")


def _undecodable(directory: Path) -> None:
    write(directory, "adapter.yaml", b"name: \xff" + SENTINEL.encode())


def _invalid(directory: Path) -> None:
    write(directory, "adapter.yaml", f"name: steady\nengine: [{SENTINEL}]\n")


def _misnamed(directory: Path) -> None:
    write_adapter(directory.parent, "shaky")
    (directory.parent / "shaky").rename(directory)


def _fifo(directory: Path) -> None:
    directory.mkdir(parents=True)
    os.mkfifo(directory / "adapter.yaml")


def _huge(directory: Path) -> None:
    directory.mkdir(parents=True)
    with (directory / "adapter.yaml").open("wb") as handle:
        handle.truncate(1 << 43)


BROKEN = {
    "no-description": (_no_description, "there is no adapter.yaml"),
    "a-directory": (_description_is_a_directory, "adapter.yaml is not a regular file"),
    "garbage": (_garbage, "adapter.yaml: not valid YAML"),
    "undecodable": (_undecodable, "adapter.yaml: not valid UTF-8"),
    "invalid": (_invalid, "adapter.yaml: engine: Input should be a valid string"),
    "misnamed": (_misnamed, "the name in adapter.yaml is not its directory name"),
    "fifo": (_fifo, "adapter.yaml is not a regular file"),
    "huge": (_huge, "adapter.yaml is larger than 1048576 bytes"),
}


@pytest.mark.parametrize(("damage", "reason"), BROKEN.values(), ids=BROKEN.keys())
def test_a_description_that_cannot_be_loaded_gives_its_directory_name_and_a_problem(
    tmp_path: Path, damage: Callable[[Path], None], reason: str
) -> None:
    damage(tmp_path / "steady")
    names = read_adapter_names(tmp_path)
    (problem,) = names.problems
    assert problem.startswith("the adapter description in 'steady' cannot be loaded (")
    assert reason in problem
    assert problem.endswith("; its directory name is linted instead")
    assert SENTINEL not in problem
    assert names.spellings == [Spelling("steady", "the adapter description in 'steady'")]


# ---------------------------------------------------------------------------
# The real thing
# ---------------------------------------------------------------------------


def test_the_core_of_this_checkout_is_neutral() -> None:
    """The core names no adapter of this checkout and branches on no identity.

    This is what keeps the repository neutral: it runs with every test, on the
    code as it is.
    """
    names = read_adapter_names(CHECKOUT / "adapters")
    assert names.problems == []
    assert names.adapters > 0
    keys = sorted({search_key(spelling.text) for spelling in names.spellings})
    assert all(keys)

    result = lint_core(CHECKOUT / "src" / "docularity", keys)
    assert result.root_problem is None
    assert result.files > 50
    assert result.modules > 50
    assert [item.path for item in result.unlintable] == []
    assert [place.where for place in result.names] == [], "the core names an engine"
    assert [f"{place.where} ({place.what})" for place in result.branches] == [], (
        "the core branches on which engine something is"
    )


def test_the_tests_of_this_checkout_name_no_adapter_of_this_checkout() -> None:
    """Tests use invented engines only. Rule 1 alone: tests branch on fake engines on purpose."""
    names = read_adapter_names(CHECKOUT / "adapters")
    keys = sorted({search_key(spelling.text) for spelling in names.spellings})
    result = lint_core(CHECKOUT / "tests", keys)
    assert result.files > 50
    assert [place.where for place in result.names] == [], "a test names an engine"
