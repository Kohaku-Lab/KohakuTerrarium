"""What the group tools do to a graph, once the rules allow it.

A tool calls ``gctx.changes``. :class:`LocalChanges` acts on this process; for a
graph on several machines the host puts
:class:`~kohakuterrarium.terrarium.multi_node.group.changes.ClusterChanges` there,
which has each machine run its part with :class:`LocalChanges`.
"""

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

import kohakuterrarium.terrarium.channels.channels as _channels
import kohakuterrarium.terrarium.channels.lifecycle as _lifecycle
import kohakuterrarium.terrarium.graph.topology as _topo
from kohakuterrarium.core.channel import is_message
from kohakuterrarium.errors import KTError
from kohakuterrarium.session.store.records.channels import message_window
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.terrarium.channels.pictures import with_files
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.session.precopy import topology_change
from kohakuterrarium.terrarium.service.dto import _channel_message_to_dict
from kohakuterrarium.terrarium.session.reading import readable_store
from kohakuterrarium.terrarium.tools.deliver import deliver_direct

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium


#: What may also be done to a member later, when its machine is back.
HOLDS = {"pause": "paused", "stop": "stopped", "kill": "killed"}

#: What takes back which of those, as long as the machine is not back.
TAKES_BACK = {"start": ("stop", "kill"), "resume": ("pause",)}

#: What the user may do later to a whole session whose machine is away. A start of
#: one of its creatures takes it back.
SESSION_STOPS = {"stop_session": "stopped", "end_session": "ended"}


class ChangeRefused(KTError):
    """The graph or a member is not in a state for the change; nothing changed."""


