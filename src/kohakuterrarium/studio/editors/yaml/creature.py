"""Round-trip YAML IO for creature configs.

Uses ruamel.yaml round-trip mode to preserve comments, quoting, and key order.
Merged saves recurse into mappings while replacing scalar and list values, which
keeps existing comments anchored to their keys.
"""

import copy
import io
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any


from kohakuterrarium.core.config.history import move_former_embedding
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.file.atomic import open_to_read, write_user_file
from kohakuterrarium.utils.wording.config_values import not_valid

if TYPE_CHECKING:
    from ruamel.yaml import YAML
    from ruamel.yaml.comments import CommentedMap

ruamel_yaml = deferred_module("ruamel.yaml")
comments = deferred_module("ruamel.yaml.comments")
yaml_error = deferred_module("ruamel.yaml.error")


class InvalidConfig(ValueError):
    """A creature config that is no YAML mapping, with the place of what is wrong."""


def _yaml() -> "YAML":
    """Return a fresh round-trip YAML serializer for creature configs."""
    y = ruamel_yaml.YAML(typ="rt")
    y.indent(mapping=2, sequence=4, offset=2)
    y.width = 120
    y.preserve_quotes = True
    y.explicit_start = False
    return y


def _parsed(source: Any) -> Any:
    """The document in ``source``."""
    try:
        doc = _yaml().load(source)
    except yaml_error.MarkedYAMLError as e:
        raise InvalidConfig(not_valid("YAML", e)) from e
    except yaml_error.YAMLError as e:
        raise InvalidConfig(str(e)) from e
    if doc is not None and not isinstance(doc, dict):
        raise InvalidConfig("a creature config must be a mapping")
    return doc


def load_creature_file(path: Path) -> dict:
    """Load a creature config while preserving round-trip metadata.

    Empty files return ``{}``; missing files propagate ``FileNotFoundError``,
    ones that are no YAML mapping raise ``InvalidConfig``.
    """
    with open_to_read(path, encoding="utf-8") as f:
        data = _parsed(f)
    move_former_embedding(data)
    return data if data is not None else {}


def save_creature_file(path: Path, data: dict[str, Any]) -> None:
    """Atomically overwrite a creature config with the supplied mapping.

    Comments absent from ``data`` are not preserved; existing documents should
    use :func:`save_creature_merged` when comment retention matters.
    """
    write_user_file(path, _text(data).encode("utf-8"))


def save_creature_merged(
    path: Path, incoming: dict, removed: Iterable[Sequence[str]] = ()
) -> None:
    """Merge a patch into a creature config while preserving comments.

    Mappings merge recursively, while lists and scalars are replaced. Missing
    files begin as empty round-trip mappings. ``removed`` are the settings that go,
    each as the keys that lead to it.
    """
    doc = None
    if path.exists():
        with open_to_read(path, encoding="utf-8") as f:
            doc = _parsed(f)
    text = _text(_merged(doc, incoming))
    for keys in removed:
        text = _without(text, keys)
    write_user_file(path, text.encode("utf-8"))


def merge_yaml_text(text: str, incoming: dict) -> str:
    """``text`` with the patch ``incoming`` merged in, comments kept."""
    return _text(_merged(_parsed(text), incoming))


def _text(data: dict) -> str:
    """``data`` as the YAML text of a creature config."""
    out = io.StringIO()
    _yaml().dump(data, out)
    return out.getvalue()


def _merged(doc: "CommentedMap | None", incoming: dict) -> "CommentedMap":
    """``doc`` with ``incoming`` merged in, former places of settings moved in both."""
    doc = doc or comments.CommentedMap()
    incoming = copy.deepcopy(incoming)
    move_former_embedding(doc)
    move_former_embedding(incoming)
    _deep_merge(doc, incoming)
    return doc


def _without(text: str, keys: Sequence[str]) -> str:
    """``text`` without the setting at ``keys``; the comment of the next one stays."""
    doc = holder = _parsed(text)
    above = []
    for key in keys:
        if not isinstance(holder, dict) or key not in holder:
            return text
        above.append(holder)
        holder = holder[key]
    if not above:
        return text
    # A mapping that would be empty goes as a whole.
    while len(above) > 1 and len(above[-1]) == 1:
        above.pop()
    holder, key = above[-1], keys[len(above) - 1]
    if any(one.fa.flow_style() for one in above):
        del holder[key]
        return _text(doc)

    lines = text.splitlines(keepends=True)
    start, column = holder.lc.key(key)
    end = start + 1
    while end < len(lines) and _belongs(lines[end], column):
        end += 1
    while end > start + 1 and _between(lines[end - 1], column):
        end -= 1
    return "".join(lines[:start] + lines[end:])


def _between(line: str, column: int) -> bool:
    """Whether ``line`` is blank or a comment that is no part of a setting at ``column``."""
    rest = line.lstrip()
    return not rest or (rest.startswith("#") and len(line) - len(rest) <= column)


def _belongs(line: str, column: int) -> bool:
    """Whether ``line`` below a setting at ``column`` comes before the next setting."""
    rest = line.lstrip()
    indent = len(line) - len(rest)
    in_list = indent == column and rest.startswith("-")
    return _between(line, column) or indent > column or in_list


def _deep_merge(target: Any, incoming: Any) -> None:
    """Recursively merge *incoming* into *target* in place."""
    if isinstance(target, comments.CommentedMap) and isinstance(incoming, dict):
        # Omitted keys remain because ``incoming`` is a patch; full replacement
        # uses ``save_creature_file``.
        for k, v in incoming.items():
            if k in target and isinstance(target[k], dict) and isinstance(v, dict):
                _deep_merge(target[k], v)
            else:
                target[k] = v
    elif isinstance(target, list) and isinstance(incoming, list):
        # List identity is section-dependent, so callers provide the complete
        # replacement list rather than relying on positional or name-based merges.
        target[:] = incoming
