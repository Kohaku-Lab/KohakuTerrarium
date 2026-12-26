"""What creatures ask whose machine does not answer now, by the copies of their sessions here.

An answer waits at the server until the machine is back, so such a question is open like any
other. One that has an answer waiting is not asked any more.
"""

import asyncio
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.output.questions.model import split_version_id
from kohakuterrarium.modules.output.widgets.question import summarize_question
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.studio.attach.held_inputs import (
    ChatPlace,
    answers_alone,
    answers_held,
    confirmed_as,
    input_message,
)
from kohakuterrarium.studio.persistence.artifacts.kept_copy import record_key
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.multi_node.away.absent import absent_rows, known_row
from kohakuterrarium.terrarium.multi_node.clocks import clock_ahead, times_here
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What a machine does to a creature once it is back that leaves its questions open.
_GOES_ON = ("", "pause")
MOST_COPIES = 64


@dataclass(frozen=True)
class AskedAway:
    """One open ``question`` of a creature, and the machine that gets the answer later."""

    question: dict[str, Any]
    creature: str
    creature_id: str
    graph_id: str
    node: str

    def to_row(self) -> dict[str, Any]:
        """As the list of open sessions has it."""
        return {"creature": self.creature, **self.question, "away_at": self.node}


@dataclass(frozen=True)
class _Copy:
    """What a copy says: who is in it, and what each asks, by the name of its records."""

    meta: dict[str, Any] = field(default_factory=dict)
    asked: dict[str, list[dict[str, Any]]] = field(default_factory=dict)


# By path, with the state of the file it was read from; the one used last at the end.
_copies: dict[Path, tuple[tuple[int, ...], _Copy]] = {}


def graphs_away(service: Any) -> set[str]:
    """The graphs of machines that are away or are just bringing them back."""
    record = record_of(service)
    away = {graph for _node, graph in record.away.values()}
    return away | {graph for _node, graph in record.returns.had}


async def asked_away(
    service: Any, graphs: Collection[str], silent: Mapping[str, str] | None = None
) -> list[AskedAway]:
    """What the creatures of ``graphs`` ask whose machine is away, and all of those in the
    ``silent`` graphs, each given with its machine, which is connected and did not answer.
    """
    mirror = getattr(service, "mirror", None)
    if mirror is None:
        return []
    record, silent = record_of(service), silent or {}
    askers = [
        one
        for one in absent_rows(service, graphs)
        if "return_failed" not in one and one["held"] in _GOES_ON
    ]
    askers += [
        known_row(info, node)
        for graph_id, node in silent.items()
        for info in record.creatures.get(node, ())
        if info.graph_id == graph_id
    ]
    if not askers:
        return []
    paths: dict[str, Path] = {}
    for graph_id in {one["graph_id"] for one in askers}:
        mirror.checkpoint(graph_id)
        paths[graph_id] = mirror.path_of(graph_id)
    copies = await asyncio.to_thread(lambda: {g: _copy_at(p) for g, p in paths.items()})
    answered = answers_held(service)
    found = []
    for one in askers:
        node, graph_id = one["home_node"], one["graph_id"]
        creature_id, copy = one["creature_id"], copies[graph_id]
        key = record_key(service, node, creature_id, copy.meta)
        ahead = clock_ahead(service, node)
        found += [
            AskedAway(
                times_here(asked, ahead), one["name"], creature_id, graph_id, node
            )
            for asked in copy.asked.get(key or "", ())
            if asked["id"] not in answered
        ]
    return found


async def find_asked_away(service: Any, question: str) -> AskedAway | None:
    """The open question with this id, when its creature's machine is away."""
    asked = await asked_away(service, graphs_away(service))
    return next((one for one in asked if one.question["id"] == question), None)


async def answer_away(
    service: Any, asked: AskedAway, authority: CommandAuthority, reply: UIReply
) -> None:
    """Hold the user's answer for the machine of the creature that asked."""
    place = ChatPlace(asked.graph_id, asked.creature_id, asked.creature)
    said = {
        "type": "widget_msg",
        "target": asked.creature,
        "event_id": asked.question["id"],
        "name": reply.action_id,
        "data": reply.values,
        "origin": "renderer",
    }
    frame = answers_alone([confirmed_as(said)], asked.creature)
    await service.messages.put(input_message(authority, place, asked.node, frame))


def _copy_at(path: Path) -> _Copy:
    """What the copy at ``path`` says; read again only when the file is another."""
    state = _state_of(path)
    if state is None:
        return _Copy()
    known = _copies.pop(path, None)
    if known is None or known[0] != state:
        known = state, _read(path)
    _copies[path] = known
    while len(_copies) > MOST_COPIES:
        _copies.pop(next(iter(_copies)), None)
    return known[1]


def _state_of(path: Path) -> tuple[int, ...] | None:
    try:
        file = path.stat()
    except OSError:
        return None
    try:
        late = path.with_name(path.name + "-wal").stat()
    except OSError:
        return file.st_mtime_ns, file.st_size
    # An empty one says nothing, and comes and goes with every reader.
    written = (late.st_mtime_ns, late.st_size) if late.st_size else ()
    return file.st_mtime_ns, file.st_size, *written


def _read(path: Path) -> _Copy:
    try:
        store = SessionStore.open_readonly(path)
    except Exception as exc:
        logger.warning("The copy of a session is not read", error=str(exc))
        return _Copy()
    try:
        meta = {key: store.meta.get(key) for key in (MANIFEST_KEY, "agents")}
        noted = store.open_questions_noted()
        names = dict.fromkeys([*(meta["agents"] or ()), *noted])
        return _Copy(
            meta, {name: [*noted.get(name, ()), *_calls(store, name)] for name in names}
        )
    except Exception as exc:
        logger.warning("The copy of a session is not read", error=str(exc))
        return _Copy()
    finally:
        store.close()


def _calls(store: SessionStore, name: str) -> list[dict[str, Any]]:
    """What a creature stands still for besides the questions of ``ask``."""
    events = [event for event, _places in store.open_question_rows(name)]
    return [
        {
            **summarize_question(
                event["widget_id"], event.get("spec"), str(event.get("title") or "")
            ),
            "wait": True,
            "asked_at": event.get("ts"),
        }
        for event in events
        if not split_version_id(event["widget_id"])
    ]


__all__ = [
    "AskedAway",
    "asked_away",
    "answer_away",
    "find_asked_away",
    "graphs_away",
]
