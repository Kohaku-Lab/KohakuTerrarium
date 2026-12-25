"""Elide stale tool-result content from a conversation.

Tool results are kept verbatim only until the model has answered them:
those behind its last message stay. Every earlier round is
reduced in place to a short head plus a recovery notice that names the
originating tool call (name + arguments), so the controller sees WHAT
it called and can re-run exactly that call instead of guessing. Full
outputs stay in the session event log, so the agent can re-run the tool
or use ``search_history`` to get them back.
"""

import re
from collections.abc import Set
from typing import Any

from kohakuterrarium.core.compact.text import extract_message_text
from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.conversation.text_size import CHARS_PER_TOKEN, text_weight
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Marker embedded in every stub; also the idempotence signal for
# messages whose metadata was lost (e.g. a resume round-trip).
ELISION_MARKER = "[tool output elided"

HEAD_CHARS = 200
# Below this size a stub saves nothing — leave the message alone.
MIN_ELIDABLE_CHARS = 320
MAX_DESC_CHARS = 80
# The line above each result of a round of calls that stood in the text.
_RESULT_OF = re.compile(r"^## (\w+)_[0-9a-f]{8} - ", re.MULTILINE)


def _describe_tool_call(conversation, tool_call_id):
    """Recover 'name(args…)' for a tool message from the matching assistant call."""
    if not tool_call_id:
        return "a tool"
    for msg in reversed(conversation.get_messages()):
        calls = getattr(msg, "tool_calls", None)
        if not calls:
            continue
        for call in calls:
            if call.get("id") != tool_call_id:
                continue
            fn = call.get("function") or {}
            name = fn.get("name") or "tool"
            args = fn.get("arguments") or ""
            if isinstance(args, dict):
                args = str(args)
            args = " ".join(str(args).split())
            if len(args) > MAX_DESC_CHARS:
                args = args[:MAX_DESC_CHARS] + "…"
            return f"{name}({args})"
    return "a tool"


def _is_tool_feedback(msg: Any) -> bool:
    if getattr(msg, "role", None) == "tool":
        return True
    meta = getattr(msg, "metadata", None)
    return isinstance(meta, dict) and meta.get("kind") == TOOL_FEEDBACK_KIND


def _stub(text: str, desc: str = "a tool") -> str:
    dropped = len(text) - HEAD_CHARS
    return (
        f"{text[:HEAD_CHARS]}\n… {ELISION_MARKER} — {dropped} chars dropped "
        f"from {desc}. Re-run the tool or use search_history if the full output is needed again]"
    )


def _of_tools(conversation: Any, names: Set[str]) -> set[int]:
    """The ``id()`` of the messages that hold a result of one of these tools."""
    messages, calls = conversation.get_messages(), set()
    for msg in messages:
        for call in getattr(msg, "tool_calls", None) or ():
            if (call.get("function") or {}).get("name") in names:
                calls.add(call.get("id"))
    found = set()
    for msg in messages:
        if getattr(msg, "tool_call_id", None) in calls:
            found.add(id(msg))
        elif _is_tool_feedback(msg):
            told = _RESULT_OF.findall(extract_message_text(msg) or "")
            if not names.isdisjoint(told):
                found.add(id(msg))
    return found


def elide_stale_tool_results(conversation: Any, keep: Set[str] = frozenset()) -> int:
    """Stub out every tool-feedback message before the model's last message.

    What follows that message the model has not read yet, also when the user
    added something behind it. Content is rewritten in place —
    role, ``tool_call_id`` and message order are preserved, so provider
    pairing and index-based edit/regen flows are unaffected. Results of the
    tools named in ``keep`` stay whole. Returns the number of messages elided.
    """
    messages = conversation.get_messages()
    tail = len(messages)
    while tail > 0 and getattr(messages[tail - 1], "role", None) != "assistant":
        tail -= 1

    elided = 0
    whole = _of_tools(conversation, keep) if keep else ()
    for msg in messages[:tail]:
        if not _is_tool_feedback(msg) or id(msg) in whole:
            continue
        meta = getattr(msg, "metadata", None)
        if isinstance(meta, dict) and meta.get("tool_results_elided"):
            continue
        text = extract_message_text(msg) or ""
        if len(text) < MIN_ELIDABLE_CHARS or ELISION_MARKER in text[: HEAD_CHARS + 80]:
            continue
        msg.content = _stub(
            text,
            _describe_tool_call(conversation, getattr(msg, "tool_call_id", None)),
        )
        if isinstance(meta, dict):
            meta["tool_results_elided"] = True
        elided += 1

    if elided:
        conversation._metadata.total_chars = conversation.get_context_length()
        logger.debug("Stale tool results elided", count=elided)
    return elided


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


def elide_after_compact(controller: Any, keep: Set[str] = frozenset()) -> int:
    """Elide stale tool results after a compact splice (compact companion).

    Compact summarizes the compact zone but leaves the live zone (recent
    turns) untouched; eliding there makes the post-compact prompt actually
    drop below the threshold instead of re-triggering compaction. Respects
    ``controller.config.elide_tool_results`` (absent config defaults to on).
    """
    if controller is None:
        return 0
    config = getattr(controller, "config", None)
    if config is not None and not getattr(config, "elide_tool_results", True):
        return 0
    return elide_stale_tool_results(controller.conversation, keep)
