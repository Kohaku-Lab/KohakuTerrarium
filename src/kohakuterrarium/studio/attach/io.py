"""Provide engine-backed bidirectional websocket attachment for creatures.

A connection translates output events into frontend frames and accepts input for
its bound creature or named siblings. Multi-creature attachments also expose shared
channel history and live messages through the same websocket.
"""

import asyncio
import time
from dataclasses import asdict
from functools import partial
from typing import Any

from fastapi import WebSocket

from kohakuterrarium.core.pending_input import new_pending_id
from kohakuterrarium.errors import WorkspaceMoveError
from kohakuterrarium.laboratory.ws_proxy import proxy_ws_to_lab
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.studio._runtime import host_engine_or_none
from kohakuterrarium.studio.attach._event_stream import (
    StreamOutput,
    get_event_log,
    session_info_frame as _session_info_frame,
)
from kohakuterrarium.studio.attach.input_ops import (
    _handle_pending_op,
    _normalize_input_content,
    _process_input,
    _resolve_target,
    addressed_name,
)
from kohakuterrarium.studio.attach.io_cluster import attach_io_cluster
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.studio.attach.widget_frames import (
    WIDGET_CLIENT_FRAMES,
    apply_client_hello,
    handle_widget_frame,
)
from kohakuterrarium.studio.sessions.cluster.fold import cluster_groups
from kohakuterrarium.studio.sessions.find import find_addressed
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.creature.typed_input import (
    is_typed_command,
    run_typed_command,
)
from kohakuterrarium.terrarium.events import EventFilter, EventKind
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Sent inputs remembered so their broadcast copy is not shown to the sender twice.
MAX_OWN_INPUTS = 512


