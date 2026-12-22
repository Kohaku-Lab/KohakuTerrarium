"""Parse what ``git diff`` prints into plain data."""

import re
from dataclasses import dataclass, field
from typing import Any

LINE_LIMIT = 2000
_STATUS = {
    "A": "added",
    "C": "added",
    "D": "deleted",
    "M": "modified",
    "R": "renamed",
    "T": "modified",
}
_HUNK = re.compile(rb"@@+ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@+ ?(.*)", re.S)
_KIND = {b" ": "context", b"+": "added", b"-": "removed"}


@dataclass
class Change:
    """One changed path, relative to the working tree's root."""

    path: bytes
    status: str
    old_path: bytes | None = None
    kind: str = "file"
    mode_changed: bool = False
    added: int | None = None
    removed: int | None = None
    binary: bool = False


def _kind(old_mode: bytes, new_mode: bytes) -> str:
    mode = new_mode if int(new_mode, 8) else old_mode
    return {b"160000": "submodule", b"120000": "symlink"}.get(mode, "file")


def parse_changes(data: bytes) -> list[Change]:
    """Parse ``--raw --numstat -z`` output, ignoring a record that was cut off."""
    fields = iter(data.split(b"\0")[:-1])
    found: dict[bytes, Change] = {}
    for item in fields:
        try:
            if item.startswith(b":"):
                old_mode, new_mode, _, _, letter = item[1:].split(b" ")
                status = _STATUS.get(letter[:1].decode("ascii", "replace"), "modified")
                old = next(fields) if letter[:1] in b"RC" else None
                path = next(fields)
                found[path] = Change(
                    path,
                    status,
                    old if status == "renamed" else None,
                    _kind(old_mode, new_mode),
                    status == "modified" and old_mode != new_mode,
                )
                continue
            added, removed, path = item.split(b"\t", 2)
            if not path:
                next(fields)
                path = next(fields)
        except (StopIteration, ValueError):
            break
        change = found.get(path)
        if change is None:
            continue
        change.binary = added == b"-"
        if not change.binary:
            change.added, change.removed = int(added), int(removed)
    return list(found.values())


@dataclass
class Patch:
    """The hunks of one file's patch."""

    hunks: list[dict[str, Any]] = field(default_factory=list)
    binary: bool = False
    truncated: bool = False


def _line(kind: str, old: int | None, new: int | None, raw: bytes) -> dict[str, Any]:
    text = raw.removesuffix(b"\n")
    line: dict[str, Any] = {"kind": kind, "old": old, "new": new}
    if text.endswith(b"\r"):
        text = text[:-1]
        line["cr"] = True
    decoded = text.decode("utf-8", "replace")
    if len(decoded) > LINE_LIMIT:
        decoded = decoded[:LINE_LIMIT]
        line["cut"] = True
    line["text"] = decoded
    return line


def _lines(data: bytes) -> list[bytes]:
    """Split at newlines only; a lone carriage return belongs to its line."""
    parts = data.split(b"\n")
    return [part + b"\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def parse_patch(data: bytes, line_limit: int, text_limit: int) -> Patch:
    """Parse a one-file patch, stopping at the given number of lines or characters."""
    patch = Patch()
    hunk: dict[str, Any] | None = None
    old = new = old_left = new_left = lines = size = 0
    for raw in _lines(data):
        if hunk is not None and raw.startswith(b"\\"):
            hunk["lines"][-1]["no_newline"] = True
            continue
        if hunk is not None and (old_left or new_left):
            kind = _KIND.get(raw[:1])
            if kind is None:
                break
            if lines >= line_limit or size >= text_limit:
                patch.truncated = True
                break
            is_old, is_new = kind != "added", kind != "removed"
            entry = _line(
                kind, old if is_old else None, new if is_new else None, raw[1:]
            )
            hunk["lines"].append(entry)
            lines += 1
            size += len(entry["text"])
            old, old_left = old + is_old, old_left - is_old
            new, new_left = new + is_new, new_left - is_new
            continue
        match = _HUNK.match(raw)
        if match:
            old, new = int(match[1]), int(match[3])
            old_left = 1 if match[2] is None else int(match[2])
            new_left = 1 if match[4] is None else int(match[4])
            hunk = {
                "old_start": old,
                "old_lines": old_left,
                "new_start": new,
                "new_lines": new_left,
                "header": match[5].strip().decode("utf-8", "replace")[:200],
                "lines": [],
            }
            patch.hunks.append(hunk)
        elif raw.startswith(b"Binary files "):
            patch.binary = True
    return patch
