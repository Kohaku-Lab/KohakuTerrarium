"""Round-trip YAML IO for workspace ``kohaku.yaml`` manifests.

Uses ruamel.yaml round-trip mode so synchronizing scaffolded modules preserves
existing comments, formatting, quoting, and key order. The helpers expose only
the loading, saving, and list-entry operations needed by manifest editors.
"""

import io
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.file.atomic import open_to_read, write_user_file

if TYPE_CHECKING:
    from ruamel.yaml import YAML
    from ruamel.yaml.comments import CommentedSeq

ruamel_yaml = deferred_module("ruamel.yaml")
comments = deferred_module("ruamel.yaml.comments")


def _yaml() -> "YAML":
    y = ruamel_yaml.YAML(typ="rt")
    y.indent(mapping=2, sequence=4, offset=2)
    y.width = 120
    y.preserve_quotes = True
    return y


def load_manifest(path: Path) -> Any:
    """Load ``kohaku.yaml`` with round-trip metadata.

    Missing and empty files return a fresh ``CommentedMap`` ready for mutation.
    """
    if not path.exists():
        return comments.CommentedMap()
    y = _yaml()
    with open_to_read(path, encoding="utf-8") as f:
        data = y.load(f)
    return data if data is not None else comments.CommentedMap()


def save_manifest(path: Path, data: Any) -> None:
    """Atomically replace a manifest with ``data``."""
    out = io.StringIO()
    _yaml().dump(data, out)
    write_user_file(path, out.getvalue().encode("utf-8"))


def ensure_list(doc: Any, key: str) -> "CommentedSeq":
    """Return ``doc[key]`` as a mutable round-trip sequence.

    Missing or plain-list values are replaced in place without disturbing other
    manifest keys.
    """
    current = doc.get(key)
    if isinstance(current, comments.CommentedSeq):
        return current
    if isinstance(current, list):
        # Convert plain lists so subsequent mutations retain round-trip metadata.
        seq = comments.CommentedSeq(current)
        doc[key] = seq
        return seq
    seq = comments.CommentedSeq()
    doc[key] = seq
    return seq


def append_entry(seq: "CommentedSeq", entry: dict) -> None:
    """Append an entry as a ``CommentedMap`` with stable key order."""
    wrapped = comments.CommentedMap()
    for k, v in entry.items():
        wrapped[k] = v
    seq.append(wrapped)
