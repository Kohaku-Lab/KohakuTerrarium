"""What the user looks at with a question, as it was when the creature asked."""

import asyncio
import hashlib
import re
from pathlib import Path
from typing import Any

from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.modules.tool.base import ToolContext, resolve_tool_path
from kohakuterrarium.session.pearls.book import pearl_book
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A larger file is only named.
MAX_COPIED = 50 * 1024 * 1024
_LINK = re.compile(r"https?://\S+", re.IGNORECASE)
_NUMBERED = re.compile(r"(.+?)(?: version |@)(\d+)")


async def shown_items(
    entries: list[Any], context: ToolContext | None, question_id: str
) -> list[dict[str, Any]]:
    """Every entry of ``show`` pinned to what it is now.

    Raises ``ValueError`` for one that is no link, file or pearl.
    """
    return [
        await _item(str(one).strip(), context, question_id)
        for one in entries
        if str(one).strip()
    ]


async def _item(
    text: str, context: ToolContext | None, question_id: str
) -> dict[str, Any]:
    if _LINK.fullmatch(text):
        return {"kind": "link", "url": text}
    agent = getattr(context, "agent", None) if context else None
    if agent is not None and (pearl := await _pearl(agent, text)) is not None:
        return pearl
    try:
        path = resolve_tool_path(text, context)
        found = await asyncio.to_thread(path.is_file)
    except (OSError, ValueError):
        found = False
    if not found:
        raise ValueError(f"`show` has no file, pearl or link {text!r}")
    guard = getattr(context, "path_guard", None)
    if guard is not None and (refused := guard.check(str(path))):
        raise ValueError(refused)
    folder = getattr(context, "working_dir", None)
    inside = folder is not None and path.is_relative_to(folder)
    name = path.relative_to(folder).as_posix() if inside else str(path)
    store = getattr(agent, "session_store", None)
    return await _file(path, name, store, question_id)


async def _pearl(agent: Any, text: str) -> dict[str, Any] | None:
    named = _NUMBERED.fullmatch(text)
    pearl_id, number = (named[1], int(named[2])) if named else (text, None)
    version = await pearl_book(agent).version(pearl_id, number)
    if version is None:
        return None
    return {
        "kind": "pearl",
        "pearl_id": version.pearl_id,
        "version_id": version.ids[-1],
        "number": version.number,
        "title": version.title,
        "pearl_kind": version.kind,
        "creature": version.creature,
    }


async def _file(path: Path, name: str, store: Any, question_id: str) -> dict[str, Any]:
    item: dict[str, Any] = {"kind": "file", "path": str(path), "name": name}
    size = (await asyncio.to_thread(path.stat)).st_size
    if size > MAX_COPIED:
        return item | {"size": size}
    data = await asyncio.to_thread(path.read_bytes)
    digest = hashlib.sha256(data).hexdigest()
    item |= {"size": size, "sha256": digest}
    if store is None or not hasattr(store, "write_artifact"):
        return item
    safe = re.sub(r"[^\w.-]", "_", path.name) or "file"
    relative = f"questions/{question_id}/{digest[:16]}/{safe}"
    try:
        written = await asyncio.to_thread(store.write_artifact, relative, data)
    except Exception as error:
        logger.warning("A shown file was not copied", error=str(error))
        return item
    return item | {"url": artifact_served_url(store, relative, written)}


__all__ = ["shown_items"]
