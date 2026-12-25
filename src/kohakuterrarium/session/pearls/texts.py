"""The content files of text pearls and exact replacements in their text."""

import hashlib
from difflib import SequenceMatcher, unified_diff
from typing import Any

from kohakuterrarium.utils.file.text.closest import not_there
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TEXT_TYPES = {"page": "text/html", "doc": "text/markdown", "code": "text/plain"}
_FOLDERS = {
    "page": ("apps/docs", "html"),
    "doc": ("pearls/docs", "md"),
    "code": ("pearls/code", "txt"),
}


class EditError(ValueError):
    """A ``{find, replace}`` edit that does not apply to the current text."""


def text_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def text_path(kind: str, digest: str) -> str:
    """Where the text of a pearl version lives inside the session's artifacts."""
    folder, suffix = _FOLDERS[kind]
    return f"{folder}/{digest}.{suffix}"


def write_text(store: Any, kind: str, text: str) -> str:
    """Write ``text`` as an artifact of ``store`` and return its path."""
    path = text_path(kind, text_digest(text))
    store.write_artifact(path, text.encode("utf-8"))
    return path


def keep_text(store: Any, kind: str, text: str) -> str:
    """Write ``text`` as an artifact; returns its path, empty when it is not kept."""
    if store is None or not hasattr(store, "write_artifact"):
        return ""
    try:
        return write_text(store, kind, text)
    except Exception as e:
        logger.warning("Pearl content not stored", error=str(e))
        return ""


def apply_edits(text: str, edits: Any) -> str:
    """Apply ``[{find, replace}]`` in order; each ``find`` must occur exactly once."""
    if not isinstance(edits, list) or not edits:
        raise EditError("edits must be a non-empty list of {find, replace}")
    for index, edit in enumerate(edits):
        if not isinstance(edit, dict):
            raise EditError(f"edits[{index}] must be an object")
        find, new = edit.get("find"), edit.get("replace", "")
        if not isinstance(find, str) or not find or not isinstance(new, str):
            raise EditError(f"edits[{index}] needs a non-empty 'find' and a 'replace'")
        count = text.count(find)
        if count == 0:
            why = not_there(text, find, "'find'", "the current text")
            raise EditError(f"edits[{index}] {why}")
        if count > 1:
            raise EditError(
                f"edits[{index}] 'find' matches {count} places; add surrounding "
                "text so it matches exactly one"
            )
        text = text.replace(find, new, 1)
    return text


def carry_edits(base: str, newest: str, edits: Any) -> str | None:
    """``newest`` with ``edits`` that were written for ``base``.

    ``None`` when one of them does not apply to both texts exactly once, or falls
    on a place where they differ.
    """
    try:
        for edit in edits if isinstance(edits, list) else [edits]:
            changed = apply_edits(base, [edit]), apply_edits(newest, [edit])
            find = edit["find"]
            if not _is_common(base, base.index(find), newest, newest.index(find), find):
                return None
            base, newest = changed
    except EditError:
        return None
    return newest


def changes_between(base: str, newest: str) -> str:
    """What differs from ``base`` in ``newest``, as a diff with a line of context."""
    diff = unified_diff(base.splitlines(), newest.splitlines(), lineterm="", n=1)
    return "\n".join(list(diff)[2:])


def _is_common(base: str, at: int, newest: str, now_at: int, found: str) -> bool:
    """Whether ``found`` is the same piece of both texts, not an equal other one."""
    end, now_end = at + len(found), now_at + len(found)
    if at == now_at and base[:end] == newest[:now_end]:
        return True
    if base[at:] == newest[now_at:]:
        return True
    old, new = base.splitlines(keepends=True), newest.splitlines(keepends=True)
    first, column = _line_of(old, at)
    now_first, now_column = _line_of(new, now_at)
    last, _ = _line_of(new, now_end - 1)
    blocks = SequenceMatcher(None, old, new, autojunk=False).get_matching_blocks()
    return column == now_column and any(
        block.b <= now_first
        and last < block.b + block.size
        and first - block.a == now_first - block.b
        for block in blocks
    )


def _line_of(lines: list[str], position: int) -> tuple[int, int]:
    """The line that holds ``position`` of the joined text, and the column in it."""
    for number, line in enumerate(lines):
        if position < len(line):
            return number, position
        position -= len(line)
    return len(lines), 0


__all__ = [
    "EditError",
    "TEXT_TYPES",
    "apply_edits",
    "carry_edits",
    "changes_between",
    "keep_text",
    "write_text",
    "text_digest",
    "text_path",
]
