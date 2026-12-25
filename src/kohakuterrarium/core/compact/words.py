"""What the user wrote, word for word behind the summary that stands for it."""

import json
import textwrap
from copy import copy
from typing import Any

from kohakuterrarium.core.conversation.locator import (
    is_summary_message,
    is_user_turn_message,
)
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.jobs.job import without_job_list
from kohakuterrarium.core.memory.compaction import without_notes
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.utils.wording.carried import says_yes

HEADING = "### What The User Wrote"
NOTE = (
    "Word for word, the oldest first. The messages below this summary are newer: "
    "where they say or show otherwise, they hold."
)
# A longer message keeps its beginning and its end.
_MOST_CHARS, _END_CHARS = 2000, 500
_ASKED_CHARS = 200


def tool_calls_of(messages: list) -> dict[str, tuple[str, dict[str, Any]]]:
    """Name and arguments of each tool call in ``messages``, by its id."""
    calls = {}
    for message in messages:
        for call in getattr(message, "tool_calls", None) or ():
            function = call.get("function") or {}
            try:
                args = json.loads(function.get("arguments") or "{}")
            except (TypeError, ValueError):
                args = {}
            args = args if isinstance(args, dict) else {}
            calls[call.get("id")] = (str(function.get("name") or ""), args)
    return calls


def answer_of_user(message: Any, calls: dict[str, tuple[str, dict[str, Any]]]) -> str:
    """What the user answered to a question of the creature; empty for other results."""
    name, args = calls.get(getattr(message, "tool_call_id", None), ("", {}))
    if getattr(message, "role", None) != "tool" or not _waits(name, args):
        return ""
    text = content_display_text(message.content).strip()
    # The tool says in brackets that nobody answered.
    if not text or text.startswith(("(no ", "Error: ")):
        return ""
    asked = " ".join(str(args.get("title") or args.get("question") or "").split())
    if len(asked) > _ASKED_CHARS:
        asked = asked[:_ASKED_CHARS] + "…"
    return f'(asked "{asked}") {text}'


def _waits(name: str, args: dict[str, Any]) -> bool:
    """Whether the result of a call is the user's answer; others come as messages."""
    if name == "ask":
        return says_yes(args.get("wait")) and not args.get("close")
    return name == "ask_user"


def words_in(messages: list) -> list[str]:
    """The user's messages and answers in ``messages``, those of earlier summaries first."""
    calls, words = tool_calls_of(messages), []
    for message in without_notes(messages):
        if is_summary_message(message):
            words += _split(content_display_text(message.content))[1]
        elif is_user_turn_message(message):
            words.append(without_job_list(content_display_text(message.content)))
        else:
            words.append(answer_of_user(message, calls))
    return [_shorter(text.strip()) for text in words if text.strip()]


def with_words(summary: str, words: list[str], budget: int) -> str:
    """``summary`` with the newest of ``words`` behind it, within ``budget`` tokens."""
    kept, room = [], budget - text_tokens(f"{HEADING}\n{NOTE}\n")
    for text in reversed(words):
        item = "- " + textwrap.indent(text, "  ").lstrip()
        room -= text_tokens(item) + 1
        if room < 0:
            break
        kept.insert(0, item)
    summary = without_words(summary)
    if not kept:
        return summary
    return "\n".join([f"{summary.rstrip()}\n\n{HEADING}", NOTE, *kept])


def without_words(summary: str) -> str:
    """A summary without the user's messages behind it."""
    return _split(summary)[0]


def summaries_without_words(messages: list) -> list:
    """``messages`` with the user's messages taken out of the summaries, as copies."""
    found = []
    for message in messages:
        content = getattr(message, "content", None)
        if isinstance(content, str) and is_summary_message(message):
            message = copy(message)
            message.content = without_words(content)
        found.append(message)
    return found


def _split(summary: str) -> tuple[str, list[str]]:
    """A summary without its section of the user's messages, and these messages."""
    lines = summary.split("\n")
    if HEADING not in lines:
        return summary, []
    start = lines.index(HEADING)
    end, items = start + 1, []
    if lines[end : end + 1] == [NOTE]:
        end += 1
    while end < len(lines):
        line = lines[end]
        if line.startswith("- "):
            items.append([line[2:]])
        elif items and (not line.strip() or line.startswith("  ")):
            items[-1].append(line[2:])
        else:
            break
        end += 1
    rest = [*lines[:start], *lines[end:]]
    return "\n".join(rest).rstrip(), ["\n".join(item).strip() for item in items]


def _shorter(text: str) -> str:
    if len(text) <= _MOST_CHARS:
        return text
    return f"{text[: _MOST_CHARS - _END_CHARS]}\n[…]\n{text[-_END_CHARS:]}"


__all__ = [
    "answer_of_user",
    "summaries_without_words",
    "tool_calls_of",
    "with_words",
    "without_words",
    "words_in",
]
