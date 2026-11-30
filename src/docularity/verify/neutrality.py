"""The neutrality lint behind check V12: names and identity branches in the core.

The rules are stated in :mod:`docularity.verify.checks.v12_neutrality`. This
module holds the machinery:

* :func:`words`, :func:`search_key` and :class:`NameSearch` find a name written
  in any of the usual ways of writing one name (rule 1);
* :func:`branches` finds the places in a Python module that compare, match or
  look up an engine identity against a string literal (rule 2);
* :func:`lint_core` applies both to every file of a directory;
* :func:`read_adapter_names` collects the names the adapters of an adapters
  directory give.

Nothing here knows any engine. The lint is part of the core it lints, so the
names it searches for always come from outside.
"""

from __future__ import annotations

import ast
import codecs
import io
import re
import tokenize
import warnings
from bisect import bisect_left
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache
from itertools import combinations, pairwise
from pathlib import Path, PurePosixPath

from pydantic import ValidationError

from docularity.adapters.contract import ADAPTER_FILENAME, AdapterSpec
from docularity.baselines import is_baseline
from docularity.jsonl import FileReadError, read_regular_file, validation_problem
from docularity.yamlio import MAX_YAML_BYTES, YamlError, parse_yaml

#: The largest file of the core that is linted. The largest module is a few
#: dozen kilobytes; a file beyond this bound is not read, and that is a finding.
MAX_FILE_BYTES = 4 * 1024 * 1024

#: Directories of compiled caches. They hold what Python compiled from the source
#: next to them and are skipped.
CACHE_DIRECTORY = "__pycache__"

#: Suffixes of compiled code, which the lint cannot read wherever it lies.
COMPILED_SUFFIXES = frozenset({".pyc", ".pyo", ".pyd", ".so", ".dylib", ".dll"})

#: Suffixes of Python source, which rule 2 parses.
PYTHON_SUFFIXES = frozenset({".py", ".pyi", ".pyw"})

#: The encoding rule 1 reads, as :func:`codecs.lookup` names it.
_UTF_8 = frozenset({"utf-8", "utf-8-sig"})

#: Files whose analysis is remembered (see :func:`_names_in_text`). The core has
#: about a hundred.
_MEMO_SIZE = 1024

#: An identifier that is, or ends with, one of these or its plural (ignoring
#: case) says which engine or adapter something is, or which several are.
IDENTITY_WORDS = ("engine", "adapter", "engine_name", "adapter_name", "image")

_IDENTITY_ENDINGS = (*IDENTITY_WORDS, *(f"{word}s" for word in IDENTITY_WORDS))

#: Methods of ``str`` whose result is still the text they were called on, changed.
_STRING_METHODS = frozenset(
    {
        "capitalize",
        "casefold",
        "lower",
        "lstrip",
        "partition",
        "removeprefix",
        "removesuffix",
        "replace",
        "rpartition",
        "rsplit",
        "rstrip",
        "split",
        "strip",
        "swapcase",
        "title",
        "upper",
    }
)

#: Calls whose result holds what their one argument holds.
_SAME_ELEMENTS = frozenset({"frozenset", "list", "reversed", "set", "sorted", "str", "tuple"})

#: Methods that compare the object they are called on with an argument, or
#: look for one in the other.
_PREDICATES = frozenset(
    {
        "__contains__",
        "__eq__",
        "__ne__",
        "count",
        "endswith",
        "find",
        "fullmatch",
        "index",
        "match",
        "rfind",
        "rindex",
        "search",
        "startswith",
    }
)

#: Functions of the standard library that compare or match their arguments, by module.
_COMPARING_FUNCTIONS: dict[str, frozenset[str]] = {
    "fnmatch": frozenset({"fnmatch", "fnmatchcase"}),
    "operator": frozenset({"contains", "countOf", "eq", "indexOf", "is_", "is_not", "ne"}),
    "re": frozenset({"fullmatch", "match", "search"}),
}

#: The same functions where they are usually imported by name.
_COMPARING_NAMES = frozenset({"fnmatch", "fnmatchcase"})

#: Methods that look their first argument up in a mapping.
_LOOKUPS = frozenset({"__getitem__", "get", "pop", "setdefault"})

#: Calls that build a mapping from their arguments.
_MAPPINGS = frozenset({"MappingProxyType", "OrderedDict", "dict"})

#: Nodes whose names are a scope of their own.
_NEW_SCOPES = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.Lambda,
    ast.ClassDef,
    ast.ListComp,
    ast.SetComp,
    ast.GeneratorExp,
    ast.DictComp,
)

