"""Mid-turn fold-in of events re-claimed from the event inbox.

Fold queued input and background events into an agent's active turn.

Events are folded only after in-flight tool results arrive, preserving native
``tool_calls`` and ``role=tool`` pairing. User-facing entries retain distinct
session records, while background completions share a delivery banner.
"""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.agent.turn.inbound import (
    inbound_metadata,
    is_inbound,
    record_inbound,
)
from kohakuterrarium.core.agent.turn.requests import (
    INPUT_TYPES,
    attach_request_slips,
)
from kohakuterrarium.core.agent.turn.waiting import COMPLETION_TYPES
from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.controller.context import (
    event_slips,
    format_events_for_context,
    split_results,
    tool_feedback_metadata,
)
from kohakuterrarium.core.conversation.slips import slips_metadata
from kohakuterrarium.core.event_inbox import EventEnvelope, TurnOutcome
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.pending_input import pending_id_of
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.llm.message import content_parts_to_dicts, join_user_contents
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _to_serializable_content(content: Any) -> Any:
    """Convert a user_input content payload into a JSON-serializable
    form for the WS sink + SQLite event store.

    ``normalize_content_parts`` (called by ``create_user_input_event``)
    turns list-of-dict WS input into typed ``[TextPart, ImagePart, ...]``
    dataclass instances. Those are fine for in-memory conversation /
    LLM consumption but break ``ws.send_json`` (TypeError) and msgpack
    serialization. Strings pass through; lists of ContentPart get
    routed through ``content_parts_to_dicts``; anything else (already
    a list of dicts, a plain string, etc.) passes through unchanged.
    """
    if content is None or isinstance(content, str):
        return content
    if isinstance(content, list):
        return content_parts_to_dicts(content)
    return content


