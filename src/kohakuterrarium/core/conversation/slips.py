"""Slips on a message that only the model reads.

A message keeps its slips in metadata as ``[position, text]`` or ``[position,
text, info]``, and they join its content when a model request is built. A position
is a character offset in string content and a part index in list content, or
``AT_END``. Those of a message that no user sent follow it as a message of their own.
"""

import re
from typing import Any

from kohakuterrarium.core.slips.model import Slip, slip_from_info

SLIPS_KEY = "slips"
_OLD_SLIPS_KEY = "model_notes"

# A position behind any content, also once the content has changed.
AT_END = 2**31 - 1
# Kind of a message that only holds slips until they join the message before it.
LOOSE_KIND = "slip"

WORKING_SLIP = (
    "[The user sent the following while you were working. Your current tasks still "
    "stand unless the user says otherwise or stops you.]"
)
SEPARATE_SLIP = (
    "[The user sent these messages separately. Handle every one of them; where two "
    "conflict, the later one counts.]"
)
# Between the two stand the requests that were cut off.
CUT_OFF_HEAD = "[The user sent the following ahead of work that is not finished"
CUT_OFF_TAIL = (
    "Handle it first, then return to that work or say that it is still open, unless "
    "the user says otherwise.]"
)
_QUOTED_SLIP_RE = re.compile(
    r"\[The user sent the following while you were working\..*?stops you\.\]"
    r"|\[The user sent these messages separately\..*?one counts\.\]"
    r"|\[The user sent the following ahead of work.*?says otherwise\.\]"
    r"|\[Message \d+\]\s*",
    re.DOTALL,
)


def slips_metadata(slips: list[list[Any]]) -> dict[str, Any]:
    """Message metadata that carries ``slips``; empty when there are none."""
    return {SLIPS_KEY: slips} if slips else {}


def loaded_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Return saved message metadata with its slips under ``SLIPS_KEY``."""
    if not metadata or _OLD_SLIPS_KEY not in metadata:
        return metadata or {}
    slips = metadata[_OLD_SLIPS_KEY]
    kept = {k: v for k, v in metadata.items() if k != _OLD_SLIPS_KEY}
    return {SLIPS_KEY: slips, **kept}


def loaded_messages(messages: list[Any]) -> list[Any]:
    """Return a saved conversation with its slips under ``SLIPS_KEY``."""
    return [
        (
            {**message, "metadata": loaded_metadata(message["metadata"])}
            if isinstance(message, dict) and isinstance(message.get("metadata"), dict)
            else message
        )
        for message in messages
    ]


def _is_bound(entry: list[Any]) -> bool:
    """Whether an entry belongs to one message of the user, not to the whole."""
    return len(entry) > 2 and entry[2].get("back") is not None


def bound_slips(metadata: dict[str, Any] | None) -> bool:
    """Whether a message holds slips of its user's messages."""
    return any(_is_bound(entry) for entry in (metadata or {}).get(SLIPS_KEY) or [])


def bind_slip(metadata: dict[str, Any], position: int, slip: Slip) -> None:
    """Put ``slip`` directly before the user's message that begins at ``position``."""
    slips = list(metadata.get(SLIPS_KEY) or [])
    if all(len(e) < 3 or e[2].get("id") != slip.id for e in slips):
        index = sum(entry[0] <= position for entry in slips)
        slips.insert(index, [position, f"{slip.text}\n\n", slip.info()])
        metadata[SLIPS_KEY] = slips


def put_slip(role: str, metadata: dict[str, Any], slip: Slip) -> None:
    """Add ``slip`` to a message: before what a user wrote, else behind it."""
    slips = list(metadata.get(SLIPS_KEY) or [])
    if role == "user" and metadata.get("kind") != "tool_results":
        before = 0
        while (
            before < len(slips)
            and slips[before][0] == 0
            and len(slips[before]) > 2
            and not _is_bound(slips[before])
        ):
            before += 1
        slips.insert(before, [0, f"{slip.text}\n\n", slip.info()])
    else:
        slips.append([AT_END, f"\n\n{slip.text}", slip.info()])
    metadata[SLIPS_KEY] = slips


