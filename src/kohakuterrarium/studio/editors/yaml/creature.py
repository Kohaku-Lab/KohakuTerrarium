"""Round-trip YAML IO for creature configs.

Uses ruamel.yaml round-trip mode to preserve comments, quoting, and key order.
Merged saves recurse into mappings while replacing scalar and list values, which
keeps existing comments anchored to their keys.
"""

import copy
import io
from pathlib import Path
from typing import TYPE_CHECKING, Any


from kohakuterrarium.core.config.history import move_former_embedding
from kohakuterrarium.utils.deferred import deferred_module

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
    with path.open("r", encoding="utf-8") as f:
        data = _parsed(f)
    move_former_embedding(data)
    return data if data is not None else {}


def save_creature_file(path: Path, data: dict[str, Any]) -> None:
    """Atomically overwrite a creature config with the supplied mapping.

    Comments absent from ``data`` are not preserved; existing documents should
    use :func:`save_creature_merged` when comment retention matters.
    """
    y = _yaml()
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as f:
        y.dump(data, f)
    tmp.replace(path)


def save_creature_merged(path: Path, incoming: dict) -> None:
    """Merge a patch into a creature config while preserving comments.

    Mappings merge recursively, while lists and scalars are replaced. Missing
    files begin as empty round-trip mappings.
    """
    y = _yaml()
    doc = _parsed(path.read_text(encoding="utf-8")) if path.exists() else None
    doc = _merged(doc, incoming)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as f:
        y.dump(doc, f)
    tmp.replace(path)


def merge_yaml_text(text: str, incoming: dict) -> str:
    """``text`` with the patch ``incoming`` merged in, comments kept."""
    y = _yaml()
    doc = _merged(_parsed(text), incoming)
    out = io.StringIO()
    y.dump(doc, out)
    return out.getvalue()


def _merged(doc: "CommentedMap | None", incoming: dict) -> "CommentedMap":
    """``doc`` with ``incoming`` merged in, former places of settings moved in both."""
    doc = doc or comments.CommentedMap()
    incoming = copy.deepcopy(incoming)
    move_former_embedding(doc)
    move_former_embedding(incoming)
    _deep_merge(doc, incoming)
    return doc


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
