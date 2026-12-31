"""Pictures and files the user gives a Symbiont: kept with its record, and named with
their place when it reads the message."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.given.files import COPIES
from kohakuterrarium.core.given.shelf import (
    FILES,
    called,
    file_name,
    inline_bytes,
    keep_file,
    picture_bytes,
    picture_name,
)
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.llm.media.stored import (
    resolve_artifact_file,
    write_artifact_bytes,
)
from kohakuterrarium.llm.message import FilePart, ImagePart, content_part_from_dict
from kohakuterrarium.studio.symbionts.record import SymbiontFolder
from kohakuterrarium.terrarium.guest.given import piece_of
from kohakuterrarium.utils.media_types import media_type

_COPY_DIGITS = 16


class _Shelf:
    """The folder of one Symbiont, as :func:`keep_file` writes into it."""

    def __init__(self, folder: SymbiontFolder) -> None:
        self.artifacts_dir = folder.files

    def write_artifact(self, name: str, data: bytes) -> Path:
        return write_artifact_bytes(self.artifacts_dir, name, data)


def place_for(name: str) -> str:
    """The name below ``folder.files`` of a file that comes before its message."""
    return f"{FILES}/{uuid4().hex}/{file_name(name)}"


def keep(folder: SymbiontFolder, parts: Sequence[dict[str, Any]]) -> list[dict]:
    """The files of one message as its entry has them (requires blocking).

    ``url`` is what the user gave. ``place`` is where the Symbiont opens it, a copy that
    it may change, below ``folder.files``. A part carries its bytes, or as ``path`` a
    place of :func:`place_for`.
    """
    return [_kept(folder, part) for part in parts]


def _kept(folder: SymbiontFolder, raw: dict[str, Any]) -> dict[str, Any]:
    try:
        part = content_part_from_dict(raw)
        if isinstance(part, ImagePart):
            name, data = picture_name(part), picture_bytes(part)
        elif isinstance(part, FilePart):
            name, data = called(part), inline_bytes(part)
        else:
            raise TypeError("neither a picture nor a file")
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise InvalidRequestError("A file of this message cannot be read.") from exc
    if data is not None:
        given, path = keep_file(data, name, _Shelf(folder))
        # The parent folder is named after the content.
        place = f"{COPIES}/{path.parent.name[:_COPY_DIGITS]}/{path.name}"
        if not (folder.files / place).exists():
            write_artifact_bytes(folder.files, place, data)
    else:
        given = place = getattr(part, "path", None) or ""
        if not given.startswith(f"{FILES}/"):
            raise InvalidRequestError(f"{name} did not come with the message.")
        path = resolve_artifact_file(folder.files, given)
    said = part.source_name if isinstance(part, ImagePart) else part.name
    return {
        "name": said or path.name,
        "mime": media_type(path),
        "size": path.stat().st_size,
        "url": folder.address(given),
        "place": place,
    }


def named(folder: SymbiontFolder, entry: dict[str, Any]) -> tuple[str, list[dict]]:
    """What a Symbiont reads of the files of an entry, and the files (blocking)."""
    lines, files = [], []
    for number, one in enumerate(entry.get("files") or (), 1):
        path = folder.files / one["place"]
        if not path.is_file():
            lines.append(f"[A file that is not there any more: {one['name']}]")
            continue
        kind = "picture" if one["mime"].startswith("image/") else "file"
        lines += [f"Attached {kind}: {one['name']}", f"Path: {path}"]
        about = {key: one[key] for key in ("name", "mime")}
        files.append({"id": f"{entry['seq']}.{number}", "path": str(path), **about})
    return "\n".join(lines), files


def piece(folder: SymbiontFolder, file: str, at: int) -> dict[str, Any]:
    """The bytes from ``at`` on of the file that a message names by the id ``file``
    (requires blocking)."""
    seq, _, number = file.partition(".")
    if seq.isdecimal() and number.isdecimal():
        entry = next(iter(folder.timeline.after(int(seq) - 1)), None)
        if entry is not None and entry["seq"] == int(seq):
            for one in (entry.get("files") or [])[int(number) - 1 : int(number)]:
                path = folder.files / one["place"]
                if path.is_file():
                    return piece_of(path, one["name"], at)
    raise NotFoundError(
        f"No message to you has the file {file!r}. Take the id from the message: "
        "`kt-link read` prints it again."
    )


__all__ = ["keep", "named", "piece", "place_for"]
