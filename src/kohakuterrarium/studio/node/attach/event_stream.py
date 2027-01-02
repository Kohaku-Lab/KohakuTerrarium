"""Translate output events into websocket frames on an asynchronous queue."""

import asyncio
import time
from collections.abc import Callable
from math import inf
from typing import Any

from kohakuterrarium.core.conversation.file_note import is_of_a_turn
from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.core.token_ledger import (
    context_figures,
    token_snapshot,
)
from kohakuterrarium.llm.cost import COST_FIELDS
from kohakuterrarium.llm.profiles.access import creature_capabilities
from kohakuterrarium.modules.output.base import OutputModule
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.turn import (
    OUTAGE_ACTIVITY,
    OUTPUT_WAITS_ACTIVITY,
    SILENCE_ACTIVITY,
)
from kohakuterrarium.session.conversation.chosen import (
    encode_branch_view,
    selected_branch_view,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

MAX_CLIENT_RENDERERS = 256
# Tells that a creature began or stopped to work.
WORK_FRAME = "work"
# Frames that have no place in the session log.
TRANSIENT_FRAMES = frozenset(
    {
        "model_recovery",
        "tool_args_progress",
        WORK_FRAME,
        OUTAGE_ACTIVITY,
        OUTPUT_WAITS_ACTIVITY,
        SILENCE_ACTIVITY,
    },
)


def work_of(agent: Any) -> dict[str, Any]:
    """Whether a creature works, and the number of that (``Agent.work_told``)."""
    read = getattr(agent, "work_told", None)
    return read() if callable(read) else {}


def model_recovery_snapshot(agent: Any) -> dict | None:
    """Read transient request state for a newly attached viewer."""
    state = getattr(
        getattr(agent, "output_router", None), "model_recovery_status", None
    )
    if not isinstance(state, dict):
        return None
    turn_index, branch_id, _ = output_turn(agent)
    if not isinstance(turn_index, int) or turn_index <= 0:
        turn_index = None
    if not isinstance(branch_id, int) or branch_id <= 0:
        branch_id = None
    return {**state, "turn_index": turn_index, "branch_id": branch_id}


def outage_told(agent: Any) -> dict | None:
    """What the creature says of a wait for its model's service, None without one."""
    desk = getattr(agent, "outage", None)
    return desk.told() if desk is not None else None


def silence_told(agent: Any) -> list[dict]:
    """The requests of the creature that a service has not begun to answer."""
    desk = getattr(agent, "silence", None)
    return desk.told() if desk is not None else []


def outputs_told(agent: Any) -> list[dict]:
    """What the creature passed on by wire and another machine has not got yet."""
    resolver = getattr(agent, "_wiring_resolver", None)
    return resolver.waiting_of(agent._creature_id) if resolver is not None else []


def session_info_frame(creature: Any) -> dict[str, Any]:
    """Build the per-creature ``session_info`` frame sent at attachment.

    The shape matches model-switch events so initial and updated tab state use the
    same canonical LLM name, raw model ID, and context limits, and carries the
    creature's running ``token_usage`` / ``context_tokens``, the queued events
    ``waiting`` for a turn, whether one is ``processing`` now and the ``outage`` of
    the model's service it waits for, its requests in ``silence`` and its ``output_waits``,
    so a viewer starts from the backend's state.
    ``source`` is the creature display name because the
    client keys per-creature state by tab name.
    """
    agent = creature.agent
    try:
        llm_name = agent.llm_identifier()
    except Exception:
        llm_name = ""
    llm = getattr(agent, "llm", None)
    model = getattr(llm, "model", "") or getattr(agent.config, "model", "") or ""
    tokens = token_snapshot(agent)
    return {
        "type": "activity",
        "activity_type": "session_info",
        "source": creature.name,
        "model": model,
        "llm_name": llm_name,
        "agent_name": creature.name,
        "config_name": getattr(creature, "config_name", ""),
        "config_ref": getattr(creature, "config_ref", None),
        **context_figures(agent),
        "token_usage": tokens["token_usage"],
        "context_tokens": tokens["context_tokens"],
        "capabilities": creature_capabilities(agent),
        "model_recovery": model_recovery_snapshot(agent),
        "outage": outage_told(agent),
        "silence": silence_told(agent),
        "output_waits": outputs_told(agent),
        "branch_view": encode_branch_view(selected_branch_view(agent)),
        "waiting": list(getattr(agent, "waiting_events", None) or []),
        "processing": bool(getattr(agent, "is_processing", False)),
        **work_of(agent),
        "ts": time.time(),
    }


def _parse_detail(detail: str) -> tuple[str, str]:
    """Split an optional ``[name]`` prefix from activity detail text."""
    try:
        if detail.startswith("["):
            end = detail.index("] ", 1)
            return detail[1:end], detail[end + 2 :]
    except ValueError:
        try:
            if detail.startswith("[") and detail.endswith("]"):
                return detail[1:-1], ""
        except ValueError:
            pass
    return "unknown", detail


def _stream_metadata(activity_type: str, metadata: dict) -> dict:
    """The fields of an activity that clients get; the bounded preview stands for the
    output, with ``output_cut`` where that is longer. A field that neither list names is
    told in the log, once."""
    for k in metadata.keys() - _KNOWN_FIELDS:
        if (activity_type, k) not in _told_left_out:
            _told_left_out.add((activity_type, k))
            logger.warning(
                "Clients do not get a field", activity=activity_type, field=k
            )
    out = {}
    for k in _STREAM_METADATA_KEYS:
        if k in metadata:
            out[k] = metadata[k]
    # Full tool output lives in the session event log; stream frames only
    # carry the bounded preview so WS payloads stay small.
    if "output_preview" in metadata and "output" in out:
        out["output"] = metadata["output_preview"]
        if len(metadata["output_preview"]) < len(metadata["output"] or ""):
            out["output_cut"] = True
    return out


def is_shown(creature: Any) -> bool:
    """Whether a client shows the conversation of ``creature`` now."""
    return creature.agent.output_router.has_secondary(StreamOutput)


class StreamOutput(OutputModule):
    """Queue source-tagged websocket frames as a secondary agent output.

    When supplied, the live agent provides turn and branch identifiers for every
    frame. Those identifiers keep regeneration and edit-rerun streams attached to
    their originating branch even if the viewer switches branches mid-turn.
    ``still_waits`` says of a frame that it has not left the queue: a text that waits
    there takes up the words that follow it.
    """

    # A person at this output can answer questions.
    supports_interactive: bool = True

    def __init__(
        self,
        source: str,
        queue: asyncio.Queue,
        *,
        agent: Any | None = None,
        own_inputs: set[str] | None = None,
        still_waits: Callable[[dict], bool] | None = None,
    ):
        self._src = source
        self._q = queue
        # Pending ids of inputs this client sent and was already shown.
        self._own_inputs = own_inputs if own_inputs is not None else set()
        self._n = 0
        self._agent = agent
        self._client_renderers: dict[str, int] = {}
        self._still_waits = still_waits
        # The text frame this output put last, unless another frame came behind it.
        self._last_text: dict | None = None

    @property
    def source(self) -> str:
        """The name this client's frames carry for the creature."""
        return self._src

    @source.setter
    def source(self, name: str) -> None:
        self._src = name

    def ui_renderers(self) -> dict[str, int]:
        """Renderers the attached client announced in its ``client_hello``."""
        return dict(self._client_renderers)

    def set_client_renderers(self, renderers: Any) -> None:
        """Replace the client's renderer map and let the router re-aggregate."""
        clean: dict[str, int] = {}
        if isinstance(renderers, dict):
            for renderer, version in list(renderers.items())[:MAX_CLIENT_RENDERERS]:
                if (
                    isinstance(renderer, str)
                    and renderer
                    and isinstance(version, int)
                    and not isinstance(version, bool)
                    and version >= 1
                ):
                    clean[renderer] = version
        self._client_renderers = clean
        router = getattr(self, "_router", None)
        if router is not None and hasattr(router, "refresh_renderers"):
            router.refresh_renderers()

    async def on_widget(self, event: OutputEvent) -> None:
        """Forward widget-family events as client frames."""
        match event.type:
            case "widget":
                msg: dict = {
                    "type": "widget",
                    "event_id": event.id,
                    "surface": event.surface,
                    "interactive": bool(event.interactive),
                    "payload": dict(event.payload),
                }
                if event.update_target is not None:
                    msg["update_target"] = event.update_target
                if event.timeout_s is not None:
                    msg["timeout_s"] = event.timeout_s
                self._put(msg)
            case "widget_close":
                self.on_widget_close(event)
            case "widget_state":
                self._put(
                    {
                        "type": "widget_state",
                        "event_id": event.update_target,
                        "state": dict(event.payload.get("state") or {}),
                    }
                )
            case "inline_ui_state":
                self._put({"type": "inline_ui_state", **dict(event.payload)})
            case "pearl_version":
                # The page's data stays in the session; clients read it by version.
                record = {k: v for k, v in event.payload.items() if k != "data"}
                self._put({"type": "pearl_version", **record})

    def on_widget_close(self, event: OutputEvent) -> None:
        """Send ``widget_close``, with the reason a legacy interaction ended."""
        msg: dict = {"type": "widget_close", "event_id": event.update_target}
        if event.payload:
            msg["payload"] = dict(event.payload)
        self._put(msg)

    def _current_turn_branch(
        self, kind: str = "", job_id: str = ""
    ) -> tuple[int | None, int | None]:
        """Return the positive turn and branch to file a frame under, if any."""
        ti, bi, _ = output_turn(self._agent, kind, job_id)
        if isinstance(ti, int) and ti > 0 and isinstance(bi, int) and bi > 0:
            return ti, bi
        return None, None

    def _way_here(self) -> dict[str, Any]:
        """The version of each earlier turn that the running one goes on from."""
        _, _, path = output_turn(self._agent)
        return {"parent_branch_path": [list(pair) for pair in path or ()]}

    def _turn_starts(self) -> dict[str, Any]:
        """The frame that says a turn begins, and on which versions."""
        work = work_of(self._agent)
        return {"type": "processing_start", **self._way_here(), **work}

    def _put_text(self, text: str) -> None:
        """Send ``text``, in the frame before it when that can take it up."""
        frame = self._last_text
        if frame is not None and self._takes_up(frame):
            frame["content"] += text
            self._stamp_position(frame)
            return
        frame = {"type": "text", "content": text}
        self._put(frame)
        self._last_text = frame

    def _takes_up(self, frame: dict) -> bool:
        """Whether the waiting ``frame`` may be written on.

        It is of the same turn and branch, and nobody read the history meanwhile: a
        reader has all of a frame up to its position, or nothing of it.
        """
        if self._still_waits is None or not self._still_waits(frame):
            return False
        here = (self._src, *self._current_turn_branch())
        if (frame["source"], frame.get("turn_index"), frame.get("branch_id")) != here:
            return False
        output = getattr(self._agent, "_session_output", None)
        read = getattr(output, "read_position", None)
        return read is None or frame.get("log_position", inf) > read

    def _put(self, msg: dict) -> None:
        self._last_text = None
        msg["source"] = self._src
        msg["ts"] = time.time()
        # Explicit frame metadata wins; otherwise snapshot the live branch so delayed
        # rendering cannot attach output to the branch currently being viewed.
        activity, ti, bi = msg.get("activity_type") or "", None, None
        # Whether the creature works is said of itself, not of a version of a turn.
        if msg["type"] != WORK_FRAME and is_of_a_turn(activity, msg.get("note")):
            ti, bi = self._current_turn_branch(activity, msg.get("job_id") or "")
        if ti is not None and "turn_index" not in msg:
            msg["turn_index"] = ti
        if bi is not None and "branch_id" not in msg:
            msg["branch_id"] = bi
        if msg.get("type") not in TRANSIENT_FRAMES:
            self._stamp_position(msg)
        self._q.put_nowait(msg)

    def _stamp_position(self, msg: dict) -> None:
        """Number a frame like the session log, so a viewer can join the two."""
        output = getattr(self._agent, "_session_output", None)
        position = getattr(output, "position", None)
        if isinstance(position, int):
            msg["log_position"] = position

    def put_open_text(self) -> None:
        """Send the text streamed before this viewer attached.

        History holds a text segment only once it ends, so a viewer attaching
        mid-segment would otherwise see the reply from the middle. The frame says
        that it restates chunks, for a viewer that comes back and shows some of them.
        """
        output = getattr(self._agent, "_session_output", None)
        read = getattr(output, "open_text", None)
        text = read() if callable(read) else ""
        if not text:
            return
        frame = {"type": "text", "content": text, "source": self._src}
        frame["restated"] = True
        frame["ts"] = time.time()
        ti, bi = self._current_turn_branch()
        if ti is not None:
            frame["turn_index"] = ti
        if bi is not None:
            frame["branch_id"] = bi
        self._stamp_position(frame)
        self._q.put_nowait(frame)

    def put_open_draft(self) -> None:
        """Send what a tool call has written before this viewer attached."""
        router = getattr(self._agent, "output_router", None)
        report = getattr(router, "open_draft", None)
        if isinstance(report, dict):
            draft = {**report["draft"], "whole": True}
            self._put({"type": "tool_args_progress", **report, "draft": draft})

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def flush(self) -> None:
        pass

    async def write(self, text: str) -> None:
        self._put_text(text)

    async def write_stream(self, chunk: str) -> None:
        if chunk:
            self._put_text(chunk)

    async def on_processing_start(self) -> None:
        self._put(self._turn_starts())

    def on_work(self, told: dict[str, Any]) -> None:
        self._put({"type": WORK_FRAME, **told})

    async def on_processing_end(self) -> None:
        frame = {"type": "processing_end", **work_of(self._agent)}
        # A turn that ended only to wait for deliverable background jobs is not
        # a completion for attention purposes; tell the client so it does not
        # raise a user-attention edge. Mirrors the agent-private reads in
        # ``_current_turn_branch``.
        if getattr(self._agent, "_turn_dispatched_bg", None):
            frame["awaiting_background"] = True
        self._put(frame)

    def on_activity(self, activity_type: str, detail: str) -> None:
        name, info = _parse_detail(detail)
        frame_id = f"{activity_type}_{self._n}"
        self._put(
            {
                "type": "activity",
                "activity_type": activity_type,
                "name": name,
                "detail": info,
                "id": frame_id,
            }
        )
        self._emit_typed_mirror(activity_type, name, info, frame_id, metadata=None)
        self._n += 1

    def on_assistant_image(
        self,
        url: str,
        *,
        detail: str = "auto",
        source_type: str | None = None,
        source_name: str | None = None,
        revised_prompt: str | None = None,
    ) -> None:
        msg: dict = {"type": "image", "url": url, "detail": detail}
        meta: dict = {}
        if source_type is not None:
            meta["source_type"] = source_type
        if source_name is not None:
            meta["source_name"] = source_name
        if revised_prompt is not None:
            meta["revised_prompt"] = revised_prompt
        if meta:
            msg["meta"] = meta
        self._put(msg)
        self._n += 1

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict
    ) -> None:
        if activity_type == OUTAGE_ACTIVITY:
            self._put({"type": OUTAGE_ACTIVITY, "outage": metadata["outage"]})
            return
        if activity_type == SILENCE_ACTIVITY:
            self._put({"type": SILENCE_ACTIVITY, "silence": metadata["silence"]})
            return
        if activity_type == OUTPUT_WAITS_ACTIVITY:
            self._put({"type": activity_type, "outputs": metadata["outputs"]})
            return
        name, info = _parse_detail(detail)
        if activity_type.startswith("subagent_"):
            name = metadata.get("subagent") or name
        frame_id = f"{activity_type}_{self._n}"
        msg: dict = {
            "type": "activity",
            "activity_type": activity_type,
            "name": name,
            "detail": info,
            "id": frame_id,
        }
        if metadata:
            msg.update(_stream_metadata(activity_type, metadata))
        self._put(msg)
        self._emit_typed_mirror(activity_type, name, info, frame_id, metadata)
        self._n += 1

    def _emit_typed_mirror(
        self,
        activity_type: str,
        name: str,
        detail: str,
        frame_id: str,
        metadata: dict | None,
    ) -> None:
        """Mirror tool and sub-agent lifecycle activities with a raw type.

        The frontend requires the wrapped ``type="activity"`` contract, while
        programmatic consumers dispatch on raw ``tool_*`` and ``subagent_*`` types.
        Mirroring only lifecycle events preserves both contracts without duplicating
        high-volume text or processing frames.
        """
        if not (
            activity_type.startswith("tool_") or activity_type.startswith("subagent_")
        ):
            return
        mirror: dict = {
            "type": activity_type,
            "activity_type": activity_type,
            "name": name,
            "detail": detail,
            "id": frame_id,
        }
        if metadata:
            mirror.update(_stream_metadata(activity_type, metadata))
        self._put(mirror)

    async def emit(self, event: OutputEvent) -> None:
        """Convert a native output event without changing websocket compatibility.

        Legacy activity keys, metadata filtering, and ID sequencing remain stable.
        UI kinds arrive through ``on_widget`` as widget frames.
        """
        match event.type:
            case "assistant_round_start" | "assistant_message":
                pass
            case "model_recovery":
                self._put({"type": "model_recovery", **event.payload})
            case "tool_args_progress":
                self._put({"type": "tool_args_progress", **event.payload})
            case "workspace_moved":
                self._put({"type": "workspace_moved", **event.payload})
            case "text":
                content = event.content
                if isinstance(content, str) and content:
                    self._put_text(content)
            case "processing_start":
                frame = self._turn_starts()
                if event.payload.get("request_id") is not None:
                    frame["request_id"] = event.payload["request_id"]
                self._put(frame)
            case "processing_end":
                # Same annotated frame as the hook path; a direct emit must
                # not bypass the awaiting_background flag.
                await self.on_processing_end()
            case "user_input":
                pending_id = event.payload.get("pending_id")
                if pending_id in self._own_inputs:
                    self._own_inputs.discard(pending_id)
                elif event.payload.get("request_id") or pending_id:
                    self._put(
                        {
                            "type": "user_input",
                            "content": event.content,
                            **self._way_here(),
                            **event.payload,
                        }
                    )
            case "assistant_image":
                payload = event.payload
                self.on_assistant_image(
                    payload["url"],
                    detail=payload.get("detail", "auto"),
                    source_type=payload.get("source_type"),
                    source_name=payload.get("source_name"),
                    revised_prompt=payload.get("revised_prompt"),
                )
            case "resume_batch":
                pass
            case _:
                detail = event.content if isinstance(event.content, str) else ""
                metadata = event.payload or {}
                if metadata:
                    self.on_activity_with_metadata(event.type, detail, metadata)
                else:
                    self.on_activity(event.type, detail)

    def on_supersede(self, event_id: str) -> None:
        """Notify the client that an interactive event no longer accepts replies."""
        self._put({"type": "ui_supersede", "event_id": event_id})


