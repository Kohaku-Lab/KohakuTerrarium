"""Messages from elsewhere, made fit for a conversation: calls and their answers in pairs."""

from collections import Counter
from collections.abc import Collection, Sequence
from typing import Any

from kohakuterrarium.core.jobs.label import canonical_tool_name
from kohakuterrarium.llm.message import Message, TextPart, changed
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Between the id of a call and its number, when others of the same answer have that id too.
_AGAIN = "\0"


def normalize_tool_names(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Repair legacy tool labels without modifying the source or provider state."""
    normalized = []
    for message in messages:
        result = message
        if message.get("role") != "tool" and not message.get("tool_calls"):
            normalized.append(message)
            continue
        if message.get("role") == "tool" and isinstance(message.get("name"), str):
            name = canonical_tool_name(message["name"])
            if name != message["name"]:
                result = {**result, "name": name}
        calls = message.get("tool_calls") or []
        repaired = []
        for call in calls:
            function = call.get("function") or {}
            name = function.get("name")
            canonical = canonical_tool_name(name) if isinstance(name, str) else name
            repaired.append(
                {**call, "function": {**function, "name": canonical}}
                if canonical != name
                else call
            )
        if any(a is not b for a, b in zip(calls, repaired)):
            result = {**result, "tool_calls": repaired}
        normalized.append(result)
    return normalized


def is_empty_content(content: Any) -> bool:
    """Whether content has no visible text and nothing beside text."""
    if isinstance(content, list):
        return all(map(_says_nothing, content))
    return content is None or isinstance(content, str) and not content.strip()


def _says_nothing(part: Any) -> bool:
    if isinstance(part, dict):
        is_text, text = part.get("type") == "text", part.get("text")
    else:
        is_text, text = isinstance(part, TextPart), getattr(part, "text", "")
    return is_text and not (text or "").strip()


def call_names(message: Message) -> list[str]:
    """A name for each call of an answer: its id, with a number where another has it too."""
    seen: Counter[str] = Counter()
    names = []
    for call in message.tool_calls or ():
        given = call.get("id") or ""
        names.append(f"{given}{_AGAIN}{seen[given]}" if seen[given] else given)
        seen[given] += 1
    return names


def answered_name(message: Message, before: Sequence[Message]) -> str:
    """The name of the call that a tool message behind ``before`` answers."""
    given, again = message.tool_call_id or "", 0
    for other in reversed(before):
        if other.role != "tool":
            break
        again += other.tool_call_id == given
    return f"{given}{_AGAIN}{again}" if again else given


def open_calls(messages: Sequence[Message]) -> tuple[int, list[str]]:
    """Where the latest calls stand in ``messages``, and the names of those without an
    answer."""
    at = len(messages) - 1
    while at > 0 and messages[at].role == "tool":
        at -= 1
    if at < 0:
        return 0, []
    behind = range(at + 1, len(messages))
    answered = {answered_name(messages[n], messages[at + 1 : n]) for n in behind}
    return at, [name for name in call_names(messages[at]) if name not in answered]


def without_calls(message: Message, dropped: Collection[str]) -> Message | None:
    """An answer without these of its calls; None when nothing of it is left."""
    named = zip(call_names(message), message.tool_calls or ())
    kept = [call for name, call in named if name not in dropped]
    if not kept and is_empty_content(message.content):
        return None
    return changed(message, tool_calls=kept or None)


def mended(messages: Sequence[Message], *, keep_open: bool = True) -> list[Message]:
    """``messages`` with every call and its answer, and neither without the other.

    An answer stands directly behind its calls. ``keep_open`` leaves the calls at the
    end alone, whose answers may still come.
    """
    found: list[Message] = []

    def close(also_open: bool) -> None:
        at, names = open_calls(found)
        gone = [one for one in names if also_open or not one.partition(_AGAIN)[0]]
        if gone:
            logger.warning("Calls without an answer left out", count=len(gone))
            found[at : at + 1] = filter(None, [without_calls(found[at], gone)])

    for message in messages:
        if message.role != "tool":
            close(True)
        elif not message.tool_call_id or (
            answered_name(message, found) not in open_calls(found)[1]
        ):
            logger.warning("An answer without a call left out")
            continue
        found.append(message)
    close(not keep_open)
    return found


__all__ = [
    "answered_name",
    "call_names",
    "is_empty_content",
    "mended",
    "normalize_tool_names",
    "open_calls",
    "without_calls",
]
