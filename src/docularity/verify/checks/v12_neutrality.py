"""V12, neutrality lint (SPEC 3.8).

    "Neutrality lint: core packages contain no engine names or engine-specific
    branches. Engine names may appear only under adapters/."

SPEC principle 1: "The core never special-cases an engine. [...] No engine name
appears in core code." The check lints the source of the core package that is
running (:meth:`VerifyContext.core`): every file under it, recursively, except
the compiled caches in ``__pycache__`` directories. The machinery is in
:mod:`docularity.verify.neutrality`.

**Which names.** The lint is part of the core, so it cannot carry an engine name
itself. It learns the names from two sources:

1. every adapter description in the adapters directory (one sub-directory per
   adapter, as for the registry): the adapter's ``name`` and its ``engine``
   display name. A description that cannot be loaded contributes its directory
   name instead, and is a finding;
2. every engine of the run's receipt: its ``adapter`` and ``engine``.

The adapter names of the baselines of SPEC 3.7
(:func:`docularity.baselines.is_baseline`) are left out: they are defined by the
specification and used in the core on purpose. What a baseline's description or
receipt entry calls its engine is linted like any other name, so that an
engine cannot be passed off as a baseline to keep its name out of the lint.
A source that cannot be read, or an adapters directory that
holds no adapter, is a finding, and the lint runs with the other source. If
neither yields a name, that is a finding too: nothing to lint against is not a
pass. A name without any letter or digit cannot be searched for and is a
finding.

**Rule 1, names.** The text of every file is cut into words at every character
that is not a letter or digit, and once more wherever a lowercase letter is
followed by an uppercase one and wherever a run of capitals runs into a
capitalized word (``ONEWord`` is two words; a letter followed by a digit is not
a cut); the words are lowercased. A name is cut the same way and squeezed into
one string.
It occurs wherever one word, or several consecutive words of one line, squeezed
together equal it. So a name is found written as ``OneWord``, ``one_word``,
``one-word``, ``ONEWORD`` or ``One Word``, and not inside a longer word that
merely contains it. The path of each file, relative to the core, is searched the
same way.

**Rule 2, branches on identity.** Independently of any name, every Python module
(``.py``, ``.pyi``, ``.pyw``) is parsed; one that does not parse is a finding,
and so is one that declares a source encoding other than UTF-8, because Python
would then run other text than the lint read.

An expression is an *identity*, saying which engine or adapter something is (or
which several are), if it is

- a name or attribute whose identifier, ignoring case, is or ends with
  ``engine``, ``adapter``, ``engine_name``, ``adapter_name`` or ``image``, or
  one of these words with an ``s`` (``engines``);
- the ``name`` attribute of an identity (``adapter.name``);
- a subscript whose key is a string that, ignoring case, is or ends with one of
  those words (``record["engine"]``), or ``x.get(key, ...)`` or
  ``getattr(x, key)`` with such a key;
- an index or a slice of an identity (``engine[:4]``), one of the ``str``
  methods ``lower``, ``upper``, ``casefold``, ``title``, ``capitalize``,
  ``swapcase``, ``strip``, ``lstrip``, ``rstrip``, ``removeprefix``,
  ``removesuffix``, ``replace``, ``split``, ``rsplit``, ``partition`` or
  ``rpartition``, or ``keys``, called on an identity, or ``str``, ``list``,
  ``tuple``, ``set``, ``frozenset``, ``sorted`` or ``reversed`` of one;
- a tuple, list or set display, a comprehension (its element; the key of a
  dict comprehension), a starred, conditional, ``and``/``or`` or assignment
  expression with an identity in it (``(adapter, config)``,
  ``[spec.adapter for spec in specs]``).

An expression is a *literal* if it holds a string literal and nothing it is
made of has to be computed:

- a string or bytes literal;
- an operator or a method call (``"X".lower()``, ``"-".join(("a", "b"))``)
  whose every operand, object and argument is a literal or a constant (a
  number, ``None``, a display of baseline constants), at least one of them a
  literal; an f-string whose every placeholder is one of these. A baseline
  constant that is itself an operand, object or placeholder is made into
  another string, and counts as a literal there;
- a tuple, list or set display, or a conditional expression, with a literal in
  it; ``str``, ``list``, ``tuple``, ``set``, ``frozenset``, ``sorted`` or
  ``reversed`` of a literal; ``re.compile`` of one; a *literal mapping*: a dict
  display with a literal among its keys (a ``**`` entry counts with the keys of
  what it unpacks), a ``dict``, ``OrderedDict`` or ``MappingProxyType`` call
  with a keyword, a literal mapping or literal pairs, ``dict.fromkeys`` of a
  literal, or ``|`` with a literal mapping;
- a name that the module, or the function or class body the expression is in,
  binds to a literal: by assignment (also element by element, ``A, B = "x",
  "y"``, and with ``+=`` or ``:=``), as the default of a parameter, or as the
  variable of a ``for`` loop or comprehension over a literal. A baseline name
  reached through a name, as a whole string, is a constant and not a literal:
  that is how the core uses the constants of :mod:`docularity.baselines`.

A *branch on identity* is

- a comparison, with any operator (``in``, ``not in``, ``is`` and ``is not``
  included), between an identity and a literal in either order; a call of
  ``startswith``, ``endswith``, ``find``, ``rfind``, ``index``, ``rindex``,
  ``count``, ``match``, ``search``, ``fullmatch``, ``__eq__``, ``__ne__`` or
  ``__contains__`` on one of them with the other among its arguments; or a
  call of ``re.match``, ``re.search``, ``re.fullmatch``, ``fnmatch.fnmatch``,
  ``fnmatch.fnmatchcase`` (also imported by name) or ``operator.eq``, ``ne``,
  ``is_``, ``is_not``, ``contains``, ``countOf`` or ``indexOf`` with both among
  its arguments;
- in a ``match`` statement on an identity, a case pattern that matches a value
  against a literal; and in any ``match``, a class-pattern keyword or a
  mapping-pattern key that is an identity word (``Spec(engine="x")``,
  ``{"engine": "x"}``) whose pattern matches a value against a literal;
- a lookup of an identity, by subscript or by ``get``, ``pop``,
  ``setdefault`` or ``__getitem__``, in a literal mapping.

Such a branch is engine-specific whatever the literal says, also for an engine
that has no adapter here. The core compares identities only with each other and
with the baseline constants. Comparing two variables, comparing a status with a
literal, or looking a metric up in a dictionary keyed by literals is not a
branch on identity.

**Files that cannot be linted.** Code that cannot be linted cannot be shown to
be neutral, so each of these is a finding: compiled code outside
``__pycache__`` (``.pyc``, ``.pyo``, ``.pyd``, ``.so``, ``.dylib``, ``.dll``),
a file that is not valid UTF-8, a Python module that does not parse or that
declares another source encoding, a file larger than
:data:`docularity.verify.neutrality.MAX_FILE_BYTES`, anything that is not a
regular file or a link to one (a link to a directory is not followed), and a
directory that cannot be listed. So is a core directory that does not exist,
cannot be listed or holds no file at all.

A finding names the file (relative to the core), the line and the name or the
kind of branch, never the content of the line.

**What the lint cannot see.** It catches the honest mistake and the crude
special case, not a determined author: a name assembled at run time, encoded or
read from somewhere else; a name written with look-alike characters of another
script or width; a name written in capitals and run together with another
word in capitals (``NAMESERVER``, which nothing cuts); an identity held in a
variable of any other name (``label = spec.engine``); a literal bound in
another module or reached as an attribute (``self.SPECIAL``); a comparison made
through a helper function other than those named above; a branch on how an
output looks rather than on which engine wrote it. ``__pycache__`` is skipped,
although Python loads a cached module instead of its source when the timestamp
and size recorded in the cache match the source. The core is linted as it is on
disk when ``verify`` runs. Tests, documentation and the adapters themselves are
not core packages and are not linted. An adapter whose name is an ordinary word
that the core uses produces findings by design: that word is then an engine name
in the core.
"""