_STREAM_METADATA_KEYS = (
    "args",
    "job_id",
    "tools_used",
    "result",
    "output",
    "turns",
    "duration",
    "task",
    "trigger_id",
    "event_type",
    # The page a message came from, and the message's name.
    "page",
    # Why a Gem woke up.
    "why",
    # A line about the session's own file.
    "note",
    "drive_id",
    "drive_kind",
    "delivery_reason",
    "delivery_id",
    "objective",
    "channel",
    "sender",
    "message_id",
    # The message a channel message answers.
    "reply_to",
    "quote",
    # The channel messages a turn answered in the creature's own chat.
    "answered",
    "content",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "cached_tokens",
    *COST_FIELDS,
    # Running per-creature totals and context fill (token_usage, compaction, clear).
    "totals",
    "context_tokens",
    "round",
    "summary",
    "messages_compacted",
    "notes_chars",
    "failed_model",
    # What made KT compact by itself in an idle time.
    "because",
    # Why a compaction came to nothing.
    "reason",
    "session_id",
    "llm_name",
    "model",
    "agent_name",
    "max_context",
    "context_window",
    "compact_threshold",
    "context_limit",
    "context_length",
    # What the model gets of the files of a message.
    "given",
    "error_type",
    # What a command answered, whole, and when it was given.
    "command",
    "answer",
    "answer_id",
    "shown",
    "given_at",
    "stopped",
    "stop_parts",
    "error",
    "messages_cleared",
    "waiting_for",
    "waiting_for_tool",
    "waiting_for_about",
    "waiting_for_window",
    "works_in",
    "works_in_users",
    "background",
    "subagent",
    # What a side conversation (`/btw`) is and what can be done with it.
    "title",
    "status",
    "started_at",
    "ended_at",
    "way_on",
    "tool",
    "call",
    # The id the model gave to a call inside a sub-agent, by which its words are found.
    "tool_call_id",
    "interrupted",
    # Who stopped a turn.
    "stopped_by",
    # Output-wiring frames need endpoint and source-event context for visualization.
    "from",
    "to",
    "with_content",
    "cross_node",
    "content_preview",
    "source_event_type",
    "source_turn_index",
    "turn_index",
    "branch_id",
    "pending_id",
    "waiting",
    "request_id",
    "final_state",
    # File-mutating tools may include a preview for immediate canvas rendering.
    "canvas_preview",
    # What is kept of a screen that a turn worked at.
    "screen",
    # The place a creature works at, and its line.
    "works_at",
    # The background results that a turn begins with.
    "labels",
    "label",
    # The message that opens the next turn by itself, of a turn stopped for it.
    "goes_alone",
    "job_name",
    # The name under which a package draws a trigger that fired.
    "ui_name",
    # The lines a tool changed in a file.
    "change",
    # When the model's service answers again, for a turn that it ended.
    "returns_at",
    # What the model's service said no to, for a turn that it ended.
    "refusal",
    # Bounded, tool-selected metadata such as generated artifact references.
    "tool_metadata",
    # Ordered assistant reasoning segments from the final LLM turn.
    "reasoning_content",
    "reasoning_summary",
    "reasoning_details",
    "reasoning",
    "_kt_assistant_segments",
)
# Fields for the session log and for what listens in this process.
_KEPT_HERE = (
    "_kt_tool_call_extra",
    "action",
    "after_web",
    "agent",
    "audience",
    "blocked",
    "by",
    "cache_creation_input_tokens",
    "cache_hit_ratio",
    "cache_read",
    "cache_read_input_tokens",
    "cache_write",
    "cache_write_tokens",
    "context_used",
    "cancelled",
    "change_id",
    "count",
    "creature_ended",
    "data",
    "detail",
    "duration_ms",
    "edited_by",
    "exit_code",
    "final_length",
    "harness_builtin",
    "hook",
    "inherited_message_count",
    "input_tokens",
    "jobs",
    "key",
    "kind",
    "limit_reached",
    "logged",
    "name",
    "original_preview",
    "output_tokens",
    "output_preview",
    "owed",
    "passing",
    "plugin",
    "reasoning_tokens",
    "response_outcome",
    "run",
    "secret",
    "side_turn",
    "size_bytes",
    "source",
    "success",
    "text",
    "title_at_turn",
    "title_source",
    "tool_call_arguments",
    "tool_name",
    "trigger_channel",
    "trigger_sender",
    "wait_ms",
    "where",
)
_KNOWN_FIELDS = frozenset(_STREAM_METADATA_KEYS + _KEPT_HERE)
# The activities and fields the log has named.
_told_left_out: set[tuple[str, str]] = set()
