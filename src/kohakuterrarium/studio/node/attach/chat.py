"""The ``chat`` stream: one client connected to a creature and its graph.

Output events of the creature and its siblings become frames, shared-channel
messages join them, and frames of the client become input, replies and edits.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterator
from functools import partial
from typing import Any

from kohakuterrarium.core.incoming.pending import new_pending_id
from kohakuterrarium.core.incoming.ways import KT, SIDES
from kohakuterrarium.errors import WorkspaceMoveError
from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.session.store.records.rooms import DECISION
from kohakuterrarium.studio.node.attach.event_stream import (
    StreamOutput,
    session_info_frame,
)
from kohakuterrarium.studio.node.attach.gathered_text import FrameSink, GatheredText
from kohakuterrarium.studio.node.attach.input_ops import (
    CONFIRMS_INPUT,
    INPUT_TAKEN,
    KNOWS_CONTENT,
    _handle_pending_op,
    _normalize_input_content,
    _process_input,
    _resolve_target,
    addressed_name,
    answers_before,
)
from kohakuterrarium.studio.node.attach.widget_frames import (
    WIDGET_CLIENT_FRAMES,
    apply_client_hello,
    handle_widget_frame,
)
from kohakuterrarium.studio.node.find import find_addressed
from kohakuterrarium.studio.node.sessions.changing.reloading import reloaded
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.creature.kept_inputs import (
    KeptInput,
    NoClient,
    run_detached,
    run_input,
)
from kohakuterrarium.terrarium.creature.typed_input import (
    is_typed_command,
    run_typed_command,
)
from kohakuterrarium.terrarium.events import EventFilter, EventKind
from kohakuterrarium.terrarium.service.limited import rights_here
from kohakuterrarium.terrarium.service.node.registry import node_op, node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.language import DEFAULT

logger = get_logger(__name__)

# Sent inputs remembered so their broadcast copy is not shown to the sender twice.
MAX_OWN_INPUTS = 512

# How long an input waits for a session that is being loaded again, in seconds.
_RELOAD_SECONDS = 10.0

# The confirmed inputs, each by its creature and the id its client gave it.
_taken = SeenMessages()


class HeldFrames:
    """Keeps frames back until :meth:`release`, then passes each one on."""

    def __init__(self, port: FrameSink) -> None:
        self._port = port
        self._held: list[dict[str, Any]] | None = []

    def put_nowait(self, frame: dict[str, Any]) -> None:
        if self._held is None:
            self._port.put_nowait(frame)
        else:
            self._held.append(frame)

    def release(self) -> None:
        held, self._held = self._held or [], None
        for frame in held:
            self._port.put_nowait(frame)


def _handle_ui_reply(
    data: dict[str, Any],
    engine: Any,
    creature: Any,
    session_id: str,
    queue: FrameSink,
) -> None:
    """Route an inbound ``ui_reply`` frame to the addressed creature's router.

    Interactive prompts may originate from a sibling rather than the creature bound
    to this connection, so replies follow the frame's ``target``. Misrouting leaves
    the sibling's pending reply unresolved. The acknowledgement uses the name
    the client addressed and is emitted even when the event is unknown or superseded.
    """
    event_id = data.get("event_id")
    if not isinstance(event_id, str) or not event_id:
        return
    try:
        target = _resolve_target(engine, creature, session_id, data)
    except KeyError:
        # Preserve replies from clients without a valid target by using the bound bus.
        target = creature
    action_id = data.get("action_id", "")
    values = data.get("values") or {}
    user = data.get("user")
    ts = data.get("ts")

    reply = UIReply(
        event_id=event_id,
        action_id=action_id,
        values=values if isinstance(values, dict) else {},
        user=user if isinstance(user, str) else None,
        timestamp=float(ts) if isinstance(ts, (int, float)) else 0.0,
    )

    try:
        _accepted, ack_status = target.agent.output_router.submit_reply_with_status(
            reply
        )
    except Exception as e:
        logger.warning("submit_reply failed", error=str(e), exc_info=True)
        ack_status = "unknown"

    ack = {
        "type": "ui_reply_ack",
        "event_id": event_id,
        "status": ack_status,
        "source": addressed_name(target, data.get("target")),
        "ts": time.time(),
    }
    queue.put_nowait(ack)


def _handle_widget_frame(
    data: dict[str, Any],
    msg_type: str,
    engine: Any,
    creature: Any,
    session_id: str,
    outputs: dict[int, Any],
    queue: FrameSink,
) -> None:
    """Route a client widget frame to the addressed creature's widget service."""
    if msg_type == "client_hello":
        apply_client_hello(data, outputs.values())
        return
    try:
        target = _resolve_target(engine, creature, session_id, data)
    except KeyError:
        target = creature
    handle_widget_frame(
        msg_type,
        data,
        target.agent,
        outputs.get(id(target.agent)),
        addressed_name(target, data.get("target")),
        queue.put_nowait,
    )


