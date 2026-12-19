"""Copies of the to-do list attached to messages of outgoing requests.

A copy stays on the message it was first attached to for as long as that
message is unchanged, so each request extends the last one. Placements live in
memory for the running process.
"""

import hashlib
import json
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.builtins.plugins.todo.board import on_live_path
from kohakuterrarium.builtins.tools.todo import Item, count_text, render_items

HEADER = "[todo reminder] Your to-do list at this point:"
ALL_COMPLETED = "All items are completed."
LIST_EMPTY = "The to-do list is empty."
# Roles whose text can grow without changing what the model itself said.
HOST_ROLES = frozenset({"user", "tool"})
MAX_SPOTS = 1024
BYTES_PER_TOKEN = 4


@dataclass(frozen=True)
class Spot:
    """A message showing the list; ``text`` is ``None`` when a tool call showed it."""

    digest: str
    text: str | None
    turn: int = 0
    branch: int = 0


def list_digest(items: list[Item]) -> str:
    """Identity of a list's exact contents."""
    raw = json.dumps(items, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def is_open(items: list[Item]) -> bool:
    """Whether any item still needs work."""
    return any(item["status"] != "completed" for item in items)


def reminder_text(items: list[Item], max_items: int) -> str:
    """The reminder for ``items``; a list over ``max_items`` says what it leaves out.

    Items in progress are kept first, then pending ones, then completed ones.
    """
    rank = {"in_progress": 0, "pending": 1, "completed": 2}
    order = sorted(range(len(items)), key=lambda i: (rank[items[i]["status"]], i))
    kept = set(order[:max_items])
    shown = [item for i, item in enumerate(items) if i in kept]
    hidden = [item for i, item in enumerate(items) if i not in kept]
    lines = [HEADER, *render_items(shown)]
    if hidden:
        lines.append(
            f"({len(hidden)} more not shown: {count_text(hidden)}. "
            "Call `todo` without `items` to read the whole list.)"
        )
    return "\n".join(lines)


def closed_reminder_text(items: list[Item]) -> str:
    """The short final copy for a completed or cleared list."""
    state = ALL_COMPLETED if items else LIST_EMPTY
    return f"{HEADER}\n{state}"


def attach(message: dict[str, Any], text: str) -> dict[str, Any]:
    """A copy of ``message`` ending with ``text``."""
    content = message.get("content")
    if isinstance(content, list):
        return {**message, "content": [*content, {"type": "text", "text": text}]}
    return {**message, "content": f"{content or ''}\n\n{text}".lstrip()}


def estimate_tokens(message: dict[str, Any]) -> int:
    """Rough size of one message's text and tool-call arguments."""
    content = message.get("content")
    texts = [content] if isinstance(content, str) else []
    if isinstance(content, list):
        texts += [str(p.get("text") or "") for p in content if isinstance(p, dict)]
    for call in message.get("tool_calls") or []:
        texts.append(str((call.get("function") or {}).get("arguments") or ""))
    size = sum(len(text.encode("utf-8", "replace")) for text in texts)
    return size // BYTES_PER_TOKEN


class ReminderTrail:
    """Remembers which messages carry a copy and decides when a new one is due."""

    def __init__(self) -> None:
        self._spots: OrderedDict[bytes, Spot] = OrderedDict()

    def clear(self) -> None:
        """Forget every copy."""
        self._spots.clear()

    def apply(
        self,
        messages: list[dict[str, Any]],
        items: list[Item],
        *,
        interval_tokens: int,
        max_items: int,
        just_listed: bool = False,
        source: tuple[int, int] | None = None,
        path: dict[int, int] | None = None,
    ) -> list[dict[str, Any]] | None:
        """``messages`` with every copy attached, or ``None`` when there is none.

        A new copy goes on the last message when the list has open items and
        the history shows no copy of it within ``interval_tokens``. When the
        list closes, one final copy records the completed or empty state.
        ``just_listed`` says the last message answers a ``todo`` call that
        showed the model the list. Spots rendered from a revision outside
        ``path`` are dropped; ``source`` is the revision of ``items``.
        """
        origin = source or (0, 0)
        out: list[dict[str, Any]] | None = None
        shown: str | None = None
        copied: str | None = None
        distance = 0
        key = b""
        seen: dict[bytes, int] = {}
        for index, message in enumerate(messages):
            if message.get("role") == "system":
                continue
            base = _fingerprint(message)
            occurrence = seen.get(base, 0)
            seen[base] = occurrence + 1
            key = _spot_key(base, occurrence)
            distance += estimate_tokens(message)
            spot = self._spots.get(key)
            if spot is None:
                continue
            if path is not None and not on_live_path(spot.turn, spot.branch, path):
                del self._spots[key]
                continue
            self._spots.move_to_end(key)
            shown, distance = spot.digest, 0
            if spot.text is not None:
                copied = spot.digest
                out = list(messages) if out is None else out
                out[index] = attach(message, spot.text)
        if not messages or messages[-1].get("role") not in HOST_ROLES:
            return out
        digest = list_digest(items)
        if key in self._spots:
            return out
        if just_listed:
            if not is_open(items) and copied is not None and copied != digest:
                return self._remember_and_attach(
                    out, messages, key, digest, closed_reminder_text(items), origin
                )
            self._remember(key, Spot(digest, None, *origin))
            return out
        if is_open(items):
            if shown == digest and distance < interval_tokens:
                return out
            return self._remember_and_attach(
                out,
                messages,
                key,
                digest,
                reminder_text(items, max_items),
                origin,
            )
        if copied is not None and copied != digest:
            return self._remember_and_attach(
                out, messages, key, digest, closed_reminder_text(items), origin
            )
        return out

    def _remember_and_attach(
        self,
        out: list[dict[str, Any]] | None,
        messages: list[dict[str, Any]],
        key: bytes,
        digest: str,
        text: str,
        origin: tuple[int, int],
    ) -> list[dict[str, Any]]:
        self._remember(key, Spot(digest, text, *origin))
        out = list(messages) if out is None else out
        out[-1] = attach(messages[-1], text)
        return out

    def _remember(self, key: bytes, spot: Spot) -> None:
        self._spots[key] = spot
        while len(self._spots) > MAX_SPOTS:
            self._spots.popitem(last=False)


def _fingerprint(message: dict[str, Any]) -> bytes:
    return json.dumps(message, sort_keys=True, default=str).encode("utf-8")


def _spot_key(fingerprint: bytes, occurrence: int) -> bytes:
    return hashlib.sha256(
        fingerprint + b"\x00" + str(occurrence).encode("ascii")
    ).digest()
