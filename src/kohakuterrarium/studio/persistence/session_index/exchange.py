"""The latest exchange of a session's primary conversation, for listings.

The primary conversation is the viewer's default agent, else the privileged
``root``, else the first agent. The exchange is the latest user prompt (tool
feedback skipped), the last reply text after it, and the number of its turn.
"""

import json
import re
import sys
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.conversation.elide import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.jobs.job import without_job_list
from kohakuterrarium.modules.output.questions.model import without_address
from kohakuterrarium.modules.trigger.channel_text import said_in_channel
from kohakuterrarium.session.run_state import RUN_PREFIX
from kohakuterrarium.stickers.marks import without_marks

QUOTE_LIMIT = 400
_SENDER = re.compile(r"^\[direct from [^\]\n]*\]\s*")
EMPTY_EXCHANGE = {"last_user": "", "last_reply": "", "turn_count": 0}


def flatten_text(content: Any, limit: int = 200) -> str:
    """Flatten message content to bounded text.

    Multimodal and unknown parts become bracketed markers (``[image]``,
    ``[file]``) so the text never embeds binary or base64 payloads. Beside
    text of its own a file has no marker.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content[:limit]
    if isinstance(content, list):
        bits: list[str] = []
        for part in content:
            if isinstance(part, str):
                bits.append(part)
            elif isinstance(part, dict):
                kind = part.get("type") or ""
                if kind == "text":
                    bits.append(str(part.get("text") or ""))
                elif kind in ("image_url", "image"):
                    bits.append("[image]")
                elif kind == "file":
                    bits.append("[file]")
                else:
                    bits.append(f"[{kind or 'attachment'}]")
        if any(b.strip() and b != "[file]" for b in bits):
            bits = [b for b in bits if b != "[file]"]
        return " ".join(b for b in bits if b)[:limit]
    if isinstance(content, dict):
        return flatten_text([content], limit)
    return str(content)[:limit]


def prompt_text(content: Any, limit: int = 200) -> str:
    """The bounded text of a prompt, without who sent it, where it came from and
    the running jobs listed before it."""
    return _said(flatten_text(content, sys.maxsize))[:limit]


def naming_text(content: Any, limit: int = 200) -> str:
    """The words of a prompt that may name its session: a sticker is none."""
    return without_marks(prompt_text(content, sys.maxsize))[:limit]


def _said(text: str) -> str:
    said = said_in_channel(without_job_list(text)).strip()
    return without_address(_SENDER.sub("", said))


def saved_summary(meta: dict) -> dict[str, str]:
    """``{text, source}`` of a session's one-line summary, empty without one."""
    saved = meta.get("summary")
    saved = saved if isinstance(saved, dict) else {}
    return {
        "text": _said(str(saved.get("text") or "")),
        "source": str(saved.get("source") or ""),
    }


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


def is_user_prompt(message: Any) -> bool:
    if not isinstance(message, dict) or message.get("role") != "user":
        return False
    metadata = message.get("metadata")
    return not (
        isinstance(metadata, dict) and metadata.get("kind") == TOOL_FEEDBACK_KIND
    )


def _prompt_indexes(messages: list) -> list[int]:
    return [
        i
        for i, m in enumerate(messages)
        if is_user_prompt(m) and prompt_text(m.get("content"))
    ]


def first_prompt(messages: list | None, limit: int = 200) -> str:
    """The first prompt with words that these messages still have."""
    for message in messages or []:
        if is_user_prompt(message):
            if text := naming_text(message.get("content"), limit):
                return text
    return ""


def _turn_of(message: dict, before: int) -> int:
    """The turn a prompt began, or the one after ``before`` when it does not say."""
    metadata = message.get("metadata")
    turn = metadata.get("turn_index") if isinstance(metadata, dict) else None
    return turn if isinstance(turn, int) and turn > 0 else before + 1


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
    """The last ``count`` exchanges, oldest first: ``{turn, user, reply}``.

    ``turn`` counts from 1 and goes on over what a compaction took out.
    """
    if not messages or count <= 0:
        return []
    prompts = _prompt_indexes(messages)
    bounds = prompts[1:] + [len(messages)]
    out = []
    turn = 0
    for at, (start, stop) in enumerate(zip(prompts, bounds), start=1):
        turn = _turn_of(messages[start], turn)
        if at <= len(prompts) - count:
            continue
        out.append(
            {
                "turn": turn,
                "user": prompt_text(messages[start].get("content"), limit),
                "reply": _reply_after(messages, start + 1, stop, limit),
            }
        )
    return out


def latest_exchange(messages: list | None, limit: int = QUOTE_LIMIT) -> dict:
    """``{last_user, last_reply, turn_count}`` of a message list."""
    last = recent_exchanges(messages, 1, limit)
    if not last:
        return dict(EMPTY_EXCHANGE)
    return {
        "last_user": last[0]["user"],
        "last_reply": last[0]["reply"],
        "turn_count": last[0]["turn"],
    }
