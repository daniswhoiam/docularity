"""Reading the YAML files people write: run specs and adapter descriptions.

Both are small, and both are read from places that may hold anything: a run
directory under verification, an adapters directory given on the command line.
So the reading is bounded. A file is refused when it is larger than any honest
one, when it is nested beyond what the parser can follow, and when it uses
aliases: an alias lets a few hundred bytes describe a structure of exponential
size, and no run spec or adapter description needs one.

A refusal says where the file is wrong, never what it contains.
"""

from __future__ import annotations

from typing import Any, cast

import yaml

#: A run spec or an adapter description is a few kilobytes.
MAX_YAML_BYTES = 1 << 20


class YamlError(ValueError):
    """A YAML file was refused. The message does not quote the file."""


class _AliasError(yaml.YAMLError):
    """An alias was found at this position (zero-based line and column)."""

    def __init__(self, line: int, column: int) -> None:
        super().__init__("alias")
        self.line = line
        self.column = column


class _RepeatedKeyError(yaml.YAMLError):
    """A mapping repeats a key at this position (zero-based line and column)."""

    def __init__(self, line: int, column: int) -> None:
        super().__init__("repeated key")
        self.line = line
        self.column = column


class _NoAliasLoader(yaml.SafeLoader):
    """The safe loader, except that an alias is an error instead of a shared node."""

    def compose_node(self, parent: yaml.Node | None, index: int) -> yaml.Node | None:
        if self.check_event(yaml.AliasEvent):
            # The stubs of the parser leave events and their marks untyped.
            mark = cast("Any", self).peek_event().start_mark
            raise _AliasError(int(mark.line), int(mark.column))
        return super().compose_node(parent, index)


class _UniqueKeyLoader(_NoAliasLoader):
    """As :class:`_NoAliasLoader`, and a key that a mapping repeats is an error.

    YAML requires the keys of a mapping to be unique (YAML 1.2.2, section
    3.2.1.1); the stock loader keeps the last value and drops the others
    without a word. A key brought in by a merge key (``<<``) and written again
    counts as repeated as well: either value could be the one meant.
    """

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        # Merge keys are resolved first, exactly as the stock loader does; doing
        # it again in the call below finds nothing more to merge.
        self.flatten_mapping(node)
        seen: set[object] = set()
        # The stubs of the constructor leave its node parameter untyped.
        construct = cast("Any", self).construct_object
        for key_node, _ in node.value:
            key: object = construct(key_node, deep=True)
            try:
                repeated = key in seen
            except TypeError:  # unhashable: the stock loader refuses it below
                continue
            if repeated:
                mark = key_node.start_mark
                raise _RepeatedKeyError(int(mark.line), int(mark.column))
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def parse_yaml(data: bytes, *, unique_keys: bool = False) -> object:
    """The document in ``data``. Raises :class:`YamlError` if it is refused.

    With ``unique_keys`` a mapping that repeats a key is refused instead of
    keeping the last value (the run spec is read so; decision record 0029).
    """
    if len(data) > MAX_YAML_BYTES:
        raise YamlError(f"larger than {MAX_YAML_BYTES} bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise YamlError(f"not valid UTF-8 (byte {exc.start})") from exc
    loader = _UniqueKeyLoader if unique_keys else _NoAliasLoader
    try:
        # The loader is a SafeLoader: it builds plain data only.
        document: object = yaml.load(text, Loader=loader)
    except RecursionError as exc:
        raise YamlError("nested too deeply") from exc
    except _AliasError as exc:
        raise YamlError(f"aliases are not allowed {_at(exc.line, exc.column)}") from exc
    except _RepeatedKeyError as exc:
        raise YamlError(f"a mapping has a repeated key {_at(exc.line, exc.column)}") from exc
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark
        where = f" {_at(mark.line, mark.column)}" if mark is not None else ""
        raise YamlError(f"not valid YAML{where}") from exc
    except yaml.YAMLError as exc:
        raise YamlError("not valid YAML") from exc
    except (ValueError, OverflowError) as exc:
        # The loader builds values from scalars and refuses some as it builds
        # them: a date that does not exist, an integer too long to convert.
        raise YamlError("not valid YAML (a value that cannot be built)") from exc
    return document


def _at(line: int, column: int) -> str:
    return f"(line {line + 1}, column {column + 1})"
