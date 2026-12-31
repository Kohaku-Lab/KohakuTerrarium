"""Route output-wiring events between Laboratory nodes.

Local targets use the in-process resolver. On a miss, every node, the host too,
hands the event to the host's cluster-wide resolver, which passes it to the
target's home node. Relayed messages are marked to prevent another forwarding hop.
"""

import asyncio
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass
from functools import partial
from typing import Any, Protocol

from kohakuterrarium.core.agent.turn.inbound import INBOUND_EVENT
from kohakuterrarium.core.channel import generate_message_id
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.errors import error_text
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import (
    RequestFailedError,
    RequestRefusedError,
)
from kohakuterrarium.laboratory.delivery.held import Delivery, HeldMessages
from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.machines.answers.telling import absent_sender, tell_sender
from kohakuterrarium.modules.output.router.turn import OUTPUT_WAITS_ACTIVITY
from kohakuterrarium.session.history.inbound import RESTARTED
from kohakuterrarium.session.machines.taken_in import note_taken_in, was_taken_in
from kohakuterrarium.session.unread_mail import left_unread, until_kept
from kohakuterrarium.terrarium.spawn.cut_off import WAITS, go_up, leave_note
from kohakuterrarium.terrarium.tools.context import machine_links
from kohakuterrarium.terrarium.wiring.output import inbound_notice
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_NAMESPACE = "terrarium.output_wire"
_MSG_INJECT = "inject"


def _away(machine: str = "") -> dict[str, Any]:
    """The answer to an event whose target cannot be reached for now, with the machine it
    waits for when that is known."""
    return {"delivered": False, "away": True, "machine": machine}


class Names(Protocol):
    """Where the creatures called something run: (graph, node, creature id)."""

    def get(self, name: str, /) -> set[tuple[str, str, str]] | None: ...


@dataclass(eq=False)
class _Output:
    """An output on its way to the host, which knows where its target runs.

    ``machine`` is the one it waits for, empty while its team is just coming back.
    """

    peer: str
    body: dict[str, Any]
    waited: bool = False
    machine: str = ""


def _packed(_target: Any, output: _Output) -> dict[str, Any]:
    return {"peer": output.peer, "body": output.body}


def _unpacked(data: Mapping[str, Any], _number: int) -> tuple[Any, _Output]:
    body = dict(data["body"])
    key = (body["source_creature_id"], body["target_name"])
    return key, _Output(data["peer"], body, waited=True)


