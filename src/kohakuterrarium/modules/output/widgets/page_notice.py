"""The line of the chat for what a page sends to the creature."""

import json
from typing import Any

from kohakuterrarium.core.events import EventNotice

PAGE_MESSAGE = "page_message"
# The name under which a page reports an error of its script to a tool that waits for it.
PAGE_ERROR = "__error__"
MAX_SHOWN_CHARS = 2000


def _words(data: dict[str, Any]) -> str:
    """``data`` as ``people: 2, city: Kyoto``; a single ``value`` stands alone."""

    def text(value: Any) -> str:
        if isinstance(value, str):
            return value
        return json.dumps(value, ensure_ascii=False, default=str)

    if set(data) == {"value"}:
        words = text(data["value"])
    else:
        words = ", ".join(f"{key}: {text(value)}" for key, value in data.items())
    cut = len(words) > MAX_SHOWN_CHARS
    return words[: MAX_SHOWN_CHARS - 1] + "…" if cut else words


def page_notice(
    title: str, name: str, data: dict[str, Any], origin: str
) -> EventNotice | None:
    """The notice of a message, or ``None`` when no page's author named it."""
    if origin != "app" or name == PAGE_ERROR:
        return None
    label = f"{title} · {name}" if title else name
    return EventNotice(PAGE_MESSAGE, label, {"page": label, "content": _words(data)})
