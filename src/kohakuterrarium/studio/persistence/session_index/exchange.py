"""The latest exchange of a session's primary conversation, for listings.

The primary conversation is the viewer's default agent, else the privileged
``root``, else the first agent. The exchange is the latest prompt of the user, the
last reply text, and the number of its turn. What other creatures and triggers said
is a prompt too, with who said it.
"""

import json
import sys
from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.conversation.elide import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.conversation.snapshot import is_summary
from kohakuterrarium.modules.output.questions.model import without_address
from kohakuterrarium.session.history.speaker import (
    DIRECT,
    Said,
    said_in,
    said_in_message,
    with_breaks,
)
from kohakuterrarium.session.run_state import RUN_PREFIX
from kohakuterrarium.stickers.marks import without_marks

QUOTE_LIMIT = 400
# The source of a summary that a person wrote.
_WRITTEN = "user"
EMPTY_EXCHANGE = {"last_user": "", "last_reply": "", "turn_count": 0, "said": ""}
# What a terminal finds a session by: so much of each prompt's start and end, of a summary,
# of all.
_SAID_START, _SAID_END, _SAID_SUMMARY, _SAID_ALL = 220, 140, 1500, 4000


def flatten_text(content: Any, limit: int = 200) -> str:
    """Flatten message content to bounded text.

    What was given beside words has no mark in it. Without words, a picture and a file
    are their names, or a mark (``[image]``, ``[file]``), so that the text never holds
    binary or base64 payloads.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content[:limit]
    if isinstance(content, dict):
        content = [content]
    if not isinstance(content, list):
        return str(content)[:limit]
    words = [_words_of(part) for part in content]
    if not any(text.strip() for text in words):
        words = [_name_of(part) for part in content]
    return " ".join(filter(None, words))[:limit]


def _words_of(part: Any) -> str:
    if isinstance(part, dict):
        return str(part.get("text") or "") if part.get("type") == "text" else ""
    return part if isinstance(part, str) else ""


def _name_of(part: Any) -> str:
    """What a part without words is called."""
    kind = part.get("type") if isinstance(part, dict) else "text"
    if kind == "text":
        return ""
    if kind in ("image_url", "image"):
        meta = part.get("meta") or {}
        given = meta.get("source_type") == "attachment"
        return str(given and meta.get("source_name") or "[image]")
    if kind == "file":
        return str((part.get("file") or {}).get("name") or "[file]")
    return f"[{kind or 'attachment'}]"


def said_by(message: dict) -> Said:
    """Who said a prompt and its whole text, without the frame it came in."""
    content = with_breaks(message.get("content"))
    said = said_in_message(message, flatten_text(content, sys.maxsize))
    return replace(said, text=without_address(said.text))


def prompt_text(content: Any, limit: int = 200) -> str:
    """The bounded text of a prompt, without who sent it, where it came from and
    the running jobs listed before it."""
    return said_by({"content": content}).text[:limit]


def saved_summary(meta: dict) -> dict[str, str]:
    """``{text, source}`` of a session's one-line summary, empty without one.

    One that KT took from what another creature or a trigger said is none.
    """
    saved = meta.get("summary")
    saved = saved if isinstance(saved, dict) else {}
    text, source = str(saved.get("text") or ""), str(saved.get("source") or "")
    if source != _WRITTEN:
        said = said_in(text)
        named = said.by_user or said.way == DIRECT
        text = without_address(said.text) if named else ""
    return {"text": text, "source": source if text else ""}


def primary_agent(meta: dict) -> str:
    agents = list(meta.get("agents") or [])
    preferred = meta.get("viewer_default_agent")
    if preferred in agents:
        return preferred
    if "root" in agents:
        return "root"
    return agents[0] if agents else ""


def primary_run(get_state: Callable[[str], Any], meta: dict) -> dict | None:
    """The run record of the primary creature; ``get_state`` reads the state table."""
    run = get_state(f"{RUN_PREFIX}{primary_agent(meta)}")
    return run if isinstance(run, dict) else None


def messages_of(snapshot: Any) -> list | None:
    """A conversation snapshot as a message list; None for a legacy or unreadable one."""
    if isinstance(snapshot, (str, bytes)):
        try:
            snapshot = json.loads(snapshot)
        except (ValueError, UnicodeDecodeError):
            return None
    if isinstance(snapshot, dict):
        snapshot = snapshot.get("messages")
    return snapshot if isinstance(snapshot, list) else None


def is_prompt(message: Any) -> bool:
    """Whether a saved message is one that the user or somebody else gave."""
    if not isinstance(message, dict) or message.get("role") != "user":
        return False
    metadata = message.get("metadata")
    return not (
        isinstance(metadata, dict) and metadata.get("kind") == TOOL_FEEDBACK_KIND
    )


def _prompts(messages: list) -> list[tuple[int, Said]]:
    """The prompts with words, each with its place among ``messages``."""
    found = ((i, said_by(m)) for i, m in enumerate(messages) if is_prompt(m))
    return [(i, said) for i, said in found if said.text]


def first_words(messages: Iterable[Any] | None) -> Said:
    """The first words of the user that these messages still have, else the first
    order of a creature or Gem; without words when there is neither. A sticker is none.
    """
    order = Said("")
    for message in filter(is_prompt, messages or []):
        said = said_by(message)
        if not said.by_user and (order.text or said.way != DIRECT):
            continue
        said = replace(said, text=without_marks(said.text).strip())
        if said.text and said.by_user:
            return said
        order = said if said.text else order
    return order


def first_prompt(messages: list | None, limit: int = 200) -> str:
    """The bounded text of :func:`first_words`."""
    return first_words(messages).text[:limit]


def _turn_told(message: dict) -> int | None:
    """The turn a prompt says that it began."""
    metadata = message.get("metadata")
    turn = metadata.get("turn_index") if isinstance(metadata, dict) else None
    return turn if isinstance(turn, int) and turn > 0 else None


def _reply_after(messages: list, start: int, stop: int, limit: int) -> str:
    """The last nonempty assistant text in ``messages[start:stop]``."""
    reply = ""
    for message in messages[start:stop]:
        if isinstance(message, dict) and message.get("role") == "assistant":
            text = flatten_text(message.get("content"), limit).strip()
            if text:
                reply = text
    return reply


def recent_exchanges(
    messages: list | None, count: int = 3, limit: int = QUOTE_LIMIT
) -> list[dict]:
    """The last ``count`` exchanges, oldest first: ``{turn, user, reply, by?}``.

    ``turn`` counts from 1 and goes on over what a compaction took out. ``by`` is there
    when ``user`` is not what the user said: who did, "" for a trigger.
    """
    if not messages or count <= 0:
        return []
    prompts = _prompts(messages)
    bounds = [start for start, _ in prompts[1:]] + [len(messages)]
    out = []
    turn = 0
    for at, ((start, said), stop) in enumerate(zip(prompts, bounds), start=1):
        turn = _turn_told(messages[start]) or turn + 1
        if at <= len(prompts) - count:
            continue
        out.append(
            {
                "turn": turn,
                "user": said.text[:limit],
                "reply": _reply_after(messages, start + 1, stop, limit),
                **({} if said.by_user else {"by": said.by}),
            }
        )
    return out


def words_said(messages: list | None) -> str:
    """What the user said and what a compaction kept, the newest first, for a list to
    be filtered by."""
    said, room = [], _SAID_ALL
    for message in reversed(messages or ()):
        if not isinstance(message, dict):
            continue
        if is_summary(message):
            text = flatten_text(message.get("content"), _SAID_SUMMARY)
        elif is_prompt(message) and (words := said_by(message)).by_user:
            text = words.text[:_SAID_START]
            if behind := words.text[_SAID_START:][-_SAID_END:]:
                text = f"{text} {behind}"
        else:
            continue
        said.append(text[:room])
        room -= len(text) + 1
        if room <= 0:
            break
    return "\n".join(filter(None, said))


def latest_exchange(messages: list | None, limit: int = QUOTE_LIMIT) -> dict:
    """``{last_user, last_reply, turn_count, said}`` of a message list; ``last_user`` is
    "" when the user said nothing in it, ``said`` is :func:`words_said`."""
    messages = messages or []
    latest, typed = None, ""
    for at in range(len(messages) - 1, -1, -1):
        if not is_prompt(messages[at]) or not (said := said_by(messages[at])).text:
            continue
        latest = at if latest is None else latest
        if said.by_user:
            typed = said.text[:limit]
            break
    if latest is None:
        return dict(EMPTY_EXCHANGE)
    turn = _turn_told(messages[latest])
    return {
        "last_user": typed,
        "last_reply": _reply_after(messages, latest + 1, len(messages), limit),
        "turn_count": turn or recent_exchanges(messages, 1, limit)[-1]["turn"],
        "said": words_said(messages),
    }