_RUN = re.compile(r"[^\W_]+")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")

COMPARISON = "comparison"
MATCH = "match pattern"
LOOKUP = "lookup"

# --------------------------------------------------------------------------
# Rule 1: names
# --------------------------------------------------------------------------


def words(text: str) -> list[str]:
    """The words of ``text``, lowercased.

    A word is a run of letters and digits, cut once more at the two places
    where names written in capitals join other words: where a lowercase letter
    is followed by an uppercase one (``oneWord``), and where a run of capitals
    ends in the first letter of a capitalized word (``ONEWord`` is ``one`` and
    ``word``). A letter followed by a digit is not a cut, so a version-like
    word stays whole.
    """
    found: list[str] = []
    for run in _RUN.findall(text):
        if run.islower() or run.isupper() or run.isdecimal():
            found.append(run.lower())
            continue
        start = 0
        for index in range(1, len(run)):
            after_lowercase = run[index - 1].islower() and run[index].isupper()
            before_capitalized = (
                run[index - 1].isupper()
                and run[index].isupper()
                and index + 1 < len(run)
                and run[index + 1].islower()
            )
            if after_lowercase or before_capitalized:
                found.append(run[start:index].lower())
                start = index
        found.append(run[start:].lower())
    return found


def search_key(name: str) -> str:
    """What a name is searched as: its words squeezed into one string; empty if it has none."""
    return "".join(words(name))


class NameSearch:
    """Finds names, given as search keys, in lines of text.

    A key occurs in a line wherever one of its words, or several consecutive
    words of the line squeezed together, equal it. A longer word that merely
    contains a key is not an occurrence.
    """

    def __init__(self, keys: Iterable[str]) -> None:
        self._keys = frozenset(key for key in keys if key)
        self._ordered = sorted(self._keys)
        self._initials = frozenset(key[0] for key in self._keys)

    @property
    def keys(self) -> frozenset[str]:
        return self._keys

    def find(self, line: str) -> list[str]:
        """The keys that occur in ``line``, sorted."""
        cut = words(line)
        found: set[str] = set()
        for start, first in enumerate(cut):
            if first[0] not in self._initials:
                continue
            candidate = ""
            for index in range(start, len(cut)):
                candidate += cut[index]
                if candidate in self._keys:
                    found.add(candidate)
                if not self._starts_a_key(candidate):
                    break
        return sorted(found)

    def _starts_a_key(self, candidate: str) -> bool:
        """Whether some key begins with ``candidate``: the keys that do sort right after it."""
        index = bisect_left(self._ordered, candidate)
        return index < len(self._ordered) and self._ordered[index].startswith(candidate)


# --------------------------------------------------------------------------
# Rule 2: branches on identity
# --------------------------------------------------------------------------


@dataclass(frozen=True, order=True)
class Branch:
    line: int
    form: str
    """:data:`COMPARISON`, :data:`MATCH` or :data:`LOOKUP`."""


def names_identity(identifier: str) -> bool:
    """Whether an identifier, or a string key, says which engine or adapter something is.

    The plural (``engines``) says which several are.
    """
    return identifier.lower().endswith(_IDENTITY_ENDINGS)


def _identity_key(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and names_identity(node.value)
    )


def _position(node: ast.expr) -> bool:
    """An index or a slice: the subscript is part of what it is taken from."""
    match node:
        case ast.Slice():
            return True
        case ast.Constant(value=int()):
            return True
        case ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=int())):
            return True
        case _:
            return False


def _builds_mapping(function: ast.expr) -> bool:
    """``dict``, ``OrderedDict`` or ``MappingProxyType``, by name or from their module."""
    match function:
        case (
            ast.Name(id=name)
            | ast.Attribute(value=ast.Name(id="builtins" | "collections" | "types"), attr=name)
        ):
            return name in _MAPPINGS
        case _:
            return False


def _comparing(function: ast.expr) -> bool:
    """A function of the standard library that compares or matches its arguments."""
    match function:
        case ast.Attribute(value=ast.Name(id=module), attr=name):
            return name in _COMPARING_FUNCTIONS.get(module, frozenset())
        case ast.Name(id=name):
            return name in _COMPARING_NAMES
        case _:
            return False