class LocalChanges:
    """Changes a graph of this process. Every answer is plain data."""

    def __init__(self, engine: "Terrarium") -> None:
        self._engine = engine

    def out_of_reach(self, creatures: Iterable[Any] = (), channel: str = "") -> str:
        """Why the machine of a creature or channel cannot act now; empty here."""
        return ""

    async def control(self, creature_id: str, action: str) -> dict[str, Any]:
        """Start, stop, pause, resume or kill a creature."""
        engine, target = self._engine, self._engine.get_creature(creature_id)
        named = f"creature {target.name!r}"
        ends_start = target.is_starting and action in ("stop", "kill")
        needs_it = action in ("pause", "stop", "kill")
        if needs_it and not (target.is_running or ends_start):
            raise ChangeRefused(f"{named} is not running")
        match action:
            case "start":
                if target.is_running:
                    raise ChangeRefused(f"{named} is already running")
                await engine.start(creature_id)
                return {"started": creature_id}
            case "stop":
                await engine.stop(creature_id)
                return {"stopped": creature_id}
            case "pause":
                if target.paused:
                    raise ChangeRefused(f"{named} is already paused")
                target.pause()
                return {"paused": creature_id}
            case "resume":
                if not target.paused:
                    raise ChangeRefused(f"{named} is not paused")
                target.resume()
                return {"resumed": creature_id}
        await engine.stop(creature_id)
        target._killed = True
        return {"killed": creature_id, "hard_kill_supported": False}

    async def remove(
        self, creature_id: str, *, subtree: bool = False
    ) -> dict[str, Any]:
        """Remove a creature, with everything below it for ``subtree``."""
        members = self._engine.get_graph(
            self._engine.get_creature(creature_id).graph_id
        ).creature_ids
        before = list(members)
        await self._engine.remove_creature(creature_id, subtree=subtree)
        return {"graph_ids": self._graphs_of(before)}

    async def adopt(self, creature_id: str, parent_id: str | None) -> dict[str, Any]:
        """Give a creature another creator, which may live on another machine.

        One that lives here in another graph merges the two.
        """
        engine, creature = self._engine, self._engine.get_creature(creature_id)
        if parent_id in engine._creatures:
            await _channels.ensure_same_graph(engine, creature_id, parent_id)
        creature.parent_creature_id = parent_id
        engine.get_graph(creature.graph_id).parent_links.pop(creature_id, None)
        if parent_id is not None:
            _topo.link_parent(engine._topology, creature_id, parent_id)
        engine._emit_parent_link(creature, "handed_over")
        await engine.checkpoint_graph(creature.graph_id)
        return {}

    async def create_channel(
        self,
        graph_id: str,
        name: str,
        *,
        description: str = "",
        creator: str | None = None,
        closed: bool | None = None,
    ) -> dict[str, Any]:
        info = await self._engine.add_channel(
            graph_id, name, description=description, creator=creator, closed=closed
        )
        return {"created": info.name}

    async def update_channel(
        self,
        graph_id: str,
        name: str,
        *,
        description: str | None = None,
        closed: bool | None = None,
    ) -> dict[str, Any]:
        info = await self._engine.update_channel(
            graph_id, name, description=description, closed=closed
        )
        return {"description": info.description, "closed": info.closed}

    async def delete_channel(self, graph_id: str, name: str) -> dict[str, Any]:
        delta = await self._engine.remove_channel(graph_id, name)
        return {"delta_kind": delta.kind, "graph_ids": list(delta.new_graph_ids)}

    async def wire(
        self,
        graph_id: str,
        creature_id: str,
        channel: str,
        direction: str,
        *,
        caller_id: str = "",
    ) -> dict[str, Any]:
        """Give a creature a listen or send edge on a channel of the graph.

        One that lives in another graph of this engine merges the two; the caller
        then takes the other end of the channel.
        """
        engine, target = self._engine, self._engine.get_creature(creature_id)
        if target.graph_id != graph_id:
            ends = (caller_id, creature_id)
            sender, receiver = ends if direction == "listen" else ends[::-1]
            await engine.connect(sender, receiver, channel=channel)
            return {"merged": True}
        if direction == "listen":
            _topo.set_listen(engine._topology, creature_id, channel, listening=True)
            env = engine._environments.get(graph_id)
            registry = getattr(env, "shared_channels", None)
            if registry is not None:
                _channels.inject_channel_trigger(
                    target.agent,
                    subscriber_id=record_key(target),
                    channel_name=channel,
                    registry=registry,
                    ignore_sender=target.name,
                    ignore_sender_id=creature_id,
                )
            if channel not in target.listen_channels:
                target.listen_channels.append(channel)
                _channels.tell_of_earlier(engine, target, channel)
        else:
            _topo.set_send(engine._topology, creature_id, channel, sending=True)
            if channel not in target.send_channels:
                target.send_channels.append(channel)
        self._emit_rewired(graph_id, {caller_id, creature_id})
        await engine.checkpoint_graph(graph_id)
        return {}

    async def unwire(
        self, creature_id: str, channel: str, direction: str, *, caller_id: str = ""
    ) -> dict[str, Any]:
        """Take a listen or send edge away; the graph may split."""
        engine, target = self._engine, self._engine.get_creature(creature_id)

        def change(state: _topo.TopologyState) -> _topo.TopologyDelta:
            return drop_edges(state, channel, [(creature_id, direction)])

        try:
            async with topology_change(engine, [target.graph_id], change):
                graph_id = target.graph_id
                delta = change(engine._topology)
                _drop_live_edge(target, channel, direction)
                if delta.kind == "split":
                    _lifecycle.apply_split_bookkeeping(engine, delta)
                else:
                    self._emit_rewired(graph_id, {caller_id, creature_id})
        except KeyError as exc:
            raise ChangeRefused(f"nothing to unwire: {exc.args[0]}") from exc
        graph_ids = delta.new_graph_ids if delta.kind == "split" else [graph_id]
        for changed in graph_ids:
            await engine.checkpoint_graph(changed)
        await engine._drain_drive_topology()
        return {"delta_kind": delta.kind, "graph_ids": list(graph_ids)}

    async def read_channel(
        self, graph_id: str, name: str, limit: int, *, before: str, around: str
    ) -> dict[str, Any]:
        """``messages`` of a channel, whether there are ``older`` and ``newer`` ones,
        and what is ``missing``. Recorded pictures come as the paths of their files.
        Raises ``KeyError`` for an unknown message id."""
        store = readable_store(self._engine, graph_id)
        if store is None:
            channel = self._engine._environments[graph_id].shared_channels.get(name)
            rows = [_channel_message_to_dict(m) for m in channel.history]
            return pick_messages(rows, limit, before=before, around=around)
        rows, older, newer = await store.run(
            store.read_channel_messages, name, limit, before=before, around=around
        )
        rows = await store.run(
            lambda: [with_files(row, store) for row in store.with_decisions(rows)]
        )
        return {"messages": rows, "older": older, "newer": newer, "missing": []}

    def output_wires(self, creature_id: str) -> list[dict[str, Any]]:
        return self._engine.list_output_wiring(creature_id)

    async def wire_output(
        self, creature_id: str, target: dict[str, Any]
    ) -> dict[str, Any]:
        """Send the turn-end text of a creature to ``target["to"]``, an id."""
        return {"edge_id": await self._engine.wire_output(creature_id, target)}

    async def unwire_output(self, creature_id: str, edge_id: str) -> dict[str, Any]:
        return {"removed": await self._engine.unwire_output(creature_id, edge_id)}

    async def tell(self, source: Any, target: Any, message: str, kind: str) -> bool:
        """Write to a creature in the name of ``source``; whether it got it."""
        if not target.is_running:
            return False
        deliver_direct(source, target, message, kind)
        await until_kept(target.agent)
        return True

    def _graphs_of(self, creature_ids: Iterable[str]) -> list[str]:
        """The graphs that hold these creatures now, without repeats."""
        found = (
            self._engine._topology.creature_to_graph.get(one) for one in creature_ids
        )
        return list(dict.fromkeys(one for one in found if one is not None))

    def _emit_rewired(self, graph_id: str, creature_ids: set[str]) -> None:
        """Refresh the prompts of creatures after an edge changed in one graph."""
        self._engine._emit(
            EngineEvent(
                kind=EventKind.TOPOLOGY_CHANGED,
                graph_id=graph_id,
                payload={
                    "kind": "nothing",
                    "old_graph_ids": [graph_id],
                    "new_graph_ids": [graph_id],
                    "affected": sorted(creature_ids - {""}),
                },
            )
        )