def _channel_frame(channel: str, message: Any) -> dict[str, Any]:
    ts = message.timestamp
    return {
        "type": "channel_message",
        "source": "channel",
        "channel": channel,
        **message.fields(),
        "decided": bool(message.metadata.get(DECISION)),
        "timestamp": ts.isoformat() if hasattr(ts, "isoformat") else str(ts),
        "ts": ts.timestamp() if hasattr(ts, "timestamp") else time.time(),
    }


class ChatConnection:
    """One client at a creature: outgoing frames, siblings, channels and input."""

    def __init__(
        self,
        service: LocalTerrariumService,
        port: FrameSink,
        creature: Any,
        *,
        session_id: str,
        called: str,
        authority: CommandAuthority,
    ) -> None:
        self._service = service
        self._engine = service.engine
        self._port = port
        self._creature = creature
        self._agent = creature.agent
        self._session_id = session_id
        self._authority = authority
        self._own_inputs: set[str] = set()
        # Ends once the last input is on disk.
        self._taking: asyncio.Task[Any] | None = None
        self._name = addressed_name(creature, called)
        # Frames made while the client is introduced follow its introduction.
        self._texts = GatheredText(port)
        self._sink = HeldFrames(self._texts)
        self._output = self._new_output(self._name, self._agent)
        self._siblings: dict[str, tuple[Any, StreamOutput]] = {}
        self._channels: list[Any] = []
        # One object, by which a channel knows the callback again.
        self._deliver = self._put_channel_message
        self._watching: asyncio.Task | None = None
        self._replaced = asyncio.Event()

    def _new_output(self, name: str, agent: Any) -> StreamOutput:
        return StreamOutput(
            name,
            self._sink,
            agent=agent,
            own_inputs=self._own_inputs,
            still_waits=self._texts.waits,
        )

    def open(self) -> None:
        """Connect the outputs and send the client what it needs to begin."""
        self._agent.output_router.add_secondary(self._output)
        self._output.put_open_text()
        self._output.put_open_draft()
        siblings = list(self._sync_siblings())
        self._watching = asyncio.create_task(self._watch_graph())
        self._sync_channels(self._port)
        self._port.put_nowait(
            {**session_info_frame(self._creature), "source": self._name}
        )
        for sibling in siblings:
            self._introduce(sibling, self._port)
        self._sink.release()

    def _introduce(self, sibling: Any, sink: FrameSink) -> None:
        # One sibling's failed frame must not block the connection.
        try:
            sink.put_nowait(session_info_frame(sibling))
        except Exception:
            logger.debug("sibling session_info frame failed", exc_info=True)

    async def close(self) -> None:
        """Disconnect; turns belong to the engine and go on without the client."""
        if self._watching is not None:
            self._watching.cancel()
        try:
            self._agent.output_router.remove_secondary(self._output)
        except Exception as e:
            logger.warning(
                "Failed to remove secondary output", error=str(e), exc_info=True
            )
        for creature_id in list(self._siblings):
            self._detach(creature_id)
        for channel in self._channels:
            channel.remove_on_send(self._deliver)
        self._texts.flush()
        if self._watching is not None:
            await asyncio.wait({self._watching})

    def _detach(self, creature_id: str) -> None:
        owner, module = self._siblings.pop(creature_id)
        try:
            owner.output_router.remove_secondary(module)
        except Exception:
            logger.warning("Failed to remove sibling secondary output", exc_info=True)

    def _put_channel_message(self, channel: str, message: Any) -> None:
        self._sink.put_nowait(_channel_frame(channel, message))

    def _sync_channels(self, sink: FrameSink) -> None:
        """Follow the graph's channels; ``sink`` gets what was said in a new one so far."""
        env = self._engine._environments.get(self._creature.graph_id)
        current = list(env.shared_channels._channels.values()) if env else []
        known, self._channels = self._channels, current
        for channel in known:
            if not any(channel is one for one in current):
                channel.remove_on_send(self._deliver)
        for channel in current:
            if any(channel is one for one in known):
                continue
            channel.on_send(self._deliver)
            for message in list(channel.history):
                frame = _channel_frame(channel.name, message)
                sink.put_nowait({**frame, "history": True})

    def _graph_siblings(self) -> dict[str, Any]:
        """The other members of the graph the creature is in now."""
        creature, engine = self._creature, self._engine
        if engine._creatures.get(creature.creature_id) is not creature:
            return {}
        graph = engine._topology.graphs.get(creature.graph_id)
        found: dict[str, Any] = {}
        for creature_id in graph.creature_ids if graph is not None else ():
            if creature_id == creature.creature_id:
                continue
            try:
                found[creature_id] = engine.get_creature(creature_id)
            except KeyError:
                continue
        return found

    def _sync_siblings(self) -> Iterator[Any]:
        """Follow the graph's members; yields each creature that is new."""
        current = self._graph_siblings()
        for creature_id, (owner, _) in list(self._siblings.items()):
            if creature_id not in current or current[creature_id].agent is not owner:
                self._detach(creature_id)
        for creature_id, sibling in current.items():
            if creature_id in self._siblings:
                continue
            try:
                module = self._new_output(sibling.name, sibling.agent)
                module.set_client_renderers(self._output.ui_renderers())
                sibling.agent.output_router.add_secondary(module)
                module.put_open_text()
                module.put_open_draft()
                self._siblings[creature_id] = (sibling.agent, module)
            except Exception:
                logger.warning("Failed to attach sibling output", exc_info=True)
                continue
            yield sibling

    async def _watch_graph(self) -> None:
        events = self._engine.subscribe(
            EventFilter(
                kinds={
                    EventKind.CREATURE_ADDED,
                    EventKind.CREATURE_STARTED,
                    EventKind.CREATURE_STOPPED,
                    EventKind.TOPOLOGY_CHANGED,
                    EventKind.SESSION_KIND_CHANGED,
                }
            )
        )
        self._follow_graph()
        async for _ in events:
            self._follow_graph()

    def _follow_graph(self) -> None:
        if self._in_place() not in (None, self._creature):
            self._replaced.set()
        for sibling in self._sync_siblings():
            self._introduce(sibling, self._sink)
        self._sync_channels(self._sink)

    def _in_place(self) -> Any:
        """The creature that has the id of this one in the engine now."""
        return self._engine._creatures.get(self._creature.creature_id)

    async def serve(self) -> None:
        """Handle the client's frames until it leaves or its session is loaded again.

        Input runs in tasks of its own, so that the replies a running turn waits
        for still arrive.
        """
        receiving = asyncio.create_task(self._receive())
        replaced = asyncio.create_task(self._replaced.wait())
        try:
            await asyncio.wait(
                {receiving, replaced}, return_when=asyncio.FIRST_COMPLETED
            )
            if receiving.done():
                await receiving
        finally:
            receiving.cancel()
            replaced.cancel()
            await asyncio.wait({receiving, replaced})

    async def _receive(self) -> None:
        while True:
            frame = await self._port.receive()
            await reloaded(self._engine, self._creature.graph_id)
            await self._engine.until_restored(self._creature)
            if self._in_place() is not self._creature and await self._comes_again():
                # Not confirmed, so it is sent on to the creature that came.
                return
            self.handle(frame)

    async def _comes_again(self) -> bool:
        """Whether the creature that was unloaded is loaded again soon."""
        try:
            await asyncio.wait_for(self._replaced.wait(), _RELOAD_SECONDS)
        except TimeoutError:
            return False
        return True

    def handle(self, data: dict[str, Any]) -> None:
        """Act on one frame of the client."""
        kind = data.get("type")
        if kind == "input":
            self._handle_input(data)
        elif kind == "ui_reply" or kind in WIDGET_CLIENT_FRAMES:
            self._handle_answer(data, self._sink)
        elif kind in ("input_edit", "input_cancel"):
            _handle_pending_op(
                data, kind, self._engine, self._creature, self._session_id, self._sink
            )
        elif kind == "input_send":
            self._send_unsent(data)

    def _handle_answer(self, data: dict[str, Any], sink: FrameSink) -> None:
        """Act on an answer to a question or on what a widget says."""
        place = self._engine, self._creature, self._session_id
        kind = data["type"]
        if kind == "ui_reply":
            _handle_ui_reply(data, *place, sink)
            return
        outputs = {id(agent): module for agent, module in self._siblings.values()}
        outputs[id(self._agent)] = self._output
        _handle_widget_frame(data, kind, *place, outputs, sink)

    def _refuse(self, source: str, text: str, **fields: Any) -> None:
        self._sink.put_nowait(
            {
                "type": "error",
                "source": source,
                "content": text,
                **fields,
                "ts": time.time(),
            }
        )

    def _handle_input(self, data: dict[str, Any]) -> None:
        sent_as = data.get(CONFIRMS_INPUT)
        if not sent_as:
            self._take_input(data)
            return
        key = (self._creature.creature_id, sent_as)
        if key in _taken:
            self._taking = run_detached(self._confirm_again(sent_as))
            return
        with _taken.taking(key):
            for answer in answers_before(data):
                self._handle_answer(answer, NoClient())
            if not self._take_input(data):
                self._confirm(sent_as)

    def _send_unsent(self, data: dict[str, Any]) -> None:
        """Start an input that was left unsent; nothing when it is there no more."""
        called = (data.get("target") or "").strip()
        try:
            agent = _resolve_target(
                self._engine, self._creature, self._session_id, data
            ).agent
        except KeyError:
            self._refuse(called, "Cannot send: target creature not found.")
            return
        entry = agent.take_unsent(str(data.get("event_id") or ""))
        if entry is None:
            return
        frame = {"target": called, "event_id": entry["id"], "content": entry["content"]}
        if not self._take_input(frame):
            agent.hold_unsent(entry)

    def _confirm(self, sent_as: str) -> None:
        self._port.put_nowait({"type": INPUT_TAKEN, "id": sent_as})

    async def _confirm_again(self, sent_as: str) -> None:
        await KeptInput(self._creature, "").is_there()
        self._confirm(sent_as)

    async def answered(self) -> None:
        """Return once the last input is on disk."""
        if self._taking is not None:
            await asyncio.wait({self._taking})

    def _take_input(self, data: dict[str, Any]) -> bool:
        """Start an input; False when there is nothing to start or it is refused."""
        content = _normalize_input_content(data)
        if not content:
            return False
        called = (data.get("target") or "").strip()
        target = self._creature
        if called and called != target.name:
            try:
                target = find_addressed(
                    self._engine, target.graph_id or self._session_id, called
                )
            except KeyError:
                self._refuse(
                    called,
                    f"Cannot route to creature {called!r}: not found in this session.",
                    event_id=data.get("event_id"),
                )
                return False
        module = (
            self._output
            if target is self._creature
            else self._siblings.get(target.creature_id, (None, None))[1]
        )
        source = addressed_name(target, called, module.source if module else "")
        if module is not None:
            module.source = source
        workspace = getattr(target.agent, "workspace", None)
        if workspace is not None and not (
            isinstance(content, str) and content.strip() == "/status"
        ):
            try:
                workspace.require_input_available()
            except WorkspaceMoveError as exc:
                self._refuse(
                    source,
                    str(exc),
                    code=exc.code,
                    status=409,
                    event_id=data.get("event_id"),
                )
                return False
        self._start_input(target, content, source, data)
        return True

    def _start_input(
        self, target: Any, content: Any, source: str, data: dict[str, Any]
    ) -> None:
        # A stable id keeps buffered input addressable for edit or cancellation.
        pending_id = (data.get("event_id") or "").strip() or new_pending_id()
        shown = {
            "type": "user_input",
            "source": source,
            "content": content,
            "event_id": pending_id,
            "pending_id": pending_id,
            "ts": time.time(),
        }
        if len(self._own_inputs) >= MAX_OWN_INPUTS:
            self._own_inputs.clear()
        self._own_inputs.add(pending_id)
        if data.get(KNOWS_CONTENT) and isinstance(content, list):
            shown = {key: shown[key] for key in shown if key != "content"}
        viewing = data.get("viewing")
        viewing = viewing if isinstance(viewing, dict) else None
        way = {"name": KT, "by": data["by"]} if data.get("by") in SIDES else None
        command = None
        if is_typed_command(target.agent, content):
            command = partial(
                run_typed_command,
                target.agent,
                content,
                creature_id=target.creature_id,
                authority=self._authority,
                service=self._service,
                engine=self._engine,
                language=str(data.get("language") or DEFAULT),
            )
        run = partial(
            _process_input,
            target.agent,
            queue=self._sink,
            source_name=source,
            pending_id=pending_id,
            branch_view=data.get("branch_view"),
            viewing=viewing,
            way=way,
            listening=data.get("listening") is True,
            wake=partial(self._engine.wake, target),
            command=command,
        )
        kept = KeptInput(target, pending_id, sent_as=data.get(CONFIRMS_INPUT) or "")
        if command is None:
            kept.entry = {"content": content, "branch_view": data.get("branch_view")}
            if viewing is not None:
                kept.entry["viewing"] = viewing
            if way is not None:
                kept.entry["way"] = way
            if data.get("listening") is True:
                kept.entry["listening"] = True
        self._taking = run_detached(kept.take())
        work = self._run_input(kept, self._taking, shown, content, run)
        run_input(target, work, pending_id)

    async def _run_input(
        self,
        kept: KeptInput,
        taking: asyncio.Task[bool],
        shown: dict[str, Any],
        content: Any,
        run: Callable[[Any], Awaitable[bool]],
    ) -> None:
        """Answer an input once it is on disk, then run it, unless it was here before.

        The client takes ``shown`` as the answer that it was sent.
        """
        is_new = await taking
        self._sink.put_nowait(shown)
        if kept.sent_as:
            self._confirm(kept.sent_as)
        if kept.entry is not None:
            content = kept.entry["content"]
        if is_new and await run(content):
            await kept.settle()


