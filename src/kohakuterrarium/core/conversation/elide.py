"""Elide stale tool-result content from a conversation.

Tool results are kept verbatim only until the model has answered them:
those behind its last message stay. Every earlier round is
reduced to a short head plus a recovery notice that names the
originating tool call (name + arguments), so the controller sees WHAT
it called. Full outputs stay in the session event log, where
``search_history`` finds them.
"""

import re
from collections.abc import Callable, Sequence, Set
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.compact.text import extract_message_text
from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.conversation.text_size import CHARS_PER_TOKEN, text_weight
from kohakuterrarium.llm.message import Message, TextPart, changed
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Marker embedded in every stub; also the idempotence signal for
# messages whose metadata was lost (e.g. a resume round-trip).
ELISION_MARKER = "[tool output elided"

HEAD_CHARS = 200
# A stub longer than this part of the output saves too little to lose it.
WORTH_IT = 0.75
MAX_DESC_CHARS = 80
# The line above each result of a round of calls that stood in the text.
_RESULT_OF = re.compile(r"^## (\w+)_[0-9a-f]{8} - ", re.MULTILINE)


def _calls_by_id(messages: Sequence[Message]) -> dict[str, dict]:
    """Every tool call by its id; of calls with one id that of the last message."""
    return {
        call.get("id"): call
        for message in messages
        for call in reversed(message.tool_calls or ())
    }


def _describe_call(call: dict | None) -> str:
    """'name(args…)' of the call that a result answers."""
    if call is None:
        return "a tool"
    fn = call.get("function") or {}
    args = fn.get("arguments") or ""
    if isinstance(args, dict):
        args = str(args)
    args = " ".join(str(args).split())
    if len(args) > MAX_DESC_CHARS:
        args = args[:MAX_DESC_CHARS] + "…"
    return f"{fn.get('name') or 'tool'}({args})"


def _is_tool_feedback(msg: Any) -> bool:
    if getattr(msg, "role", None) == "tool":
        return True
    meta = getattr(msg, "metadata", None)
    return isinstance(meta, dict) and meta.get("kind") == TOOL_FEEDBACK_KIND


def _stub(text: str, desc: str = "a tool") -> str:
    dropped = len(text) - HEAD_CHARS
    return (
        f"{text[:HEAD_CHARS]}\n… {ELISION_MARKER}: {dropped} more characters of "
        f"{desc}. search_history has them; repeat only a call that changes nothing]"
    )


def _of_tools(messages: Sequence[Message], names: Set[str]) -> set[int]:
    """The places of the messages that hold a result of one of these tools."""
    calls = set()
    for msg in messages:
        for call in getattr(msg, "tool_calls", None) or ():
            if (call.get("function") or {}).get("name") in names:
                calls.add(call.get("id"))
    found = set()
    for at, msg in enumerate(messages):
        if getattr(msg, "tool_call_id", None) in calls:
            found.add(at)
        elif _is_tool_feedback(msg):
            told = _RESULT_OF.findall(extract_message_text(msg) or "")
            if not names.isdisjoint(told):
                found.add(at)
    return found


def stale_results(
    messages: Sequence[Message], keep: Set[str] = frozenset()
) -> dict[int, Message]:
    """Stubs for the tool feedback before the model's last message, by their places.

    What follows that message the model has not read yet, also when the user
    added something behind it. Results of the tools named in ``keep`` stay whole.
    """
    tail = len(messages)
    while tail > 0 and messages[tail - 1].role != "assistant":
        tail -= 1

    stubs: dict[int, Message] = {}
    whole = _of_tools(messages, keep) if keep else ()
    calls = _calls_by_id(messages)
    for at, msg in enumerate(messages[:tail]):
        if not _is_tool_feedback(msg) or at in whole:
            continue
        if msg.metadata.get("tool_results_elided"):
            continue
        text = extract_message_text(msg) or ""
        if len(text) <= HEAD_CHARS or ELISION_MARKER in text[: HEAD_CHARS + 80]:
            continue
        call = calls.get(msg.tool_call_id) if msg.tool_call_id else None
        stub = _stub(text, _describe_call(call))
        if len(stub) > WORTH_IT * len(text):
            continue
        shorter = msg.with_metadata(tool_results_elided=True)
        stubs[at] = changed(shorter, content=stub)
    return stubs


def elide_stale_tool_results(conversation: Any, keep: Set[str] = frozenset()) -> int:
    """Stub out every tool-feedback message before the model's last message.

    Role, ``tool_call_id`` and message order are preserved, so provider
    pairing and index-based edit/regen flows are unaffected. Results of the
    tools named in ``keep`` stay whole. Returns the number of messages elided.
    """
    stubs = stale_results(conversation.get_messages(), keep)
    conversation.replace(stubs)
    if stubs:
        logger.debug("Stale tool results elided", count=len(stubs))
    return len(stubs)


def shorten_messages(conversation: Any, shorter: Callable[[str], str]) -> int:
    """Have ``shorter`` rewrite the text of every user message its model has answered.

    Tool results are left alone. Returns the number of messages that became shorter.
    """
    messages = conversation.get_messages()
    roles = [msg.role for msg in messages]
    tail = len(roles) - roles[::-1].index("assistant") if "assistant" in roles else 0
    others: dict[int, Message] = {}
    for at, msg in enumerate(messages[:tail]):
        if msg.role != "user" or _is_tool_feedback(msg):
            continue
        if isinstance(msg.content, str):
            content = shorter(msg.content)
        else:
            content = [
                (
                    replace(part, text=shorter(part.text))
                    if type(part) is TextPart
                    else part
                )
                for part in msg.content
            ]
        if content != msg.content:
            others[at] = changed(msg, content=content)
    conversation.replace(others)
    return len(others)


def estimate_message_tokens(msg: Any) -> int:
    """Conservatively estimate one message's model-visible tokens."""
    if getattr(msg, "fitted", None) is not None:
        msg = msg.as_sent()
    total_chars = text_weight(extract_message_text(msg) or "")
    parts = getattr(msg, "content", None)
    for part in parts if isinstance(parts, list) else ():
        for one in (getattr(part, "shown", None) or {}).get("parts", ()):
            total_chars += text_weight(one.get("text") or "")
    for call in getattr(msg, "tool_calls", None) or []:
        fn = call.get("function") or {}
        args = fn.get("arguments") or ""
        if not isinstance(args, str):
            args = str(args)
        total_chars += text_weight(args)
    return max(1, int(total_chars / CHARS_PER_TOKEN))


def estimate_messages_tokens(messages: list[Any]) -> int:
    """Conservatively estimate a sequence of model-visible messages."""
    return sum(estimate_message_tokens(msg) for msg in messages)


def estimate_tokens(conversation: Any) -> int:
    """Conservative prompt-token estimate for a rebuilt conversation."""
    return estimate_messages_tokens(conversation.get_messages())


def may_elide(controller: Any) -> bool:
    """Whether the config of ``controller`` lets old tool results be shortened."""
    if controller is None:
        return False
    config = getattr(controller, "config", None)
    return config is None or bool(getattr(config, "elide_tool_results", True))


def elide_after_compact(controller: Any, keep: Set[str] = frozenset()) -> int:
    """Elide stale tool results after a compact splice (compact companion).

    Compact summarizes the compact zone but leaves the live zone (recent
    turns) untouched; eliding there makes the post-compact prompt actually
    drop below the threshold instead of re-triggering compaction. Respects
    ``controller.config.elide_tool_results`` (absent config defaults to on).
    """
    if not may_elide(controller):
        return 0
    return elide_stale_tool_results(controller.conversation, keep)
