"""Persist routed agent output and activity events to a session store.

Event appends are dispatched to the store's single-worker affinity thread in
submit order. :meth:`SessionOutput.drain` waits for queued writes to complete;
turn snapshots and recovery-slot clearing explicitly flush the native cache.
Readers that use the store's affinity thread observe earlier submitted writes.
The synchronous hooks keep their signatures for producers that cannot await.
"""

import asyncio
import itertools
import threading
import time
from concurrent.futures import Future
from contextlib import nullcontext
from functools import partial
from typing import Any, Callable

import kohakuterrarium.session.store.records.channel_activity as channel_activity
import kohakuterrarium.session.store.records.limit_told as limit_told
import kohakuterrarium.session.unread_mail as unread_mail
from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.llm.cost import cost_fields
from kohakuterrarium.core.conversation.file_note import CUT_OFF, FILE_NOTE
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.output.activity import (
    SessionActivityMixin,
    _parse_detail,
    _subagent_name as _subagent_name,  # noqa: F401
    _token_metadata as _token_metadata,  # noqa: F401
)
from kohakuterrarium.session.output.assistant import AssistantOutputMixin
from kohakuterrarium.session.output.boundary import BoundaryMixin
from kohakuterrarium.session.output.hook_times import HookTimes
from kohakuterrarium.session.output.memory import SessionMemoryMixin
from kohakuterrarium.session.output.saving import SavingWatchMixin
from kohakuterrarium.session.output.widgets import SessionWidgetsMixin
from kohakuterrarium.session.run_state import RunTracker, is_frozen, note_cut_off
from kohakuterrarium.session.store.events.digest import job_of
from kohakuterrarium.session.store.records.resume_point import stage_point
from kohakuterrarium.session.store.records.conversation.snapshot import compact_state
from kohakuterrarium.session.output.text_buffer import (
    OpenTextSegment,
    last_persisted_turn_branch,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.modules.output.base import OutputModule
from kohakuterrarium.modules.output.event import OutputEvent

logger = get_logger(__name__)

# Shared by every session output and started from the clock, so the numbers of a
# replacement output or a restarted process keep going upwards.
_POSITIONS = itertools.count(time.time_ns() // 1000)


def _written_soon(
    store: Any, write: Callable[..., Any], *args: Any, **kwargs: Any
) -> Any:
    with getattr(store, "soon", nullcontext)():
        return write(*args, **kwargs)


class SessionOutput(
    AssistantOutputMixin,
    SessionActivityMixin,
    SessionMemoryMixin,
    SessionWidgetsMixin,
    SavingWatchMixin,
    BoundaryMixin,
    OutputModule,
):
    """Output module that records events to a SessionStore.

    Streamed text is coalesced into one durable segment and flushed at the
    next non-text boundary. Interrupted segments retain their original turn.
    Activity is recorded immediately when enabled, and each processing cycle
    saves the conversation snapshot and agent state.
    """

    # A record of the questions, not a place to answer them.
    supports_interactive: bool = False

    def __init__(
        self,
        agent_name: str,
        store: Any,
        agent: Any,
        *,
        capture_activity: bool = True,
        event_key_prefix: str | None = None,
    ):
        self._agent_name = agent_name
        self._store = store
        self._agent = agent
        self._capture_activity = capture_activity
        # Attached agents require a host-scoped namespace to avoid collisions.
        self._event_key_prefix = event_key_prefix or agent_name
        # Durable buffering preserves partial text across process interruption.
        # Sequence numbers restart for each assistant response.
        self._open_text = OpenTextSegment(
            store, self._event_key_prefix, submit=self._submit_store_write
        )
        self._recovered_open_text: bool = False
        self._chunk_seq: int = 0
        self._hook_times = HookTimes()
        # Number of the latest routed output handled here; see ``live_tail``.
        self.position: int = 0
        # The position up to which ``live_tail`` told last.
        self.read_position: int = 0
        # Ids of display-only widgets whose updates and close are not recorded.
        self._unrecorded_widgets: dict[str, None] = {}
        self._widget_places: dict[str, tuple[int | None, int | None]] = {}
        # Retain tasks for child runs that lack SubAgentManager persistence.
        self._subagent_tasks: dict[str, dict] = {}
        # Secondary outputs may skip ``start``, so totals restore lazily before use.
        self._token_totals_restored: bool = False
        self._total_input_tokens: int = 0
        self._total_output_tokens: int = 0
        self._total_cached_tokens: int = 0
        self._total_cost: dict[str, float] = {}
        # The agent's own namespace persists the agent's running totals carried
        # on ``token_usage`` frames; attached namespaces count their own.
        self._derive_totals: bool = event_key_prefix is None
        # Event writes queued on the store's affinity thread, drained at
        # turn boundaries. Populated before recovery so the constructor can
        # queue without an event loop.
        self._pending_writes: list[Future] = []
        self._scratchpad_lock = threading.Lock()
        self._scratchpad_latest: dict[str, str] | None = None
        self._scratchpad_pending = False
        self._scratchpad_scheduled = False
        self._checkpoint_turn_ok = True
        self._run = RunTracker(store, self._event_key_prefix, self._submit_store_write)
        self._init_saving_watch()
        self._init_boundary()
        # Recover immediately so read-only resumes expose interrupted text.
        self._recover_open_text()
        self._mark_cut_off_turn()
        self._close_questions_left_open()

    def _current_turn_branch(
        self, kind: str = "", job_id: str = ""
    ) -> tuple[int | None, int | None]:
        """Return the positive turn and branch to file an event under, if any."""
        ti, bi, _ = output_turn(self._agent, kind, job_id)
        if isinstance(ti, int) and ti > 0 and isinstance(bi, int) and bi > 0:
            return ti, bi
        return None, None

    def _current_parent_path(
        self, kind: str = "", job_id: str = ""
    ) -> list[tuple[int, int]] | None:
        """Return a mutable snapshot of the matching branch lineage, if any."""
        _, _, path = output_turn(self._agent, kind, job_id)
        if not isinstance(path, list):
            return None
        return [tuple(p) for p in path]

    def _record(self, event_type: str, data: dict, *, in_turn: bool = True) -> Future:
        """Record a non-text event, closing the open text segment first.

        A routed non-text event defines a segment boundary, so buffered text
        must be persisted first to preserve event order. Without ``in_turn``
        the event belongs to no turn.
        """
        self.position = next(_POSITIONS)
        if event_type == "processing_start":
            self._checkpoint_turn_ok = True
        elif event_type in {"processing_error", "activity:interrupt"}:
            self._checkpoint_turn_ok = False
        self._recover_open_text()
        self._flush_text_segment()
        if in_turn:
            return self._append_event(event_type, data)
        return self._append_event_at(event_type, data, None, None, None)

    def _append_event(self, event_type: str, data: dict) -> Future:
        """Append one event under this sink's configured namespace."""
        job_id = job_of(data)
        ti, bi = self._current_turn_branch(event_type, job_id)
        return self._append_event_at(
            event_type, data, ti, bi, self._current_parent_path(event_type, job_id)
        )

    def _append_event_at(
        self,
        event_type: str,
        data: dict,
        turn_index: int | None,
        branch_id: int | None,
        parent_branch_path: list[tuple[int, int]] | None,
    ) -> Future:
        """Queue one event with explicit turn/branch/path stamps.

        Writes go to the store's affinity thread in submit order and are
        awaited at the next :meth:`drain`; stores without an affinity
        executor fall back to an inline append.
        """
        self._run.touch()
        return self._submit_store_write(
            self._store.append_event,
            self._event_key_prefix,
            event_type,
            data,
            turn_index=turn_index,
            branch_id=branch_id,
            parent_branch_path=parent_branch_path,
        )

    def _submit_store_write(
        self, fn: Callable[..., Any], /, *args: Any, **kwargs: Any
    ) -> Future:
        """Queue a store write and expose its outcome to dependent writes.

        Submission order matches call order. What is written may wait for the rows
        that follow, except the events that are committed when they are appended.
        Stores without an affinity executor run inline; failures retain the
        standard record warning.
        """
        write = partial(_written_soon, self._store, fn)
        try:
            submit = getattr(self._store, "submit", None)
            if callable(submit):
                future = submit(write, *args, **kwargs)
                self._pending_writes.append(future)
                return future
            result = write(*args, **kwargs)
        except Exception as e:
            self._checkpoint_turn_ok = False
            self._store._resume_candidate = None
            logger.warning("Session record failed", error=str(e), exc_info=True)
            self.not_saved(e)
            future = Future()
            future.set_exception(e)
            return future
        future = Future()
        future.set_result(result)
        return future

    async def drain(self) -> None:
        """Wait for every queued write to reach the store.

        Turn boundaries await this before reading or snapshotting so the
        persisted view includes everything dispatched during the turn.
        Failures surface here with the same warning the inline path used.

        Cancellation-safe: the in-flight write is shielded so it completes
        on its own, and writes not yet started are put back at the head of
        the queue for the next drain — a cancelled turn must not silently
        drop events it already emitted.
        """
        pending, self._pending_writes = self._pending_writes, []
        for idx, fut in enumerate(pending):
            try:
                await asyncio.shield(asyncio.wrap_future(fut))
            except asyncio.CancelledError:
                self._pending_writes[:0] = [f for f in pending[idx:] if not f.done()]
                raise
            except Exception as e:
                self._checkpoint_turn_ok = False
                self._store._resume_candidate = None
                logger.warning("Session record failed", error=str(e), exc_info=True)
                self.not_saved(e)

    def _ensure_token_totals_restored(self) -> None:
        """Seed cumulative totals from the persisted slot, exactly once.

        Counters are namespace-scoped and restored before accumulation so a
        resumed run extends rather than replaces prior totals.
        """
        if self._token_totals_restored:
            return
        self._token_totals_restored = True
        try:
            usage = self._store.state.get(f"{self._event_key_prefix}:token_usage")
            if isinstance(usage, dict):
                self._total_input_tokens = usage.get("total_input_tokens", 0)
                self._total_output_tokens = usage.get("total_output_tokens", 0)
                self._total_cached_tokens = usage.get("total_cached_tokens", 0)
                self._total_cost = cost_fields(usage)
        except (KeyError, TypeError):
            pass

    def mark_paused(self, paused: bool) -> None:
        """The agent takes no turns, or takes them again."""
        self._run.paused(paused)

    def mark_first_task(self, known: dict[str, Any]) -> None:
        """What the agent owes the creature that spawned it."""
        self._run.first_task(known)

    def keep_channel_activity(self, activity: dict[str, Any]) -> None:
        """Hold in which of its last turns the agent wrote in a channel."""
        self._submit_store_write(
            channel_activity.keep, self._store, self._event_key_prefix, activity
        )

    def keep_limit_told(self, told: tuple[Any, ...]) -> None:
        """Hold of which limit the user was told last."""
        self._submit_store_write(
            limit_told.keep, self._store, self._event_key_prefix, told
        )

    def keep_mail(self, waiting: list[dict[str, Any]]) -> None:
        """Hold what others sent and waits for a turn in the session."""
        self._submit_store_write(
            unread_mail.keep, self._store, self._event_key_prefix, waiting
        )

    def mark_running(self) -> None:
        """The agent was started: a stopped run record becomes idle again."""
        self._run.started()

    async def start(self) -> None:
        await self.drain()
        self._ensure_token_totals_restored()
        # Finalize any segment left by an interrupted process.
        self._recover_open_text()

    async def stop(self) -> None:
        self._run.stopped()
        self._write_hook_times()
        await self.flush()
        self.stop_watching()

    async def write(self, text: str) -> None:
        self._ingest_text(text)

    async def write_stream(self, chunk: str) -> None:
        self._ingest_text(chunk)

    def _ingest_text(self, chunk: str) -> None:
        """Buffer a streamed text chunk into the open segment.

        Chunks accumulate in durable state and flush as one ``text_chunk`` at
        the next non-text event or processing boundary.
        """
        self._recover_open_text()
        if chunk:
            self.position = next(_POSITIONS)
            self._run.touch()
            self._open_text.append(chunk)

    def open_text(self) -> str:
        """Streamed text of the segment still being written, not yet an event."""
        return self._open_text.peek()

    def live_tail(self) -> dict[str, Any]:
        """What a log read queued now leaves out: the text still being written.

        ``position`` is the latest output the log and that text cover. Live
        frames carry the same numbering, so a viewer that joins a log read to
        its stream shows only the frames after it.
        """
        turn_index, branch_id = self._current_turn_branch()
        self.read_position = self.position
        return {
            "position": self.position,
            "text": self.open_text(),
            "turn_index": turn_index,
            "branch_id": branch_id,
        }

    def _recover_open_text(self) -> None:
        """Flush a segment orphaned by a crashed process, exactly once.

        Recovery is idempotent and runs during construction so view-only resumes
        surface partial text. The recovered event uses the interrupted turn's
        stamps rather than the resumed agent's current turn.
        """
        if self._recovered_open_text:
            return
        self._recovered_open_text = True
        recovered = self._open_text.recover()
        if not recovered:
            return
        ti, bi, ppath = last_persisted_turn_branch(self._store, self._event_key_prefix)
        recorded = self._append_event_at(
            "text_chunk",
            {
                "content": recovered,
                "chunk_seq": self._chunk_seq,
                "finalize": "recovered",
            },
            ti,
            bi,
            ppath,
        )
        self._chunk_seq += 1
        self._open_text.clear(after=recorded)

    def _mark_cut_off_turn(self) -> None:
        """Say once, under a turn that an ended process left open, that it broke off."""
        if getattr(self._store, "_readonly", False):
            return
        if not note_cut_off(self._store, self._event_key_prefix):
            return
        place = last_persisted_turn_branch(self._store, self._event_key_prefix)
        self._append_event_at(FILE_NOTE, {"kind": CUT_OFF}, *place)

    def _flush_text_segment(self, *, finalize: str | None = None) -> None:
        """Write the open segment as one ``text_chunk`` event and clear it."""
        text = self._open_text.take()
        if text:
            recorded = self._append_text_chunk(text, finalize=finalize)
            self._open_text.clear(after=recorded)

    def _append_text_chunk(
        self, content: str, *, finalize: str | None = None
    ) -> Future:
        data: dict[str, Any] = {"content": content, "chunk_seq": self._chunk_seq}
        if finalize:
            data["finalize"] = finalize
        self._chunk_seq += 1
        return self._append_event("text_chunk", data)

    async def flush(self) -> None:
        self._flush_text_segment()
        await self.drain()

    def flush_sync(self) -> None:
        """Finalize output before a synchronous store handoff (requires blocking)."""
        self._write_hook_times()
        self._flush_text_segment()
        pending, self._pending_writes = self._pending_writes, []
        for future in pending:
            try:
                future.result()
            except Exception as exc:
                self._checkpoint_turn_ok = False
                self._store._resume_candidate = None
                logger.warning("Session record failed", error=str(exc), exc_info=True)
                self.not_saved(exc)

    def rebind(
        self,
        store: Any,
        event_id: Callable[[int], int | None] | None,
        *,
        prefix: str | None = None,
    ) -> None:
        """Continue every open round, run and counter in the copy of the session.

        ``event_id`` gives the copy's id of a recorded event, ``prefix`` the
        namespace when it changes. Call it after :meth:`flush_sync`, before the
        previous store takes further writes.
        """
        self._store = store
        self._watch_saving()
        if prefix is not None:
            self._event_key_prefix = prefix
        self._open_text.rebind(store, self._event_key_prefix)
        self._run.rebind(store, self._event_key_prefix)
        self._rebind_assistant_round(event_id)
        self._boundary = None

    async def on_processing_start(self, *, request_id: str | None = None) -> None:
        # Sequence numbers are local to one assistant response.
        self._chunk_seq = 0
        self._boundary = None
        self._saving_turn_started()
        self._write_hook_times(but=self._current_turn_branch())
        payload = {"request_id": request_id} if request_id is not None else {}
        self._record("processing_start", payload)
        self._note_use()
        self._run.turn_started(turn_id=self._current_turn_branch()[0])

    async def on_processing_end(self) -> None:
        # The snapshot below must observe every event queued during the
        # turn, so drain before reading the store.
        await self.drain()
        self._flush_text_segment()
        self._write_hook_times()
        # A turn that the end of its server cuts off is no use of the session. Committed
        # with the event that ends the turn.
        if not is_frozen(self._store):
            self._note_use()
        self._run.turn_ended()
        self._set_boundary(self._record("processing_end", {}), is_open=False)
        # _record flushed the open text segment and queued processing_end
        # itself; drain again so the turn's final events are durable and
        # the snapshot watermark below cannot run ahead of the log.
        await self.drain()
        await self._save_turn()
        self._saving_turn_ended()

    def _note_use(self) -> None:
        """A turn is a use of the session."""
        self._submit_store_write(self._store.touch)

    async def _save_turn(self) -> None:
        """Save the conversation and the state of the agent, for its next start."""
        # Agent-side inputs are read here; the store writes and the
        # fallback event scan run on the store's affinity thread (inline
        # for duck-typed stores without submit).
        messages: list | None = None
        branch_tag: dict | None = None
        state_kwargs: dict = {}
        saved_compact_state = compact_state(
            getattr(self._agent, "compact_manager", None)
        )
        try:
            if self._agent and hasattr(self._agent, "controller"):
                messages = self._agent.controller.conversation.snapshot_messages()
            agent = self._agent
            turn_index = getattr(agent, "_turn_index", None) if agent else None
            branch_id = getattr(agent, "_branch_id", None) if agent else None
            if (
                isinstance(turn_index, int)
                and turn_index > 0
                and isinstance(branch_id, int)
                and branch_id > 0
            ):
                # Tag the snapshot with the agent's branch so resume can
                # reject it when the target branch differs and rebuild via
                # replay instead.
                branch_tag = {
                    "turn_index": turn_index,
                    "branch_id": branch_id,
                    "parent_branch_path": getattr(agent, "_parent_branch_path", None),
                    "context_cutoff_event_id": getattr(
                        agent, "_context_cutoff_event_id", 0
                    ),
                }
            if agent and hasattr(agent, "session") and agent.session:
                pad = agent.session.scratchpad
                if hasattr(pad, "to_dict"):
                    state_kwargs["scratchpad"] = pad.to_dict()
                if hasattr(pad, "saved_entries"):
                    state_kwargs["notes"] = pad.saved_entries()
        except Exception as e:
            # A controller-read failure must not abort persistence; the
            # dispatched unit rebuilds the conversation via event replay.
            logger.warning("Conversation snapshot failed", error=str(e))

        persist = getattr(self._store, "run", None)
        if callable(persist):
            await persist(
                self._persist_turn_snapshot,
                messages,
                branch_tag,
                state_kwargs,
                saved_compact_state,
            )
        else:
            self._persist_turn_snapshot(
                messages, branch_tag, state_kwargs, saved_compact_state
            )

    def save_scratchpad(self) -> None:
        """Queue the current scratchpad snapshot for persistence.

        Repeated toggles coalesce onto at most one queued store write; the
        write always saves the latest snapshot.
        """
        agent = self._agent
        session = getattr(agent, "session", None)
        scratchpad = getattr(session, "scratchpad", None)
        to_dict = getattr(scratchpad, "to_dict", None)
        if not callable(to_dict):
            return
        entries = getattr(scratchpad, "saved_entries", None)
        snapshot = (to_dict(), entries() if callable(entries) else None)
        with self._scratchpad_lock:
            self._scratchpad_latest = snapshot
            self._scratchpad_pending = True
            if self._scratchpad_scheduled:
                return
            self._scratchpad_scheduled = True
        future = self._submit_store_write(self._flush_scratchpad_save)
        if future.done() and future.exception() is not None:
            with self._scratchpad_lock:
                self._scratchpad_scheduled = False

    def _flush_scratchpad_save(self) -> None:
        """Write the latest scratchpad snapshot; runs on the store thread."""
        while True:
            with self._scratchpad_lock:
                if not self._scratchpad_pending:
                    self._scratchpad_scheduled = False
                    return
                pad, notes = self._scratchpad_latest
                self._scratchpad_pending = False
            try:
                self._store.save_state(
                    self._event_key_prefix, scratchpad=pad, notes=notes
                )
            except BaseException:
                with self._scratchpad_lock:
                    self._scratchpad_scheduled = False
                raise

    def _persist_turn_snapshot(
        self,
        messages: list | None,
        branch_tag: dict | None,
        state_kwargs: dict,
        saved_compact_state: dict | None = None,
    ) -> None:
        """Persist the post-turn snapshot, watermark, and state.

        Runs on the store's affinity thread where available. ``messages``
        is ``None`` when the controller was absent; the full event log is
        only replayed in that case (otherwise a single-key read supplies
        ``last_event_id`` — the O(N) scan here used to make every turn
        cost linear in total session length). All of it is committed together,
        with what else the end of the turn writes.
        """
        with getattr(self._store, "soon", nullcontext)():
            self._write_turn_snapshot(
                messages, branch_tag, state_kwargs, saved_compact_state
            )

    def _write_turn_snapshot(
        self,
        messages: list | None,
        branch_tag: dict | None,
        state_kwargs: dict,
        saved_compact_state: dict | None,
    ) -> None:
        self._store._resume_candidate = None
        snapshot_saved = False
        try:
            if messages is None:
                events = self._store.get_events(self._event_key_prefix)
                messages = replay_conversation(events, include_metadata=True)
            sequence_of = getattr(self._store, "content_sequence", None)
            sequence = (
                sequence_of(self._event_key_prefix) if callable(sequence_of) else None
            )
            try:
                last_event_id = self._store.max_event_id(self._event_key_prefix)
            except AttributeError:
                # Duck-typed store without the counter: fall back to a scan.
                last_event_id = 0
                for evt in self._store.get_events(self._event_key_prefix):
                    eid = evt.get("event_id")
                    if isinstance(eid, int) and eid > last_event_id:
                        last_event_id = eid
            saver = getattr(self._store, "save_branch_snapshot", None)
            if callable(saver):
                position = {} if sequence is None else {"sequence": sequence}
                saver(
                    self._event_key_prefix,
                    messages,
                    branch=branch_tag,
                    watermark=last_event_id,
                    compact_state=saved_compact_state,
                    **position,
                )
            else:
                self._store.save_conversation(self._event_key_prefix, messages)
            try:
                # A store with branch checkpoints writes these marks itself.
                if not callable(saver):
                    marks = {
                        f"{self._event_key_prefix}:snapshot_event_id": last_event_id
                    }
                    if branch_tag is not None:
                        marks[f"{self._event_key_prefix}:snapshot_branch"] = branch_tag
                    self._store.state.update(marks)
                snapshot_saved = True
                if branch_tag is None:
                    # The snapshot was rewritten but the agent's branch state
                    # is missing/invalid; clear any stale tag from a prior
                    # run so resume does not trust a branch that no longer
                    # matches this snapshot.
                    self._store.state.pop(
                        f"{self._event_key_prefix}:snapshot_branch", None
                    )
            except Exception as e:
                snapshot_saved = False
                logger.warning(
                    "Failed to save snapshot_event_id",
                    error=str(e),
                    exc_info=True,
                )
        except Exception as e:
            logger.warning("Conversation snapshot failed", error=str(e))
            self.not_saved(e)

        # Token totals have a separate cumulative writer and must not be
        # overwritten; a per-call token shape here would clobber them.
        try:
            if state_kwargs:
                self._store.save_state(self._event_key_prefix, **state_kwargs)
        except Exception as e:
            snapshot_saved = False
            logger.warning("State save failed", error=str(e), exc_info=True)
            self.not_saved(e)

        try:
            agent = self._agent
            config = getattr(agent, "config", None)
            if (
                snapshot_saved
                and self._checkpoint_turn_ok
                and config is not None
                and not config.plugins
                and not config.default_plugins
                and not config.triggers
                and not config.startup_trigger
                and not config.mcp_servers
                and not config.output_wiring
                and not any(
                    plugin["enabled"]
                    and plugin["name"] not in agent.plugins.default_on_names()
                    for plugin in agent.plugins.list_plugins()
                )
                and not agent.executor.job_store.get_running_jobs()
                and not agent.executor.job_store.get_pending_jobs()
                and not agent.has_pending_mid_turn_inputs
                and branch_tag is not None
                and saved_compact_state is not None
                and messages is not None
            ):
                stage_point(
                    self._store,
                    self._event_key_prefix,
                    messages,
                    branch_tag,
                    saved_compact_state,
                )
        except Exception as e:
            logger.warning(
                "Clean continuation point failed", error=str(e), exc_info=True
            )
            self.not_saved(e)

    def on_activity(self, activity_type: str, detail: str) -> None:
        self.position = next(_POSITIONS)
        if not self._capture_activity:
            return
        name, info = _parse_detail(detail)
        self._record_activity(activity_type, name, info, {})

    def on_assistant_image(
        self,
        url: str,
        *,
        detail: str = "auto",
        source_type: str | None = None,
        source_name: str | None = None,
        revised_prompt: str | None = None,
    ) -> None:
        """Append an ``assistant_image`` event to the session log.

        Image bytes already reside in artifact storage; this event records the
        metadata required by resume and history consumers.
        """
        payload: dict = {
            "url": url,
            "detail": detail,
        }
        if source_type is not None:
            payload["source_type"] = source_type
        if source_name is not None:
            payload["source_name"] = source_name
        if revised_prompt is not None:
            payload["revised_prompt"] = revised_prompt
        self._record("assistant_image", payload)

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict
    ) -> None:
        self.position = next(_POSITIONS)
        if not self._capture_activity:
            return
        name, info = _parse_detail(detail)
        self._record_activity(activity_type, name, info, metadata)

    async def emit(self, event: OutputEvent) -> None:
        """Native event consumer.

        Translate each native event to the same persistence path used by the
        corresponding output hooks.
        """
        match event.type:
            case "assistant_round_start":
                self._begin_assistant_round()
            case "assistant_message":
                self._finish_assistant_round(event.payload["message"])
            case "model_recovery" | "tool_args_progress":
                pass
            case "workspace_moved":
                # In the log already; telling it has a place of its own.
                self.position = next(_POSITIONS)
            case "text":
                content = event.content
                if isinstance(content, str) and content:
                    self._ingest_text(content)
            case "processing_start":
                await self.on_processing_start(
                    request_id=event.payload.get("request_id")
                )
            case "processing_end":
                await self.on_processing_end()
            case "user_input":
                self.position = next(_POSITIONS)
                self._note_input(event)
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
                # Replay batches are consumed by readers, not persisted again.
                pass
            case _:
                self.position = next(_POSITIONS)
                if not self._capture_activity:
                    return
                detail = event.content if isinstance(event.content, str) else ""
                name, info = _parse_detail(detail)
                self._record_activity(event.type, name, info, event.payload or {})

    def _note_input(self, event: OutputEvent) -> None:
        """Nothing: the agent itself records what it is asked."""

    def on_supersede(self, event_id: str) -> None:
        """Persist the terminal lifecycle marker used by history reconstruction."""
        if self._capture_activity:
            self._record("ui_supersede", {"ui_event_id": event_id})
