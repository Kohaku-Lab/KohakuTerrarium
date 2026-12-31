"""Forward channel messages between Laboratory nodes.

Each node owns its local half of a cross-node channel and subscribes to sends
from the remote half. Injected messages retain normal local listener behavior
but are marked so the persistence hook does not broadcast them again.
"""

import asyncio
import time
from collections import Counter
from collections.abc import (
    Awaitable,
    Callable,
    Collection,
    Coroutine,
    Iterable,
    Mapping,
)
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import partial
from typing import Any

from kohakuterrarium.builtins.tools.waiting import SAY_AFTER_SECONDS
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.errors import error_text
from kohakuterrarium.laboratory._internal.app.app import AppMessage, error_kind
from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import (
    OperationUnknownError,
    RequestFailedError,
    RequestRefusedError,
)
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.delivery.held import Delivery, HeldMessages
from kohakuterrarium.laboratory.delivery.pictures import with_pictures
from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.machines.answers.telling import tell_sender
from kohakuterrarium.machines.answers.terrarium.hearers import Hearers
from kohakuterrarium.machines.answers.terrarium.listeners import PeerListeners
from kohakuterrarium.session.machines.taken_in import was_taken_in
from kohakuterrarium.terrarium.attention.hearers import Listener
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.multi_node.channels.subscribing import (
    GROUP_NAMESPACE,
    NAMESPACE,
    SubscribesOthers,
)
from kohakuterrarium.terrarium.multi_node.late import LateMachines, NotYetError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

HOST_SECONDS = 5.0

# The answer of a node that never heard a channel since it started: the session that
# did may still be resumed there, and subscribes again then.
_NOT_YET = "not_running"

# (peer, own graph, channel)
Key = tuple[str, str, str]


class _NotYetError(Exception):
    """Nobody here has heard a channel since this process started."""


@dataclass(eq=False)
class _Forward:
    """A message for one peer; ``session`` is the file its pictures belong to."""

    message: dict[str, Any]
    session: str | None
    waited: bool = False
    sent_at: float = field(default_factory=time.monotonic)
    # When the host said first that the peer does not hear the channel any more.
    doubted_at: float | None = None


def _packed(key: Key, forward: _Forward) -> dict[str, Any]:
    return {"key": key, "message": forward.message, "session": forward.session}


def _unpacked(data: Mapping[str, Any], _number: int) -> tuple[Key, _Forward]:
    peer, graph_id, channel = data["key"]
    forward = _Forward(dict(data["message"]), data["session"], waited=True)
    return (peer, graph_id, channel), forward


def _rekey(held: dict[Any, Any], now: Callable[[Any], Any]) -> None:
    """Keep each value of ``held`` by the key it has ``now``."""
    renamed = [(key, now(key)) for key in held if now(key) != key]
    for key, new in renamed:
        held[new] = held.pop(key)