from __future__ import annotations

from docularity.baselines import is_baseline
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext
from docularity.verify.model import summarize
from docularity.verify.neutrality import (
    CoreLint,
    Place,
    Spelling,
    lint_core,
    read_adapter_names,
    search_key,
)


def check(context: VerifyContext) -> Outcome:
    outcome = Outcome()
    spellings: list[Spelling] = []

    described = 0
    try:
        adapters_dir = context.adapters()
    except UnavailableError as exc:
        outcome.findings.append(f"cannot read the adapter descriptions: {exc}")
    else:
        found = read_adapter_names(adapters_dir)
        described = found.adapters
        spellings += found.spellings
        outcome.findings += found.problems

    received = 0
    try:
        receipt = context.receipt()
    except UnavailableError as exc:
        outcome.findings.append(f"cannot read the engines of the receipt: {exc}")
    else:
        pairs = sorted({(entry.adapter, entry.engine) for entry in receipt.engines})
        received = len({adapter for adapter, _ in pairs})
        for adapter, engine in pairs:
            origin = f"the receipt's entry for adapter {adapter!r}"
            if not is_baseline(adapter):
                spellings.append(Spelling(adapter, origin))
            spellings.append(Spelling(engine, origin))

    names = _names(spellings, outcome)
    core = context.core()
    lint = lint_core(core, names)
    outcome.checked = (
        f"{lint.files} file(s) of the core with {lint.lines} line(s), {lint.modules} of them "
        f"Python modules, against {len(names)} name(s) from {described} adapter "
        f"description(s) and {received} engine(s) of the receipt"
    )
    _report(core_label=str(core), lint=lint, names=names, outcome=outcome)
    return outcome