class TerrariumOutputWireAdapter:
    """Route graph-bound output events with exact identities and acknowledgements.

    On the host ``engine`` is None when the creatures of this computer run in a
    process of their own; it then only passes the events of others on.
    """

    def __init__(
        self,
        engine: Any,
        messenger: LabNode,
        *,
        names: Names | None = None,
        cluster_members: Callable[[str], set[str]] | None = None,
        away_at: Callable[[str, set[str]], str] | None = None,
    ) -> None:
        self._engine = engine
        self._messenger = messenger
        self._names = names if names is not None else {}
        self._cluster_members = cluster_members or (lambda graph_id: {graph_id})
        self._away_at = away_at or (lambda _name, _graph_ids: "")
        self._has_peers: Callable[[], bool] = lambda: True
        self._may_return: Callable[[str, str], bool] = lambda _graph_id, _name: False
        self._missed: Callable[[str], list[str]] = lambda _graph_id: []
        self._is_starting: Callable[[str], bool] = lambda _creature_id: False
        self._held = HeldMessages(
            self._deliver,
            self._give_up,
            pack=_packed,
            unpack=_unpacked,
            on_change=self._tell_what_waits,
        )
        # Per creature, what its viewers were told last.
        self._told: dict[str, list[dict[str, Any]]] = {}
        self._seen = SeenMessages()
        register = getattr(messenger, "register_app_extension", None)
        if register is None:
            register = getattr(messenger, "register_handler", None)
        if register is None:
            raise TypeError("messenger does not support APP extensions")
        register(_NAMESPACE, self._dispatch)
        if engine is not None:
            engine._output_wire_adapter = self

    def detach(self) -> None:
        self._held.close()
        if getattr(self._engine, "_output_wire_adapter", None) is self:
            self._engine._output_wire_adapter = None
        unregister = getattr(self._messenger, "unregister_app_extension", None)
        if unregister is None:
            unregister = getattr(self._messenger, "unregister_handler", None)
        if unregister is not None:
            unregister(_NAMESPACE)

    def _node_id(self) -> str:
        value = getattr(self._messenger, "node_id", None)
        if callable(value):
            value = value()
        if not value:
            value = getattr(self._messenger, "client_id", None)
        if not value:
            value = "_host"
        return str(value)

    @property
    def _finds_targets(self) -> bool:
        """Whether this is the host, which knows where every creature runs."""
        return getattr(self._messenger, "client_id", None) is None

    @property
    def has_peers(self) -> bool:
        """Whether creatures on other machines can belong to a team of this node."""
        return self._has_peers()

    def set_has_peers(self, has_peers: Callable[[], bool]) -> None:
        self._has_peers = has_peers

    def set_may_return(self, may_return: Callable[[str, str], bool]) -> None:
        """``may_return(graph_id, name)``: whether that creature may still come back to
        its team."""
        self._may_return = may_return

    def set_missed(self, missed: Callable[[str], list[str]]) -> None:
        """``missed(graph_id)``: the machines of its team that are away."""
        self._missed = missed

    def set_is_starting(self, is_starting: Callable[[str], bool]) -> None:
        """``is_starting(creature_id)``: whether its session is being resumed."""
        self._is_starting = is_starting

    def set_names(self, names: Names) -> None:
        self._names = names

    def set_cluster_members(self, resolver: Callable[[str], set[str]]) -> None:
        self._cluster_members = resolver

    def set_away_at(self, away_at: Callable[[str, set[str]], str]) -> None:
        """``away_at(name, graph_ids)``: the absent worker that runs that creature."""
        self._away_at = away_at

    def peer_for_target(
        self, target_name: str, *, graph_id: str | None = None
    ) -> str | None:
        if not self._finds_targets:
            return "_host"
        entries = self._names.get(target_name) or set()
        if graph_id is not None:
            graph_ids = self._cluster_members(graph_id)
            entries = {entry for entry in entries if entry[0] in graph_ids}
            if not entries and (
                self._away_at(target_name, graph_ids)
                or (
                    self._may_return(graph_id, target_name) and self._has_team(graph_id)
                )
            ):
                return "_host"
        return "_host" if len(entries) == 1 else None

    def _has_team(self, graph_id: str) -> bool:
        """Whether the team of a graph here is on other machines too, or was when it ran
        last."""
        return bool(machine_links(self._engine, graph_id))

    def forward_event(
        self,
        *,
        target_name: str,
        event: dict[str, Any],
        source_creature_id: str | None = None,
        source_graph_id: str | None = None,
        hop: int = 0,
    ) -> Coroutine[Any, Any, bool]:
        """Put an event on its way at once; the coroutine tells whether it arrived."""
        if not source_creature_id or not source_graph_id or hop != 0:
            return _has_arrived(None)
        peer = self.peer_for_target(target_name, graph_id=source_graph_id)
        if peer is None:
            return _has_arrived(None)
        body = {
            "target_name": target_name,
            "event": dict(event),
            "source_creature_id": source_creature_id,
            "source_graph_id": source_graph_id,
            "hop": hop,
            "peer": self._node_id(),
            "message_id": generate_message_id(),
        }
        key = (source_creature_id, target_name)
        return _has_arrived(self._held.put(key, _Output(peer, body)))

    def keep_on(self, shelf: MessageShelf) -> None:
        """Keep outputs that wait on disk, and go on with those of before."""
        self._held.keep_on(shelf.line("output"))

    def try_now(self) -> None:
        """Try again at once what waits: a machine may be back."""
        self._held.try_now()

    def waiting_of(self, creature_id: str) -> list[dict[str, Any]]:
        """The outputs of a creature that wait: of which turn, for whom, and the machine,
        empty while their team is just coming back."""
        found = []
        for key, one in self._held.held():
            context = one.body["event"].get("context", {})
            if key[0] != creature_id or context.get(WAITS):
                continue
            # Only the first of those for one target is tried.
            machine = self._held.waiting(key)[0].machine
            turn = context.get("turn_index") or 0
            found.append({"turn": turn, "to": key[1], "machine": machine})
        return found

    def _tell_what_waits(self) -> None:
        """Show the viewers of each creature which of its outputs wait now."""
        creatures = dict(getattr(self._engine, "_creatures", {}))
        before, self._told = self._told, {
            creature_id: self.waiting_of(creature_id) for creature_id in creatures
        }
        for creature_id, waiting in self._told.items():
            agent = getattr(creatures[creature_id], "agent", None)
            router = getattr(agent, "output_router", None)
            if router is not None and waiting != before.get(creature_id, []):
                told = {"outputs": waiting}
                router.notify_activity(OUTPUT_WAITS_ACTIVITY, "", told)

    async def _deliver(self, _target: Any, output: _Output) -> Delivery:
        """Try once to hand an event to its target."""
        peer, body = output.peer, output.body
        source = getattr(self._engine, "_creatures", {}).get(body["source_creature_id"])
        if source is not None:
            body["source_graph_id"] = source.graph_id
        elif output.waited:
            return absent_sender(self._engine, body["source_graph_id"])
        try:
            request = self._request(peer, _MSG_INJECT, body)
            result = await while_heard(self._messenger, peer, request)
        except (RequestRefusedError, RequestFailedError):
            return Delivery.LOST
        except Exception:
            output.waited, output.machine = True, "the host"
            return Delivery.HELD
        if result.get("delivered", False):
            return Delivery.ARRIVED
        may_return = result.get("may_return") and (
            output.waited or self._has_team(body["source_graph_id"])
        )
        if not result.get("away") and not may_return:
            return Delivery.LOST
        output.waited, output.machine = True, result.get("machine") or ""
        return Delivery.HELD

    async def _give_up(self, _target: Any, output: _Output) -> bool:
        """Tell the source of a held output that it did not arrive."""
        body = output.body
        if body["event"].get("context", {}).get(WAITS):
            return True
        source, target = body["source_creature_id"], body["target_name"]
        logger.warning(
            "output of a creature given up; its target is gone",
            source=source,
            target=target,
        )
        text = f"An output of yours did not reach {target!r}, which no longer runs."
        content = body["event"].get("content", "")
        return await tell_sender(
            self._engine, source, body["source_graph_id"], text, content
        )

    async def _request(
        self, peer: str, msg_type: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        request: Callable[..., Any] = self._messenger.request
        if self._engine is None and peer == "_host":
            # The host serves this namespace too: the event is for its node process.
            request = partial(request, past_host=True)
        try:
            return await request(peer, msg_type, body)
        except TypeError:
            return await request(
                to_node=peer,
                namespace=_NAMESPACE,
                type=msg_type,
                body=body,
            )

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any]:
        try:
            if msg.type != _MSG_INJECT:
                raise ValueError(f"unknown output-wire op: {msg.type}")
            body = dict(msg.body)
            body["_sender_node"] = msg.sender_node
            return await self._op_inject(body)
        except Exception as exc:
            logger.warning("output-wire op failed", error=str(exc))
            return {"delivered": False, "error": error_text(exc)}

    async def _op_inject(self, body: dict[str, Any]) -> dict[str, Any]:
        target_name = body.get("target_name")
        source_id = body.get("source_creature_id")
        source_graph_id = body.get("source_graph_id")
        hop = body.get("hop")
        peer_claim = body.get("peer")
        sender_node = body.get("_sender_node")
        if (
            not isinstance(target_name, str)
            or not isinstance(source_id, str)
            or not isinstance(source_graph_id, str)
            or not isinstance(hop, int)
            or hop < 0
            or hop > 1
            or peer_claim != sender_node
        ):
            return {"delivered": False, "error": "invalid routing identity"}

        if hop == 0:
            if not self._finds_targets:
                return {"delivered": False, "error": "invalid relay peer"}
            source_identity = (
                source_graph_id,
                sender_node,
                source_id,
            )
            sources = self._names.get(source_id)
            if not sources:
                # Its worker is back and has not listed its creatures yet.
                return _away()
            if source_identity not in sources:
                return {"delivered": False, "error": "forged source identity"}
            event = body.get("event", {})
            event_source = event.get("source")
            context_source = event.get("context", {}).get("source")
            if event_source not in {None, source_id} or context_source not in {
                None,
                source_id,
            }:
                return {"delivered": False, "error": "forged event source"}
            graph_ids = self._cluster_members(source_graph_id)
            entries = {
                entry
                for entry in self._names.get(target_name) or ()
                if entry[0] in graph_ids
            }
            if not entries and (at := self._away_at(target_name, graph_ids)):
                return _away(at)
            if len(entries) != 1:
                return {
                    "delivered": False,
                    "error": "target not found or ambiguous",
                    "may_return": not entries
                    and self._may_return(source_graph_id, target_name),
                    "machine": ", ".join(self._missed(source_graph_id)),
                }
            target_graph_id, peer, target_creature_id = next(iter(entries))
            relayed = {
                "target_name": target_name,
                "event": dict(body.get("event", {})),
                "source_creature_id": source_id,
                "source_graph_id": source_graph_id,
                "target_graph_id": target_graph_id,
                "target_creature_id": target_creature_id,
                "hop": 1,
                "peer": self._node_id(),
                "message_id": body.get("message_id", ""),
            }
            # Asked before, since a resume may end while the answer is on its way.
            starting = self._is_starting(target_creature_id)
            try:
                request = self._request(peer, _MSG_INJECT, relayed)
                result = await while_heard(self._messenger, peer, request)
            except (RequestRefusedError, RequestFailedError):
                raise
            except Exception:
                return _away(peer)
            if result.get("delivered", False):
                return {"delivered": True}
            starting = starting or self._is_starting(target_creature_id)
            starting = starting or result.get("coming")
            return _away() if starting else {"delivered": False}

        if sender_node != "_host":
            return {"delivered": False, "error": "invalid relay peer"}
        target_creature_id = body.get("target_creature_id")
        target_graph_id = body.get("target_graph_id")
        if not isinstance(target_creature_id, str) or not isinstance(
            target_graph_id, str
        ):
            return {"delivered": False, "error": "missing exact target identity"}
        key = (source_graph_id, target_creature_id, body.get("message_id") or "")
        target_agent, local_graph_id = self._resolve_local_target(target_creature_id)
        store = getattr(target_agent, "session_store", None)
        if await was_taken_in(store, key[2]) or (key[2] and key in self._seen):
            await until_kept(target_agent)
            return {"delivered": True}
        if target_agent is None:
            return {"delivered": False, "error": "target not found locally"}
        if local_graph_id != target_graph_id:
            return {"delivered": False, "error": "target graph mismatch"}
        if local_graph_id in self._engine._restoring_stores:
            # Its file, which knows what came before, is not there yet.
            return {"delivered": False, "error": "target not running", "coming": True}
        event = _event_from_dict(dict(body.get("event", {})))
        if event.context.get(WAITS):
            creator = self._engine._creatures[target_creature_id]
            with self._seen.taking(key):
                leave_note(creator, source_id, text := event.get_text_content())
            note_taken_in(store, key[2])
            await until_kept(target_agent)
            go_up(self._engine, creator, stands=bool(text))
            return {"delivered": True}
        if await _was_given(target_agent, event, source_id):
            return {"delivered": True}
        if not getattr(target_agent, "_running", False):
            # Its machine goes on with a resume when its connection ends.
            coming = self._engine.arrivals.is_coming(target_graph_id)
            answer = {"delivered": False, "error": "target not running"}
            return {**answer, "coming": True} if coming else answer
        event.notice = inbound_notice(
            source=str(event.context.get("source_name") or source_id),
            to=target_name,
            content=event.get_text_content(),
            with_content=bool(event.context.get("with_content", True)),
            source_event_type=str(event.context.get("source_event_type") or ""),
            turn_index=int(event.context.get("turn_index") or 0),
            note=str(event.context.get("note") or ""),
            cross_node=True,
        )
        with self._seen.taking(key):
            target_agent.post_event(event)
        note_taken_in(store, key[2])
        await until_kept(target_agent)
        return {"delivered": True}

    def _resolve_local_target(
        self, target_creature_id: str
    ) -> tuple[Any | None, str | None]:
        creature = getattr(self._engine, "_creatures", {}).get(target_creature_id)
        if creature is None:
            return None, None
        return getattr(creature, "agent", None), getattr(creature, "graph_id", None)