def denotes_identity(node: ast.expr) -> bool:
    """Whether ``node`` says which engine or adapter something is (rule 2, "identity")."""
    match node:
        case ast.Name(id=identifier) | ast.Attribute(attr=identifier) if names_identity(identifier):
            return True
        case ast.Attribute(value=inner, attr="name"):
            return denotes_identity(inner)
        case ast.Subscript(value=inner, slice=key):
            return _identity_key(key) or (_position(key) and denotes_identity(inner))
        case ast.Call(func=ast.Attribute(attr="get"), args=[key, *_]) if _identity_key(key):
            return True
        case ast.Call(func=ast.Name(id="getattr"), args=[_, key, *_]):
            return _identity_key(key)
        case ast.Call(func=ast.Attribute(value=inner, attr=method)) if (
            method in _STRING_METHODS or method == "keys"
        ):
            return denotes_identity(inner)
        case ast.Call(func=ast.Name(id=function), args=[inner]) if function in _SAME_ELEMENTS:
            return denotes_identity(inner)
        case ast.Tuple(elts=elements) | ast.List(elts=elements) | ast.Set(elts=elements):
            return any(denotes_identity(element) for element in elements)
        case ast.BoolOp(values=elements):
            return any(denotes_identity(element) for element in elements)
        case (
            ast.ListComp(elt=inner)
            | ast.SetComp(elt=inner)
            | ast.GeneratorExp(elt=inner)
            | ast.DictComp(key=inner)
            | ast.Starred(value=inner)
        ):
            return denotes_identity(inner)
        case ast.NamedExpr(target=target, value=inner):
            return denotes_identity(target) or denotes_identity(inner)
        case ast.IfExp(body=body, orelse=orelse):
            return denotes_identity(body) or denotes_identity(orelse)
        case _:
            return False


class _Value(Enum):
    """What rule 2 knows of an expression without running the module."""

    LITERAL = "holds a string literal"
    CONSTANT = "known, and holds no string literal (a number, None, a baseline constant)"
    UNKNOWN = "computed"


def _computed(values: Iterable[_Value]) -> _Value:
    """What an operation on these values gives: a literal only if nothing it uses is unknown."""
    seen = set(values)
    if _Value.UNKNOWN in seen:
        return _Value.UNKNOWN
    return _Value.LITERAL if _Value.LITERAL in seen else _Value.CONSTANT


def _collected(values: Iterable[_Value]) -> _Value:
    """What a collection of these values holds: a literal if any of them is one."""
    seen = set(values)
    if _Value.LITERAL in seen:
        return _Value.LITERAL
    return _Value.UNKNOWN if _Value.UNKNOWN in seen else _Value.CONSTANT


type _Bindings = dict[str, list[ast.expr | None]]


class _Scope:
    """The names a module, function or class body binds, and to what.

    ``None`` stands for a value rule 2 does not follow (a parameter, an import,
    the target of a ``with``). What a name is found to be is remembered, so that
    every name is worked out once, however often and however deeply it is used.
    """

    def __init__(self, bindings: _Bindings, parent: _Scope | None, *, is_class: bool) -> None:
        self.bindings = bindings
        self.parent = parent
        self.is_class = is_class
        self.values: dict[tuple[str, bool], _Value] = {}
        self.mappings: dict[str, bool] = {}

    def lookup(self, identifier: str) -> _Scope | None:
        """The innermost scope that binds ``identifier``."""
        scope: _Scope | None = self
        while scope is not None and identifier not in scope.bindings:
            scope = scope.parent
        return scope

    def enclosing(self) -> _Scope:
        """The scope a function defined here sees: Python skips class bodies."""
        scope = self
        while scope.is_class and scope.parent is not None:
            scope = scope.parent
        return scope