class TerrariumBroadcastAdapter(SubscribesOthers):
    """Per-node channel subscription and message-forwarding extension.

    ``_subs`` records peers receiving this node's sends; ``_my_subs`` records
    this node's remote subscriptions for teardown. ``_targets`` names the local
    graphs each remote subscription feeds. Injected messages are marked to prevent
    forwarding loops.
    """

    NAMESPACE = NAMESPACE
    REQUEST_TIMEOUT = 10.0

    def __init__(self, engine: Terrarium, lab_node: LabNode) -> None:
        super().__init__(lab_node)
        self._engine = engine
        self._subs: dict[tuple[str, str], set[str]] = {}
        self._my_subs: dict[tuple[str, str], set[str]] = {}
        # (own graph, channel) -> the creatures of the graph when a peer subscribed.
        self._heard_of: dict[tuple[str, str], frozenset[str]] = {}
        # (own graph, channel, peer) -> the graphs of the peer that hear it.
        self._heard_in: dict[tuple[str, str, str], set[str]] = {}
        # (peer, peer graph, channel) -> local graph -> its creatures at subscribe time.
        # A ``None`` graph comes from a host that names no target.
        self._targets: dict[tuple[str, str, str], dict[str | None, frozenset[str]]] = {}
        # Every remote subscription since the start, those that ended too.
        self._heard: set[Key] = set()
        # Peers whose session does not run yet, and those that stopped listening
        # while messages waited for them; both until they subscribe again.
        self._not_yet: set[Key] = set()
        self._ended: set[Key] = set()
        # How often each peer subscribed: an answer from before the last time is old.
        self._times: Counter[Key] = Counter()
        # The peer and own graph that what waits goes by instead: the only graph that
        # heard it was resumed elsewhere, or the own one merged or split.
        self._moved: dict[Key, tuple[str, str]] = {}
        # What peers called a channel before -> its name now.
        self._called: dict[Key, str] = {}
        self._held = HeldMessages(
            self._deliver, self._give_up, pack=_packed, unpack=_unpacked
        )
        self._seen = SeenMessages()
        self._late = LateMachines()
        self._hearers = Hearers(engine)
        self._listeners = PeerListeners(engine, self._heard_here, self._ask_peer)
        lab_node.register_app_extension(self.NAMESPACE, self._dispatch)
        # Engine discovery avoids an import cycle in the persistence hook.
        engine._broadcast_adapter = self
        logger.info("lab adapter registered", namespace=self.NAMESPACE)

    def detach(self) -> None:
        if getattr(self._engine, "_broadcast_adapter", None) is self:
            self._engine._broadcast_adapter = None
        self._node.unregister_app_extension(self.NAMESPACE)
        self._held.close()
        self._late.close()
        self._listeners.close()
        self._subs.clear()
        self._my_subs.clear()
        self._heard_in.clear()
        self._heard_of.clear()
        self._targets.clear()
        logger.info("lab adapter detached", namespace=self.NAMESPACE)

    def peers_for(self, graph_id: str, channel: str) -> set[str]:
        return set(self._heard_as(graph_id, channel))

    def _heard_as(self, graph_id: str, channel: str) -> dict[str, str]:
        """The peers that hear a channel of a graph here, each with the id it knows
        the graph by: that of an earlier one until the host has followed.

        Those that heard it when the graph ran before are among them.
        """
        found = dict.fromkeys(self._subs.get((graph_id, channel), ()), graph_id)
        for (own, name), peers in self._subs.items():
            if name == channel and graph_id in self._now(own, channel):
                found = dict.fromkeys(peers, own) | found
        before = self._hearers.of(graph_id, channel) - {self._own_node()}
        return dict.fromkeys(before, graph_id) | found

    def _heard_here(self) -> list[tuple[Key, set[str]]]:
        """Each channel of a peer that is heard here, and the graphs that hear it."""
        return [
            (key, set().union(*(self._fed(*one, key[2]) for one in targets.items())))
            for key, targets in list(self._targets.items())
        ]

    def listeners_changed(self) -> None:
        """Somebody here may listen, be called or be active otherwise than before."""
        for key in [one for one in self._listeners.known if not self._now(*one[1:])]:
            # Who hears the channel once its graph runs again is told anew.
            self._listeners.forget(key)
        self._listeners.look()

    async def tell_listeners(self) -> None:
        """Return once the peers know who listens here now, or are late."""
        await self._listeners.tell_now()

    def listeners_elsewhere(self, graph_id: str, channel: str) -> list[Listener]:
        """Who hears a channel of a graph on other machines. Of a machine that is out of
        reach nobody is active."""
        found = []
        for peer, known_as in self._heard_as(graph_id, channel).items():
            key = (peer, known_as, channel)
            away = any(one.waited for one in self._held.waiting(key))
            for one in self._listeners.at(key):
                found.append(replace(one, active=one.active and not away))
        return found

    def _own_node(self) -> str:
        return getattr(self._node, "client_id", None) or HOST_NODE_ID

    def _now(self, graph_id: str, channel: str) -> set[str]:
        """The graphs here that have the channel of one a peer subscribed to."""
        recorded = self._heard_of.get((graph_id, channel), frozenset())
        return self._fed(graph_id, recorded, channel)

    def links_of(self, graph_id: str) -> dict[str, set[str]]:
        """The machines a local graph shares channels with, and which channels."""
        links: dict[str, set[str]] = {}
        for (own_graph, channel), peers in self._subs.items():
            for peer in peers if own_graph == graph_id else ():
                links.setdefault(peer, set()).add(channel)
        for (peer, _graph, channel), targets in self._targets.items():
            if any(graph_id in self._fed(*one, channel) for one in targets.items()):
                links.setdefault(peer, set()).add(channel)
        return links

    def _fed(
        self, target: str | None, recorded: frozenset[str], channel: str
    ) -> set[str]:
        """The local graphs a target means now.

        One that merged or split is followed through its creatures to the graphs
        that have the channel.
        """
        graphs = self._engine._topology.graphs
        if target is None:
            return set()
        if target in graphs and channel in graphs[target].channels:
            return {target}
        return {
            graph_id
            for graph_id, graph in graphs.items()
            if channel in graph.channels and recorded & set(graph.creature_ids)
        }

    def rename(self, graphs: Collection[str], old: str, new: str) -> None:
        """Know a channel of these graphs, of here and of peers, by another name.

        The graphs here have it by that name already. Messages that wait go by it, and
        those that a peer sent by the old one still arrive.
        """
        known = {*graphs, *self._earlier_ids(set(graphs), old, new)}

        def now(key: tuple[str, ...], at: int = 1) -> tuple[str, ...]:
            its = key[at] in known and key[at + 1] == old
            return (*key[: at + 1], new, *key[at + 2 :]) if its else key

        for by_graph in (self._subs, self._my_subs, self._heard_of, self._heard_in):
            _rekey(by_graph, partial(now, at=0))
        known_listeners = self._listeners.known
        for by_peer in (self._targets, self._times, self._moved, known_listeners):
            _rekey(by_peer, now)
        for key in self._heard:
            if now(key) != key:
                self._called[key] = new
        for key, called in self._called.items():
            if key[1] in known and called == old:
                self._called[key] = new
        for keys in (self._heard, self._not_yet, self._ended):
            renamed = set(map(now, keys))
            keys.clear()
            keys |= renamed
        for graph_id in known:
            self._hearers.rename(graph_id, old, new)
        self._held.rename(now)

    def _earlier_ids(self, graphs: set[str], old: str, new: str) -> set[str]:
        """What ``graphs`` were called before a merge or split, as far as still used."""
        own = {
            graph_id
            for (graph_id, channel), members in self._heard_of.items()
            if channel == old and self._fed(graph_id, members, new) & graphs
        }
        return own | {
            graph_id
            for (_peer, graph_id, channel), targets in self._targets.items()
            if channel == old
            if any(self._fed(*one, new) & graphs for one in targets.items())
        }

    def bridges(self) -> list[dict[str, Any]]:
        """Each channel between a graph here and one of a peer, in one direction.

        ``hears`` says that ``graph_id``, the graph here, is the one that hears.
        """
        found = [
            (graph_id, peer, peer_graph, channel, False)
            for (graph_id, channel, peer), graphs in self._heard_in.items()
            for peer_graph in graphs
        ]
        found += [
            (graph_id, peer, peer_graph, channel, True)
            for (peer, peer_graph, channel), targets in self._targets.items()
            for graph_id in set().union(
                *(self._fed(*one, channel) for one in targets.items())
            )
        ]
        names = ("graph_id", "peer", "peer_graph_id", "channel", "hears")
        graphs = self._engine._topology.graphs
        return [
            dict(zip(names, one))
            for one in sorted(found)
            if one[0] in graphs and one[3] in graphs[one[0]].channels
        ]

    def beside(self, graph_id: str, channel: str) -> set[str]:
        """The other graphs here that hear the same channel of a peer: they are parts of
        one team, and what is said in one is heard in all."""
        found: set[str] = set()
        for (_peer, _graph, name), targets in self._targets.items():
            if name == channel:
                fed = set().union(*(self._fed(*one, name) for one in targets.items()))
                found |= fed if graph_id in fed else set()
        return found - {graph_id}

    def forward_send(
        self,
        graph_id: str,
        channel: str,
        wire_message: dict[str, Any],
    ) -> Coroutine[Any, Any, dict[str, Delivery]]:
        """Forward a local channel message to every peer that is subscribed now, and to
        the graphs here that are parts of the same team.

        Returns how it fared with each. A peer out of reach stays subscribed and
        gets the message when it is back; one that no longer listens does not. The
        pictures in it go along. It is in the queues once this returns, where a new name
        of the channel reaches it.
        """
        store = self._engine._session_stores.get(graph_id)
        path = getattr(store, "path", None)
        session = str(path) if path else None
        on_the_way = {
            peer: self._held.put(
                (peer, known_as, channel), _Forward(dict(wire_message), session)
            )
            for peer, known_as in sorted(self._heard_as(graph_id, channel).items())
        }
        beside = self._send_beside(graph_id, channel, wire_message, session)
        return self._outcomes(beside, on_the_way)

    @staticmethod
    async def _outcomes(
        beside: Awaitable[None], on_the_way: dict[str, Awaitable[Delivery]]
    ) -> dict[str, Delivery]:
        await beside
        return {peer: await how for peer, how in on_the_way.items()}

    async def _send_beside(
        self,
        graph_id: str,
        channel: str,
        wire_message: dict[str, Any],
        session: str | None,
    ) -> None:
        """Send a message of a graph into the same channel of those ``beside`` it."""
        graphs = self.beside(graph_id, channel)
        if not graphs:
            return
        content = await asyncio.to_thread(
            with_pictures, wire_message.get("content"), session
        )
        environments = self._engine._environments
        channels = [environments[one].shared_channels.get(channel) for one in graphs]
        await self._send_into(channels, {**wire_message, "content": content})
        await self._until_kept(graphs)

    def keep_on(self, shelf: MessageShelf) -> None:
        """Keep messages that wait on disk, and go on with those of before."""
        self._held.keep_on(shelf.line("channel"))

    def try_now(self) -> None:
        """Try again at once what waits: a peer may be back."""
        self._held.try_now()

    def _try_everything(self) -> None:
        """Try again at once what any creature here said to another machine."""
        links = ("_broadcast_adapter", "_group_link", "_output_wire_adapter")
        for link in (getattr(self._engine, name, None) for name in links):
            if link is not None:
                link.try_now()

    def waiting_of(self, creature_id: str) -> list[str]:
        """Where the messages of a creature wait to go, one entry for each."""
        return [
            f"channel {channel} on {'the host' if peer == '_host' else peer}"
            for (peer, _graph, channel), one in self._held.everything()
            if one.message.get("sender_id") == creature_id
        ]

    def held_in(self, graph_id: str) -> dict[str, dict[str, list[str]]]:
        """Per channel of a graph the messages that wait for machines, by their id, and
        those that a machine has not taken for a while."""
        late = time.monotonic() - SAY_AFTER_SECONDS
        found: dict[str, dict[str, list[str]]] = {}
        for (peer, graph, channel), one in self._held.everything():
            message_id = one.message.get("message_id")
            waits = one.waited or one.sent_at < late
            if graph == graph_id and waits and message_id:
                machines = found.setdefault(channel, {}).setdefault(message_id, [])
                machines.append(peer)
        return found

    def not_reached_yet(self, message_id: str) -> list[str]:
        """The machines that have not taken a message yet."""
        return sorted(
            peer
            for (peer, _graph, _channel), one in self._held.everything()
            if one.message.get("message_id") == message_id
        )

    async def _deliver(self, key: Key, forward: _Forward) -> Delivery:
        """Try once to hand a message to a peer, by the ids that hold when it answers."""
        if key in self._ended:
            return Delivery.LOST
        if key in self._not_yet:
            times = self._times[key]
            awaited = await self._is_awaited(key, booked=True)
            if awaited is not False or times != self._times[key]:
                forward.doubted_at = None
            elif forward.doubted_at is None:
                forward.doubted_at = time.monotonic()
            elif time.monotonic() - forward.doubted_at >= self._held.retry_seconds:
                # Its team may be on the way back: only a second, later no counts.
                self._unsubscribe(*key)
                return Delivery.LOST
            return self._wait(forward)
        while True:
            place = self._moved.get(key, key[:2])
            outcome = await self._deliver_to(place, key, forward)
            if outcome is not Delivery.LOST or self._moved.get(key, place) == place:
                return outcome

    async def _deliver_to(
        self, place: tuple[str, str], key: Key, forward: _Forward
    ) -> Delivery:
        """Try once with a peer and the graph it knows the channel by.

        A message that waited goes after a question without it, so that a large one
        is not sent again and again to a peer that is away.
        """
        (peer, graph_id), channel = place, key[2]
        where = {"graph_id": graph_id, "channel": channel}
        subscriber = (peer, graph_id, channel)
        times = self._times[subscriber]
        try:
            answer = await self._ask_hears(peer, where) if forward.waited else {}
            if "error" not in answer:
                content = await asyncio.to_thread(
                    with_pictures, forward.message.get("content"), forward.session
                )
                message = {**forward.message, "content": content}
                answer = await self._ask_peer(
                    peer, "inject", {**where, "message": message}
                )
        except (RequestRefusedError, RequestFailedError) as exc:
            reason = str(exc)
        except Exception:
            return self._wait(forward)
        else:
            if "error" not in answer:
                return Delivery.ARRIVED
            if error_kind(answer) == _NOT_YET:
                if times == self._times[subscriber]:
                    self._not_yet.add(key)
                return self._wait(forward)
            reason = str(answer["error"])
            if error_kind(answer) == "not_found":
                awaited = await self._is_awaited(key, booked=False)
                if awaited or times != self._times[subscriber]:
                    return self._wait(forward)
                self._unsubscribe(peer, graph_id, channel)
        logger.warning(
            "channel message not delivered",
            peer=peer,
            graph_id=graph_id,
            channel=channel,
            reason=reason,
        )
        return Delivery.LOST

    async def _is_awaited(self, key: Key, *, booked: bool) -> bool | None:
        """Whether the host expects that a peer will hear a channel, None if unknown.

        With ``booked`` it is enough that the peer is to hear it, whatever runs.
        """
        peer, graph_id = self._moved.get(key, key[:2])
        body = {
            "peer": peer,
            "graph_id": graph_id,
            "channel": key[2],
            "booked": booked,
        }
        try:
            answer = await self._node.request(
                to_node=HOST_NODE_ID,
                namespace=GROUP_NAMESPACE,
                type="is_awaited",
                body=body,
                timeout=HOST_SECONDS,
            )
        except Exception as exc:  # noqa: BLE001 - it is asked again
            logger.debug("the host does not say who will hear", error=str(exc))
            return None
        return answer.get("awaited") if isinstance(answer, dict) else None

    @staticmethod
    def _wait(forward: _Forward) -> Delivery:
        forward.waited = True
        return Delivery.HELD

    async def _ask_hears(self, peer: str, where: dict[str, str]) -> dict[str, Any]:
        """Why a peer takes no message of a channel now; empty when it may.

        A peer or host of an older version does not know the question.
        """
        try:
            return await self._ask_peer(peer, "hears", where)
        except (OperationUnknownError, RequestRefusedError):
            return {}

    async def _ask_peer(self, peer: str, type_: str, body: Any) -> dict[str, Any]:
        request = self._node.request(
            to_node=peer,
            namespace=self.NAMESPACE,
            type=type_,
            body=body,
            timeout=self.REQUEST_TIMEOUT,
        )
        answer = await while_heard(self._node, peer, request)
        return answer if isinstance(answer, dict) else {}

    async def _give_up(self, key: Key, forward: _Forward) -> bool:
        """Tell the sender of a held message that it did not arrive."""
        (peer, graph_id, channel), message = key, forward.message
        message_id = message.get("message_id")
        logger.warning(
            "channel message given up",
            peer=peer,
            channel=channel,
            message_id=message_id,
        )
        text = (
            f"Your message {message_id} on channel {channel!r} did not reach the "
            f"creatures on machine {peer!r}: they no longer listen."
        )
        return await tell_sender(
            self._engine,
            message.get("sender_id"),
            graph_id,
            text,
            message.get("content"),
        )

    def _unsubscribe(self, peer: str, graph_id: str, channel: str) -> None:
        """Send a peer no more messages of a channel."""
        self._hearers.forget(graph_id, channel, peer)
        self._listeners.forget((peer, graph_id, channel))
        self._heard_in.pop((graph_id, channel, peer), None)
        key = (peer, graph_id, channel)
        if self._held.has_waiting(key) and key not in self._moved:
            self._ended.add(key)
        subs = self._subs.get((graph_id, channel))
        if subs is not None:
            subs.discard(peer)
            if not subs:
                self._subs.pop((graph_id, channel), None)

    def _note_hearers(
        self,
        peer: str,
        graph_id: str,
        channel: str,
        now_in: Collection[str],
        not_in: Collection[str],
    ) -> None:
        """Know which graphs of a peer hear a channel, and which do not any more.

        An older host names none.
        """
        self._hearers.note(graph_id, channel, peer, now_in, not_in)
        key = (graph_id, channel, peer)
        self._heard_in[key] = {*self._heard_in.get(key, ()), *now_in} - set(not_in)

    def _follow(self, peer: str, graph_id: str, channel: str, heard_in: str) -> None:
        """Send what waits for ``heard_in`` to ``peer``, where it was resumed.

        Where other sessions of its machine before hear the channel, it waits for
        them too.
        """
        heard = self._hearers.sessions(graph_id, channel)
        for (own, name, node), graphs in self._heard_in.items():
            if (own, name) == (graph_id, channel):
                heard.setdefault(node, set()).update(graphs)
        for before, sessions in heard.items():
            if before == peer or heard_in not in sessions:
                continue
            waiting = self._waiting_for(before, graph_id, channel)
            if sessions == {heard_in}:
                for key in waiting:
                    self._moved[key] = (peer, graph_id)
                    self._not_yet.discard(key)
                self._unsubscribe(before, graph_id, channel)
                continue
            self._note_hearers(before, graph_id, channel, (), [heard_in])
            for forward in [one for key in waiting for one in self._held.waiting(key)]:
                copy = replace(forward, waited=True, doubted_at=None)
                self._held.put((peer, graph_id, channel), copy)

    def _waiting_for(self, peer: str, graph_id: str, channel: str) -> list[Key]:
        """The keys of the messages that wait to go to ``peer`` by this graph id."""
        return [
            key
            for key in self._held.targets()
            if key[2] == channel and self._moved.get(key, key[:2]) == (peer, graph_id)
        ]

    def _follow_own(self, peer: str, graph_id: str, channel: str) -> None:
        """Send what waits for ``peer`` by the id it knows this graph by from now on."""
        for key in self._held.targets():
            before, own, name = key
            if (before, name) == (peer, channel) and own != graph_id:
                if graph_id in self._now(own, channel):
                    self._moved[key] = (peer, graph_id)
                    self._ended.discard(key)
                    self._not_yet.discard(key)

    def _members(self, graph_id: str | None) -> frozenset[str]:
        graph = self._engine._topology.graphs.get(graph_id)
        return frozenset(graph.creature_ids) if graph is not None else frozenset()

    def _drop_target(self, key: tuple[str, str, str], graph_id: str | None) -> bool:
        """Stop feeding ``graph_id``; return whether other graphs still are.

        Those it became by a merge or a split are. ``None`` drops every graph.
        """
        remaining: dict[str | None, frozenset[str]] = {}
        for target, recorded in self._targets.pop(key, {}).items():
            others = self._fed(target, recorded, key[2]) - {graph_id}
            if graph_id is None or not others:
                continue
            if target != graph_id:
                remaining[target] = recorded
            else:
                remaining |= {one: self._members(one) for one in others}
        if remaining:
            self._targets[key] = remaining
        return bool(remaining)

    def _became_others(self, key: Key) -> list[str]:
        """The graphs that heard a channel of a peer and merged or split since."""
        return [
            target
            for target, recorded in self._targets.get(key, {}).items()
            if (now := self._fed(target, recorded, key[2])) and target not in now
        ]

    async def subscribe_remote(
        self,
        peer_node: str,
        graph_id: str,
        channel: str,
        target_graph_id: str | None = None,
        others: Collection[str] = (),
    ) -> None:
        """Subscribe one local graph to a peer graph's channel sends.

        The target is recorded first, because the peer may send as soon as it
        accepts, and with it the ``others`` that subscribe next. A request confirms
        that the remote subscription state exists before it is recorded locally for
        teardown. A graph that merged or split since is still followed.
        """
        key = (peer_node, graph_id, channel)
        self._heard.add(key)
        self._called.pop(key, None)
        graphs, before = self._engine._topology.graphs, self._targets.get(key, {})
        known = target_graph_id in before
        recorded = before.get(target_graph_id, frozenset())
        became = self._fed(target_graph_id, recorded, channel) - {target_graph_id}
        beside = [
            one
            for one in others
            if one not in before and one in graphs and channel in graphs[one].channels
        ]
        for one in beside:
            self._targets.setdefault(key, {})[one] = self._members(one)
        self._targets.setdefault(key, {})[target_graph_id] = (
            recorded if became else self._members(target_graph_id)
        )
        try:
            resp = await self._node.request(
                to_node=peer_node,
                namespace=self.NAMESPACE,
                type="subscribe",
                body={
                    "graph_id": graph_id,
                    "channel": channel,
                    "heard_in": target_graph_id,
                    "now_in": sorted(became),
                    "not_in": self._became_others(key),
                },
                timeout=self.REQUEST_TIMEOUT,
            )
            if isinstance(resp, dict) and "error" in resp:
                raise RuntimeError(f"subscribe failed on {peer_node}: {resp['error']}")
        except BaseException:
            for one in beside:
                self._drop_target(key, one)
            if not known:
                self._drop_target(key, target_graph_id)
            raise
        self._my_subs.setdefault((graph_id, channel), set()).add(peer_node)
        self._listeners.tell_anew(key)

    async def unsubscribe_remote(
        self,
        peer_node: str,
        graph_id: str,
        channel: str,
        target_graph_id: str | None = None,
    ) -> None:
        """Stop feeding one local graph, and the subscription with the last one.

        Nothing of it is heard here from then on; a peer that is late is told by itself.
        """
        body: dict[str, Any] = {"graph_id": graph_id, "channel": channel}
        key = (peer_node, graph_id, channel)
        left = {target_graph_id, *self._became_others(key)}
        others = self._drop_target(key, target_graph_id)
        if others:
            now_in = (self._fed(*one, channel) for one in self._targets[key].items())
            body["now_in"] = sorted(set().union(*now_in))
            body["not_in"] = sorted(left - {None})
        told = self._node.request(
            to_node=peer_node,
            namespace=self.NAMESPACE,
            # An older peer does not know the first and keeps the subscription.
            type="heard_in" if others else "unsubscribe",
            body=body,
            timeout=self.REQUEST_TIMEOUT,
        )
        try:
            await self._late.ask(peer_node, told)
        except NotYetError:
            logger.info("a peer hears later that its channel is left", peer=peer_node)
        except Exception:
            # Clear local state even when the peer has already disappeared.
            logger.debug(
                "unsubscribe RPC failed; clearing local state anyway",
                peer=peer_node,
                graph_id=graph_id,
                channel=channel,
            )
        if others:
            return
        subs = self._my_subs.get((graph_id, channel))
        if subs is not None:
            subs.discard(peer_node)
            if not subs:
                self._my_subs.pop((graph_id, channel), None)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any]:
        try:
            return await self._handle(msg)
        except _NotYetError as e:
            return {"error": {"kind": _NOT_YET, "message": str(e)}}
        except KeyError as e:
            return {"error": {"kind": "not_found", "message": error_text(e)}}
        except ValueError as e:
            return {"error": {"kind": "invalid", "message": str(e)}}
        except Exception as e:  # pragma: no cover - defensive
            logger.exception("terrarium.broadcast handler failed: %s", msg.type)
            return {"error": {"kind": "broadcast", "message": error_text(e)}}

    async def _handle(self, msg: AppMessage) -> dict[str, Any]:
        match msg.type:
            case "subscribe":
                graph_id = msg.body["graph_id"]
                channel = msg.body["channel"]
                self._subs.setdefault((graph_id, channel), set()).add(msg.sender_node)
                subscriber = (msg.sender_node, graph_id, channel)
                self._times[subscriber] += 1
                # Somebody else may listen there now; it tells who.
                self._listeners.forget(subscriber)
                if subscriber in self._not_yet:
                    self._not_yet.discard(subscriber)
                    self._held.try_now()
                self._ended.discard(subscriber)
                self._moved.pop(subscriber, None)
                self._heard_of[graph_id, channel] = self._members(graph_id)
                self._follow_own(*subscriber)
                heard_in = msg.body.get("heard_in")
                now_in = {heard_in, *msg.body.get("now_in", ())} - {None}
                self._note_hearers(*subscriber, now_in, msg.body.get("not_in", ()))
                if heard_in:
                    self._follow(*subscriber, heard_in)
                return {"subscribed": True}
            case "heard_in":
                body = msg.body
                where = (msg.sender_node, body["graph_id"], body["channel"])
                if msg.sender_node in self._subs.get(where[1:], ()):
                    self._note_hearers(*where, body["now_in"], body["not_in"])
                return {"noted": True}
            case "listeners":
                body = msg.body
                where = body["graph_id"], body["channel"]
                if self._now(*where) and msg.sender_node in self.peers_for(*where):
                    self._listeners.heed(self._subscriber(msg), body["listeners"])
                return {"noted": True}
            case "unsubscribe":
                self._unsubscribe(
                    msg.sender_node, msg.body["graph_id"], msg.body["channel"]
                )
                return {"unsubscribed": True}
            case "proxy_subscribe":
                # The proxy must subscribe itself so the peer records the
                # receiving node, not the controller, as the subscriber.
                await self.subscribe_remote(
                    msg.body["peer"],
                    msg.body["graph_id"],
                    msg.body["channel"],
                    msg.body.get("target_graph_id"),
                    msg.body.get("others", ()),
                )
                return {"subscribed": True}
            case "proxy_unsubscribe":
                await self.unsubscribe_remote(
                    msg.body["peer"],
                    msg.body["graph_id"],
                    msg.body["channel"],
                    msg.body.get("target_graph_id"),
                )
                return {"unsubscribed": True}
            case "try_now":
                self._try_everything()
                return {"tried": True}
            case "hears":
                self._listening(*self._place_of(msg))
                return {"hears": True}
            case "inject":
                return await self._op_inject(msg)
            case _:
                return {
                    "error": {
                        "kind": "unknown_type",
                        "message": f"unsupported terrarium.broadcast type: {msg.type!r}",
                    }
                }

    @staticmethod
    def _subscriber(msg: AppMessage) -> Key:
        return msg.sender_node, msg.body["graph_id"], msg.body["channel"]

    def _place_of(self, msg: AppMessage) -> Key:
        """The channel of a peer that a message is of, by the name it has now."""
        graph_id, channel = msg.body.get("graph_id", ""), msg.body["channel"]
        key = (msg.sender_node, graph_id, channel)
        return (*key[:2], self._called.get(key, channel))

    def _local_channels(
        self, sender_node: str, graph_id: str, channel: str
    ) -> dict[str, Any]:
        """The local channels that subscribed to one peer graph's, by their graph.

        A subscribed graph that merged or split is followed through its creatures.
        A subscription without a target counts only when one graph has the channel.
        """
        local: dict[str, Any] = {}
        for gid, env in self._engine._environments.items():
            registry = getattr(env, "shared_channels", None)
            found = registry.get(channel) if registry is not None else None
            if found is not None:
                local[gid] = found
        chosen: set[str] = set()
        targets = self._targets.get((sender_node, graph_id, channel), {})
        for target, members in targets.items():
            if target in local:
                chosen.add(target)
            elif target is not None:
                chosen.update(g for g in local if members & self._members(g))
            elif len(local) == 1:
                chosen.update(local)
        return {gid: local[gid] for gid in sorted(chosen)}

    def _listening(
        self, sender_node: str, graph_id: str, channel: str
    ) -> dict[str, Any]:
        """As :meth:`_local_channels`, and why there are none."""
        channels = self._local_channels(sender_node, graph_id, channel)
        if channels:
            return channels
        text = f"no graph on this node subscribed to channel {channel!r}"
        known = (sender_node, graph_id, channel) in self._heard
        raise KeyError(text) if known else _NotYetError(text)

    async def _op_inject(self, msg: AppMessage) -> dict[str, Any]:
        """Replay a peer's send through the local channels subscribed to it.

        Local listeners run normally; the injected marker prevents the
        persistence callback from forwarding the message again. One that comes again
        goes only to the graphs that did not have it, which the file of a session that
        is being resumed tells once that is over. The channel may get another name
        meanwhile.
        """
        for graph_id in self._local_channels(*self._place_of(msg)):
            await self._engine._restoring_stores.until_over(graph_id)
        message = msg.body.get("message") or {}
        msg_id = message.get("message_id") or ""
        # Without the channel, which may have another name when the message comes again.
        seen_as = (*self._place_of(msg)[:2], msg_id)
        before = await self._taken_before(self._place_of(msg), msg_id)
        place = self._place_of(msg)
        had = self._seen.had_by(seen_as) | before if msg_id else frozenset()
        found = self._local_channels(*place) if had else self._listening(*place)
        # A graph that merged or split since is known by its creatures.
        known = {gid: {gid, *self._members(gid)} for gid in found}
        channels = [found[gid] for gid, who in known.items() if had.isdisjoint(who)]
        if not channels:
            await self._until_kept(known)
            return {"injected": True}
        with self._seen.taking(seen_as, set().union(*known.values())):
            await self._send_into(channels, message)
        await self._until_kept(known)
        return {"injected": True}

    async def _taken_before(self, place: Key, message_id: str) -> set[str]:
        """The graphs here that have a message by their files, which an earlier process
        may have written."""
        stores = self._engine._session_stores
        return {
            gid
            for gid in self._local_channels(*place)
            if await was_taken_in(stores.get(gid), message_id)
        }

    async def _until_kept(self, graph_ids: Iterable[str]) -> None:
        """Return once what these graphs were sent outlasts the end of KT."""
        for graph_id in graph_ids:
            store = self._engine._session_stores.get(graph_id)
            if store is not None and not store.closed:
                await store.run(store.secure)

    async def _send_into(self, channels: list[Any], message: dict[str, Any]) -> None:
        """Send a message of another graph through local channels, marked as that."""
        # Preserve the local message shape for listener filters. ChannelMessage
        # is not slotted, allowing the persistence hook's runtime marker.
        ts_raw = message.get("timestamp", "")
        if isinstance(message.get("ts"), (int, float)):
            # Seconds hold between machines of different time zones.
            stamped = datetime.fromtimestamp(message["ts"])
        elif isinstance(ts_raw, str) and ts_raw:
            try:
                stamped = datetime.fromisoformat(ts_raw)
            except ValueError:
                stamped = datetime.now()
        else:
            stamped = datetime.now()
        for channel in channels:
            msg = ChannelMessage(
                sender=message.get("sender", ""),
                content=message.get("content", ""),
                timestamp=stamped,
                sender_id=message.get("sender_id"),
                metadata=dict(message.get("metadata") or {}),
                reply_to=message.get("reply_to"),
                quote=message.get("quote"),
                attention=message.get("attention"),
                model=message.get("model"),
            )
            if message.get("message_id"):
                msg.message_id = message["message_id"]
            msg._injected = True  # type: ignore[attr-defined]
            await channel.send(msg)


__all__ = ["TerrariumBroadcastAdapter"]
