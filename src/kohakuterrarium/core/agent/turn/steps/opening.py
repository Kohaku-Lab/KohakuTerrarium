"""The beginning of a turn: what is recorded and shown of it, and its first messages."""

from contextlib import AbstractContextManager, nullcontext
from typing import Any

from kohakuterrarium.core.agent.turn.crossed import tell_crossed
from kohakuterrarium.core.agent.turn.inbound import inbound_metadata
from kohakuterrarium.core.agent.turn.intake import is_fresh_user_input
from kohakuterrarium.core.agent.turn.later import is_later, takes_later_along
from kohakuterrarium.core.agent.turn.mid_turn import to_serializable_content
from kohakuterrarium.core.agent.turn.steps.running import RunningTurn
from kohakuterrarium.core.controller.command_answers import CommandAnswers
from kohakuterrarium.core.events import EventType, TriggerEvent, message_source
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.core.incoming.pending import pending_id_of
from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.core.incoming.ways import way_said
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.loop.host import Heard, Written
from kohakuterrarium.core.recovery.missing_folder import tell_folder_gone
from kohakuterrarium.llm.message import content_parts_to_dicts
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.session.history.raw import append_user_event_pair
from kohakuterrarium.skills.hints import inject_skill_path_hint
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.work_clock import Scope
from kohakuterrarium.utils.wording.carried import fault_text

logger = get_logger(__name__)


