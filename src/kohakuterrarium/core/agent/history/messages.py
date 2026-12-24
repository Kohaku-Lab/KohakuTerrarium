"""Message edit / regenerate / rewind mixin for Agent.

Modify past messages, regenerate responses, and replay conversation branches.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any, TypeVar

from kohakuterrarium.core.agent.lifecycle import wait_for_turn_completion
from kohakuterrarium.core.agent.history.beside import (
    HistoryMovedError,
    look_up_beside,
    prepare_beside,
)
from kohakuterrarium.core.agent.history.carry import carry_turn
from kohakuterrarium.core.agent.history.last_answer import (
    held_turn,
    prepare_before_last_answer,
    prepare_recorded_turn,
    read_answer_window,
    summary_tells_answer,
)
from kohakuterrarium.core.agent.history.message_history import (
    live_user_turns as _live_user_turns,
    max_branch_id_for_turn as _max_branch_id_for_turn,
    previous_branch_user_content as _previous_branch_user_content,
    reload_conversation_under_branch_view as _reload_branch_view,
    resolve_edit_message_index as _resolve_edit_message_index,
    turn_index_for_user_position as _turn_index_for_user_position,
    user_message_content_for_turn as _user_message_content_for_turn,
)
from kohakuterrarium.core.agent.history.raw_history import (
    prepare_held_prefix,
    prepare_raw_prefix_for_target,
    raw_target_content,
    shown_message,
)
from kohakuterrarium.core.agent.turn.pictures import keep_pictures
from kohakuterrarium.core.agent.turn.startup_output import output_turn
from kohakuterrarium.core.conversation.continuation import (
    live_branch_path,
    persist_branch_view,
    require_no_active_compact,
    require_no_running_jobs,
    require_switch_admissible,
    select_branch,
)
from kohakuterrarium.core.compact.branch import compact_source_path_from_event
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.conversation.locator import (
    INBOUND_KIND,
    feedback_jobs,
    is_answerable_message,
    is_summary_message,
    is_user_turn_message,
    joined_answer,
    results_before,
    place_in_turn,
)
from kohakuterrarium.core.event_inbox import EventEnvelope
from kohakuterrarium.core.conversation.slips import bound_slips
from kohakuterrarium.core.conversation.source import (
    PreparedHistorySource,
    prepare_branch_source,
)
from kohakuterrarium.core.viewing import carry_viewing
from kohakuterrarium.core.ways import carry_ways
from kohakuterrarium.core.conversation.settled_refresh import (
    needs_saved_results,
    prepare_mutation_prefix,
)
from kohakuterrarium.errors import (
    ConflictError,
    HistoryMutationConflictError,
    InvalidRequestError,
)
from kohakuterrarium.llm.message import content_parts_to_dicts, normalize_content_parts
from kohakuterrarium.session.history.prefix_window import read_prefix_window
from kohakuterrarium.session.history.replay import REWOUND_EVENT, replay_conversation
from kohakuterrarium.session.store.records.snapshot import save_agent_snapshot
from kohakuterrarium.session.history.raw import (
    UserMessageSelector,
    append_user_event_pair,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_T = TypeVar("_T")


def _prepare_selected_branch(
    agent: Any,
    source: PreparedHistorySource,
    branch_view: dict[int, int],
    **stored: Any,
) -> PreparedHistorySource:
    """The history of ``branch_view``, built with ``source``'s prompts and limits."""
    prepared = _reload_branch_view(
        agent, branch_view, replay=replay_conversation, apply=False, **stored
    )
    return prepare_branch_source(agent, source, prepared)


_ON_BUSY_MODES = frozenset({"reject", "clear"})


@dataclass(frozen=True, slots=True)
class RerunBranch:
    """The branch that one edit / regenerate request opened for its rerun."""

    request_id: str | None
    turn_index: int
    branch_id: int
    parent_branch_path: tuple[tuple[int, int], ...]