def _own_nodes(nodes: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """``nodes`` and everything in them, parents first, without the bodies of other scopes."""
    queue = deque(nodes)
    while queue:
        node = queue.popleft()
        yield node
        if not isinstance(node, _NEW_SCOPES):
            queue.extend(ast.iter_child_nodes(node))


def _bindings(nodes: Iterable[ast.AST], arguments: ast.arguments | None = None) -> _Bindings:
    """What every name of a scope is bound to: by assignment, as a default or in a loop."""
    bindings: _Bindings = {}

    def bind(identifier: str, value: ast.expr | None) -> None:
        bindings.setdefault(identifier, []).append(value)

    if arguments is not None:
        positional = [*arguments.posonlyargs, *arguments.args]
        padding: list[ast.expr | None] = [None] * (len(positional) - len(arguments.defaults))
        defaults = [*padding, *arguments.defaults]
        keywords = zip(arguments.kwonlyargs, arguments.kw_defaults, strict=True)
        for argument, default in [*zip(positional, defaults, strict=True), *keywords]:
            bind(argument.arg, default)
        for argument in (arguments.vararg, arguments.kwarg):
            if argument is not None:
                bind(argument.arg, None)
    followed: set[int] = set()
    for node in _own_nodes(nodes):
        match node:
            case ast.Assign(targets=targets, value=value):
                for target in targets:
                    _unpack(target, value, bind, followed)
            case (
                ast.AnnAssign(target=ast.Name() as target, value=ast.expr() as value)
                | ast.AugAssign(target=ast.Name() as target, value=value)
                | ast.NamedExpr(target=target, value=value)
                | ast.For(target=ast.Name() as target, iter=value)
                | ast.AsyncFor(target=ast.Name() as target, iter=value)
                | ast.comprehension(target=ast.Name() as target, iter=value)
            ):
                bind(target.id, value)
                followed.add(id(target))
            case ast.Name(id=identifier, ctx=ast.Store() | ast.Del()) if id(node) not in followed:
                bind(identifier, None)
            case (
                ast.FunctionDef(name=identifier)
                | ast.AsyncFunctionDef(name=identifier)
                | ast.ClassDef(name=identifier)
                | ast.ExceptHandler(name=str() as identifier)
                | ast.MatchAs(name=str() as identifier)
                | ast.MatchStar(name=str() as identifier)
                | ast.MatchMapping(rest=str() as identifier)
            ):
                bind(identifier, None)
            case ast.Import(names=aliases) | ast.ImportFrom(names=aliases):
                for alias in aliases:
                    bind((alias.asname or alias.name).split(".")[0], None)
            case _:
                pass
    return bindings


def _unpack(
    target: ast.expr,
    value: ast.expr,
    bind: Callable[[str, ast.expr | None], None],
    followed: set[int],
) -> None:
    """Bind the names of an assignment's target, element by element where the value is a display."""
    if isinstance(target, ast.Name):
        bind(target.id, value)
        followed.add(id(target))
        return
    if not (isinstance(target, ast.Tuple | ast.List) and isinstance(value, ast.Tuple | ast.List)):
        return
    elements = [*target.elts, *value.elts]
    if len(target.elts) != len(value.elts) or any(isinstance(e, ast.Starred) for e in elements):
        return
    for inner_target, inner_value in zip(target.elts, value.elts, strict=True):
        _unpack(inner_target, inner_value, bind, followed)


class _Module:
    """Rule 2 on one parsed module."""

    def __init__(self, tree: ast.Module) -> None:
        self._tree = tree

    def branches(self) -> list[Branch]:
        found: set[Branch] = set()
        stack: list[tuple[ast.AST, _Scope]] = [
            (self._tree, _Scope(_bindings(self._tree.body), None, is_class=False))
        ]
        while stack:
            node, scope = stack.pop()
            found.update(Branch(line, form) for line, form in self._visit(node, scope))
            stack.extend(_children(node, scope))
        return sorted(found)

    def _visit(self, node: ast.AST, scope: _Scope) -> list[tuple[int, str]]:
        match node:
            case ast.Compare(left=left, comparators=comparators):
                operands = [left, *comparators]
                if any(self._against(a, b, scope) for a, b in pairwise(operands)):
                    return [(node.lineno, COMPARISON)]
            case ast.Call(func=function, args=args):
                return self._call(node, function, args, scope)
            case ast.Subscript(value=table, slice=key):
                if denotes_identity(key) and self.mapping(table, scope):
                    return [(node.lineno, LOOKUP)]
            case ast.Match(subject=subject, cases=cases) if denotes_identity(subject):
                return [
                    (each.pattern.lineno, MATCH)
                    for each in cases
                    if self._matches(each.pattern, scope)
                ]
            case ast.MatchClass(kwd_attrs=attributes, kwd_patterns=patterns):
                return [
                    (pattern.lineno, MATCH)
                    for attribute, pattern in zip(attributes, patterns, strict=True)
                    if names_identity(attribute) and self._matches(pattern, scope)
                ]
            case ast.MatchMapping(keys=keys, patterns=patterns):
                return [
                    (pattern.lineno, MATCH)
                    for key, pattern in zip(keys, patterns, strict=True)
                    if _identity_key(key) and self._matches(pattern, scope)
                ]
            case _:
                pass
        return []

    def _call(
        self, node: ast.Call, function: ast.expr, args: list[ast.expr], scope: _Scope
    ) -> list[tuple[int, str]]:
        if isinstance(function, ast.Attribute):
            subject, method = function.value, function.attr
            if method in _PREDICATES and any(self._against(subject, a, scope) for a in args):
                return [(node.lineno, COMPARISON)]
            if (
                method in _LOOKUPS
                and args
                and denotes_identity(args[0])
                and self.mapping(subject, scope)
            ):
                return [(node.lineno, LOOKUP)]
        if _comparing(function) and any(
            self._against(a, b, scope) for a, b in combinations(args, 2)
        ):
            return [(node.lineno, COMPARISON)]
        return []

    def _against(self, first: ast.expr, second: ast.expr, scope: _Scope) -> bool:
        """One side says which engine something is, the other is a string literal."""
        return (denotes_identity(first) and self.literal(second, scope)) or (
            denotes_identity(second) and self.literal(first, scope)
        )

    def _matches(self, pattern: ast.pattern, scope: _Scope) -> bool:
        """Whether a pattern matches some value against a string literal."""
        return any(
            isinstance(node, ast.MatchValue) and self.literal(node.value, scope)
            for node in ast.walk(pattern)
        )

    # ------------------------------------------------------------ literals

    def literal(self, node: ast.expr, scope: _Scope) -> bool:
        """Whether ``node`` is, or holds, a string literal (rule 2, "literal")."""
        return self._value(node, scope, named=False, whole=True) is _Value.LITERAL

    def _value(self, node: ast.expr, scope: _Scope, *, named: bool, whole: bool) -> _Value:
        """What ``node`` is known to be.

        ``named`` is set once the value is reached through a name, and ``whole``
        while a string is not an operand of an operation that makes another
        string of it. A baseline name reached through a name, whole, is one of
        the baseline constants, which the core may compare identities with.
        """
        match node:
            case ast.Constant(value=str() as text):
                exempt = named and whole and is_baseline(text)
                return _Value.CONSTANT if exempt else _Value.LITERAL
            case ast.Constant(value=bytes()):
                return _Value.LITERAL
            case ast.Constant():
                return _Value.CONSTANT
            case ast.Name(id=identifier):
                return self._name_value(identifier, scope, whole=whole)
            case ast.Dict() | ast.Call() | ast.BinOp(op=ast.BitOr()) if self.mapping(
                node, scope, named=named
            ):
                return _Value.LITERAL
            case ast.JoinedStr(values=values):
                parts = [
                    self._value(value.value, scope, named=named, whole=False)
                    for value in values
                    if isinstance(value, ast.FormattedValue)
                ]
                return _Value.UNKNOWN if _Value.UNKNOWN in parts else _Value.LITERAL
            case ast.BinOp(left=left, right=right):
                return _computed(
                    self._value(side, scope, named=named, whole=False) for side in (left, right)
                )
            case ast.UnaryOp(operand=operand):
                return _computed([self._value(operand, scope, named=named, whole=False)])
            case ast.Tuple(elts=elements) | ast.List(elts=elements) | ast.Set(elts=elements):
                return _collected(
                    self._value(element, scope, named=named, whole=True) for element in elements
                )
            case ast.Starred(value=inner) | ast.NamedExpr(value=inner):
                return self._value(inner, scope, named=named, whole=whole)
            case ast.IfExp(body=body, orelse=orelse):
                return _collected(
                    self._value(side, scope, named=named, whole=whole) for side in (body, orelse)
                )
            case ast.Call(func=ast.Name(id=function), args=[inner]) if function in _SAME_ELEMENTS:
                return self._value(inner, scope, named=named, whole=whole)
            case ast.Call(func=ast.Attribute(value=ast.Name(id="re"), attr="compile"), args=args):
                return _computed(
                    self._value(argument, scope, named=named, whole=False) for argument in args
                )
            case ast.Call(func=ast.Attribute(value=subject), args=args, keywords=keywords):
                used = [subject, *args, *(keyword.value for keyword in keywords)]
                return _computed(
                    self._value(each, scope, named=named, whole=False) for each in used
                )
            case _:
                return _Value.UNKNOWN

    def _name_value(self, identifier: str, scope: _Scope, *, whole: bool) -> _Value:
        owner = scope.lookup(identifier)
        if owner is None:
            return _Value.UNKNOWN
        key = (identifier, whole)
        if key not in owner.values:
            owner.values[key] = _Value.UNKNOWN
            owner.values[key] = _collected(
                _Value.UNKNOWN
                if bound is None
                else self._value(bound, owner, named=True, whole=whole)
                for bound in owner.bindings[identifier]
            )
        return owner.values[key]

    def mapping(self, node: ast.expr, scope: _Scope, *, named: bool = False) -> bool:
        """Whether ``node`` is a mapping with a string literal among its keys."""
        match node:
            case ast.Dict(keys=keys, values=values):
                return any(
                    self._value(key, scope, named=named, whole=True) is _Value.LITERAL
                    if key is not None
                    else self.mapping(value, scope, named=named)
                    for key, value in zip(keys, values, strict=True)
                )
            case ast.Call(
                func=ast.Attribute(value=ast.Name(id="dict"), attr="fromkeys"), args=[keys, *_]
            ):
                return self._value(keys, scope, named=named, whole=True) is _Value.LITERAL
            case ast.Call(func=function, args=args, keywords=keywords) if _builds_mapping(function):
                return any(
                    self.mapping(keyword.value, scope, named=named)
                    if keyword.arg is None
                    else not (named and is_baseline(keyword.arg))
                    for keyword in keywords
                ) or any(
                    self.mapping(argument, scope, named=named)
                    or self._value(argument, scope, named=named, whole=True) is _Value.LITERAL
                    for argument in args
                )
            case ast.BinOp(op=ast.BitOr(), left=left, right=right):
                return self.mapping(left, scope, named=named) or self.mapping(
                    right, scope, named=named
                )
            case ast.Name(id=identifier):
                return self._name_mapping(identifier, scope)
            case _:
                return False

    def _name_mapping(self, identifier: str, scope: _Scope) -> bool:
        owner = scope.lookup(identifier)
        if owner is None:
            return False
        if identifier not in owner.mappings:
            owner.mappings[identifier] = False
            owner.mappings[identifier] = any(
                bound is not None and self.mapping(bound, owner, named=True)
                for bound in owner.bindings[identifier]
            )
        return owner.mappings[identifier]


def _children(node: ast.AST, scope: _Scope) -> list[tuple[ast.AST, _Scope]]:
    """The nodes directly in ``node``, each with the scope its names are looked up in."""
    match node:
        case (
            ast.FunctionDef(body=body, args=arguments)
            | ast.AsyncFunctionDef(body=body, args=arguments)
        ):
            inner = _Scope(_bindings(body, arguments), scope.enclosing(), is_class=False)
            inside: list[ast.AST] = [*body]
        case ast.Lambda(body=expression, args=arguments):
            inner = _Scope(_bindings([expression], arguments), scope.enclosing(), is_class=False)
            inside = [expression]
        case ast.ClassDef(body=body):
            inner = _Scope(_bindings(body), scope, is_class=True)
            inside = [*body]
        case (
            ast.ListComp(generators=generators)
            | ast.SetComp(generators=generators)
            | ast.GeneratorExp(generators=generators)
            | ast.DictComp(generators=generators)
        ):
            # The variables of a comprehension are its own, as in Python 3.
            inner = _Scope(_bindings(generators), scope.enclosing(), is_class=False)
            inside = [*ast.iter_child_nodes(node)]
        case _:
            return [(child, scope) for child in ast.iter_child_nodes(node)]
    within = {id(each) for each in inside}
    return [
        (child, inner if id(child) in within else scope) for child in ast.iter_child_nodes(node)
    ]


def branches(tree: ast.Module) -> list[Branch]:
    """Every place of a module that branches on an engine identity against a string literal.

    Raises ``RecursionError`` on expressions nested too deeply to analyse.
    """
    return _Module(tree).branches()


# --------------------------------------------------------------------------
# Linting a directory
# --------------------------------------------------------------------------


@dataclass(frozen=True, order=True)
class Place:
    """Where something was found: a file relative to the core, and a line of it."""

    path: str
    line: int
    """0 for the file's path itself."""
    what: str
    """The search key of a name, or the form of a branch."""

    @property
    def where(self) -> str:
        return f"{self.path}:{self.line}" if self.line else f"{self.path} (in its path)"


@dataclass(frozen=True, order=True)
class Unlintable:
    """A file of the core that cannot be linted, and why."""

    path: str
    reason: str


@dataclass
class CoreLint:
    """What linting a core directory found."""

    files: int = 0
    """Files that were read and linted."""
    lines: int = 0
    modules: int = 0
    """Of those, Python modules that were parsed for rule 2."""
    names: list[Place] = field(default_factory=list[Place])
    branches: list[Place] = field(default_factory=list[Place])
    unlintable: list[Unlintable] = field(default_factory=list[Unlintable])
    root_problem: str | None = None
    """Why the directory itself cannot be linted, if it cannot."""


def lint_core(core: Path, keys: Iterable[str]) -> CoreLint:
    """Rules 1 and 2 on every file under ``core``, searching for the names ``keys``.

    Never raises. Directories are visited in name order, and every list in the
    result is sorted, so the same directory gives the same result.
    """
    search = NameSearch(keys)
    result = CoreLint()
    problem = _root_problem(core)
    if problem is not None:
        result.root_problem = problem
        return result
    stack: list[tuple[Path, str]] = [(core, "")]
    while stack:
        directory, prefix = stack.pop()
        try:
            children = sorted(directory.iterdir(), key=lambda child: child.name)
        except OSError as exc:
            reason = f"cannot be listed ({exc.strerror or type(exc).__name__})"
            if not prefix:
                result.root_problem = reason
                return result
            result.unlintable.append(Unlintable(prefix.rstrip("/"), reason))
            continue
        for child in children:
            relative = f"{prefix}{child.name}"
            kind = _kind(child)
            if kind == _DIRECTORY:
                if child.name != CACHE_DIRECTORY:
                    stack.append((child, f"{relative}/"))
                continue
            result.names.extend(Place(relative, 0, key) for key in search.find(relative))
            if kind == _FILE:
                _lint_file(child, relative, search.keys, result)
            else:
                result.unlintable.append(Unlintable(relative, kind))
    result.names.sort()
    result.branches.sort()
    result.unlintable.sort()
    return result


def _root_problem(core: Path) -> str | None:
    try:
        if not core.exists():
            return "it does not exist"
        if not core.is_dir():
            return "it is not a directory"
    except OSError as exc:
        return f"it cannot be examined ({exc.strerror or type(exc).__name__})"
    return None


_DIRECTORY = "directory"
_FILE = "file"


def _kind(path: Path) -> str:
    """:data:`_DIRECTORY`, :data:`_FILE`, or why the entry is neither that the lint reads."""
    try:
        if path.is_symlink():
            if path.is_dir():
                return "a symbolic link to a directory, which the lint does not follow"
            return _FILE
        return _DIRECTORY if path.is_dir() else _FILE
    except OSError as exc:
        return f"cannot be examined ({exc.strerror or type(exc).__name__})"


def _lint_file(path: Path, relative: str, keys: frozenset[str], result: CoreLint) -> None:
    suffix = PurePosixPath(relative).suffix.lower()
    if suffix in COMPILED_SUFFIXES:
        result.unlintable.append(Unlintable(relative, "compiled code, which the lint cannot read"))
        return
    try:
        data = read_regular_file(path, limit=MAX_FILE_BYTES)
    except FileReadError as exc:
        result.unlintable.append(Unlintable(relative, _unreadable(exc, path)))
        return
    if data is None:
        result.unlintable.append(
            Unlintable(relative, "cannot be opened: it vanished or is a link to nothing")
        )
        return
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        result.unlintable.append(Unlintable(relative, f"not valid UTF-8 (byte {exc.start})"))
        return
    count, found = _names_in_text(text, keys)
    result.files += 1
    result.lines += count
    result.names.extend(Place(relative, line, key) for line, key in found)
    if suffix not in PYTHON_SUFFIXES:
        return
    outcome = _module_outcome(data)
    if isinstance(outcome, str):
        result.unlintable.append(Unlintable(relative, outcome))
        return
    result.modules += 1
    result.branches.extend(Place(relative, branch.line, branch.form) for branch in outcome)


# Both are pure functions of their arguments, memoized on all of them: the memo
# spares a process that verifies many runs from linting the same core again,
# and cannot change a result.


@lru_cache(maxsize=_MEMO_SIZE)
def _names_in_text(text: str, keys: frozenset[str]) -> tuple[int, tuple[tuple[int, str], ...]]:
    """The number of lines of ``text``, and (line number, key) for every name in it."""
    lines = _LINE_BREAK.split(text)
    if lines[-1] == "":
        lines.pop()
    if not keys:
        return len(lines), ()
    search = NameSearch(keys)
    return len(lines), tuple(
        (number, key) for number, line in enumerate(lines, start=1) for key in search.find(line)
    )


@lru_cache(maxsize=_MEMO_SIZE)
def _module_outcome(data: bytes) -> tuple[Branch, ...] | str:
    """The branches of a Python module, or why it cannot be analysed.

    Python reads a module in the encoding its first lines declare, and rule 1
    reads it as UTF-8: under another encoding (``unicode_escape``, say) the
    text Python runs is not the text the lint read.
    """
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
        if codecs.lookup(encoding).name not in _UTF_8:
            return "declares a source encoding other than UTF-8, which the lint does not read"
        with warnings.catch_warnings():
            # Warnings about the source (an invalid escape, say) are not the lint's business.
            warnings.simplefilter("ignore")
            tree = ast.parse(data)
        return tuple(branches(tree))
    except SyntaxError as exc:
        # The message can quote the source, so only the line is given.
        where = f" (line {exc.lineno})" if exc.lineno else ""
        return f"does not parse as Python{where}"
    except ValueError:
        return "does not parse as Python"
    except RecursionError:
        return "is nested too deeply to be analysed"


def _unreadable(exc: FileReadError, path: Path) -> str:
    """Why a file could not be read, without the absolute path the error message carries."""
    cause = exc.__cause__
    if isinstance(cause, OSError) and cause.strerror:
        return f"cannot be read ({cause.strerror})"
    return str(exc).removeprefix(f"{path} ")


# --------------------------------------------------------------------------
# Names from an adapters directory
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Spelling:
    """A name as some source writes it."""

    text: str
    origin: str
    """Where it comes from, for a finding: ``the adapter description in 'x'``."""


@dataclass
class AdapterNames:
    """The names the adapters of an adapters directory give."""

    adapters: int = 0
    """Adapter directories that were read for names."""
    spellings: list[Spelling] = field(default_factory=list[Spelling])
    problems: list[str] = field(default_factory=list[str])
    """Findings: the directory cannot be read or holds no adapter, or a
    description cannot be loaded."""


def read_adapter_names(adapters_dir: Path) -> AdapterNames:
    """The adapter name and engine name of every adapter under ``adapters_dir``.

    An adapter is a direct sub-directory whose name does not start with ``_`` or
    ``.``, as for the registry. Of a baseline only the engine name is taken:
    the adapter names of the baselines are the specification's and the core
    uses them on purpose, but what a baseline's description calls its engine
    is a name like any other. A description that cannot be loaded contributes
    its directory name instead (unless it is a baseline's), and is a problem.
    Never raises; every description is read with a size bound.
    """
    names = AdapterNames()
    try:
        entries = sorted(adapters_dir.iterdir(), key=lambda entry: entry.name)
    except OSError as exc:
        names.problems.append(
            f"cannot list the adapters directory {adapters_dir}: "
            f"{exc.strerror or type(exc).__name__}"
        )
        return names
    found = 0
    for entry in entries:
        if entry.name.startswith(("_", ".")) or not _is_directory(entry):
            continue
        found += 1
        baseline = is_baseline(entry.name)
        names.adapters += 1
        origin = f"the adapter description in {entry.name!r}"
        try:
            spec = _load_description(entry)
        except _DescriptionError as exc:
            if baseline:
                names.problems.append(f"{origin} cannot be loaded ({exc})")
            else:
                names.problems.append(
                    f"{origin} cannot be loaded ({exc}); its directory name is linted instead"
                )
                names.spellings.append(Spelling(entry.name, origin))
            continue
        if not baseline:
            names.spellings.append(Spelling(spec.name, origin))
        names.spellings.append(Spelling(spec.engine, origin))
    if not found:
        names.problems.append(f"the adapters directory {adapters_dir} holds no adapter")
    return names


def _is_directory(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


class _DescriptionError(Exception):
    """An adapter description cannot be loaded. The message quotes nothing of it."""


def _load_description(directory: Path) -> AdapterSpec:
    """``adapter.yaml`` of ``directory``, read with a size bound and validated like the registry."""
    path = directory / ADAPTER_FILENAME
    try:
        data = read_regular_file(path, limit=MAX_YAML_BYTES)
    except FileReadError as exc:
        raise _DescriptionError(f"{ADAPTER_FILENAME} {_unreadable(exc, path)}") from exc
    if data is None:
        raise _DescriptionError(f"there is no {ADAPTER_FILENAME}")
    try:
        spec = AdapterSpec.model_validate(parse_yaml(data))
    except YamlError as exc:
        raise _DescriptionError(f"{ADAPTER_FILENAME}: {exc}") from exc
    except ValidationError as exc:
        raise _DescriptionError(f"{ADAPTER_FILENAME}: {validation_problem(exc)}") from exc
    if spec.name != directory.name:
        raise _DescriptionError(f"the name in {ADAPTER_FILENAME} is not its directory name")
    return spec
