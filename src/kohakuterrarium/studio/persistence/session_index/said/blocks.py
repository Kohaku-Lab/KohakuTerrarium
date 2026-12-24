"""The words of the user and of the creatures in a session file, in searchable blocks."""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from functools import partial
from operator import lt
from pathlib import Path
from typing import Any

from kohakuterrarium.session.history.speaker import said_in
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.search.blocks import event_blocks

# Turns are put together up to this many characters.
BLOCK_CHARS = 6_000


@dataclass
class SaidBlock:
    """Words of ``agent``'s conversation; ``turns`` has where in them each turn begins."""

    agent: str
    text: str = ""
    turns: list[tuple[int, int]] = field(default_factory=list)


@dataclass(frozen=True)
class SaidSince:
    """What was said after the event ``after`` names for each agent, and the last ones now."""

    blocks: list[SaidBlock]
    after: dict[str, str]


def read_said(path: Path, after: Mapping[str, str]) -> SaidSince:
    """What the session at ``path`` says beyond ``after`` (blocking)."""
    blocks: list[SaidBlock] = []
    reached = dict(after)
    with SessionReadView(path) as reader:
        for agent in reader.load_meta()["agents"]:
            is_new = partial(lt, reached.get(agent, ""))
            rows = reader.items("events", prefix=f"{agent}:e", wanted=is_new)
            blocks += _blocks(agent, _noting(rows, agent, reached))
    return SaidSince(blocks, reached)


def _noting(
    rows: Iterable[tuple[str, Any]], agent: str, reached: dict[str, str]
) -> Iterator[Any]:
    for key, event in rows:
        reached[agent] = key
        yield event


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
    """What the user or the creature says in ``event``; "" for anything else."""
    blocks = event_blocks(event)
    match blocks[0].block_type if blocks else "":
        case "user":
            return said_in(blocks[0].content).text
        case "text":
            return "\n\n".join(block.content for block in blocks)
    return ""


__all__ = ["SaidBlock", "SaidSince", "read_said"]
