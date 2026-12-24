"""The pictures of emoji and stickers, as the creature gets them with a text."""

import base64
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.unseen import agent_sees
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.studio.chat.conversation import SYMBOL, symbol_label

# So many new pictures come with one message; the others by their names.
MOST = 8


def symbol_parts(agent: Any, symbols: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each picture that is not in the conversation now, after its name."""
    if not (wanted := {one["key"]: one for one in symbols if one["view"]}):
        return []
    if not agent_sees(agent):
        return []
    known = _in_conversation(agent)
    new = [one for key, one in wanted.items() if f"{SYMBOL}:{key}" not in known]
    parts: list[dict[str, Any]] = []
    for symbol in new[:MOST]:
        try:
            data = base64.b64encode(Path(symbol["view"]).read_bytes()).decode("ascii")
        except OSError:
            continue
        parts.append({"type": "text", "text": symbol_label(symbol["token"])})
        parts.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{data}", "detail": "low"},
                "meta": {
                    "source_type": f"{SYMBOL}:{symbol['key']}",
                    "source_name": symbol["token"],
                },
            }
        )
    return parts


def _in_conversation(agent: Any) -> set[str]:
    return {
        part.source_type or ""
        for message in agent.controller.conversation.get_messages()
        if isinstance(message.content, list)
        for part in message.content
        if isinstance(part, ImagePart)
    }


__all__ = ["symbol_parts"]
