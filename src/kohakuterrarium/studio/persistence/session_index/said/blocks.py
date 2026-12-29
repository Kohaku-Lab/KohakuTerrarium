"""The words of the user and of the creatures in a session file, in searchable blocks."""

import math
import time
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.core.channel import plain_text
from kohakuterrarium.session.history.speaker import said_in
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.search.blocks import event_blocks
from kohakuterrarium.session.store.events.seq_index import event_seq

# Turns are put together up to this many characters.
BLOCK_CHARS = 6_000


@dataclass
class SaidBlock:
    """Words of ``agent``'s conversation; ``turns`` has where in them each turn begins.

    Those of a channel are of ``ch:<channel>`` and have no turns.
    """

    agent: str
    text: str = ""
    turns: list[tuple[int, int]] = field(default_factory=list)


@dataclass(frozen=True)
class SaidSince:
    """What was said after the row ``after`` names for each agent, and the last ones now."""

    blocks: list[SaidBlock]
    after: dict[str, str]
    # Whether it goes to the end of the session.
    whole: bool = True


class _Reach:
    """How far each agent is read, and when to stop."""

    def __init__(self, after: Mapping[str, str], until: float) -> None:
        self.after = dict(after)
        self._until = until
        self._read = False

    @property
    def over(self) -> bool:
        """Whether the time is over; never before one event is read."""
        return self._read and time.monotonic() >= self._until

    def rows(self, rows: Iterable[tuple[str, Any]], agent: str) -> Iterator[Any]:
        """The values of ``rows`` while there is time."""
        for key, event in rows:
            if self.over:
                return
            self.after[agent], self._read = key, True
            yield event


def read_said(
    path: Path, after: Mapping[str, str], *, until: float = math.inf
) -> SaidSince:
    """What the session at ``path`` says beyond ``after`` (blocking).

    It ends at the time ``until`` of ``time.monotonic()``, then not ``whole``; what is
    left begins at the new ``after``.
    """
    blocks: list[SaidBlock] = []
    reach = _Reach(after, until)
    with SessionReadView(path) as reader:
        for agent in reader.load_meta()["agents"]:
            if reach.over:
                break
            last = event_seq(reach.after.get(agent, ""), agent)
            start = 0 if last is None else last + 1
            rows = reader.event_rows(agent, start)
            blocks += _blocks(agent, reach.rows(rows, agent))
        for channel in reader.channel_names():
            if reach.over:
                break
            agent = f"ch:{channel}"
            is_new = partial(_is_after, reach.after.get(agent, ""), len(channel) + 2)
            rows = reader.items("channels", prefix=f"{channel}:m", wanted=is_new)
            blocks += _blocks(agent, reach.rows(rows, agent))
    return SaidSince(blocks, reach.after, whole=not reach.over)


def _is_after(last: str, at: int, key: str) -> bool:
    """Whether ``key`` is a message of the channel whose numbers stand ``at``, after ``last``."""
    return key[at:].isdigit() and key > last


def _blocks(agent: str, events: Iterable[Any]) -> Iterator[SaidBlock]:
    block, latest = SaidBlock(agent), 0
    for event in events:
        said = _words_of(event) if isinstance(event, dict) else ""
        turn = event.get("turn_index") if said else 0
        for start in range(0, len(said), BLOCK_CHARS):
            piece = said[start : start + BLOCK_CHARS]
            if block.text and len(block.text) + len(piece) > BLOCK_CHARS:
                yield block
                block, latest = SaidBlock(agent), 0
            block.text += "\n\n" if block.text else ""
            if isinstance(turn, int) and turn != latest:
                block.turns.append((len(block.text), turn))
                latest = turn
            block.text += piece
    if block.text:
        yield block


def _words_of(event: dict[str, Any]) -> str:
    """What somebody says in ``event`` or in a message; "" for anything else."""
    if "sender" in event and "type" not in event:
        return plain_text(event.get("content"))
    blocks = event_blocks(event)
    match blocks[0].block_type if blocks else "":
        case "user":
            return said_in(blocks[0].content).text
        case "text":
            return "\n\n".join(block.content for block in blocks)
    return ""


__all__ = ["SaidBlock", "SaidSince", "read_said"]
