"""Pictures a model generates, kept as image pearls."""

import re
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.core.conversation.continuation import selected_branch_view
from kohakuterrarium.session.pearls.read import pearl_with_content
from kohakuterrarium.session.pearls.record import (
    IMAGE_TYPES,
    image_pearl_id,
    new_version,
    publish_version,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Metadata of a tool result with pictures: their title and what they were made from.
MADE_OF = "_made_of"
MAX_TITLE = 60
_DIGEST = re.compile(r"/([0-9a-f]{64})/")


def content_digest(url: str) -> str:
    """The content hash inside the URL of a stored picture, or an empty string."""
    found = _DIGEST.search(url or "")
    return found.group(1) if found else ""


async def keep_generated(
    agent: Any, urls: list[str], title: str, sources: list[str] | None = None
) -> None:
    """Make each stored picture in ``urls`` a pearl titled ``title``.

    ``sources`` are the content hashes of the pictures it was made from. One
    picture made from one that a pearl holds is that pearl's next version.
    """
    store = getattr(agent, "session_store", None)
    if store is None or not hasattr(store, "event_digest"):
        return
    try:
        pearl_id = ""
        if len(urls) == 1 and sources and len(sources) == 1 and sources[0]:
            pearl_id = await store.run(
                pearl_with_content,
                store,
                agent.config.name,
                sources[0],
                selected_branch_view(agent),
            )
        for url in urls:
            await _keep(agent, store, url, title, pearl_id)
    except Exception as e:  # noqa: BLE001 - the picture itself is already delivered
        logger.warning("Generated picture not kept as a pearl", error=str(e))


async def _keep(agent: Any, store: Any, url: str, title: str, pearl_id: str) -> None:
    _, stored, path = url.partition("/artifacts/")
    if not stored:
        return
    artifact = unquote(path)
    name = PurePosixPath(artifact)
    # The page already shows the picture in the message, so no card is due.
    version = new_version(
        pearl_id or image_pearl_id(artifact),
        "image",
        " ".join(title.split())[:MAX_TITLE] or name.name,
        artifact,
        media_type=IMAGE_TYPES.get(name.suffix.lstrip(".").lower(), "image/png"),
        size=(Path(store.artifacts_dir) / artifact).stat().st_size,
        change={"kind": "edited"} if pearl_id else None,
        surface="canvas" if pearl_id else "chat",
    )
    await publish_version(agent, version)


__all__ = ["MADE_OF", "content_digest", "keep_generated"]
