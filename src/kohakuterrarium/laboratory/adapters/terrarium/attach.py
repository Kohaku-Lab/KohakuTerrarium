"""Bridge remote creature attach sessions to WebSocket frame streams."""

import asyncio
import time
from typing import Any

from kohakuterrarium.core.pending_input import new_pending_id
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.protocols import LabRegistrar
from kohakuterrarium.laboratory.ws_proxy import WSFrameSink, WSProxyAdapter
from kohakuterrarium.llm.message import (
    content_parts_to_dicts,
    normalize_content_parts,
)
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.studio.attach._event_stream import (
    StreamOutput,
    get_event_log,
    session_info_frame,
)
from kohakuterrarium.studio.attach.widget_frames import (
    WIDGET_CLIENT_FRAMES,
    apply_client_hello,
    handle_widget_frame,
)
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.creature.typed_input import (
    is_typed_command,
    run_typed_command,
    typed_text,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class _AttachSession:
    """Per-stream bookkeeping for an attach session."""

    def __init__(
        self,
        creature: Any,
        agent: Any,
        primary_out: StreamOutput,
        sibling_modules: list[tuple[Any, Any]],
        channel_cbs: list[tuple[Any, Any]],
        consumer_task: asyncio.Task,
    ) -> None:
        self.creature = creature
        self.agent = agent
        self.primary_out = primary_out
        self.sibling_modules = sibling_modules
        self.channel_cbs = channel_cbs
        self.consumer_task = consumer_task
        self.input_tasks: list[asyncio.Task] = []

    def teardown(self) -> None:
        try:
            self.agent.output_router.remove_secondary(self.primary_out)
        except Exception:
            logger.debug("failed to remove primary sink", exc_info=True)
        for sib_agent, sib_module in self.sibling_modules:
            try:
                sib_agent.output_router.remove_secondary(sib_module)
            except Exception:
                logger.debug("failed to remove sibling sink", exc_info=True)
        for ch, cb in self.channel_cbs:
            try:
                ch.remove_on_send(cb)
            except Exception:
                logger.debug("failed to remove channel callback", exc_info=True)
        if not self.consumer_task.done():
            self.consumer_task.cancel()


class _SinkQueueAdapter:
    """Shim that makes a :class:`WSFrameSink` look like an ``asyncio.Queue``.

    :class:`StreamOutput` only calls ``put_nowait`` on its queue; the
    sink's sync ``send_json_nowait`` matches that interface exactly so
    we can drop the sink in as the queue without touching
    :class:`StreamOutput`.
    """

    def __init__(self, sink: WSFrameSink) -> None:
        self._sink = sink

    def put_nowait(self, frame: dict) -> None:
        self._sink.send_json_nowait(frame)


class TerrariumAttachAdapter(WSProxyAdapter):
    """Worker-side ``terrarium.attach`` APP extension."""

    NAMESPACE = "terrarium.attach"

    def __init__(self, engine: Terrarium, lab_node: LabRegistrar) -> None:
        self._engine = engine
        self._service = LocalTerrariumService(
            engine, node_id=getattr(lab_node, "client_id", None) or "_host"
        )
        super().__init__(lab_node)

    async def on_start(
        self,
        body: dict[str, Any],
        sink: WSFrameSink,
    ) -> dict[str, Any] | None:
        creature_id = body["creature_id"]
        session_id = body.get("session_id", "_")
        creature = self._engine.get_creature(creature_id)
        agent = creature.agent

        log = get_event_log(f"{session_id}:{creature.creature_id}")
        queue_shim = _SinkQueueAdapter(sink)
        primary = StreamOutput(creature.name, queue_shim, log, agent=agent)  # type: ignore[arg-type]
        agent.output_router.add_secondary(primary)

        # A graph attach includes sibling output so the remote view matches a local attach.
        sibling_modules: list[tuple[Any, Any]] = []
        if creature.graph_id and creature.graph_id in self._engine._topology.graphs:
            graph = self._engine._topology.graphs[creature.graph_id]
            for cid in graph.creature_ids:
                if cid == creature.creature_id:
                    continue
                try:
                    sibling = self._engine.get_creature(cid)
                except KeyError:
                    continue
                sib_module = StreamOutput(
                    sibling.name, queue_shim, log, agent=sibling.agent
                )  # type: ignore[arg-type]
                sibling.agent.output_router.add_secondary(sib_module)
                sibling_modules.append((sibling.agent, sib_module))
                sink.send_json_nowait(session_info_frame(sibling))

        # Replay precedes live delivery so an attach starts with a coherent channel view.
        channel_cbs = self._register_channel_callbacks(creature.graph_id, sink)
        self._replay_channel_history(creature.graph_id, sink)

        # Only the host says who types; another node attaches as an ordinary user.
        authority = CommandAuthority()
        if sink.consumer == HOST_NODE_ID:
            authority = CommandAuthority(
                principal=str(body.get("principal") or authority.principal),
                is_operator=body.get("is_operator") is True,
            )
        consumer_task = asyncio.create_task(
            self._consume_input(sink, creature, agent, authority)
        )
        self._sessions[sink.stream_id] = _AttachSession(
            creature=creature,
            agent=agent,
            primary_out=primary,
            sibling_modules=sibling_modules,
            channel_cbs=channel_cbs,
            consumer_task=consumer_task,
        )

        return {"setup": session_info_frame(creature)}

    async def on_close(self, stream_id: str) -> None:
        session = self._sessions.get(stream_id)
        if session is not None:
            session.teardown()

    async def _consume_input(
        self,
        sink: WSFrameSink,
        creature: Any,
        agent: Any,
        authority: CommandAuthority = CommandAuthority(),
    ) -> None:
        try:
            while True:
                frame = await sink.receive_json()
                frame_type = frame.get("type")
                if frame_type == "ui_reply":
                    self._handle_ui_reply(sink, creature, frame)
                    continue
                if frame_type == "ui_dismiss":
                    continue
                if frame_type in WIDGET_CLIENT_FRAMES:
                    self._handle_widget_frame(sink, creature, frame, frame_type)
                    continue
                if frame_type not in {"input", "input_edit", "input_cancel"}:
                    continue
                target_name = (frame.get("target") or "").strip()
                target = creature
                target_agent = agent
                target_name_eff = creature.name
                if target_name and target_name != creature.name:
                    sibling = self._find_sibling_by_name(creature, target_name)
                    if sibling is None:
                        sink.send_json_nowait(
                            {
                                "type": "error",
                                "source": target_name,
                                "content": (
                                    f"Cannot route to creature {target_name!r}: "
                                    "not found in this session."
                                ),
                                "ts": time.time(),
                            }
                        )
                        continue
                    target = sibling
                    target_agent = sibling.agent
                    target_name_eff = sibling.name
                if frame_type in {"input_edit", "input_cancel"}:
                    self._handle_pending_op(
                        sink,
                        target_agent,
                        frame,
                        frame_type,
                        target_name_eff,
                    )
                    continue
                content = _normalize_input_content(frame)
                if not content:
                    continue
                pending_id = (frame.get("event_id") or "").strip() or new_pending_id()
                sink.send_json_nowait(
                    {
                        "type": "user_input",
                        "source": target_name_eff,
                        "content": content,
                        "event_id": pending_id,
                        "ts": time.time(),
                    }
                )
                if is_typed_command(target_agent, content):
                    asyncio.create_task(
                        self._process_command(
                            sink, target, content, target_name_eff, authority
                        )
                    )
                    continue
                asyncio.create_task(
                    self._process_input(
                        sink,
                        target_agent,
                        content,
                        target_name_eff,
                        pending_id,
                        branch_view=frame.get("branch_view"),
                        wake=target,
                    )
                )
        except asyncio.CancelledError:
            raise

    def _register_channel_callbacks(
        self, graph_id: str, sink: WSFrameSink
    ) -> list[tuple[Any, Any]]:
        env = self._engine._environments.get(graph_id)
        if env is None or not env.shared_channels.list_channels():
            return []
        cbs: list[tuple[Any, Any]] = []

        def make_cb(ch_name: str):
            def cb(channel_name, message):
                ts = (
                    message.timestamp.isoformat()
                    if hasattr(message.timestamp, "isoformat")
                    else str(message.timestamp)
                )
                sink.send_json_nowait(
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
            cbs.append((ch, cb))
        return cbs

    def _replay_channel_history(self, graph_id: str, sink: WSFrameSink) -> None:
        env = self._engine._environments.get(graph_id)
        if env is None or not env.shared_channels.list_channels():
            return
        for ch in env.shared_channels._channels.values():
            for msg in getattr(ch, "history", []) or []:
                ts = (
                    msg.timestamp.isoformat()
                    if hasattr(msg.timestamp, "isoformat")
                    else str(msg.timestamp)
                )
                sink.send_json_nowait(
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

    def _find_sibling_by_name(self, creature: Any, name: str) -> Any | None:
        graph_id = creature.graph_id
        if not graph_id or graph_id not in self._engine._topology.graphs:
            return None
        graph = self._engine._topology.graphs[graph_id]
        for cid in graph.creature_ids:
            try:
                c = self._engine.get_creature(cid)
            except KeyError:
                continue
            if c.name == name or c.creature_id == name:
                return c
        return None

    def _handle_ui_reply(
        self,
        sink: WSFrameSink,
        creature: Any,
        frame: dict,
    ) -> None:
        event_id = frame.get("event_id")
        if not isinstance(event_id, str) or not event_id:
            return
        # Replies must reach the creature that raised the prompt; otherwise its
        # pending interaction remains unresolved. Unknown targets fall back to
        # the attached creature for compatibility with untargeted clients.
        target = creature
        target_name = (frame.get("target") or "").strip()
        if target_name and target_name != creature.name:
            sibling = self._find_sibling_by_name(creature, target_name)
            if sibling is not None:
                target = sibling
        reply = UIReply(
            event_id=event_id,
            action_id=frame.get("action_id", ""),
            values=frame.get("values") if isinstance(frame.get("values"), dict) else {},
            user=frame.get("user") if isinstance(frame.get("user"), str) else None,
            timestamp=(
                float(frame["ts"])
                if isinstance(frame.get("ts"), (int, float))
                else time.time()
            ),
        )
        try:
            _ok, ack_status = target.agent.output_router.submit_reply_with_status(reply)
        except Exception:
            logger.warning("submit_reply failed", exc_info=True)
            ack_status = "unknown"
        sink.send_json_nowait(
            {
                "type": "ui_reply_ack",
                "event_id": event_id,
                "status": ack_status,
                "source": target.name,
                "ts": time.time(),
            }
        )

    def _handle_widget_frame(
        self,
        sink: WSFrameSink,
        creature: Any,
        frame: dict,
        frame_type: str,
    ) -> None:
        session = self._sessions.get(sink.stream_id)
        outputs: dict[int, Any] = {}
        if session is not None:
            outputs[id(session.agent)] = session.primary_out
            outputs.update({id(a): m for a, m in session.sibling_modules})
        if frame_type == "client_hello":
            apply_client_hello(frame, outputs.values())
            return
        target = creature
        target_name = (frame.get("target") or "").strip()
        if target_name and target_name != creature.name:
            target = self._find_sibling_by_name(creature, target_name) or creature
        handle_widget_frame(
            frame_type,
            frame,
            target.agent,
            outputs.get(id(target.agent)),
            target.name,
            sink.send_json_nowait,
        )

    @staticmethod
    def _handle_pending_op(
        sink: WSFrameSink,
        agent: Any,
        frame: dict[str, Any],
        frame_type: str,
        source_name: str,
    ) -> None:
        event_id = (frame.get("event_id") or "").strip()
        committed = False
        if event_id:
            if frame_type == "input_edit":
                committed = agent.edit_pending(
                    event_id, _normalize_input_content(frame)
                )
            else:
                committed = agent.cancel_pending(event_id)
        sink.send_json_nowait(
            {
                "type": f"{frame_type}_ack",
                "source": source_name,
                "event_id": event_id,
                "status": (
                    "edited"
                    if committed and frame_type == "input_edit"
                    else "cancelled" if committed else "already_sent"
                ),
            }
        )

    async def _process_command(
        self,
        sink: WSFrameSink,
        target: Any,
        text: str,
        source_name: str,
        authority: CommandAuthority,
    ) -> None:
        """Run a typed command and answer the client that sent it."""
        try:
            answer = await run_typed_command(
                target.agent,
                text,
                creature_id=target.creature_id,
                authority=authority,
                service=self._service,
                engine=self._engine,
            )
        except asyncio.CancelledError:
            raise
        except Exception as e:
            answer = {"type": "error", "content": str(e)}
        sink.send_json_nowait({**answer, "source": source_name, "ts": time.time()})
        if answer["type"] != "error" and not target.agent.is_processing:
            sink.send_json_nowait(
                {"type": "idle", "source": source_name, "ts": time.time()}
            )

    async def _process_input(
        self,
        sink: WSFrameSink,
        agent: Any,
        content: Any,
        source_name: str,
        pending_id: str,
        branch_view: dict | None = None,
        wake: Any = None,
    ) -> None:
        """Run one input turn; ``wake`` is the target creature, started if stopped."""
        try:
            if wake is not None:
                await self._engine.wake(wake)
            options = {"branch_view": branch_view} if branch_view is not None else {}
            dispatched = await agent.inject_input(
                content,
                source="web",
                pending_id=pending_id,
                **options,
            )
        except asyncio.CancelledError:
            raise
        except Exception as e:
            sink.send_json_nowait(
                {
                    "type": "error",
                    "source": source_name,
                    "content": str(e),
                    "ts": time.time(),
                }
            )
            return
        if dispatched is False:
            sink.send_json_nowait(
                {
                    "type": "input_queued",
                    "source": source_name,
                    "event_id": pending_id,
                    "ts": time.time(),
                }
            )
            return
        sink.send_json_nowait(
            {"type": "idle", "source": source_name, "ts": time.time()}
        )


def _normalize_input_content(frame: dict) -> Any:
    content = frame.get("content")
    if isinstance(content, list):
        parts = normalize_content_parts(content) or []
        return typed_text(content_parts_to_dicts(parts))
    if isinstance(content, str):
        return content
    message = frame.get("message", "")
    return message if isinstance(message, str) else ""


__all__ = ["TerrariumAttachAdapter"]
