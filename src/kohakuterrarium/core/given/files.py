"""Pictures and files a creature is given become files of its session, once each."""

import base64
import hashlib
import re
from collections.abc import Iterable
from itertools import count
from pathlib import Path, PurePosixPath
from typing import Any

from kohakuterrarium.core.event_inbox import EventInbox
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.pointing import is_pointing
from kohakuterrarium.core.tools.output import (
    artifact_served_url,
    materialize_image_part,
)
from kohakuterrarium.llm.media.reference import (
    artifact_reference,
    session_media_path,
)
from kohakuterrarium.llm.message import FilePart, ImagePart, content_part_from_dict
from kohakuterrarium.session.store.records.artifacts import (
    DELETED_SUFFIX,
    write_artifact_bytes,
)
from kohakuterrarium.session.store.records.mentions import mentioned
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

PICTURES, FILES = FOLDERS = ("given_images", "given_files")
# The copies a creature opens and may change; the given ones stay what they were.
COPIES = "given_copies"
_COPY_DIGITS = 16
# What every client shows and every provider takes; anything else stays inline.
_INLINE = re.compile(r"^data:image/(png|jpe?g|gif|webp);base64,", re.IGNORECASE)
_STEM_CHARS, _SUFFIX_CHARS = 60, 20
# The fields of a file part that hold its content.
_HELD = ("content", "data_base64", "encoding", "is_inline")


def file_name(given: str) -> str:
    """``given`` as the name of a file on any system."""
    name = given.replace("\\", "/").rpartition("/")[2]
    name = re.sub(r"[^\w.\- ()]", "_", name).strip(". ") or "file"
    suffix = Path(name).suffix[:_SUFFIX_CHARS]
    stem = name[: -len(suffix)] if suffix else name
    return f"{stem[:_STEM_CHARS].rstrip('. ') or 'file'}{suffix}"


def inline_bytes(part: FilePart) -> bytes | None:
    """The bytes a file part carries itself; None when it names a file."""
    if part.path or is_pointing(part):
        return None
    if part.data_base64 is not None:
        return base64.b64decode(part.data_base64)
    return None if part.content is None else part.content.encode("utf-8")


def _numbered(name: str, number: int) -> str:
    suffix = Path(name).suffix
    return name if number == 1 else f"{Path(name).stem} ({number}){suffix}"


def _given_as(address: str) -> tuple[str, str, str] | None:
    """The folder, digest and name of the given file at ``address``; None for others."""
    reference = artifact_reference(address or "")
    place = PurePosixPath(reference[1]).parts if reference else ()
    return place if len(place) == 3 and place[0] in FOLDERS else None


def own_copy(address: str, session_path: Path, *, unchanged: bool = False) -> Path:
    """The creature's own copy of the given file at ``address`` (blocking).

    It is in the session that has the given file, so a fork beside it opens the same.
    With ``unchanged`` it is one that nobody has changed. A file that was not kept
    here as a given one is its own copy. Raises as :func:`session_media_path` does.
    """
    path = session_media_path(address, session_path=session_path)
    if path is None or (given := _given_as(address)) is None:
        return path
    _, digest, name = given
    folder = f"{COPIES}/{digest[:_COPY_DIGITS]}"
    artifacts = path.parents[2]
    raw = None
    for number in count(1):
        called = f"{folder}/{_numbered(name, number)}"
        copy = artifacts / called
        if copy.exists() and not unchanged:
            return copy
        raw = path.read_bytes() if raw is None else raw
        if not copy.exists():
            return write_artifact_bytes(artifacts, called, raw)
        if copy.is_file() and copy.read_bytes() == raw:
            return copy