def _handle_ui_reply(
    data: dict[str, Any],
    engine: Any,
    creature: Any,
    session_id: str,
    queue: asyncio.Queue,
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
    ts = data.get("ts") or time.time()

    reply = UIReply(
        event_id=event_id,
        action_id=action_id,
        values=values if isinstance(values, dict) else {},
        user=user if isinstance(user, str) else None,
        timestamp=float(ts) if isinstance(ts, (int, float)) else time.time(),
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
    try:
        queue.put_nowait(ack)
    except asyncio.QueueFull:
        logger.debug("ui_reply_ack dropped — queue full")


def _handle_widget_frame(
    data: dict[str, Any],
    msg_type: str,
    engine: Any,
    creature: Any,
    session_id: str,
    outputs: dict[int, Any],
    queue: asyncio.Queue,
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


async def _forward_queue(queue: asyncio.Queue, ws: WebSocket) -> None:
    """Drain queued frames while isolating failures to the individual send.

    A malformed or non-serializable frame must not terminate the forwarding task;
    later valid frames would otherwise accumulate indefinitely with no visible
    websocket failure.
    """
    try:
        while True:
            msg = await queue.get()
            if msg is None:
                break
            try:
                await ws.send_json(msg)
            except Exception as send_exc:
                logger.warning(
                    "WS send_json failed — dropping frame, forward task continues",
                    msg_type=(msg.get("type") if isinstance(msg, dict) else None),
                    activity_type=(
                        msg.get("activity_type") if isinstance(msg, dict) else None
                    ),
                    error=str(send_exc),
                    exc_info=True,
                )
    except Exception as e:
        logger.warning("WS forward queue error", error=str(e), exc_info=True)


def _register_channel_callbacks(
    env: Any, queue: asyncio.Queue
) -> list[tuple[Any, Any]]:
    """Subscribe the outbound queue to every shared channel in an environment."""
    out: list[tuple[Any, Any]] = []

    def make_cb(ch_name: str):
        def cb(channel_name, message):
            ts = (
                message.timestamp.isoformat()
                if hasattr(message.timestamp, "isoformat")
                else str(message.timestamp)
            )
            queue.put_nowait(
                {
                    "type": "channel_message",
                    "source": "channel",
                    "channel": channel_name,
                    "sender": message.sender,
                    "content": message.content,
                    "message_id": message.message_id,
                    "timestamp": ts,
                    "ts": time.time(),
                }
            )

        return cb

    for ch in env.shared_channels._channels.values():
        cb = make_cb(ch.name)
        ch.on_send(cb)
        out.append((ch, cb))
    return out


async def _send_channel_history(ws: WebSocket, env: Any) -> None:
    """Replay shared-channel messages that predate this websocket attachment."""
    for ch in env.shared_channels._channels.values():
        for msg in ch.history:
            ts = (
                msg.timestamp.isoformat()
                if hasattr(msg.timestamp, "isoformat")
                else str(msg.timestamp)
            )
            await ws.send_json(
                {
                    "type": "channel_message",
                    "source": "channel",
                    "channel": ch.name,
                    "sender": msg.sender,
                    "content": msg.content,
                    "message_id": msg.message_id,
                    "timestamp": ts,
                    "ts": time.time(),
                    "history": True,
                }
            )


async def _attach_io_remote(
    websocket: WebSocket,
    service: "TerrariumService",
    creature_info: Any,
    session_id: str,
    authority: CommandAuthority = CommandAuthority(),
) -> None:
    """Proxy a full-fidelity attachment to the creature's remote worker.

    The worker adapter mirrors local output, sibling, channel, and interactive-reply
    behavior, so the controller only needs to relay the websocket protocol.
    """
    cid = creature_info.creature_id
    home = await _resolve_creature_home(service, cid)
    if home is None or home == "_host":
        raise KeyError(cid)
    await proxy_ws_to_lab(
        websocket=websocket,
        sender=service.host,
        demux=service.demux,
        target_node=home,
        namespace="terrarium.attach",
        body={"creature_id": cid, "session_id": session_id, **asdict(authority)},
    )


async def _resolve_creature_home(service: "TerrariumService", cid: str) -> str | None:
    """Return the creature's worker ID, ``"_host"``, or ``None`` on failure.

    ``"_host"`` denotes a service without multi-node routing. Resolver failures are
    converted to ``None`` so the attachment boundary can report a uniform missing
    creature error.
    """
    resolver = getattr(service, "_resolve_home", None)
    if resolver is None:
        return "_host"
    try:
        return await resolver(cid)
    except Exception:
        return None


async def attach_io(
    websocket: WebSocket,
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    *,
    authority: CommandAuthority = CommandAuthority(),
) -> None:
    """Run a local or proxied creature attachment until disconnection.

    A typed command runs with ``authority``; no client frame can change it.

    Local creatures receive secondary output sinks directly. Remote creatures are
    attached through their worker because the controller has no local agent router.
    """
    # Lab hosts have no local engine, while standalone services attach directly to
    # the creature's output router.
    engine = host_engine_or_none(service)
    creature = None
    if engine is not None:
        try:
            creature = find_addressed(engine, session_id, creature_id)
        except KeyError:
            creature = None
    if creature is None:
        # Cluster attachments multiplex one upstream per worker. Targeted inputs are
        # routed to the owning worker, while channel replicas converge by message ID.
        groups = cluster_groups(service)
        primary = None
        for prim, member_sids in groups.items():
            if session_id == prim or session_id in member_sids:
                primary = prim
                break
        if primary is not None:
            try:
                await attach_io_cluster(
                    websocket, service, primary, creature_id, authority
                )
                return
            except KeyError:
                # A stale cluster view degrades to a single-worker attachment.
                pass
        info = await find_session_creature(service, session_id, creature_id)
        if info is None:
            raise KeyError(creature_id)
        await _attach_io_remote(websocket, service, info, session_id, authority)
        return
    agent = creature.agent

    queue: asyncio.Queue = asyncio.Queue()
    log = get_event_log(f"{session_id}:{creature.creature_id}")
    own_inputs: set[str] = set()
    bound_name = addressed_name(creature, creature_id)
    out_module = StreamOutput(
        bound_name, queue, log, agent=agent, own_inputs=own_inputs
    )
    agent.output_router.add_secondary(out_module)
    out_module.put_open_text()
    sibling_modules: dict[str, tuple[Any, StreamOutput]] = {}
    channel_cbs: list[tuple[Any, Any]] = []
    input_tasks: list[asyncio.Task] = []
    fwd_task: asyncio.Task | None = None
    watch_task: asyncio.Task | None = None

    def detach(cid):
        owner, module = sibling_modules.pop(cid)
        try:
            owner.output_router.remove_secondary(module)
        except Exception:
            logger.warning("Failed to remove sibling secondary output", exc_info=True)

    def sync_siblings():
        """Return newly attached members of the original creature's current graph."""
        bound = engine._creatures.get(creature.creature_id)
        graph = (
            engine._topology.graphs.get(creature.graph_id)
            if bound is creature
            else None
        )
        current = {}
        if graph is not None:
            for cid in graph.creature_ids:
                if cid == creature.creature_id:
                    continue
                try:
                    current[cid] = engine.get_creature(cid)
                except KeyError:
                    continue
        for cid, (owner, _) in list(sibling_modules.items()):
            if cid not in current or current[cid].agent is not owner:
                detach(cid)
        for cid, sibling in current.items():
            if cid in sibling_modules:
                continue
            try:
                module = StreamOutput(
                    sibling.name,
                    queue,
                    log,
                    agent=sibling.agent,
                    own_inputs=own_inputs,
                )
                module.set_client_renderers(out_module.ui_renderers())
                sibling.agent.output_router.add_secondary(module)
                module.put_open_text()
                sibling_modules[cid] = (sibling.agent, module)
            except Exception:
                logger.warning("Failed to attach sibling output", exc_info=True)
                continue
            yield sibling

    def refresh_siblings():
        for sibling in sync_siblings():
            try:
                queue.put_nowait(_session_info_frame(sibling))
            except Exception:
                logger.debug("sibling session_info frame failed", exc_info=True)

    async def watch_siblings():
        events = engine.subscribe(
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
        refresh_siblings()
        async for _ in events:
            refresh_siblings()

    try:
        siblings = list(sync_siblings())
        watch_task = asyncio.create_task(watch_siblings())

        # Channel history and live sends share the same ordered websocket stream.
        env = engine._environments.get(creature.graph_id)
        if env is not None and env.shared_channels.list_channels():
            channel_cbs = _register_channel_callbacks(env, queue)
            await _send_channel_history(websocket, env)

        # Initialization events predate attachment, so each tab needs a fresh model-state
        # frame before live forwarding begins.
        await websocket.send_json(
            {**_session_info_frame(creature), "source": bound_name}
        )
        for sibling in siblings:
            # One sibling's failed frame must not block attachment.
            try:
                await websocket.send_json(_session_info_frame(sibling))
            except Exception:  # pragma: no cover
                logger.debug("sibling session_info frame failed", exc_info=True)

        fwd_task = asyncio.create_task(_forward_queue(queue, websocket))

        # Input runs independently so the receive loop can deliver replies awaited by
        # interactive tools. Turns belong to the engine rather than the viewer and must
        # survive websocket refreshes or disconnects.
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            if msg_type == "ui_reply":
                # The addressed router resolves the pending prompt and supersedes peers.
                _handle_ui_reply(data, engine, creature, session_id, queue)
                continue
            if msg_type == "ui_dismiss":
                # Display-only dismissals require no pending-future resolution.
                continue
            if msg_type in WIDGET_CLIENT_FRAMES:
                _handle_widget_frame(
                    data,
                    msg_type,
                    engine,
                    creature,
                    session_id,
                    {
                        id(agent): out_module,
                        **{id(a): m for a, m in sibling_modules.values()},
                    },
                    queue,
                )
                continue
            if msg_type in ("input_edit", "input_cancel"):
                # Pending operations are valid only until the mid-turn drain claims the ID.
                _handle_pending_op(data, msg_type, engine, creature, session_id, queue)
                continue
            if msg_type != "input":
                continue
            content = _normalize_input_content(data)
            if not content:
                continue
            # A single graph websocket accepts input for every named creature tab.
            target_name = (data.get("target") or "").strip()
            target_creature = creature
            target_agent = agent
            if target_name and target_name != creature.name:
                try:
                    target_creature = find_addressed(
                        engine, creature.graph_id or session_id, target_name
                    )
                    target_agent = target_creature.agent
                except KeyError:
                    queue.put_nowait(
                        {
                            "type": "error",
                            "source": target_name or creature.name,
                            "content": (
                                f"Cannot route to creature {target_name!r}: not "
                                "found in this session."
                            ),
                            "ts": time.time(),
                        }
                    )
                    continue
            module = (
                out_module
                if target_creature is creature
                else sibling_modules.get(target_creature.creature_id, (None, None))[1]
            )
            source_name = addressed_name(
                target_creature, target_name, module.source if module else ""
            )
            if module is not None:
                module.source = source_name
            workspace = getattr(target_agent, "workspace", None)
            if workspace is not None and not (
                isinstance(content, str) and content.strip() == "/status"
            ):
                try:
                    workspace.require_input_available()
                except WorkspaceMoveError as exc:
                    queue.put_nowait(
                        {
                            "type": "error",
                            "source": source_name,
                            "content": str(exc),
                            "code": exc.code,
                            "status": 409,
                            "ts": time.time(),
                        }
                    )
                    continue
            # A stable ID keeps buffered input addressable for edit or cancellation.
            pending_id = (data.get("event_id") or "").strip() or new_pending_id()
            user_evt = {
                "type": "user_input",
                "source": source_name,
                "content": content,
                "event_id": pending_id,
                "pending_id": pending_id,
                "ts": time.time(),
            }
            if len(own_inputs) >= MAX_OWN_INPUTS:
                own_inputs.clear()
            own_inputs.add(pending_id)
            log.append(user_evt)
            await queue.put(user_evt)
            # Do not block delivery of replies that the injected turn may await.
            task = asyncio.create_task(
                _process_input(
                    target_agent,
                    content,
                    queue,
                    source_name,
                    pending_id,
                    branch_view=data.get("branch_view"),
                    wake=partial(engine.wake, target_creature),
                    command=(
                        partial(
                            run_typed_command,
                            target_agent,
                            content,
                            creature_id=target_creature.creature_id,
                            authority=authority,
                            service=service,
                            engine=engine,
                        )
                        if is_typed_command(target_agent, content)
                        else None
                    ),
                )
            )
            input_tasks.append(task)
            # Retain only live tasks needed to preserve their ownership.
            input_tasks[:] = [t for t in input_tasks if not t.done()]
    finally:
        if watch_task is not None:
            watch_task.cancel()
        queue.put_nowait(None)
        if fwd_task is not None:
            fwd_task.cancel()
        # Engine-owned turns outlive the viewer. Their final frames may enter the
        # unbounded orphaned queue, which is released after the tasks finish.
        try:
            agent.output_router.remove_secondary(out_module)
        except Exception as e:
            logger.warning(
                "Failed to remove secondary output",
                error=str(e),
                exc_info=True,
            )
        # Every per-connection sibling sink must be removed on disconnect.
        for cid in list(sibling_modules):
            detach(cid)
        for ch, cb in channel_cbs:
            try:
                ch.remove_on_send(cb)
            except Exception as e:
                logger.warning(
                    "Failed to remove channel callback",
                    error=str(e),
                    exc_info=True,
                )
        if watch_task is not None:
            await asyncio.gather(watch_task, return_exceptions=True)