def _names(spellings: list[Spelling], outcome: Outcome) -> dict[str, tuple[str, ...]]:
    """Search key -> every spelling of it, sorted; findings for names that cannot be searched."""
    by_key: dict[str, set[str]] = {}
    unsearchable: list[str] = []
    for spelling in spellings:
        key = search_key(spelling.text)
        if key:
            by_key.setdefault(key, set()).add(spelling.text)
        elif spelling.origin not in unsearchable:
            unsearchable.append(spelling.origin)
    outcome.findings += [
        f"{origin} gives a name without any letter or digit, which the lint cannot search for"
        for origin in unsearchable
    ]
    if not by_key:
        outcome.findings.append(
            "there is no engine name to lint the core against: neither the adapters directory "
            "nor the receipt names an adapter that is not a baseline"
        )
    return {key: tuple(sorted(by_key[key])) for key in sorted(by_key)}


def _report(
    *, core_label: str, lint: CoreLint, names: dict[str, tuple[str, ...]], outcome: Outcome
) -> None:
    if lint.root_problem is not None:
        outcome.findings.append(
            f"the core package at {core_label} cannot be linted: {lint.root_problem}"
        )
    elif not lint.files and not lint.unlintable:
        outcome.findings.append(f"the core package at {core_label} holds no file to lint")
    if lint.unlintable:
        outcome.findings.append(
            summarize(
                "file(s) of the core that cannot be linted and so cannot be shown to be neutral",
                [f"{item.path} ({item.reason})" for item in lint.unlintable],
            )
        )
    by_key: dict[str, list[Place]] = {}
    for place in lint.names:
        by_key.setdefault(place.what, []).append(place)
    for key, spellings in names.items():
        if key in by_key:
            label = " / ".join(repr(spelling) for spelling in spellings)
            outcome.findings.append(
                summarize(
                    f"place(s) in the core naming {label}",
                    [place.where for place in by_key[key]],
                )
            )
    if lint.branches:
        outcome.findings.append(
            summarize(
                "place(s) in the core that branch on which engine or adapter something is, "
                "against a string literal",
                [f"{place.where} ({place.what})" for place in lint.branches],
            )
        )