def pick_messages(
    rows: list[dict[str, Any]], limit: int, *, before: str, around: str
) -> dict[str, Any]:
    """The answer of :meth:`LocalChanges.read_channel` from all messages in order."""
    position = None
    if wanted := before or around:
        places = [i for i, m in enumerate(rows) if is_message(m["message_id"], wanted)]
        if not places:
            raise KeyError(wanted)
        position = places[-1]
    shown = message_window(len(rows), limit, position, around=bool(around))
    return {
        "messages": rows[shown.start : shown.stop],
        "older": shown.start > 0,
        "newer": shown.stop < len(rows),
        "missing": [],
    }


def drop_edges(
    state: _topo.TopologyState, channel: str, edges: list[tuple[str, str]]
) -> _topo.TopologyDelta:
    """Remove single listen or send edges, then split what no longer connects."""
    for creature_id, direction in edges:
        if direction == "listen":
            _topo.set_listen(state, creature_id, channel, listening=False)
        else:
            _topo.set_send(state, creature_id, channel, sending=False)
    ids = {creature_id for creature_id, _ in edges}
    graph = state.graph_of(edges[0][0])
    return _topo._normalize_components(state, graph, affected=ids)


def _drop_live_edge(target: Any, channel: str, direction: str) -> None:
    """Take a removed topology edge off the live creature."""
    if direction == "listen":
        _channels.remove_channel_trigger(
            target.agent, subscriber_id=record_key(target), channel_name=channel
        )
        if channel in target.listen_channels:
            target.listen_channels.remove(channel)
    elif channel in target.send_channels:
        target.send_channels.remove(channel)


__all__ = ["ChangeRefused", "LocalChanges", "drop_edges"]