class AgentMidTurnMixin:
    """Drain and fold queued events into an active agent turn."""

    @property
    def has_pending_mid_turn_inputs(self) -> bool:
        """Whether any event is queued on the inbox awaiting a turn.

        This public probe keeps fairness checks independent of the private
        inbox representation."""
        return bool(self._event_inbox)

    def holds_event_type(self, prefix: str) -> bool:
        """Whether the running turn or the inbox holds an event type starting with ``prefix``."""
        active = getattr(self, "_active_event_run", None) or []
        if any(env.event.type.startswith(prefix) for env in active):
            return True
        return self._event_inbox.has_event(lambda ev: ev.type.startswith(prefix))

    def edit_pending(self, pending_id: str, content: Any) -> bool:
        """Rewrite a queued message before its envelope is claimed.

        Returns ``False`` if the consumer has already claimed it.
        """
        return self._event_inbox.edit(pending_id, content)

    def cancel_pending(self, pending_id: str) -> bool:
        """Drop a queued message, returning ``False`` if already claimed."""
        return self._drop_queued(lambda event: pending_id_of(event) == pending_id)

    def withdraw_queued(self, correlation_id: str) -> bool:
        """Drop a queued event by its correlation id; ``False`` once a turn has it."""
        return self._drop_queued(
            lambda event: (event.context or {}).get("correlation_id") == correlation_id
        )

    def _drop_queued(self, pred: Callable[[TriggerEvent], bool]) -> bool:
        """Drop the queued events matching ``pred`` and tell who waits for them."""
        removed = self._event_inbox.remove_where(pred)
        if not removed:
            return False
        for envelope in removed:
            fut = envelope.future
            if fut is not None and not fut.done():
                fut.set_result(TurnOutcome(status="rejected", was_primary=False))
            self._close_reply_capture(envelope.capture)
        return True

    def _claim_foldable(self) -> list[EventEnvelope]:
        """Claim every queued event the running turn may take now.

        Nothing joins the startup turn or a turn an edit is about to discard;
        what arrived after a workspace move was asked for belongs to the new
        workspace and waits for it, and what waited before a rerun was asked for
        is answered after the rerun.
        """
        if (
            not getattr(self, "_active_turn_open", True)
            or getattr(self, "_consumer_hold", None) is not None
        ):
            return []
        workspace = getattr(self, "workspace", None)
        since = getattr(workspace, "move_requested_at", None)
        return self._event_inbox.drain_foldable(
            queued_before=since, after=getattr(self, "_rerun_number", 0)
        )

    def _join_claimed(self, claimed: list[EventEnvelope]) -> None:
        """Make claimed envelopes part of the running turn."""
        active_run = getattr(self, "_active_event_run", None)
        if active_run is not None:
            active_run.extend(claimed)
        active_captures = getattr(self, "_active_event_captures", None)
        if active_captures is not None:
            for envelope in claimed:
                capture = envelope.capture
                if capture is None:
                    continue
                if isinstance(capture, ReplyCapture):
                    self._attach_claimed_capture(capture)
                elif capture not in active_captures:
                    active_captures.append(capture)
                    self.output_router.add_secondary(capture)
        # A completion in this turn needs no follow-up turn of its own, so its
        # output wiring is not deferred any longer.
        owed = getattr(self, "_turn_dispatched_bg", None)
        if owed is not None:
            for envelope in claimed:
                if envelope.event.type in COMPLETION_TYPES:
                    owed.discard(envelope.event.job_id or "")

    async def _drain_mid_turn_pending_inputs(self, controller: Controller) -> int:
        """Take every waiting event into the running turn; return how many.

        Events that arrive while others are being recorded are taken too.
        """
        active_run = getattr(self, "_active_event_run", None)
        working = active_run is None or self._answered_events < len(active_run)
        folded = 0
        while claimed := self._claim_foldable():
            self._join_claimed(claimed)
            joined = await self._fold_claimed(controller, claimed, working=working)
            folded += joined
            # What comes next joins messages that are not answered yet.
            working = working or joined > 0
        return folded

    async def _fold_claimed(
        self, controller: Controller, claimed: list[EventEnvelope], *, working: bool
    ) -> int:
        """Append ``claimed`` to the conversation and show each event.

        The results of finished jobs are one message, what others said the next.
        """
        drained: list[TriggerEvent] = [env.event for env in claimed]
        pairs = [(evt, self._resolve_injected_content(evt)) for evt in drained]
        contents = {id(evt): content or "" for evt, content in pairs}
        # Empty events cannot form a meaningful user message.
        pairs = [(evt, c) for evt, c in pairs if c is not None and c != ""]
        if not pairs:
            await self._show_claimed(drained, record_inputs=False, contents=contents)
            return 0
        self._note_turn_events([evt for evt, _ in pairs])

        joining = [evt for evt, _ in pairs]
        recorded = [evt for evt in joining if evt.type in INPUT_TYPES]
        slips = attach_request_slips(joining, recorded, working=working)
        results, others = split_results(joining)
        try:
            if results:
                self._append_results(controller, results, contents)
            if others:
                combined, starts = join_user_contents([contents[id(e)] for e in others])
                controller.conversation.append(
                    "user",
                    combined,
                    metadata={
                        "origin_known": False,
                        **inbound_metadata(others),
                        **slips_metadata(event_slips(others, starts)),
                    },
                )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(
                "Mid-turn input injection failed", error=str(exc), exc_info=True
            )
            return 0

        kept = {id(evt) for evt, _ in pairs}
        await self._show_claimed(
            [evt for evt in drained if evt.type not in INPUT_TYPES or id(evt) in kept],
            contents=contents,
        )
        for slip in slips:
            self._record_slip(slip)
        logger.info(
            "Drained %d mid-turn folded event(s)",
            len(drained),
            turn_index=self._turn_index,
        )
        return len(drained)

    def _append_results(
        self,
        controller: Controller,
        results: list[TriggerEvent],
        contents: dict[int, Any],
    ) -> None:
        """Append the results of background jobs, and name the jobs that still run."""
        combined = join_user_contents([contents[id(evt)] for evt in results])[0]
        # A single completion arriving while siblings still run reads
        # as "the others failed" without explicit status.
        hint = self._background_status_hint()
        if hint and isinstance(combined, str):
            combined = f"{combined}\n\n{hint}"
        elif hint:
            combined = [*combined, {"type": "text", "text": f"\n\n{hint}"}]
        controller.conversation.append(
            "user",
            combined,
            metadata={
                "origin_known": False,
                "delivered": True,
                **tool_feedback_metadata(results),
            },
        )

    async def _show_claimed(
        self,
        events: list[TriggerEvent],
        *,
        primary: TriggerEvent | None = None,
        opener: TriggerEvent | None = None,
        record_inputs: bool = True,
        contents: dict[int, Any] | None = None,
    ) -> None:
        """Record and show each event a turn has taken, in the order they arrived.

        An input gets its record and its own frame, a message from elsewhere one
        record that holds its text and its notice, and all completions share one
        banner at the place of the first. ``primary`` was already shown as the
        turn's input; ``opener`` is the input recorded as the start of the turn.
        ``contents`` maps ``id(event)`` to the text the model reads, if made.
        """
        self._publish_waiting()
        banner_shown = False
        for evt in events:
            if evt.type in COMPLETION_TYPES:
                if not banner_shown:
                    self._emit_batch_background_banner(events)
                banner_shown = True
                continue
            shown = dict(evt.notice.metadata) if evt.notice is not None else {}
            if evt.type not in INPUT_TYPES and is_inbound(evt):
                if await record_inbound(self, evt, (contents or {}).get(id(evt))):
                    shown["logged"] = True
            if evt.notice is not None:
                self.output_router.notify_activity(
                    evt.notice.activity, evt.notice.detail, metadata=shown
                )
            if record_inputs and evt.type in INPUT_TYPES and evt is not primary:
                await self._record_folded_user_event(evt, opens_turn=evt is opener)

    def _resolve_injected_content(self, evt: TriggerEvent) -> Any:
        """Extract the injectable content string / parts list from a
        buffered TriggerEvent. Non-user types get the same bracketed
        prefixes ``Controller._format_events_for_context`` would give
        them, so a drained event reads identically to one that started
        its own turn."""
        if evt.type == "user_input":
            return evt.content
        if evt.type == "tool_complete":
            formatted = format_events_for_context([evt])
            if isinstance(formatted, list):
                return content_parts_to_dicts(formatted)
            return formatted
        if evt.type == "subagent_output":
            prefix = f"[Sub-agent {evt.job_id} output]"
            if isinstance(evt.content, list):
                return [{"type": "text", "text": prefix}] + [
                    p
                    for p in content_parts_to_dicts(evt.content)
                    if isinstance(p, dict)
                ]
            return f"{prefix}\n{evt.get_text_content()}"
        # Fall-back chain — prompt_override → content → a bracketed
        # label keyed on whatever id the event carried.
        if evt.prompt_override:
            if isinstance(evt.content, list):
                formatted = format_events_for_context([evt])
                if isinstance(formatted, list):
                    return content_parts_to_dicts(formatted)
                return formatted
            return evt.prompt_override
        if evt.content:
            return evt.content
        trigger_id = evt.context.get("trigger_id", "?") if evt.context else "?"
        if evt.type == "trigger":
            return f"[trigger fired: {trigger_id}]"
        return f"[{evt.type} event: {trigger_id}]"

    def _background_status_hint(self) -> str:
        """Status line for still-running background jobs plus a
        don't-duplicate / don't-assume-failed hint; "" when idle."""
        jobs: list[Any] = []
        executor = getattr(self, "executor", None)
        if executor is not None and hasattr(executor, "get_running_jobs"):
            jobs.extend(executor.get_running_jobs())
        manager = getattr(self, "subagent_manager", None)
        if manager is not None and hasattr(manager, "get_running_jobs"):
            jobs.extend(manager.get_running_jobs())
        seen: set[str] = set()
        names: list[str] = []
        for status in jobs:
            job_id = getattr(status, "job_id", None)
            if not job_id or job_id in seen:
                continue
            seen.add(job_id)
            label = getattr(status, "type_name", "") or job_id
            names.append(f"{label} ({job_id})")
        if not names:
            return ""
        return (
            "[background status] Still running: "
            + ", ".join(names)
            + ". Their results arrive automatically in later turns — do "
            "NOT restart or duplicate them, and do NOT treat them as "
            "failed."
        )

    async def _record_injected_input_event(
        self, content: Any, *, pending_id: str | None = None, source: str = ""
    ) -> None:
        """Append a ``user_input_injected`` event at the current
        ``(turn_index, branch_id)``. Distinct from ``user_input`` so
        the FE replay's ``(turn, branch)`` dedupe doesn't drop it —
        mid-turn injections share ids with the turn-starter and would
        otherwise collide."""
        store = getattr(self, "session_store", None)
        if store is None:
            return
        try:
            payload = {"content": content}
            if pending_id:
                payload["pending_id"] = pending_id
            if source:
                payload["source"] = source
            await store.run(
                store.append_event,
                self.config.name,
                "user_input_injected",
                payload,
                turn_index=self._turn_index,
                branch_id=self._branch_id,
                parent_branch_path=[
                    tuple(p) for p in getattr(self, "_parent_branch_path", [])
                ],
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(
                "Mid-turn input session record failed",
                error=str(exc),
                exc_info=True,
            )