async def _has_arrived(sent: asyncio.Future[Delivery] | None) -> bool:
    return sent is not None and await sent is Delivery.ARRIVED


async def _was_given(agent: Any, event: TriggerEvent, source_id: str) -> bool:
    """Whether ``agent`` got an output already whose sender was restarted after it."""
    store = getattr(agent, "session_store", None)
    if event.context.get("source_event_type") != RESTARTED or store is None:
        return False
    if store.closed:
        return False
    return await store.run(_has_output, store, agent.config.name, event, source_id)


def _has_output(store: Any, agent: str, event: TriggerEvent, source_id: str) -> bool:
    """Whether the record of ``agent`` has the text of ``event``, of the same turn of its
    source, or keeps it for the next turn (requires blocking)."""
    source = str(event.context.get("source_name") or source_id)
    said_in = int(event.context.get("turn_index") or 0)
    text = event.get_text_content().strip() or str(event.prompt_override or "")
    told = str(event.prompt_override or text)
    if any(one["text"] == told for one in left_unread(store, agent)):
        return True
    for row in store.iter_events_reversed(agent, jobs=False):
        notice = row.get("notice") or {}
        if row.get("type") != INBOUND_EVENT or notice.get("from") != source:
            continue
        turn = int(notice.get("source_turn_index") or 0)
        if turn < said_in:
            return False
        if turn == said_in and text in render_content_text(row.get("content")):
            return True
    return False


def _event_from_dict(data: dict[str, Any]) -> TriggerEvent:
    """Rebuild the minimal TriggerEvent used for output-wire injection."""
    return TriggerEvent(
        type=str(data.get("type", "creature_output")),
        content=str(data.get("content", "")),
        context=dict(data.get("context", data.get("metadata", {}))),
        prompt_override=data.get("prompt_override"),
    )
