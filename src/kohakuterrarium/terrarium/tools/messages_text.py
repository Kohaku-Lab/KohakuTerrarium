"""Channel messages as the text a creature reads."""

import json
from datetime import datetime
from typing import Any

from kohakuterrarium.core.channel import plain_text, short_id

CONTINUATION = "  "


def message_line(message: dict[str, Any], *, clock: str = "") -> str:
    """``[sender #id] text``; later lines are indented under the first."""
    head = str(message.get("sender") or "")
    if message.get("message_id"):
        head += f" #{short_id(message['message_id'])}"
    if clock:
        head += f" {clock}"
    if message.get("reply_to"):
        head += f", reply to #{short_id(message['reply_to'])}"
    if message.get("decided"):
        head += ", decision"
    return f"[{head}] {_body(message.get('content'))}"


def message_lines(messages: list[dict[str, Any]]) -> list[str]:
    """One line for each message with its time, and one where a day begins."""
    lines, day = [], ""
    for message in messages:
        at = datetime.fromtimestamp(float(message.get("ts") or 0))
        if f"{at:%Y-%m-%d}" != day:
            day = f"{at:%Y-%m-%d}"
            lines.append(f"## {day}")
        lines.append(message_line(message, clock=f"{at:%H:%M}"))
    return lines


def _body(content: Any) -> str:
    if isinstance(content, list):
        content = plain_text(content)
    elif not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False, default=str)
    return content.replace("\n", "\n" + CONTINUATION)