class AgentOpeningMixin:
    """Open a turn for the events that it begins with."""

    running_turn: RunningTurn | None

    def _open_turn(self, run: list[EventEnvelope]) -> RunningTurn:
        """Begin the turn of ``run``, and forget the one before.

        A stop from now on is a stop of this turn. What a stopped turn has put into the
        conversation already comes behind the others.
        """
        run = sorted(run, key=lambda env: env.told)
        waits = Scope(self._turn_waits)
        turn = self.running_turn = RunningTurn(run, self.outage.tries(), waits)
        turn.stopping = run[0].stopped
        self.turn_over = False
        self.controller.answer = None
        self._clear_rerun_execution_error(turn.primary)
        self._last_turn_text = []
        self._turn_stopped = ""
        self._turn_held = False
        self._turn_worked = False
        # The output wires wait only for jobs that this turn starts.
        self._turn_dispatched_bg = set()
        # Framework commands at the end of the last message, waiting to be read.
        self._command_answers = CommandAnswers()
        self.trigger_manager.set_context_all(turn.primary.context)
        if self._termination_checker:
            self._termination_checker.record_activity()
        # What the requests of the turn use, told as one when it ends.
        self._turn_usage_accum.pop("reasoning_tokens", None)
        for kind in self._turn_usage_accum:
            self._turn_usage_accum[kind] = 0
        for env in run:
            self._attach_capture(turn, env.capture)
        if turn.is_open:
            self.reads_later.turn_began()
        self._startup_output.begin_turn(run)
        return turn

    async def write_messages(self, heard: Heard) -> Written:
        """The messages by which the model reads what the turn has taken in.

        When something breaks on the way, the events are kept in the conversation all
        the same, and the turn ends as failed.
        """
        if heard.opening and self.running_turn is None:
            self._open_turn(heard.events)
        turn = self.running_turn
        also: list[EventEnvelope] = []
        try:
            with turn.waits.inside(), self._keeping_apart():
                if heard.opening:
                    messages = await self._write_opening(turn, heard, also)
                else:
                    messages = await self._write_joined(turn, heard, also)
        except Exception as exc:
            logger.error("A turn broke", exc_info=True)
            turn.broke, turn.failure = exc, self._tell_fault(exc)
            turn.publishes = False
            events = [env.event for env in (*heard.events, *also)]
            messages = self.controller.messages_of(events) if events else []
        for env in (*heard.events, *also):
            env.told = True
        self.trigger_manager.taken([env.event for env in (*heard.events, *also)])
        return Written(messages, also)

    def _keeping_apart(self) -> AbstractContextManager:
        """What the session notes of messages that are being written is not taken for
        something the conversation has."""
        output = self._session_output
        return output.writing_messages() if output is not None else nullcontext()

    async def _write_opening(
        self, turn: RunningTurn, heard: Heard, also: list[EventEnvelope]
    ) -> list[Any]:
        events = [env.event for env in turn.run if not env.told]
        begun = len(events)
        await self._keep_waiting_given()
        if turn.is_shared:
            events += self._join_late(also)
        elif takes_later_along(turn.run[0]):
            events += self._join_late(also, only_later=True)
        await self._begin_batch(events)
        while turn.is_shared:
            await self._keep_waiting_given()
            if not (late := self._join_late(also)):
                break
            events += late
            await self._show_claimed(late)
        self._open_requests(events, begun, heard.cut)
        messages = await self._messages_that_open(events)
        await self.output_router.emit(
            OutputEvent(
                type="processing_start",
                payload={"request_id": self._branch_request_id},
            )
        )
        if turn.primary.type.startswith("drive_"):
            self._notify_drive_turn(turn.primary)
        return messages

    async def _messages_that_open(self, events: list[TriggerEvent]) -> list[Any]:
        """One combined message, with the branch it is written on, so that a later
        compaction can attribute its text."""
        self._bind_deferred_model()
        await self._renew_model_access()
        self.controller.model_fault = None
        self._note_turn_events(events)
        return self.controller.messages_of(events, self._message_origin(events))

    def _join_late(
        self, also: list[EventEnvelope], *, only_later: bool = False
    ) -> list[TriggerEvent]:
        """Have what waits now join the turn whose messages are written; its events."""
        late = self._claim(self._event_inbox.envelopes())
        if only_later:
            late = [env for env in late if env.aside and is_later(env.event)]
        self._join_claimed(late)
        for env in late:
            env.taken = True
        also += late
        return [env.event for env in late]

    def _tell_fault(self, exc: Exception) -> str:
        """Show ``exc`` as what broke the turn; its text for those who wait."""
        error_type, error = type(exc).__name__, fault_text(exc)
        self.output_router.notify_activity(
            "processing_error",
            f"[{error_type}] {error}",
            metadata={"error_type": error_type, "error": error},
        )
        return f"{error_type}: {error}"

    async def _begin_batch(self, events: list) -> None:
        """Pre-turn side effects for the whole batch: primary branch /
        session / output / plugin bookkeeping, folded-event injected
        records, and ONE combined background-delivery banner."""
        primary = events[0]
        tell_crossed(self, events)
        is_rerun = bool(primary.context.get("rerun")) if primary.context else False
        is_edited = bool(primary.context.get("edited")) if primary.context else False
        is_pure_rerun = is_rerun and not is_edited

        # A fresh (non-rerun) user_input introduces a NEW user turn — advance
        # even when it is FOLDED behind a non-user primary (e.g. a background
        # completion claimed in the same batch), so the folded message is
        # stamped under the new (turn_index, branch_id), not the previous
        # turn's stale ids. A rerun primary keeps its pre-incremented branch.
        # The first fresh user_input opens the turn even when folded behind a
        # non-user primary, so the branch tree records the turn it advanced to.
        opener = (
            None
            if is_rerun
            else next((e for e in events if is_fresh_user_input(e)), None)
        )
        if opener is not None:
            self._advance_turn_for_user_input()
            if self.session_store is not None:
                try:
                    await self._record_primary_user_input(opener)
                except Exception as exc:
                    # The creature answers all the same, and the user hears of it.
                    logger.warning(
                        "User input not recorded", error=str(exc), exc_info=True
                    )
                    if self._session_output is not None:
                        self._session_output.not_saved(exc)
            await tell_folder_gone(self)

        if (
            primary.type == "user_input"
            and self.output_router is not None
            and not is_pure_rerun
        ):
            content = to_serializable_content(primary.content)
            payload = {"turn_index": self._turn_index, "branch_id": self._branch_id}
            if pending_id := pending_id_of(primary):
                payload["pending_id"] = pending_id
            if request_id := primary.context.get("request_id"):
                payload["request_id"] = request_id
            if way := way_said(primary):
                payload["way"] = way
            await self.output_router.emit(
                OutputEvent(type="user_input", content=content, payload=payload)
            )

        if self.plugins is not None:
            await self.plugins.notify("on_event", event=primary)
        if primary.type == "user_input" or any(
            is_fresh_user_input(event) for event in events
        ):
            inject_skill_path_hint(self)

        await self._show_claimed(events, primary=primary, opener=opener)

    def _advance_turn_for_user_input(self) -> None:
        """Bump turn_index + allocate a collision-safe branch_id for a fresh
        user turn (was inline in ``_process_event``)."""
        if self._session_output is not None:
            self._session_output.turn_passes()
        if self._turn_index > 0 and self._branch_id > 0:
            self._parent_branch_path = list(self._parent_branch_path)
            self._parent_branch_path.append((self._turn_index, self._branch_id))
        self._turn_index += 1
        helper = getattr(self, "_max_branch_id_for_turn", None)
        existing_max = helper(self._turn_index) if helper else 0
        self._branch_id = existing_max + 1 if existing_max > 0 else 1

    async def _record_primary_user_input(self, event) -> None:
        """Append the ``user_input`` + ``user_message`` session events for a
        fresh (non-rerun) user turn."""
        content = (
            content_parts_to_dicts(event.content)
            if hasattr(event, "is_multimodal") and event.is_multimodal()
            else (event.content or "")
        )
        ppath = [tuple(p) for p in self._parent_branch_path]
        payload = {"content": content}
        pending_id = pending_id_of(event)
        if pending_id:
            payload["pending_id"] = pending_id
        if source := message_source(event):
            payload["source"] = source
        if way := way_said(event):
            payload["way"] = way
        await self.session_store.run(
            append_user_event_pair,
            self.session_store,
            self.config.name,
            dict(payload),
            self._turn_index,
            self._branch_id,
            ppath,
        )

    def _emit_batch_background_banner(self, events: list) -> None:
        """Emit ONE ``background_result`` activity for every background
        completion in the batch — ``delivered: a, b, c`` instead of one
        banner per completion. Carries per-event metadata in ``jobs`` and
        keeps singular ``label`` / ``job_id`` for un-updated renderers."""
        jobs: list[dict] = []
        labels: list[str] = []
        kinds: set[str] = set()
        for evt in events:
            if evt.type != EventType.TOOL_COMPLETE:
                continue
            job_id = getattr(evt, "job_id", "") or ""
            if not job_id:
                continue
            kind = "subagent" if job_id.startswith("agent_") else "tool"
            _, label = make_job_label(job_id)
            jobs.append({"job_id": job_id, "kind": kind, "label": label})
            labels.append(label)
            kinds.add(kind)
        if not jobs:
            return
        turn_index, branch_id, _ = output_turn(self)
        kind = next(iter(kinds)) if len(kinds) == 1 else "mixed"
        noun = "result" if len(labels) == 1 else "results"
        self.output_router.notify_activity(
            "background_result",
            f"background {noun} delivered: " + ", ".join(labels),
            metadata={
                "labels": labels,
                "jobs": jobs,
                "kind": kind,
                "count": len(labels),
                "label": labels[0] if len(labels) == 1 else ", ".join(labels),
                "job_id": jobs[0]["job_id"],
                "turn_index": turn_index,
                "branch_id": branch_id,
            },
        )

    def _notify_drive_turn(self, event) -> None:
        """Mark a turn that a Drive delivery started, for every output surface."""
        ctx = event.context or {}
        projected = ctx.get("drive") if isinstance(ctx.get("drive"), dict) else {}
        drive_id = str(ctx.get("drive_id") or "")
        kind = str(ctx.get("drive_kind") or projected.get("kind") or "drive")
        reason = str(ctx.get("delivery_reason") or event.type.removeprefix("drive_"))
        objective = str(projected.get("objective") or "")
        detail = f"[drive] {kind} {drive_id} ({reason})"
        if objective:
            detail += f": {objective[:240]}"
        self.output_router.notify_activity(
            "drive_turn",
            detail,
            metadata={
                "drive_id": drive_id,
                "drive_kind": kind,
                "delivery_reason": reason,
                "delivery_id": str(ctx.get("delivery_id") or ""),
                "objective": objective,
                "event_type": event.type,
                "turn_index": self._turn_index,
                "branch_id": self._branch_id,
            },
        )

    def _message_origin(self, events: list) -> dict[str, Any]:
        """Branch provenance for the user message this batch produces.

        A batch that mixes real user input with job results merges both into
        one message without naming the jobs, so nothing proves which turns it
        came from and it is marked unknown. A pure feedback round does name
        them (``job_ids``), which is resolvable downstream.
        """
        turn_index, branch_id, _ = output_turn(self)
        if not isinstance(turn_index, int) or not isinstance(branch_id, int):
            return {}
        kinds = {event.type == EventType.TOOL_COMPLETE for event in events}
        return {
            "turn_index": turn_index,
            "branch_id": branch_id,
            "origin_known": len(kinds) < 2,
            **inbound_metadata(events),
        }

    def _clear_rerun_execution_error(self, event) -> None:
        """Drop a prior accepted-rerun error once a new rerun starts executing."""
        if event.context.get("rerun"):
            self._branch_execution_error = None

    def _record_rerun_execution_error(self, event, exc: BaseException) -> None:
        """Bind an accepted rerun's failure to the request that opened the branch."""
        if not event.context.get("rerun"):
            return
        self._branch_execution_error = (
            event.context.get("request_id"),
            str(exc),
        )


__all__ = ["AgentOpeningMixin"]
