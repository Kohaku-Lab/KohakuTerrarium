"""Pictures a creature is given become files of its session, like those of tools."""

import re
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import Any

from kohakuterrarium.core.event_inbox import EventInbox
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.tools.output import materialize_image_part
from kohakuterrarium.llm.media.reference import artifact_reference
from kohakuterrarium.llm.message import ImagePart, content_part_from_dict
from kohakuterrarium.session.store.records.artifacts import DELETED_SUFFIX
from kohakuterrarium.session.store.records.mentions import mentioned
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FOLDER = "given_images"
# What every client shows and every provider takes; anything else stays inline.
_INLINE = re.compile(r"^data:image/(png|jpe?g|gif|webp);base64,", re.IGNORECASE)


def _picture(item: Any) -> ImagePart | None:
    part = content_part_from_dict(item) if isinstance(item, dict) else item
    return part if isinstance(part, ImagePart) else None


def _inline_picture(item: Any) -> ImagePart | None:
    part = _picture(item)
    return part if part and _INLINE.match(part.url or "") else None


def _has_inline(content: Any) -> bool:
    return isinstance(content, list) and any(map(_inline_picture, content))


def _kept(item: Any, store: Any) -> Any:
    if (part := _inline_picture(item)) is None:
        return item
    # The name does not tell the time, so the same picture is one file.
    stem = Path(part.source_name or "").stem or "image"
    kept = materialize_image_part(part, store, subdir=FOLDER, stem_hint=stem)
    return kept.to_dict() if isinstance(item, dict) else kept


def pictures_as_files(content: Any, store: Any) -> Any:
    """``content`` with each inline picture replaced by its file (require blocking)."""
    if store is None or not isinstance(content, list):
        return content
    return [_kept(item, store) for item in content]


async def keep_pictures(content: Any, store: Any) -> Any:
    """:func:`pictures_as_files` in the thread of ``store``; as it is when that fails."""
    if store is None or not _has_inline(content):
        return content
    try:
        return await store.run(pictures_as_files, content, store)
    except Exception as exc:
        logger.warning("a given picture is not a file", error=str(exc))
        return content


def _digests(content: Any) -> set[str]:
    """The given pictures of ``content``, by the folder that holds the files of each."""
    found = set()
    for part in map(_picture, content if isinstance(content, list) else ()):
        reference = artifact_reference(part.url or "") if part else None
        place = PurePosixPath(reference[1]).parts if reference else ()
        if len(place) == 3 and place[0] == FOLDER:
            found.add(place[1])
    return found


def drop_unused_pictures(content: Any, store: Any, waiting: Iterable[Any]) -> None:
    """Delete the given pictures of ``content`` that nothing else has (blocking).

    ``waiting`` is what events hold that no record of the session has yet.
    """
    pictures = _digests(content)
    if not pictures:
        return
    for other in waiting:
        pictures -= _digests(pictures_as_files(other, store))
    for picture in pictures - mentioned(store, pictures):
        for path in (store.artifacts_dir / FOLDER / picture).iterdir():
            if not path.name.endswith(DELETED_SUFFIX):
                store.delete_artifact(f"{FOLDER}/{picture}/{path.name}")


async def keep_waiting_pictures(inbox: EventInbox, store: Any) -> None:
    """Make files of the pictures in ``inbox`` before a turn takes their events.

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
        kept = await keep_pictures(content, store)
        tried += [content, kept]
        if event.content is content:
            event.content = kept
