"""Other shapes of the same conversation, for services that refuse the usual one.

Every function returns the messages to send and leaves the given ones as they are.
"""

import hashlib
import re
from typing import Any

from kohakuterrarium.llm.openai.helpers import move_tool_result_images

_Messages = list[dict[str, Any]]

_REASONING = ("reasoning_content", "reasoning_details", "reasoning")
_SHORT_ID = re.compile(r"[A-Za-z0-9]{9}")
# What stands where a service wants a message that nobody wrote.
_READ = "(Results read.)"
_BEFORE = "(What was said before follows.)"
_GAP = "\n\n"


def has_reasoning(messages: _Messages) -> bool:
    """Whether an answer carries its thinking."""
    return any(
        any(field in message for field in _REASONING) or _thinks(message)
        for message in messages
        if message.get("role") == "assistant"
    )


def has_tool_images(messages: _Messages) -> bool:
    """Whether the result of a tool holds a picture."""
    return move_tool_result_images(messages) is not messages


def _thinks(message: dict[str, Any]) -> bool:
    content = message.get("content")
    return isinstance(content, list) and any(
        isinstance(part, dict) and part.get("type") == "thinking" for part in content
    )


def without_reasoning(messages: _Messages) -> _Messages:
    """No answer carries its thinking."""
    changed = []
    for message in messages:
        if message.get("role") == "assistant":
            message = {k: v for k, v in message.items() if k not in _REASONING}
            if _thinks(message):
                message["content"] = "".join(
                    part.get("text", "")
                    for part in message["content"]
                    if part.get("type") == "text"
                )
        changed.append(message)
    return changed


def with_all_reasoning(messages: _Messages) -> _Messages:
    """Every answer has thinking, also one that another model gave without it."""
    return [
        (
            {**message, "reasoning_content": " "}
            if message.get("role") == "assistant"
            and not message.get("reasoning_content")
            else message
        )
        for message in messages
    ]


def one_call_each(messages: _Messages) -> _Messages:
    """An answer with several calls becomes several, each followed by its result."""
    changed: _Messages = []
    at = 0
    while at < len(messages):
        message = messages[at]
        at += 1
        calls = message.get("tool_calls") or []
        if len(calls) < 2:
            changed.append(message)
            continue
        results = []
        while at < len(messages) and messages[at].get("role") == "tool":
            results.append(messages[at])
            at += 1
        rest = {"role": "assistant", "content": ""}
        for number, call in enumerate(calls):
            changed.append({**(rest if number else message), "tool_calls": [call]})
            changed += [r for r in results if r.get("tool_call_id") == call.get("id")]
    return changed


def _short(call_id: Any) -> str:
    text = str(call_id or "")
    if _SHORT_ID.fullmatch(text):
        return text
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:9]


def with_short_ids(messages: _Messages) -> _Messages:
    """Ids of calls are nine letters and digits."""
    changed = []
    for message in messages:
        if calls := message.get("tool_calls"):
            calls = [{**call, "id": _short(call.get("id"))} for call in calls]
            message = {**message, "tool_calls": calls}
        elif message.get("role") == "tool":
            message = {**message, "tool_call_id": _short(message.get("tool_call_id"))}
        changed.append(message)
    return changed


def one_system_message(messages: _Messages) -> _Messages:
    """A system message after the first becomes one of the user."""
    return [
        ({**m, "role": "user"} if at and m.get("role") == "system" else m)
        for at, m in enumerate(messages)
    ]


def system_into_user(messages: _Messages) -> _Messages:
    """What the system messages say stands before the first words of the user."""
    said = [m for m in messages if m.get("role") == "system"]
    rest = [m for m in messages if m.get("role") != "system"]
    if not said:
        return messages
    first = {"role": "user", "content": _joined([m["content"] for m in said])}
    if rest and rest[0].get("role") == "user":
        first["content"] = _joined([first["content"], rest.pop(0)["content"]])
    return [first, *rest]


def answer_after_tools(messages: _Messages) -> _Messages:
    """The user never speaks right after the result of a tool."""
    changed: _Messages = []
    for message in messages:
        if changed and message.get("role") == "user" and changed[-1]["role"] == "tool":
            changed.append({"role": "assistant", "content": _READ})
        changed.append(message)
    return changed


def alternating(messages: _Messages) -> _Messages:
    """After the system message, user and assistant take turns, the user first."""
    changed: _Messages = []
    for message in messages:
        last = changed[-1] if changed else None
        role = message.get("role")
        if role == "assistant" and (last is None or last["role"] == "system"):
            changed.append({"role": "user", "content": _BEFORE})
        elif (
            last is not None
            and role == last["role"]
            and role in ("user", "assistant")
            and not (message.get("tool_calls") or last.get("tool_calls"))
        ):
            whole = _joined([last["content"], message["content"]])
            changed[-1] = {**last, "content": whole}
            continue
        changed.append(message)
    return changed


def _joined(contents: list[Any]) -> Any:
    """Several contents as one: a text, or parts when one of them has parts."""
    if all(isinstance(content, str) for content in contents):
        return _GAP.join(content for content in contents if content)
    parts: list[Any] = []
    for content in contents:
        if isinstance(content, str):
            content = [{"type": "text", "text": content}] if content else []
        parts += content or []
    return parts


__all__ = [
    "alternating",
    "answer_after_tools",
    "has_reasoning",
    "has_tool_images",
    "move_tool_result_images",
    "one_call_each",
    "one_system_message",
    "system_into_user",
    "with_all_reasoning",
    "with_short_ids",
    "without_reasoning",
]
