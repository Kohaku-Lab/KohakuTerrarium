"""Activity-event payload builders for :class:`SessionOutput`.

Each handler translates one routed activity into its durable event payload
and hands it to :meth:`SessionOutput._record`. Pure dispatch + shaping —
all persistence goes through the host class's write-behind queue.
"""

from typing import Any

from kohakuterrarium.core.channel import quoted
from kohakuterrarium.core.conversation.file_note import (
    FILE_NOTE,
    SAVED_AGAIN,
    is_of_a_turn,
)
from kohakuterrarium.core.jobs.label import canonical_tool_name, make_job_label
from kohakuterrarium.core.memory.compaction import NOTES_CHARS
from kohakuterrarium.core.memory.model import CHANGED_EVENT
from kohakuterrarium.llm.cost import add_cost, cost_fields
from kohakuterrarium.llm.message import ASSISTANT_STATE_KEYS
from kohakuterrarium.session.history.told import OWED
from kohakuterrarium.modules.output.router.turn import (
    OUTAGE_ACTIVITY,
    OUTPUT_WAITS_ACTIVITY,
    SILENCE_ACTIVITY,
    fails_turn,
    is_of_service,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How a record names the model that was asked.
_MODEL = ("llm_name", "model")
# What it made, too: the size of its pictures or its video.
_MADE = (*_MODEL, "size")


class SessionActivityMixin:
    """Translate routed activity events into persisted session events."""

    # String targets keep activity dispatch declarative at class scope.
    _ACTIVITY_HANDLERS: dict[str, str] = {
        "trigger_fired": "_handle_trigger_fired",
        "tool_start": "_handle_tool_start",
        "tool_done": "_handle_tool_done",
        "tool_error": "_handle_tool_error",
        "subagent_start": "_handle_subagent_start",
        "subagent_done": "_handle_subagent_done",
        "subagent_error": "_handle_subagent_error",
        "subagent_token_update": "_handle_subagent_token_update",
        "token_usage": "_handle_token_usage",
        "compact_start": "_handle_compact_start",
        "compact_complete": "_handle_compact_complete",
        "compact_skipped": "_handle_compact_skipped",
        "background_result": "_handle_background_result",
        "processing_complete": "_handle_processing_complete",
        "processing_error": "_handle_processing_error",
        "context_cleared": "_handle_context_cleared",
        "tool_wait": "_handle_tool_wait",
        "turn_token_usage": "_handle_turn_token_usage",
        "plugin_hook_timing": "_handle_plugin_hook_timing",
        "session_info": "_handle_session_info",
        "cache_stats": "_handle_cache_stats",
        "assistant_reasoning": "_handle_assistant_reasoning",
        "scratchpad_write": "_handle_scratchpad_write",
        FILE_NOTE: "_handle_file_note",
        # Suppress duplicate activity rows for what the agent persists itself.
        "user_input_injected": "_handle_already_recorded",
        CHANGED_EVENT: "_handle_already_recorded",
        # Shown while it lasts; ``tool_wait`` keeps how long it took.
        "tool_waiting": "_skip_activity",
        "tool_window": "_skip_activity",
        "event_queue": "_skip_activity",
        OUTAGE_ACTIVITY: "_skip_activity",
        SILENCE_ACTIVITY: "_skip_activity",
        OUTPUT_WAITS_ACTIVITY: "_skip_activity",
        SAVED_AGAIN: "_skip_activity",
    }

    def _record_activity(
        self, activity_type: str, name: str, detail: str, metadata: dict
    ) -> None:
        if metadata.get("logged"):
            # Its record in the log holds this notice.
            return
        handler_name = self._ACTIVITY_HANDLERS.get(activity_type)
        if handler_name:
            getattr(self, handler_name)(name, detail, metadata)
        elif activity_type.startswith("subagent_tool_"):
            self._handle_subagent_tool(activity_type, name, detail, metadata)
        else:
            self._record(
                f"activity:{activity_type}",
                {"name": name, "detail": detail, **metadata},
            )

    def _handle_file_note(self, name: str, detail: str, metadata: dict) -> None:
        if not metadata.get("recorded"):
            note = metadata["note"]
            self._record(FILE_NOTE, note, in_turn=is_of_a_turn(FILE_NOTE, note))

    def _skip_activity(self, name: str, detail: str, metadata: dict) -> None:
        """An activity that is only for whoever watches now."""

    def _handle_assistant_reasoning(
        self, name: str, detail: str, metadata: dict
    ) -> None:
        payload = {}
        for key in ASSISTANT_STATE_KEYS:
            value = metadata.get(key)
            if value not in (None, "", [], {}):
                payload[key] = value
        if payload:
            self._record("assistant_reasoning", payload)

    def _handle_trigger_fired(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "trigger_fired",
            {
                "trigger_id": metadata.get("trigger_id", ""),
                "channel": metadata.get("channel", ""),
                "sender": metadata.get("sender", ""),
                "content": metadata.get("content", ""),
                **quoted(metadata),
            },
        )

    def _handle_tool_start(self, name: str, detail: str, metadata: dict) -> None:
        data = {
            "name": metadata.get("tool_name") or canonical_tool_name(name),
            "call_id": metadata.get("job_id", ""),
            "args": metadata.get("args", {}),
        }
        if metadata.get("background"):
            data["background"] = True
        if metadata.get("tool_call_id"):
            data["tool_call_id"] = metadata["tool_call_id"]
            data["tool_call_arguments"] = metadata.get("tool_call_arguments")
        self._record(
            "tool_call",
            data,
        )

    def _handle_tool_done(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "tool_result",
            {
                "name": _tool_name(name, metadata),
                "call_id": metadata.get("job_id", ""),
                "output": metadata.get("result", metadata.get("output", detail)),
                "exit_code": metadata.get("exit_code", 0),
                **_drawn_with(metadata),
                **_owed(metadata),
            },
        )

    def _handle_tool_error(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "tool_result",
            {
                "name": _tool_name(name, metadata),
                "call_id": metadata.get("job_id", ""),
                "output": metadata.get("result", metadata.get("output", detail)),
                "exit_code": metadata.get("exit_code", 1),
                "error": metadata.get("error", detail),
                "interrupted": bool(metadata.get("interrupted", False)),
                "cancelled": bool(metadata.get("cancelled", False)),
                "final_state": metadata.get("final_state", "error"),
                **_drawn_with(metadata),
                **_owed(metadata),
            },
        )

    def _handle_subagent_start(self, name: str, detail: str, metadata: dict) -> None:
        name = _subagent_name(name, metadata)
        task = metadata.get("task", detail)
        job_id = metadata.get("job_id", "")
        if job_id:
            # Completion may need the task to synthesize missing child history.
            self._subagent_tasks[job_id] = {
                "name": name,
                "task": task,
                "llm_name": metadata.get("llm_name", ""),
                "model": metadata.get("model", ""),
            }
        self._record(
            "subagent_call",
            {
                "name": name,
                "task": task,
                "job_id": job_id,
                "background": bool(metadata.get("background", False)),
                "llm_name": metadata.get("llm_name", ""),
                "model": metadata.get("model", ""),
                **(
                    {"tool_call_id": metadata["tool_call_id"]}
                    if metadata.get("tool_call_id")
                    else {}
                ),
            },
        )

    def _handle_subagent_done(self, name: str, detail: str, metadata: dict) -> None:
        job_id = metadata.get("job_id", "")
        task_record = self._subagent_tasks.get(job_id) or {}
        name = _subagent_name(name, metadata)
        output_text = metadata.get("result", detail)
        self._record(
            "subagent_result",
            {
                "name": name,
                "job_id": job_id,
                "output": output_text,
                "tools_used": metadata.get("tools_used", []),
                "turns": metadata.get("turns", 0),
                "duration": metadata.get("duration", 0),
                "llm_name": metadata.get("llm_name", "")
                or task_record.get("llm_name", ""),
                "model": metadata.get("model", "") or task_record.get("model", ""),
                **_token_metadata(metadata),
                **_owed(metadata),
            },
        )
        # Preserve history for child runs outside SubAgentManager.
        self._persist_subagent_conversation(
            name, job_id, output_text, success=True, metadata=metadata
        )

    def _handle_subagent_token_update(
        self, name: str, detail: str, metadata: dict
    ) -> None:
        self._record(
            "subagent_token_usage",
            {
                "name": _subagent_name(name, metadata),
                "job_id": metadata.get("job_id", ""),
                **{key: metadata[key] for key in _MADE if metadata.get(key)},
                **_token_metadata(metadata),
            },
        )

    def _handle_subagent_error(self, name: str, detail: str, metadata: dict) -> None:
        job_id = metadata.get("job_id", "")
        task_record = self._subagent_tasks.get(job_id) or {}
        name = _subagent_name(name, metadata)
        output_text = metadata.get("result", detail)
        self._record(
            "subagent_result",
            {
                "name": name,
                "job_id": job_id,
                "output": output_text,
                "error": metadata.get("error", detail),
                "success": False,
                "interrupted": bool(metadata.get("interrupted", False)),
                "cancelled": bool(metadata.get("cancelled", False)),
                "final_state": metadata.get("final_state", "error"),
                "tools_used": metadata.get("tools_used", []),
                "turns": metadata.get("turns", 0),
                "duration": metadata.get("duration", 0),
                "llm_name": metadata.get("llm_name", "")
                or task_record.get("llm_name", ""),
                "model": metadata.get("model", "") or task_record.get("model", ""),
                **_token_metadata(metadata),
                **_owed(metadata),
            },
        )
        self._persist_subagent_conversation(
            name, job_id, output_text, success=False, metadata=metadata
        )

    def _persist_subagent_conversation(
        self,
        name: str,
        job_id: str,
        output_text: str,
        *,
        success: bool,
        metadata: dict,
    ) -> None:
        """Persist a minimal conversation when no full child history exists.

        Managed sub-agents already store their complete conversation; this path
        preserves tool-like child runs that bypass that persistence. The
        find-then-write runs as one queued unit so it observes previously
        submitted writes and stays atomic with them.
        """
        task_record = self._subagent_tasks.pop(job_id, None)
        self._submit_store_write(
            self._write_subagent_conversation,
            name,
            job_id,
            output_text,
            success=success,
            metadata=metadata,
            task_record=task_record,
        )

    def _write_subagent_conversation(
        self,
        name: str,
        job_id: str,
        output_text: str,
        *,
        success: bool,
        metadata: dict,
        task_record: dict | None,
    ) -> None:
        task_text = task_record.get("task", "") if task_record is not None else ""
        try:
            find_run = getattr(self._store, "find_subagent_run", None)
            if (
                callable(find_run)
                and find_run(job_id, parent=self._agent_name) is not None
            ):
                return
            run = self._store.next_subagent_run(self._agent_name, name)
            convo = [
                {"role": "user", "content": task_text},
                {"role": "assistant", "content": output_text or ""},
            ]
            self._store.save_subagent(
                parent=self._agent_name,
                name=name,
                run=run,
                meta={
                    "job_id": job_id,
                    "task": task_text,
                    "turns": metadata.get("turns", 0),
                    "tools_used": metadata.get("tools_used", []),
                    "success": success,
                    "duration": metadata.get("duration", 0),
                    "llm_name": metadata.get("llm_name", "")
                    or (task_record or {}).get("llm_name", ""),
                    "model": metadata.get("model", "")
                    or (task_record or {}).get("model", ""),
                    "output_preview": (output_text or "")[:500],
                    "source": "session_output",
                },
                messages=convo,
            )
        except Exception as e:
            logger.warning(
                "Failed to persist sub-agent conversation via SessionOutput",
                error=str(e),
                exc_info=True,
            )

    def _handle_token_usage(self, name: str, detail: str, metadata: dict) -> None:
        self._ensure_token_totals_restored()
        prompt = metadata.get("prompt_tokens", 0)
        completion = metadata.get("completion_tokens", 0)
        cached = metadata.get("cached_tokens", 0)
        context = metadata.get("context_tokens", prompt)
        self._add_to_totals(metadata)
        self._record(
            "token_usage",
            _with_reasoning_tokens(
                {
                    "prompt_tokens": prompt,
                    "completion_tokens": completion,
                    "total_tokens": metadata.get("total_tokens", 0),
                    "cached_tokens": cached,
                    **({"context_tokens": context} if context != prompt else {}),
                    **cost_fields(metadata),
                },
                metadata,
            ),
        )
        self._persist_token_totals(context)

    def _add_to_totals(self, metadata: dict) -> None:
        """Take over the running totals of a frame, or add its tokens to our own."""
        totals = metadata.get("totals")
        if getattr(self, "_derive_totals", False) and isinstance(totals, dict):
            self._total_input_tokens = int(totals.get("prompt", 0) or 0)
            self._total_output_tokens = int(totals.get("completion", 0) or 0)
            self._total_cached_tokens = int(totals.get("cached", 0) or 0)
            self._total_cost = cost_fields(totals)
        else:
            self._total_input_tokens += metadata.get("prompt_tokens", 0)
            self._total_output_tokens += metadata.get("completion_tokens", 0)
            self._total_cached_tokens += metadata.get("cached_tokens", 0)
            add_cost(self._total_cost, metadata)

    def _persist_token_totals(self, last_prompt: int) -> None:
        """Write this namespace's cumulative token slot.

        Namespacing keeps attached agents from colliding with hosts.
        """
        self._submit_store_write(
            self._store.save_state,
            self._event_key_prefix,
            token_usage={
                "total_input_tokens": self._total_input_tokens,
                "total_output_tokens": self._total_output_tokens,
                "total_cached_tokens": self._total_cached_tokens,
                "last_prompt_tokens": last_prompt,
                **self._total_cost,
            },
        )

    def _persist_context_fill(self, metadata: dict) -> None:
        """Persist the context fill an event reports (compaction / clear zero it)."""
        if "context_tokens" not in metadata:
            return
        self._ensure_token_totals_restored()
        if "prompt_tokens" in metadata:
            self._add_to_totals(metadata)
        self._persist_token_totals(int(metadata.get("context_tokens") or 0))

    def _handle_compact_start(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "compact_start",
            {"round": metadata.get("round", 0), **_why_compacted(metadata)},
        )

    def _handle_compact_complete(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "compact_complete",
            {
                "round": metadata.get("round", 0),
                "summary": metadata.get("summary", ""),
                "messages_compacted": metadata.get("messages_compacted", 0),
                "replaced_from_event_id": metadata.get("replaced_from_event_id"),
                "replaced_to_event_id": metadata.get("replaced_to_event_id"),
                "compact_path": metadata.get("compact_path"),
                "compact_source_path": metadata.get("compact_source_path"),
                "compact_result_event_ids": metadata.get(
                    "compact_result_event_ids", []
                ),
                "turn_index": metadata.get("turn_index"),
                "branch_id": metadata.get("branch_id"),
                "parent_branch_path": metadata.get("parent_branch_path"),
                NOTES_CHARS: metadata.get(NOTES_CHARS, 0),
                **_why_compacted(metadata),
                **_written_by(metadata),
            },
        )
        self._persist_context_fill(metadata)

    def _handle_compact_skipped(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "compact_skipped",
            {
                "round": metadata.get("round", 0),
                "reason": metadata.get("reason", ""),
                **_why_compacted(metadata),
                **_written_by(metadata),
            },
        )
        self._persist_context_fill(metadata)

    def _handle_background_result(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "background_result",
            {
                "job_id": metadata.get("job_id", ""),
                "kind": metadata.get("kind", "tool"),
                "label": metadata.get("label", ""),
                "labels": list(metadata.get("labels") or ()),
            },
        )

    def _handle_subagent_tool(
        self, activity_type: str, name: str, detail: str, metadata: dict
    ) -> None:
        self._record(
            "subagent_tool",
            {
                "subagent": metadata.get("subagent", name),
                "tool_name": metadata.get("tool", ""),
                "activity": activity_type.replace("subagent_", ""),
                "detail": metadata.get("detail", detail),
                "job_id": metadata.get("job_id", ""),
                "call": metadata.get("call", ""),
                **(
                    {"tool_call_id": metadata["tool_call_id"]}
                    if metadata.get("tool_call_id")
                    else {}
                ),
                **_change_of(metadata),
            },
        )

    def _handle_context_cleared(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "context_cleared",
            {"messages_cleared": metadata.get("messages_cleared", 0)},
        )
        self._persist_context_fill(metadata)

    def _handle_processing_error(self, name: str, detail: str, metadata: dict) -> None:
        if fails_turn("processing_error", metadata):
            self._run.turn_failed(is_of_service(metadata))
        self._record(
            "processing_error",
            {
                "error_type": metadata.get("error_type", "Error"),
                "error": metadata.get("error", detail),
                **({"stopped": True} if metadata.get("stopped") else {}),
                **(
                    {"returns_at": metadata["returns_at"]}
                    if metadata.get("returns_at")
                    else {}
                ),
                **(
                    {"refusal": metadata["refusal"]}
                    if isinstance(metadata.get("refusal"), dict)
                    else {}
                ),
                **(
                    {"stop_parts": metadata["stop_parts"]}
                    if isinstance(metadata.get("stop_parts"), dict)
                    else {}
                ),
                **(
                    {"response_outcome": metadata["response_outcome"]}
                    if isinstance(metadata.get("response_outcome"), dict)
                    else {}
                ),
            },
        )

    def _handle_processing_complete(
        self, name: str, detail: str, metadata: dict
    ) -> None:
        self._record(
            "processing_complete",
            {
                "trigger_channel": metadata.get("trigger_channel", ""),
                "trigger_sender": metadata.get("trigger_sender", ""),
                "output_preview": metadata.get("output_preview", ""),
                "answered": metadata.get("answered") or [],
            },
        )

    def _handle_tool_wait(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "tool_wait",
            {
                "tool": metadata.get("tool", name),
                "wait_ms": metadata.get("wait_ms", 0),
                "reason": metadata.get("reason", "call_order"),
            },
        )

    def _handle_turn_token_usage(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "turn_token_usage",
            _with_reasoning_tokens(
                {
                    "turn_index": metadata.get("turn_index", 0),
                    "prompt_tokens": metadata.get("prompt_tokens", 0),
                    "completion_tokens": metadata.get("completion_tokens", 0),
                    "cached_tokens": metadata.get("cached_tokens", 0),
                    "total_tokens": metadata.get("total_tokens", 0),
                    **cost_fields(metadata),
                },
                metadata,
            ),
        )
        # Persist the derived rollup at the source to avoid repeated event scans.
        turn_index = metadata.get("turn_index", 0)
        if self._store and isinstance(turn_index, int) and turn_index > 0:
            self._submit_store_write(
                self._store.save_turn_rollup,
                self._event_key_prefix,
                turn_index,
                {
                    "started_at": metadata.get("started_at"),
                    "ended_at": metadata.get("ended_at"),
                    "tokens_in": int(metadata.get("prompt_tokens") or 0),
                    "tokens_out": int(metadata.get("completion_tokens") or 0),
                    "tokens_cached": int(metadata.get("cached_tokens") or 0),
                    **cost_fields(metadata),
                },
            )

    def _handle_plugin_hook_timing(
        self, name: str, detail: str, metadata: dict
    ) -> None:
        """Record a call that blocked; the others are summed up for their turn."""
        hook, plugin = metadata.get("hook", name), metadata.get("plugin", "")
        duration_ms = metadata.get("duration_ms", 0)
        if not metadata.get("blocked"):
            turn_index, branch_id = self._current_turn_branch()
            self._hook_times.add(
                turn_index,
                branch_id,
                self._current_parent_path(),
                plugin=plugin,
                hook=hook,
                duration_ms=duration_ms,
            )
            return
        self._record(
            "plugin_hook_timing",
            {
                "hook": hook,
                "plugin": plugin,
                "duration_ms": duration_ms,
                "blocked": True,
            },
        )

    def _handle_session_info(self, name: str, detail: str, metadata: dict) -> None:
        """Published when a creature has started, so its start hooks come first."""
        self._write_hook_times()
        self._record(
            "activity:session_info", {"name": name, "detail": detail, **metadata}
        )

    def _write_hook_times(
        self, *, but: tuple[int | None, int | None] | None = None
    ) -> None:
        for data, *stamp in self._hook_times.take(but=but):
            self._append_event_at("plugin_hook_timing", data, *stamp)

    def _handle_cache_stats(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "cache_stats",
            {
                "agent": metadata.get("agent", self._agent_name),
                "cache_write": metadata.get("cache_write", 0),
                "cache_read": metadata.get("cache_read", 0),
                "cache_hit_ratio": metadata.get("cache_hit_ratio", 0.0),
            },
        )

    def _handle_scratchpad_write(self, name: str, detail: str, metadata: dict) -> None:
        self._record(
            "scratchpad_write",
            {
                "agent": metadata.get("agent", self._agent_name),
                "key": metadata.get("key", name),
                "action": metadata.get("action", "set"),
                "size_bytes": metadata.get("size_bytes", 0),
            },
        )

    def _handle_already_recorded(self, name: str, detail: str, metadata: dict) -> None:
        # The agent already wrote the canonical event with branch attribution.
        return


def _subagent_name(fallback: str, metadata: dict) -> str:
    raw = metadata.get("subagent") or metadata.get("subagent_name")
    if isinstance(raw, str) and raw:
        return raw
    job_id = str(metadata.get("job_id") or "")
    if fallback == "agent" and job_id.startswith("agent_"):
        body = job_id[len("agent_") :]
        if "_" in body:
            return body.rsplit("_", 1)[0]
    return fallback


def _with_reasoning_tokens(data: dict, metadata: dict) -> dict:
    """Return ``data`` plus ``reasoning_tokens`` when the metadata reports it."""
    if metadata.get("reasoning_tokens") is not None:
        data["reasoning_tokens"] = metadata["reasoning_tokens"]
    return data


def _token_metadata(metadata: dict) -> dict[str, Any]:
    prompt = metadata.get("prompt_tokens")
    completion = metadata.get("completion_tokens")
    total = metadata.get("total_tokens")
    cached = metadata.get("cached_tokens")
    if prompt is None:
        prompt = metadata.get("tokens_in", 0)
    if completion is None:
        completion = metadata.get("tokens_out", 0)
    if cached is None:
        cached = metadata.get("tokens_cached", 0)
    if total is None:
        try:
            total = int(prompt or 0) + int(completion or 0)
        except (TypeError, ValueError):
            total = 0
    return {
        "total_tokens": total or 0,
        "prompt_tokens": prompt or 0,
        "completion_tokens": completion or 0,
        "cached_tokens": cached or 0,
        **cost_fields(metadata),
    }


def _change_of(metadata: dict) -> dict[str, Any]:
    """The lines a tool changed in a file, when it changed some."""
    change = metadata.get("change")
    return {"change": change} if isinstance(change, dict) else {}


def _owed(metadata: dict) -> dict[str, bool]:
    return {OWED: True} if metadata.get(OWED) else {}


def _drawn_with(metadata: dict) -> dict[str, Any]:
    """What a page draws a finished call with, so that a reload reads no file again."""
    kept = _change_of(metadata)
    if metadata.get("canvas_preview"):
        kept["canvas_preview"] = metadata["canvas_preview"]
    if isinstance(metadata.get("tool_metadata"), dict):
        kept["tool_metadata"] = dict(metadata["tool_metadata"])
    return kept


def _why_compacted(metadata: dict) -> dict[str, str]:
    """Why a compaction began, and why one that nobody asked for came to nothing."""
    return {name: metadata[name] for name in ("because", "error") if metadata.get(name)}


def _written_by(metadata: dict) -> dict[str, Any]:
    """Which model wrote the summary of a compaction, and what it used."""
    names = (*_MODEL, "failed_model")
    said = {name: metadata[name] for name in names if metadata.get(name)}
    return said | (_token_metadata(metadata) if "prompt_tokens" in metadata else {})


def _tool_name(label: str, metadata: dict) -> str:
    """Resolve canonical identity from structured activity or legacy labels."""
    return metadata.get("tool_name") or (
        make_job_label(metadata["job_id"])[0]
        if "_" in metadata.get("job_id", "")
        else canonical_tool_name(label)
    )


def _parse_detail(detail: str) -> tuple[str, str]:
    """Extract [name] prefix from detail string.

    Handles nested brackets by finding ``] `` (closing bracket + space).
    """
    try:
        if detail.startswith("["):
            # The delimiter preserves nested brackets inside the label.
            end = detail.index("] ", 1)
            return detail[1:end], detail[end + 2 :]
    except ValueError:
        # A bare bracketed label has no detail suffix.
        try:
            if detail.startswith("[") and detail.endswith("]"):
                return detail[1:-1], ""
        except ValueError:
            pass
    return "unknown", detail
