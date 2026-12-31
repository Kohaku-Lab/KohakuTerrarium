"""The pictures and files in the messages of a guest: named with their place, and brought
to a guest on another computer."""

import base64
from pathlib import Path
from typing import Any, NamedTuple

from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    TextPart,
    normalize_content_parts,
)

#: So much of a file goes in one answer.
PIECE_BYTES = 8 * 1024 * 1024


class _Read(NamedTuple):
    """A message as a guest reads it: its lines, and its files by their path."""

    lines: list[str]
    files: dict[str, str]


def _read(content: Any, agent: Any) -> _Read:
    lines, files = [], {}
    for part in normalize_content_parts(content) or ():
        if not isinstance(part, (FilePart, ImagePart)):
            lines.append(render_content_text([part]))
            continue
        text, path = agent.controller.given.placed(part)
        lines.append(text)
        name = part.source_name if isinstance(part, ImagePart) else part.name
        if path and Path(path).is_file():
            files.setdefault(path, name or Path(path).name)
    return _Read(lines, files)


def told(content: Any, ref: str, agent: Any) -> tuple[str, list[dict[str, str]]]:
    """A message as text, and its files: ``name``, ``path`` on this machine and the ``id``
    under which a guest elsewhere gets it, ``ref`` with a number (blocking)."""
    if not isinstance(content, list):
        return render_content_text(content), []
    read = _read(content, agent)
    files = [
        {"id": f"{ref}.{number}", "name": name, "path": path}
        for number, (path, name) in enumerate(read.files.items(), 1)
    ]
    return "\n".join(filter(None, read.lines)), files


def with_files(text: str, files: tuple[FilePart | ImagePart, ...]) -> str | list[dict]:
    """The content of a message as the record keeps it."""
    if not files:
        return text
    words = [TextPart(text=text)] if text else []
    return [part.to_dict() for part in (*words, *files)]


def _is_kept(path: str, store: Any) -> bool:
    """Whether KT keeps a file beside the sessions of the account."""
    if store is None:
        return False
    folder = Path(store.path).resolve().parent
    parents = Path(path).resolve().parents
    return any(one.parent == folder and one.suffix == ".artifacts" for one in parents)


def piece(content: Any, number: int, at: int, agent: Any) -> dict[str, Any]:
    """The bytes from ``at`` on of the ``number``-th file of a message (blocking)."""
    files = [*_read(content, agent).files.items()] if isinstance(content, list) else []
    if not 0 < number <= len(files):
        raise NotFoundError("This message has no such file, or the file is gone.")
    path, name = files[number - 1]
    limits = agent.limits
    if limits is not None and not _is_kept(path, agent.session_store):
        if limits.refusal(path):
            raise InvalidRequestError(f"{name} is in a folder that is closed to you.")
    return piece_of(path, name, at)


def read_at(body: dict[str, Any]) -> int:
    """After how many bytes the piece begins that a request asks for."""
    try:
        return int(body.get("at") or 0)
    except (TypeError, ValueError) as exc:
        raise InvalidRequestError(
            "`at` is the number of bytes to begin after."
        ) from exc


def piece_of(path: str | Path, name: str, at: int) -> dict[str, Any]:
    """What one answer has of the file ``path`` (blocking)."""
    with open(path, "rb") as file:
        size = file.seek(0, 2)
        file.seek(max(0, at))
        data = file.read(PIECE_BYTES)
    return {"name": name, "size": size, "data": base64.b64encode(data).decode("ascii")}


__all__ = ["piece", "piece_of", "read_at", "told", "with_files"]
