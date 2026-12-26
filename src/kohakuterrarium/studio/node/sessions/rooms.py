"""The rooms of the running sessions of a node: what is new, decided and said in them.

A team over several machines has a graph on each; ``graphs`` names those of one team,
and every node answers for the ones it runs.
"""

import asyncio
from collections.abc import Iterator, Sequence
from typing import Any

from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.reading import readable_store


def _rooms(engine: Any, graphs: Sequence[str] | None = None) -> Iterator[tuple]:
    """``(graph id, store, names of its rooms)``; a creature's own inbox is no room."""
    for graph in engine.list_graphs():
        if graphs is not None and graph.graph_id not in graphs:
            continue
        names = [one.name for one in graph.channels.values() if not one.direct]
        store = readable_store(engine, graph.graph_id)
        if names and store is not None and not getattr(store, "_closed", False):
            yield graph.graph_id, store, names


def _with_room(service: Any, graphs: Sequence[str], room: str) -> Iterator[Any]:
    """The stores of those ``graphs`` that have the room."""
    for _graph_id, store, names in _rooms(service.engine, graphs):
        if room in names:
            yield store


@node_op("rooms.stop")
async def stop(
    service: Any, *, graphs: list[str], room: str, again: bool = False
) -> int:
    """Stop the members of a room once; how many of them were at work.

    What they told each other so far is read with the next thing that wakes them.
    ``again``: only who answers a teammate is stopped.
    """
    members = [
        one.agent.stop_answering_teammates(only_that=again)
        for one in service.engine.list_creatures()
        if one.graph_id in graphs and room in (*one.listen_channels, *one.send_channels)
    ]
    return sum(await asyncio.gather(*members))


@node_op("rooms.read_now")
async def read_now(
    service: Any, *, graphs: list[str], room: str, creatures: list[str] | None = None
) -> list[str]:
    """Have members of a room read what waits for them there; the names of those who do."""
    found = []
    for one in service.engine.list_creatures():
        wanted = creatures is None or one.creature_id in creatures
        if wanted and one.graph_id in graphs and one.agent.reads_later.read_now({room}):
            found.append(one.name)
    return found


@node_op("rooms.states")
async def states(service: Any) -> dict[str, dict[str, Any]]:
    """Per graph and room what a list of sessions says of it.

    ``waits_for`` names the machines that have not got a message yet, by its id.
    """

    def read(store: Any, names: list[str]) -> dict[str, Any]:
        return {name: store.room_state(name) for name in names}

    found = {
        graph_id: await store.run(read, store, names)
        for graph_id, store, names in list(_rooms(service.engine))
    }
    line = getattr(service.engine, "_broadcast_adapter", None)
    for graph_id, rooms in found.items() if line is not None else ():
        held = line.held_in(graph_id)
        for name in rooms.keys() & held.keys():
            rooms[name]["waits_for"] = held[name]
    return found


@node_op("rooms.read")
async def read_up_to(
    service: Any, *, graphs: list[str], room: str, message_id: str = ""
) -> bool:
    """The user has read a room up to a message, or all of it; whether that was news."""
    told = False
    for store in _with_room(service, graphs, room):
        told |= await store.run(store.read_room, room, message_id)
    return told


@node_op("rooms.decisions")
async def decisions(
    service: Any, *, graphs: list[str], room: str
) -> list[dict[str, Any]]:
    """The messages of a room that settled something, newest first."""
    found: list[dict[str, Any]] = []
    for store in _with_room(service, graphs, room):
        found += await store.run(store.room_decisions, room)
    return found


@node_op("rooms.decide")
async def decide(
    service: Any,
    *,
    graphs: list[str],
    room: str,
    message_id: str,
    decided: bool,
    at: float,
) -> bool:
    """Mark a message as a decision or take the mark away; whether the room has it."""
    known = False
    for store in _with_room(service, graphs, room):
        known |= await store.run(store.decide_message, room, message_id, decided, at)
    return known


@node_op("rooms.team_read")
async def team_read(service: Any, *, graph_id: str) -> dict[str, list[Any]]:
    """What the user called decisions, or not, in the part of a team that runs here."""
    for _graph_id, store, _names in _rooms(service.engine, [graph_id]):
        marks = await store.run(store.dated_marks)
        return {one: list(mark) for one, mark in marks.items()}
    return {}


@node_op("rooms.team_join")
async def team_join(
    service: Any, *, graph_id: str, marks: dict[str, list[Any]]
) -> bool:
    """Take in what the user called decisions in the other parts of a team."""
    for _graph_id, store, _names in _rooms(service.engine, [graph_id]):
        return await store.run(store.take_marks, marks)
    return False


@node_op("rooms.attention_read")
async def attention_read(service: Any, *, graph_id: str) -> dict[str, dict[str, Any]]:
    """What the channels of the part of a team that runs here say of when they are read."""
    graph = service.engine.get_graph(graph_id)
    return {one.name: one.attention for one in graph.channels.values() if one.attention}


@node_op("rooms.attention_join")
async def attention_join(
    service: Any, *, graph_id: str, channels: dict[str, dict[str, Any]]
) -> None:
    """Take in what the other parts of a team say of that, where it was said later."""
    await service.engine.take_attention(graph_id, channels)


@node_op("rooms.find")
async def find(
    service: Any, *, graphs: list[str], room: str, words: str, limit: int
) -> dict[str, Any]:
    """The newest messages of a room with all ``words``, and whether there are more."""
    rows: list[dict[str, Any]] = []
    more = False
    for store in _with_room(service, graphs, room):
        found, left = await store.run(store.find_in_room, room, words, limit)
        rows += found
        more |= left
    return {"messages": rows, "more": more}