class AgentMessagesMixin:
    """Message edit / regenerate / rewind operations."""

    # Branch of the edit / regenerate call that returned last.
    _rerun_branch: RerunBranch | None = None

    def _validate_busy_options(self, on_busy: str) -> None:
        """Reject unsupported busy modes before any state is touched."""
        if on_busy not in _ON_BUSY_MODES:
            raise InvalidRequestError(
                f"Unsupported on_busy {on_busy!r}; expected one of "
                f"{sorted(_ON_BUSY_MODES)}"
            )

    async def regenerate_last_response(
        self,
        *,
        turn_index: int | None = None,
        branch_view: dict[int, int] | None = None,
        request_id: str | None = None,
        target: UserMessageSelector | None = None,
        on_busy: str = "reject",
    ) -> None:
        """Answer a turn again, on a new branch, with the current model and settings.

        The new answer starts where the turn's last answer began: the question,
        what joined the turn and its earlier answers stay. Without a named turn
        it is the newest one; ``turn_index`` or ``target`` name another.

        ``branch_view`` says which branches the caller looks at; without it an
        older turn is taken from the live history, or else its latest branch.

        ``on_busy="clear"`` interrupts the active turn and reruns as soon
        as the agent settles (see :mod:`core.agent.history.clear_way`).
        """
        self._validate_busy_options(on_busy)
        self._rerun_branch = None
        if target is not None:
            raw_target_content(self, target, branch_view=branch_view)
            turn_index = target.turn_index
        elif (
            turn_index is not None
            and self.session_store is not None
            and self._user_message_content_for_turn(turn_index, branch_view=branch_view)
            is None
        ):
            logger.warning("Cannot find user_message for turn", turn=turn_index)
            return
        clear = on_busy == "clear"
        async with self._get_message_mutation_lock():
            if clear:
                await self._clear_the_way(
                    target_turn_index=turn_index or self._turn_index
                )
            staged = await self._queue_rerun(
                self._regenerate_locked(
                    turn_index,
                    branch_view,
                    target,
                    request_id=request_id,
                    tolerate_queued_input=clear,
                )
            )
        await self._finish_rerun(staged)

    async def _on_steady_history(self, mutate: Callable[..., Awaitable[bool]]) -> bool:
        """Run an admitted mutation again when history moved while it prepared.

        The last attempt prepares on the event loop, where nothing can move."""
        for in_place in (False, False):
            try:
                return await mutate(in_place=in_place)
            except HistoryMovedError:
                logger.info("History moved; preparing the rerun again")
        return await mutate(in_place=True)

    async def _prepare(
        self,
        captured: PreparedHistorySource,
        in_place: bool,
        prepare: Callable[..., _T],
        *args: Any,
        window: Callable[[], list[dict] | None] | None = None,
        **kwargs: Any,
    ) -> _T:
        """Run ``prepare`` on this agent; it is still admissible afterwards.

        ``window`` reads the part of the log that is tried before all of it.
        """
        if in_place:
            return prepare(self, *args, **kwargs)
        prepared = await prepare_beside(
            self, captured, prepare, *args, window=window, **kwargs
        )
        self._ensure_still_admissible()
        return prepared

    def _ensure_still_admissible(self) -> None:
        """Refuse a mutation overtaken while it prepared; new input waits behind it."""
        self._ensure_history_mutation_idle(tolerate_queued_input=True)
        self._ensure_rerun_available(allow_running_jobs=True)

    async def _recorded_content(
        self,
        captured: PreparedHistorySource,
        in_place: bool,
        source: PreparedHistorySource,
    ) -> Any:
        """The user content recorded for the last turn of ``source``."""
        return await self._look_up(
            captured,
            in_place,
            partial(
                self._user_message_content_for_turn,
                source.turn_index,
                branch_view=source.view,
            ),
        )

    async def _look_up(
        self, captured: PreparedHistorySource, in_place: bool, look_up: Callable[[], _T]
    ) -> _T:
        """Run ``look_up`` on the log's index; this agent is still admissible afterwards."""
        if in_place:
            return look_up()
        found = await look_up_beside(self, captured, look_up)
        self._ensure_still_admissible()
        return found

    async def _prefix_up_to(
        self,
        captured: PreparedHistorySource,
        in_place: bool,
        target: UserMessageSelector,
        branch_view: dict[int, int] | None,
    ) -> PreparedHistorySource:
        """The history up to and with ``target``."""
        named = {"branch_view": branch_view, "source": captured}
        held = await self._look_up(
            captured, in_place, partial(prepare_held_prefix, self, target, **named)
        )
        if held is not None:
            return held
        return await self._prepare(
            captured,
            in_place,
            prepare_raw_prefix_for_target,
            target,
            window=self._window_up_to(target, branch_view),
            **named,
        )

    def _window_up_to(
        self, target: UserMessageSelector, branch_view: dict[int, int] | None
    ) -> Callable[[], list[dict] | None]:
        """Reads the part of the log that the history up to ``target`` needs."""
        return partial(
            read_prefix_window,
            self.session_store,
            self.config.name,
            target,
            branch_view,
        )

    async def _with_saved_results(
        self,
        captured: PreparedHistorySource,
        in_place: bool,
        source: PreparedHistorySource,
        index: int,
        kept: Sequence[Any] = (),
    ) -> tuple[PreparedHistorySource, int]:
        """``source`` with the finished results its messages before ``index`` await.

        ``kept`` are the messages behind ``index`` that stay; what they tell of
        a job is not told again.
        """
        told = feedback_jobs(kept)
        if not needs_saved_results(self, source, index, told):
            return source, index
        return await self._prepare(
            captured, in_place, prepare_mutation_prefix, source, index, told=told
        )

    async def _prepare_changed_summary_inputs(
        self,
        source: PreparedHistorySource,
        turn_index: int | None,
        branch_id: int,
        *,
        captured: PreparedHistorySource,
        in_place: bool,
    ) -> PreparedHistorySource:
        """Prepare a reconstructed source when a mutation changes summary inputs."""
        if not any(
            (inputs := compact_source_path_from_event(msg.metadata)) is None
            or turn_index is None
            or any(turn >= turn_index for turn, _ in inputs)
            for msg in source.conversation.get_messages()
            if is_summary_message(msg)
        ):
            return source
        if self.session_store is None or turn_index is None:
            raise ConflictError(
                "Cannot reconstruct summarized history without a persisted target"
            )
        targets = self.session_store.user_message_events(
            self.config.name, turn_index, branch_id
        )
        if len(targets) != 1:
            raise ConflictError("Cannot identify the summarized turn to mutate")
        target = UserMessageSelector(targets[0]["event_id"], turn_index, branch_id)
        return await self._prepare(
            captured,
            in_place,
            prepare_raw_prefix_for_target,
            target,
            window=self._window_up_to(target, source.view),
            branch_view=source.view,
            source=source,
        )

    async def _regenerate_locked(
        self,
        turn_index: int | None = None,
        branch_view: dict[int, int] | None = None,
        target: UserMessageSelector | None = None,
        *,
        request_id: str | None,
        tolerate_queued_input: bool = False,
    ) -> bool:
        """Open a sibling branch of the turn, then return whether to rerun."""
        await self._admit_history_mutation(tolerate_queued_input=tolerate_queued_input)
        return await self._on_steady_history(
            partial(
                self._branch_from_last_answer,
                turn_index,
                branch_view,
                target,
                request_id=request_id,
            )
        )

    async def _branch_from_last_answer(
        self,
        turn_index: int | None,
        branch_view: dict[int, int] | None,
        target: UserMessageSelector | None,
        *,
        request_id: str | None,
        in_place: bool,
    ) -> bool:
        captured = source = PreparedHistorySource.capture(self)
        if turn_index is not None:
            source = held_turn(captured, turn_index, branch_view, target)
        if source is None and self.session_store is not None:
            source = await self._prepare(
                captured,
                in_place,
                prepare_recorded_turn,
                captured,
                turn_index,
                branch_view,
                target,
                window=partial(
                    read_answer_window, self, captured, turn_index, branch_view, target
                ),
            )
        elif source is not None and summary_tells_answer(
            source.conversation.get_messages(),
            source.conversation.find_last_user_index(),
            source.turn_index,
        ):
            source = await self._prepare(
                captured,
                in_place,
                prepare_before_last_answer,
                source,
                window=partial(read_answer_window, self, source, source.turn_index),
            )
        if source is None:
            logger.warning("Cannot find the turn to answer again", turn=turn_index)
            return False
        last_user = source.conversation.find_last_user_index()
        if last_user < 0:
            logger.warning("No user message to regenerate from")
            return False
        behind = source.conversation.get_messages()[last_user + 1 :]
        joined = list(filter(joined_answer, behind))
        source, last_user = await self._with_saved_results(
            captured, in_place, source, last_user, joined
        )
        prev_content = await self._recorded_content(captured, in_place, source)
        next_branch = self._max_branch_id_for_turn(source.turn_index) + 1
        conv = source.adopt(self, copy=False)
        conv.truncate_from(last_user + 1)
        for message in joined:
            conv.append_message(message)
        self._branch_id = next_branch
        question = self._move_turn_to_branch(
            conv.get_messages(), last_user, source.branch_id
        )
        logger.info(
            "Regenerating",
            dropped=len(behind) - len(joined),
            turn_index=self._turn_index,
            branch_id=self._branch_id,
        )
        if self.session_store is not None and prev_content is not None:
            ppath = [tuple(p) for p in getattr(self, "_parent_branch_path", [])]
            _, event_id = await self.session_store.run(
                append_user_event_pair,
                self.session_store,
                self.config.name,
                {
                    "content": prev_content,
                    **({"request_id": request_id} if request_id else {}),
                },
                self._turn_index,
                self._branch_id,
                ppath,
                replaces=(source.turn_index, source.branch_id),
            )
            if question is not None:
                question.metadata["event_id"] = event_id
        opening = self._carry_opening_slips(conv.get_messages())
        messages = conv.get_messages()
        turn = messages[opening:]
        kept_slips = self._keep_slips(turn[1:])
        jobs = feedback_jobs(messages[results_before(messages, opening) :])
        if self.session_store is not None and (
            jobs
            or len(turn) > 1
            or turn[0].metadata.get("kind") == INBOUND_KIND
            or bound_slips(turn[0].metadata)
        ):
            await self.session_store.run(
                partial(
                    carry_turn,
                    self.session_store,
                    self.config.name,
                    self._turn_index,
                    (source.branch_id, self._branch_id),
                    [tuple(p) for p in getattr(self, "_parent_branch_path", [])],
                    jobs=jobs,
                    slips=kept_slips,
                )
            )
            if (inline_ui := self.output_router.inline_ui) is not None:
                inline_ui.look_again()
        persist_branch_view(
            self.session_store, self.config.name, live_branch_path(self)
        )
        self._branch_request_id = request_id
        return True

    def _move_turn_to_branch(
        self, messages: list[Any], answered: int, old_branch: int
    ) -> Any | None:
        """Label the current turn's messages with the new branch.

        ``answered`` is the message the new reply answers. Returns the user's
        own message of the turn, when it is still there.
        """
        old = (self._turn_index, old_branch)
        moved = [
            message
            for index, message in enumerate(messages)
            if index == answered
            or (message.metadata.get("turn_index"), message.metadata.get("branch_id"))
            == old
        ]
        for message in moved:
            message.metadata.update(
                turn_index=self._turn_index, branch_id=self._branch_id
            )
            message.metadata.pop("event_id", None)
        for message in filter(is_summary_message, messages):
            told = compact_source_path_from_event(message.metadata) or set()
            if old in told:
                told = told - {old} | {(self._turn_index, self._branch_id)}
                message.metadata["compact_source_path"] = sorted(map(list, told))
        return next(filter(is_user_turn_message, moved), None)

    async def edit_and_rerun(
        self,
        message_idx: int,
        new_content: str,
        *,
        turn_index: int | None = None,
        user_position: int | None = None,
        branch_view: dict[int, int] | None = None,
        request_id: str | None = None,
        target: UserMessageSelector | None = None,
        on_busy: str = "reject",
    ) -> bool:
        """Serialize conversation reconstruction; the rerun turn runs after the lock.

        ``on_busy="clear"`` interrupts the active turn and cancels jobs the
        discarded turns spawned before mutating (see
        :mod:`core.agent.history.clear_way`); jobs from retained turns keep
        running and deliver later as separate messages (PR3)."""
        self._validate_busy_options(on_busy)
        self._rerun_branch = None
        new_content = await keep_pictures(new_content, self.session_store)
        if on_busy == "clear":
            return await self._clear_and_edit(
                message_idx,
                new_content,
                turn_index=turn_index,
                user_position=user_position,
                branch_view=branch_view,
                request_id=request_id,
                target=target,
            )
        async with self._get_message_mutation_lock():
            staged = await self._queue_rerun(
                self._edit_and_rerun_locked(
                    message_idx,
                    new_content,
                    turn_index=turn_index,
                    user_position=user_position,
                    branch_view=branch_view,
                    request_id=request_id,
                    target=target,
                ),
                new_content,
            )
        return await self._finish_rerun(staged)

    async def _clear_and_edit(
        self,
        message_idx: int,
        new_content: str,
        *,
        turn_index: int | None = None,
        user_position: int | None = None,
        branch_view: dict[int, int] | None = None,
        request_id: str | None = None,
        target: UserMessageSelector | None = None,
    ) -> bool:
        """Edit via the clear flow: hold, settle, mutate, rerun at the front.

        Runs ``_clear_the_way`` (interrupt + job/compaction settlement under
        the mutation lock), then the standard mutation, then installs the
        rerun envelope at the inbox FRONT so it runs before every queued
        event."""
        async with self._get_message_mutation_lock():
            discard_from = (
                target.turn_index
                if target is not None and target.turn_index is not None
                else (
                    turn_index
                    if turn_index is not None
                    else self._resolve_discard_turn_index(
                        message_idx,
                        user_position=user_position,
                        branch_view=branch_view,
                    )
                )
            )
            await self._clear_the_way(target_turn_index=discard_from)
            staged = await self._queue_rerun(
                self._edit_and_rerun_locked(
                    message_idx,
                    new_content,
                    turn_index=turn_index,
                    user_position=user_position,
                    branch_view=branch_view,
                    request_id=request_id,
                    target=target,
                    tolerate_queued_input=True,
                ),
                new_content,
            )
        return await self._finish_rerun(staged)

    def _resolve_discard_turn_index(
        self,
        message_idx: int,
        *,
        user_position: int | None = None,
        branch_view: dict[int, int] | None = None,
    ) -> int | None:
        """Cheap pre-lock turn resolution for the clear flow's job window."""
        if user_position is not None:
            return self._turn_index_for_user_position(
                user_position, branch_view=branch_view
            )
        msgs = self.controller.conversation.get_messages()
        if 0 <= message_idx < len(msgs):
            resolved = msgs[message_idx].metadata.get("turn_index")
            if isinstance(resolved, int):
                return resolved
            position = (
                sum(1 for m in msgs[: message_idx + 1] if is_user_turn_message(m)) - 1
            )
            if position >= 0:
                return self._turn_index_for_user_position(
                    position, branch_view=branch_view
                )
        return None

    async def _edit_and_rerun_locked(
        self,
        message_idx: int,
        new_content: str,
        *,
        turn_index: int | None = None,
        user_position: int | None = None,
        branch_view: dict[int, int] | None = None,
        request_id: str | None = None,
        target: UserMessageSelector | None = None,
        tolerate_queued_input: bool = False,
    ) -> bool:
        """Prepare the selected source, replace its user target, and open a sibling.

        Accepts canonical targets, turn/user coordinates, or a legacy message index.
        """
        await self._admit_history_mutation(tolerate_queued_input=tolerate_queued_input)
        return await self._on_steady_history(
            partial(
                self._branch_from_edit,
                message_idx,
                new_content,
                turn_index=turn_index,
                user_position=user_position,
                branch_view=branch_view,
                request_id=request_id,
                target=target,
            )
        )

    async def _branch_from_edit(
        self,
        message_idx: int,
        new_content: str,
        *,
        turn_index: int | None,
        user_position: int | None,
        branch_view: dict[int, int] | None,
        request_id: str | None,
        target: UserMessageSelector | None,
        in_place: bool,
    ) -> bool:
        captured = source = PreparedHistorySource.capture(self)
        if target is None and turn_index and branch_view and self.session_store:
            shown = await self._look_up(
                captured,
                in_place,
                partial(shown_message, self, turn_index, branch_view),
            )
            target, branch_view = shown or (None, branch_view)
        if target is not None:
            source = await self._prefix_up_to(captured, in_place, target, branch_view)
            turn_index = target.turn_index
            user_position = None
        elif branch_view and self.session_store is not None:
            source = await self._prepare(
                captured, in_place, _prepare_selected_branch, source, branch_view
            )

        conv = source.conversation
        msgs = conv.get_messages()
        resolved_idx = self._resolve_edit_message_index(
            msgs,
            message_idx,
            turn_index=turn_index,
            user_position=user_position,
            branch_view=branch_view,
        )
        if resolved_idx is None:
            logger.warning(
                "Invalid edit target",
                index=message_idx,
                turn_index=turn_index,
                user_position=user_position,
            )
            return False
        source, resolved_idx = await self._with_saved_results(
            captured, in_place, source, resolved_idx
        )
        msgs = source.conversation.get_messages()
        target = msgs[resolved_idx]
        if not is_answerable_message(target):
            logger.warning("Can only edit user messages", role=target.role)
            return False
        # Compute the user-message position so we can map back to a
        # turn_index in the event log.
        resolved_user_position = (
            sum(1 for m in msgs[: resolved_idx + 1] if is_user_turn_message(m)) - 1
        )
        resolved_turn = turn_index or target.metadata.get("turn_index")
        if resolved_turn is None:
            if any(is_summary_message(msg) for msg in msgs):
                raise ConflictError(
                    "Cannot identify an untagged target in summarized history"
                )
            resolved_turn = self._turn_index_for_user_position(
                resolved_user_position, branch_view=branch_view
            )
        resolved_branch = target.metadata.get("branch_id") or (branch_view or {}).get(
            resolved_turn, source.branch_id
        )
        reconstructed = await self._prepare_changed_summary_inputs(
            source,
            resolved_turn,
            resolved_branch,
            captured=captured,
            in_place=in_place,
        )
        if reconstructed is not source:
            resolved_idx = reconstructed.conversation.find_last_user_index()
            if resolved_idx < 0:
                raise ConflictError("Prepared history has no mutation target")
            source, resolved_idx = await self._with_saved_results(
                captured, in_place, reconstructed, resolved_idx
            )
        turn_index = resolved_turn
        target_turn_index = turn_index
        if target_turn_index is None:
            target_turn_index = self._turn_index_for_user_position(
                resolved_user_position,
                branch_view=branch_view,
            )
        if target_turn_index is None and user_position is not None:
            # No session/event metadata (common in narrow tests or
            # legacy in-memory agents). Position-based targeting still
            # found the right user message, so preserve old fallback
            # semantics and open a new branch on the current turn.
            target_turn_index = source.turn_index if source.turn_index > 0 else None
        next_branch = (
            self._max_branch_id_for_turn(target_turn_index) + 1
            if target_turn_index is not None and self.session_store is not None
            else max(source.branch_id, 1) + 1
        )
        conv = source.adopt(self, copy=False)
        replaced = conv.truncate_from(resolved_idx)[:1]
        if target_turn_index is not None:
            self._turn_index = target_turn_index
        self._branch_id = next_branch
        logger.info(
            "Edited and re-running",
            index=resolved_idx,
            turn_index=self._turn_index,
            branch_id=self._branch_id,
        )
        # Emit user_input + user_message events for the new branch
        # carrying the edited content. ``_process_event`` in
        # ``agent_handlers`` skips its own append for rerun-flagged
        # triggers, so this is the authoritative writer for the new
        # branch's user-side events (we have the correct branch_id +
        # parent_branch_path computed already, which the handler
        # cannot replicate without re-reading the event log).
        # Edit+rerun on an EARLIER turn drops every later-turn entry
        # from the parent path — those follow-ups belong to a previous
        # subtree and the new edit forks from this point.
        cur_path = list(getattr(self, "_parent_branch_path", []))
        cur_path = [(t, b) for (t, b) in cur_path if t < self._turn_index]
        self._parent_branch_path = cur_path
        carry_viewing(self, replaced)
        carry_ways(self, replaced)
        if self.session_store is not None:
            ppath = [tuple(p) for p in cur_path]
            await self.session_store.run(
                append_user_event_pair,
                self.session_store,
                self.config.name,
                {
                    "content": (
                        content_parts_to_dicts(new_content)
                        if isinstance(new_content, list)
                        else new_content
                    ),
                    **({"request_id": request_id} if request_id else {}),
                },
                self._turn_index,
                self._branch_id,
                ppath,
                replaces=(target_turn_index, resolved_branch),
            )
        persist_branch_view(
            self.session_store, self.config.name, live_branch_path(self)
        )
        self._branch_request_id = request_id
        return True

    async def _record_rewind(self, turn: int | None, kept: int, removed: int) -> None:
        """Note in the log which messages are no longer in the conversation."""
        turn_index, branch_id, path = output_turn(self)
        await self.session_store.run(
            self.session_store.append_event,
            self.config.name,
            REWOUND_EVENT,
            {"turn": turn, "kept": kept, "messages_removed": removed},
            turn_index=turn_index or None,
            branch_id=branch_id or None,
            parent_branch_path=[tuple(pair) for pair in path or ()],
        )

    async def rewind_to(self, message_idx: int) -> None:
        """Drop messages from ``message_idx`` onward without re-running."""
        async with self._get_message_mutation_lock():
            await self._wait_for_history_finalization()
            self._ensure_history_mutation_idle()
            conv = self.controller.conversation
            messages = list(conv.get_messages())
            removed = conv.truncate_from(message_idx)
            logger.info("Rewound", index=message_idx, dropped=len(removed))
            if self.session_store:
                try:
                    if removed:
                        turn, kept = place_in_turn(messages, len(conv))
                        await self._record_rewind(turn, kept, len(removed))
                    save_agent_snapshot(
                        self.session_store,
                        self.config.name,
                        self,
                        conv.snapshot_messages(),
                    )
                except Exception as e:
                    logger.warning(
                        "Failed to save conversation after rewind",
                        error=str(e),
                        exc_info=True,
                    )

    async def select_branch(
        self, turn_index: int | None = None, branch_id: int | None = None
    ) -> int:
        """Make a recorded branch the live history that new input continues.

        Without arguments every turn returns to its latest branch. The choice is
        saved with the session; effects of tools that already ran stay. Input
        arriving during the switch runs after it. Returns the number of messages
        in the selected history; raises ``HistoryMutationConflictError`` while a
        turn, compaction or job is running.
        """
        if self.session_store is None:
            raise ConflictError("Cannot select a branch without a session store")
        async with self._get_message_mutation_lock():
            await self._wait_for_history_finalization()
            self._ensure_history_mutation_idle()
            require_no_running_jobs(self)
            self._ensure_no_claimed_input()
            self._acquire_consumer_hold()
            try:
                return await select_branch(self, turn_index, branch_id)
            finally:
                self._release_consumer_hold()

    async def _switch_to_branch(self, path: dict[int, int]) -> None:
        """Install and persist the history of ``path`` for the input that asked.

        The caller has found the agent idle. Input arriving meanwhile stays
        queued; a refusal or failure leaves the live history as it was.
        """
        async with self._get_message_mutation_lock():
            self._ensure_no_claimed_input()
            self._acquire_consumer_hold()
            try:
                await self._on_steady_history(partial(self._install_branch, path))
            finally:
                self._release_consumer_hold()

    async def _install_branch(self, path: dict[int, int], *, in_place: bool) -> bool:
        captured = PreparedHistorySource.capture(self)
        if in_place:
            source = _prepare_selected_branch(self, captured, path)
        else:
            source = await prepare_beside(
                self, captured, _prepare_selected_branch, captured, path
            )
            require_switch_admissible(self, tolerate_queued_input=True)
        persist_branch_view(self.session_store, self.config.name, path)
        source.adopt(self, copy=False)
        return True

    def _get_message_mutation_lock(self) -> asyncio.Lock:
        """Return the per-agent lock guarding destructive history mutations."""
        lock = getattr(self, "_message_mutation_lock", None)
        if lock is None:
            lock = asyncio.Lock()
            self._message_mutation_lock = lock
        return lock

    async def _admit_history_mutation(self, *, tolerate_queued_input: bool) -> None:
        """Refuse a busy agent, else park the event consumer in the same step.

        Input arriving afterwards stays queued until :meth:`_queue_rerun`
        frees the consumer."""
        await self._wait_for_history_finalization()
        self._ensure_history_mutation_idle(tolerate_queued_input=tolerate_queued_input)
        self._ensure_rerun_available(allow_running_jobs=tolerate_queued_input)
        if not tolerate_queued_input:
            self._ensure_no_claimed_input()
        self._acquire_consumer_hold()

    async def _wait_for_history_finalization(self) -> None:
        """Wait for cancellation or finalization, never for an actively generating turn."""
        if (
            getattr(self, "_interrupt_requested", False)
            or getattr(self, "_processing_task", None) is None
        ):
            await wait_for_turn_completion(
                self, getattr(self, "_turn_completion", None)
            )

    def _ensure_history_mutation_idle(
        self, *, tolerate_queued_input: bool = False
    ) -> None:
        """Reject destructive history changes while another turn can observe it.

        ``tolerate_queued_input`` admits inbox-resident events (the clear flow
        re-queues them behind the rerun envelope it is about to install)."""
        require_no_active_compact(self)
        processing_lock = getattr(self, "_processing_lock", None)
        inbox = getattr(self, "_event_inbox", None)
        turn_active = processing_lock is not None and processing_lock.locked()
        input_pending = inbox is not None and len(inbox) > 0
        if getattr(self, "_active_event_run", None) or turn_active:
            raise HistoryMutationConflictError(
                "Cannot mutate conversation history while a turn is active",
                code="turn_active",
            )
        if input_pending and not tolerate_queued_input:
            raise HistoryMutationConflictError(
                "Cannot mutate conversation history while a turn is active",
                code="input_queued",
            )

    def _ensure_rerun_available(self, *, allow_running_jobs: bool = False) -> None:
        """Reject reruns before mutation when the event loop cannot admit them.

        The clear flow passes ``allow_running_jobs``: it has already settled
        every obstacle it must, and retained-turn jobs are allowed to keep
        running (PR3) — their results arrive later as separate messages.
        The reject path keeps the strict refusal."""
        if getattr(self, "_paused", False):
            raise HistoryMutationConflictError(
                "Cannot rerun conversation while the agent is paused",
                code="paused",
            )
        if getattr(self, "_running", True) is False:
            raise HistoryMutationConflictError(
                "Cannot rerun conversation while the agent is not running",
                code="not_running",
            )
        if not allow_running_jobs:
            require_no_running_jobs(self)

    def _ensure_no_claimed_input(self) -> None:
        """Reject while the consumer holds input it has drained but not started."""
        consumer = getattr(self, "_consumer_task", None)
        if consumer is None or consumer.done() or self._consumer_quiescent.is_set():
            return
        raise HistoryMutationConflictError(
            "Cannot mutate conversation history while input is waiting to run",
            code="input_queued",
        )

    async def _queue_rerun(
        self, mutation: Awaitable[bool], new_user_content: str | list = ""
    ) -> tuple[asyncio.Future, RerunBranch] | None:
        """Run ``mutation``, put its rerun ahead of all input, free the consumer.

        Returns ``None`` when the mutation found nothing to rerun. The consumer
        is freed on every exit; a mutation that returned True without reaching
        staging clears the request id it wrote."""
        mutated = False
        staged = False
        try:
            mutated = await mutation
            if not mutated:
                return None
            branch = RerunBranch(
                self._branch_request_id,
                self._turn_index,
                self._branch_id,
                tuple(tuple(pair) for pair in self._parent_branch_path),
            )
            future = self._stage_rerun_envelope(new_user_content)
            staged = True
            return future, branch
        finally:
            if mutated and not staged:
                self._branch_request_id = None
            if self._consumer_hold is not None:
                self._release_consumer_hold()

    async def _finish_rerun(
        self, staged: tuple[asyncio.Future, RerunBranch] | None
    ) -> bool:
        """Await a queued rerun and publish its branch; ``False`` without one."""
        if staged is None:
            return False
        future, branch = staged
        try:
            await self._await_staged_rerun(future)
        finally:
            self._branch_request_id = None
        self._rerun_branch = branch
        return True

    def _stage_rerun_envelope(
        self, new_user_content: str | list = ""
    ) -> asyncio.Future:
        """Enqueue the rerun at the inbox front and return its pending future.

        Called while the consumer hold is set; the caller releases the hold and
        then awaits the turn (via :meth:`_await_staged_rerun`). A stopped or
        paused agent raises instead of enqueueing into an inbox nobody drains."""
        if not getattr(self, "_running", True):
            raise HistoryMutationConflictError(
                "Cannot rerun conversation while the agent is not running",
                code="not_running",
            )
        if getattr(self, "_paused", False):
            raise HistoryMutationConflictError(
                "Cannot rerun conversation while the agent is paused",
                code="paused",
            )
        event = self._build_rerun_event(new_user_content)
        # A late notification can land between the clear flow's sweep and
        # this staging call (the mutation awaits finalization in between):
        # re-sweep right before the envelope takes the front slot.
        floor = getattr(self, "_clear_discard_floor", None)
        if floor is not None:
            self._sweep_discarded_notifications(floor)
        fut = asyncio.get_running_loop().create_future()
        self._event_inbox.put_front([EventEnvelope(event, future=fut)])
        return fut

    def _build_rerun_event(self, new_user_content: str | list = "") -> TriggerEvent:
        """Build the non-stackable rerun event with normalized content parts."""
        edited = bool(new_user_content)
        normalised = normalize_content_parts(new_user_content)
        if normalised is None:
            normalised = new_user_content if isinstance(new_user_content, str) else ""
        context = {
            "rerun": True,
            "edited": edited,
            "request_id": getattr(self, "_branch_request_id", None),
        }
        return TriggerEvent(
            type=EventType.USER_INPUT,
            content=normalised,
            context=context,
            stackable=False,
        )

    async def _await_staged_rerun(self, fut: asyncio.Future) -> None:
        """Await the rerun's turn; raise when the agent stopped before it began."""
        outcome = await fut
        if outcome.status == "rejected":
            raise HistoryMutationConflictError(
                "The agent stopped before the rerun could start",
                code="not_running",
            )

    def _resolve_edit_message_index(
        self,
        msgs: list[object],
        message_idx: int,
        *,
        turn_index: int | None = None,
        user_position: int | None = None,
        branch_view: dict[int, int] | None = None,
    ) -> int | None:
        """Resolve by turn metadata or exact unique legacy-content matching."""
        return _resolve_edit_message_index(
            self,
            msgs,
            message_idx,
            turn_index=turn_index,
            user_position=user_position,
            branch_view=branch_view,
        )

    def _live_user_turns(
        self,
        *,
        branch_view: dict[int, int] | None = None,
    ) -> list[int]:
        """Return live user turn_index values in visible order.

        "Live" must match what the user actually SEES — the freshest
        subtree of the branch tree. Older subtrees that have been
        orphaned by a higher-up edit/retry must NOT contribute (their
        turns inflate positions).

        Defers to ``select_live_event_ids`` from ``session/history/replay.py``
        so this stays in lock-step with the replay logic.
        """
        return _live_user_turns(self, branch_view=branch_view)

    def _turn_index_for_user_position(
        self,
        user_position: int,
        *,
        branch_view: dict[int, int] | None = None,
    ) -> int | None:
        """Return the ``turn_index`` of the ``user_position``-th live
        user_message event, or ``None`` if it cannot be resolved.

        Live = belonging to the chosen branch of its turn under
        ``branch_view`` (or the latest subtree when ``branch_view``
        is ``None``).
        """
        return _turn_index_for_user_position(
            self,
            user_position,
            branch_view=branch_view,
        )

    def _max_branch_id_for_turn(self, turn_index: int) -> int:
        """Return the largest persisted branch ID for a turn, or zero."""
        return _max_branch_id_for_turn(self, turn_index)

    def _user_message_content_for_turn(
        self,
        turn_index: int,
        *,
        branch_view: dict[int, int] | None = None,
    ):
        """Return the ``user_message`` content recorded at the chosen
        branch of ``turn_index`` under ``branch_view``, or ``None``.

        A new answer to the turn carries it to the new branch. Without
        ``branch_view`` it is the latest branch globally.
        """
        return _user_message_content_for_turn(
            self,
            turn_index,
            branch_view=branch_view,
        )

    def _reload_conversation_under_branch_view(
        self,
        branch_view: dict[int, int],
        *,
        events=None,
        apply: bool = True,
    ):
        """Replay ``branch_view`` and optionally install it on the agent."""
        return _reload_branch_view(
            self,
            branch_view,
            replay=replay_conversation,
            events=events,
            apply=apply,
        )

    def _previous_branch_user_content(self):
        """Return the ``user_message`` content recorded for the most
        recent prior branch of ``self._turn_index``, or ``None`` if no
        such event is found.

        Used by ``regenerate_last_response`` to seed the new branch's
        ``user_message`` event with the same wording as the original
        branch (pure regen does not change the user message).
        """
        return _previous_branch_user_content(self)
