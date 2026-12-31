"""Pictures and files a creature is given become files of its session, once each."""

import base64
import re
from collections.abc import Iterable
from functools import partial
from itertools import count
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.given.shelf import FILES, keep_file, numbered
from kohakuterrarium.core.incoming.pointing import is_pointing
from kohakuterrarium.core.tools.output import (
    artifact_served_url,
    materialize_file_part,
    materialize_image_part,
)
from kohakuterrarium.llm.media.played import VIDEO, kind_of
from kohakuterrarium.llm.media.reference import (
    artifact_reference,
    resolve_media_url,
    session_media_path,
)
from kohakuterrarium.llm.media.stored import (
    DELETED_SUFFIX,
    write_artifact_bytes,
)
from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    changed,
    content_part_from_dict,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.incoming.inbox import EventInbox

logger = get_logger(__name__)

mentioned = deferred("kohakuterrarium.session.store.records.mentions:mentioned")

PICTURES = "given_images"
FOLDERS = (PICTURES, FILES)
# The copies a creature opens and may change; the given ones stay what they were.
COPIES = "given_copies"
_COPY_DIGITS = 16
# What every client shows and every provider takes; anything else stays inline.
_INLINE = re.compile(r"^data:image/(png|jpe?g|gif|webp);base64,", re.IGNORECASE)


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
        called = f"{folder}/{numbered(name, number)}"
        copy = artifacts / called
        if copy.exists() and not unchanged:
            return copy
        raw = read_all(path) if raw is None else raw
        if not copy.exists():
            return write_artifact_bytes(artifacts, called, raw)
        if copy.is_file() and read_all(copy) == raw:
            return copy


def with_bytes(part: ImagePart, store: Any) -> ImagePart:
    """A picture of the session of ``store`` with its bytes, for a program that cannot
    open an address of KT (blocking)."""
    if (path := getattr(store, "path", None)) is None:
        return part
    find = partial(session_media_path, session_path=Path(path))
    url = resolve_media_url(part.url, find)
    return part if url == part.url else changed(part, url=url)


def _typed(item: Any) -> Any:
    return content_part_from_dict(item) if isinstance(item, dict) else item


def _is_inline(item: Any) -> bool:
    if kind_of(item):
        meta = item.get("meta") or {}
        inside = [*(meta.get("frames") or ()), meta.get("sound")]
        own = (item.get(item["type"]) or {}).get("url") or ""
        return own.startswith("data:") or any(map(_is_inline, filter(None, inside)))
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
    if kind_of(item):
        return _kept_recording(item, store)
    part = _typed(item)
    if isinstance(part, ImagePart):
        # The name does not tell the time, so the same picture is one file.
        stem = Path(part.source_name or "").stem or "image"
        kept = materialize_image_part(part, store, subdir=PICTURES, stem_hint=stem)
    else:
        kept = materialize_file_part(part, store)
    return kept.to_dict() if isinstance(item, dict) else kept


def _kept_recording(part: dict[str, Any], store: Any) -> dict[str, Any]:
    """A sound or a video whose bytes, pictures and sound are files."""
    held, meta = part[part["type"]], dict(part.get("meta") or {})
    if held["url"].startswith("data:"):
        raw = base64.b64decode(held["url"].partition(",")[2])
        ending = "mp4" if kind_of(part) == VIDEO else held["format"]
        stem = Path(meta.get("source_name") or "recording").stem
        name, path = keep_file(raw, f"{stem}.{ending}", store)
        held = {**held, "url": artifact_served_url(store, name, path)}
    if meta.get("frames"):
        meta["frames"] = [_kept(one, store) for one in meta["frames"]]
    if meta.get("sound"):
        meta["sound"] = _kept_recording(meta["sound"], store)
    return {**part, part["type"]: held, "meta": meta}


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


async def keep_waiting_given(inbox: "EventInbox", store: Any) -> None:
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