def placed_slips(metadata: dict[str, Any] | None) -> list[Slip]:
    """The slips of a message that have a source."""
    if not metadata or SLIPS_KEY not in metadata:
        return []
    return [
        slip_from_info(entry[1].strip("\n"), entry[2])
        for entry in metadata[SLIPS_KEY] or []
        if len(entry) > 2 and isinstance(entry[2], dict)
    ]


def mentioned(messages: list[Any], word: str) -> bool:
    """Whether a message of a conversation, or a slip on one, holds ``word``."""
    return any(
        word in str(message.content) or word in str(message.metadata.get(SLIPS_KEY))
        for message in reversed(messages)
    )


def still_holds(messages: list[Any], source: str, text: str) -> bool:
    """Whether a slip of ``source`` with this ``text`` is on one of ``messages``."""
    return any(
        slip.source == source and slip.text == text
        for message in reversed(messages)
        for slip in placed_slips(message.metadata)
    )


def replay_slip(messages: list[dict[str, Any]], slip: Slip) -> None:
    """Put a recorded slip where it was placed; with no message, let it wait."""
    if not messages:
        messages.append({"role": "user", "content": "", "metadata": {}})
        messages[0]["metadata"]["kind"] = LOOSE_KIND
    metadata = messages[-1].setdefault("metadata", {})
    if all(known.id != slip.id for known in placed_slips(metadata)):
        put_slip(messages[-1]["role"], metadata, slip)


def join_loose_slips(
    messages: list[dict[str, Any]], tail: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """``tail`` for appending to ``messages``, its waiting slips put on their last one."""
    if not tail or (tail[0].get("metadata") or {}).get("kind") != LOOSE_KIND:
        return tail
    if messages:
        for slip in placed_slips(tail[0]["metadata"]):
            replay_slip(messages, slip)
    return tail[1:]


def render_slips(content: Any, slips: list[list[Any]] | None) -> Any:
    """Return ``content`` as the model reads it, leaving the original untouched."""
    if not slips or not isinstance(content, (str, list)):
        return content
    pieces: list[Any] = []
    start = 0
    for position, text, *_ in slips:
        end = min(max(position, start), len(content))
        pieces.append(content[start:end])
        pieces.append(
            text if isinstance(content, str) else [{"type": "text", "text": text}]
        )
        start = end
    pieces.append(content[start:])
    if isinstance(content, str):
        return "".join(pieces)
    return [part for piece in pieces for part in piece]


def slips_message(slips: list[list[Any]]) -> dict[str, Any]:
    """The message that says ``slips`` behind one no user sent."""
    texts = [entry[1].strip("\n") for entry in slips]
    return {"role": "user", "content": "\n\n".join(texts)}


def beside_newest(
    messages: list[dict[str, Any]], rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """A request with ``rows`` before its newest message, or behind newest tool results.

    What stands before them stays as the provider's cache knows it.
    """
    if not rows:
        return messages
    last = len(messages) - (bool(messages) and messages[-1].get("role") == "user")
    return [*messages[:last], *rows, *messages[last:]]


def summary_slips(slips: list[list[Any]] | None) -> list[list[Any]]:
    """Those of ``slips`` that a compaction may use."""
    return [e for e in slips or [] if len(e) < 3 or e[2].get("in_summary")]


def slips_after_drop(slips: list[list[Any]], kept: list[bool]) -> list[list[Any]]:
    """Return ``slips`` at their positions once the parts not ``kept`` are gone."""
    return [
        [AT_END if entry[0] == AT_END else sum(kept[: entry[0]]), *entry[1:]]
        for entry in slips
    ]


def without_slip_text(text: str) -> str:
    """Return ``text`` without the slips it quotes."""
    return _QUOTED_SLIP_RE.sub("", text)


def without_slips(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return stored messages without the slips, for readers other than the model."""
    cleaned = []
    for message in messages:
        metadata = message.get("metadata")
        if isinstance(metadata, dict) and SLIPS_KEY in metadata:
            metadata = {k: v for k, v in metadata.items() if k != SLIPS_KEY}
            message = {k: v for k, v in message.items() if k != "metadata"}
            if metadata:
                message["metadata"] = metadata
        cleaned.append(message)
    return cleaned