@node_stream("attach.chat")
async def attach_chat(
    service: LocalTerrariumService,
    port: NodePort,
    *,
    session_id: str,
    creature_id: str,
    called: str,
    authority: dict[str, Any],
) -> None:
    """Connect a client to ``creature_id``, which it calls ``called``.

    Typed commands run with ``authority`` and in the folders of the caller in force;
    no frame of the client can change either.
    """
    connection = ChatConnection(
        service,
        port,
        service.engine.get_creature(creature_id),
        session_id=session_id,
        called=called,
        authority=rights_here(**authority),
    )
    try:
        connection.open()
        port.ready({CONFIRMS_INPUT: True})
        await connection.serve()
    finally:
        await connection.close()


@node_op("attach.input")
async def take_input(
    service: LocalTerrariumService,
    *,
    session_id: str,
    creature_id: str,
    called: str,
    authority: dict[str, Any],
    frame: dict[str, Any],
) -> None:
    """Take an input whose client or connection is gone, unless it is here already.

    One for a session that is being resumed waits until its file takes it. It is on
    disk when this returns.
    """
    await service.engine.until_restored(creature_id)
    connection = ChatConnection(
        service,
        NoClient(),
        service.engine.get_creature(creature_id),
        session_id=session_id,
        called=called,
        authority=rights_here(**authority),
    )
    connection._sink.release()
    connection.handle(frame)
    await connection.answered()


__all__ = ["ChatConnection", "HeldFrames", "attach_chat", "take_input"]