def keep_file(raw: bytes, name: str, shelf: Any) -> tuple[str, Path]:
    """Write a given file into ``shelf`` once; its name there and its path (blocking).

    A copy that somebody changed there stays as it is.
    """
    name = file_name(name)
    folder = f"{FILES}/{hashlib.sha256(raw).hexdigest()}"
    for number in count(1):
        called = _numbered(name, number)
        path = shelf.artifacts_dir / folder / called
        if not path.exists():
            return f"{folder}/{called}", shelf.write_artifact(f"{folder}/{called}", raw)
        if path.is_file() and path.read_bytes() == raw:
            return f"{folder}/{called}", path


def _typed(item: Any) -> Any:
    return content_part_from_dict(item) if isinstance(item, dict) else item


def _is_inline(item: Any) -> bool:
    part = _typed(item)
    if isinstance(part, ImagePart):
        return bool(_INLINE.match(part.url or ""))
    held = isinstance(part, FilePart) and not part.path and not is_pointing(part)
    return held and (part.data_base64 is not None or part.content is not None)


def _has_inline(content: Any) -> bool:
    return isinstance(content, list) and any(map(_is_inline, content))


def _kept(item: Any, store: Any) -> Any:
    if not _is_inline(item):
        return item
    part = _typed(item)
    if isinstance(part, ImagePart):
        # The name does not tell the time, so the same picture is one file.
        stem = Path(part.source_name or "").stem or "image"
        kept = materialize_image_part(part, store, subdir=PICTURES, stem_hint=stem)
    else:
        raw = inline_bytes(part)
        name, path = keep_file(raw, part.name or "", store)
        said = part.to_dict()
        file = {key: said["file"][key] for key in said["file"] if key not in _HELD}
        file |= {"path": artifact_served_url(store, name, path), "size": len(raw)}
        kept = content_part_from_dict({**said, "file": file})
    return kept.to_dict() if isinstance(item, dict) else kept


def as_session_files(content: Any, store: Any) -> Any:
    """``content`` with each inline picture and file replaced by its file (blocking)."""
    if store is None or not isinstance(content, list):
        return content
    return [_kept(item, store) for item in content]


async def keep_given(content: Any, store: Any) -> Any:
    """:func:`as_session_files` in the thread of ``store``; as it is when that fails."""
    if store is None or not _has_inline(content):
        return content
    try:
        return await store.run(as_session_files, content, store)
    except Exception as exc:
        logger.warning("a given picture or file is not on disk", error=str(exc))
        return content


def _digests(content: Any) -> set[tuple[str, str]]:
    """What ``content`` has of the given files, by the two folders each is in."""
    found = set()
    for part in map(_typed, content if isinstance(content, list) else ()):
        address = part.url if isinstance(part, ImagePart) else getattr(part, "path", "")
        if given := _given_as(address):
            found.add(given[:2])
    return found


def drop_unused(content: Any, store: Any, waiting: Iterable[Any]) -> None:
    """Delete the given files of ``content`` that nothing else has (blocking).

    ``waiting`` is what events hold that no record of the session has yet.
    """
    given = _digests(content)
    if not given:
        return
    for other in waiting:
        given -= _digests(as_session_files(other, store))
    known = mentioned(store, {digest for _, digest in given})
    for folder, digest in given:
        if digest in known:
            continue
        for path in (store.artifacts_dir / folder / digest).iterdir():
            if not path.name.endswith(DELETED_SUFFIX):
                store.delete_artifact(f"{folder}/{digest}/{path.name}")


async def keep_waiting_given(inbox: EventInbox, store: Any) -> None:
    """Make files of what is given in ``inbox`` before a turn takes its events.

    What is stopped meanwhile stays in the inbox, and an edit made meanwhile wins.
    """
    tried: list[Any] = []

    def is_new(event: TriggerEvent) -> bool:
        known = any(event.content is content for content in tried)
        return not known and _has_inline(event.content)

    while store is not None:
        waiting = (envelope.event for envelope in inbox.envelopes())
        event = next(filter(is_new, waiting), None)
        if event is None:
            return
        content = event.content
        kept = await keep_given(content, store)
        tried += [content, kept]
        if event.content is content:
            event.content = kept
