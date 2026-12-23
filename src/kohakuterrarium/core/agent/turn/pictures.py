"""Pictures a creature is given become files of its session, like those of tools."""

import asyncio
import re
from pathlib import Path
from typing import Any

from kohakuterrarium.core.event_inbox import EventInbox
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.tools.output import materialize_image_part
from kohakuterrarium.llm.message import ImagePart, content_part_from_dict

FOLDER = "given_images"
# What every client shows and every provider takes; anything else stays inline.
_INLINE = re.compile(r"^data:image/(png|jpe?g|gif|webp);base64,", re.IGNORECASE)


def _inline_picture(item: Any) -> ImagePart | None:
    part = content_part_from_dict(item) if isinstance(item, dict) else item
    if isinstance(part, ImagePart) and _INLINE.match(part.url or ""):
        return part
    return None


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
    """:func:`pictures_as_files` in a thread, when there is an inline picture."""
    if store is None or not _has_inline(content):
        return content
    return await asyncio.to_thread(pictures_as_files, content, store)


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
