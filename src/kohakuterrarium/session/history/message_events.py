"""Events made from the messages of a saved conversation."""

from typing import Any


def events_of_message(msg: dict[str, Any]) -> list[tuple[str, dict]]:
    """The events that replay to ``msg``, as ``(type, data)``."""
    role = (msg.get("role") or "").lower()
    content = msg.get("content", "")
    tool_calls = msg.get("tool_calls")
    name = msg.get("name", "")
    tool_call_id = msg.get("tool_call_id", "") or msg.get("call_id", "")

    if role == "system":
        return [("system_prompt_set", {"content": content})]
    if role == "user":
        return [("user_message", {"content": content})]
    if role == "assistant":
        events: list[tuple[str, dict]] = []
        text = content if isinstance(content, str) else ""
        if text:
            events.append(("text_chunk", {"content": text, "chunk_seq": 0}))
        if tool_calls:
            events.append(
                (
                    "assistant_tool_calls",
                    {"tool_calls": tool_calls, "content": text},
                )
            )
        if not events:
            events.append(("text_chunk", {"content": "", "chunk_seq": 0}))
        return events
    if role == "tool":
        return [
            (
                "tool_result",
                {
                    "name": name,
                    "call_id": tool_call_id,
                    "output": content,
                },
            )
        ]
    return []
