"""One compaction, from the messages it covers to its one end."""

import asyncio
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.compact.aim import Aim
from kohakuterrarium.core.compact.arguments import after_compact
from kohakuterrarium.core.compact.branch import (
    capture_compact_metadata,
    live_turn_window,
    newest_turn,
    persist_compacted,
)
from kohakuterrarium.core.compact.carry import carry_over, earlier_summary
from kohakuterrarium.core.compact.from_cache import FromCache, cheaper_from_cache
from kohakuterrarium.core.compact.splice import (
    latest_user_index,
    select_compact_boundary,
    splice_conversation,
)
from kohakuterrarium.core.compact.text import summary_input, what_follows
from kohakuterrarium.core.compact.words import with_words, words_in
from kohakuterrarium.core.compact.writing import SummaryWriting
from kohakuterrarium.core.known_files.record import keep_known_files, read_known_files
from kohakuterrarium.core.memory.compaction import NOTES_CHARS, with_notes
from kohakuterrarium.core.token_ledger import count_beside, reset_context_tokens
from kohakuterrarium.errors import ConversationSealedError
from kohakuterrarium.utils.async_utils import let_loop_run
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.compact.manager import CompactManager

refusal_of = deferred("kohakuterrarium.llm.recovery.refusal:refusal_of")
logger = get_logger(__name__)


class _Skipped(Exception):
    """The compaction ends without a change, for ``reason``."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


class CompactRound:
    """One compaction of ``messages`` before ``boundary``.

    Messages that the turn adds meanwhile stay behind the summary. It tells its
    start, and then exactly one ``compact_complete`` or ``compact_skipped``.
    """

    def __init__(
        self,
        manager: "CompactManager",
        messages: list,
        boundary: int,
        size: int,
        aim: Aim,
    ) -> None:
        self._manager = manager
        self._aim = aim
        self._conversation = manager._controller.conversation
        self._messages = messages
        self._boundary = boundary
        # Tokens of the request before it.
        self._size = size
        self._number = manager._compact_count + 1
        # Why it began, where that is not plain; every notice of it has that.
        self._why = {"because": aim.because} if aim.because else {}
        # What the end tells of the summary: its writer and what that took.
        self._written: dict[str, Any] = {}
        # Tokens and cost of the summary, once they are counted.
        self.used: dict[str, Any] = {}
        # Which recorded events the summary stands for.
        self._metadata: dict[str, Any] = {}
        self._ended = False
        # Whether the summary is being put in place: from then on it is not cancelled.
        self.splicing = False
        manager.tell(
            "compact_start",
            f"Compacting context (round {self._number})",
            {"round": self._number, **self._why},
        )
        self.task = asyncio.create_task(self._run())
        # A task that is cancelled before its first step runs none of its code.
        self.task.add_done_callback(lambda _: self.close())

    def close(self) -> None:
        """Tell the end if nothing did, and leave the place to the next one."""
        self._skip("cancelled", "Compaction cancelled")
        self._manager.round_is_over(self)

    def renumber(self, renumbered: Callable[[dict], dict]) -> None:
        """Name the events as the store does that the session moved to."""
        self._metadata.update(renumbered(self._metadata))

    async def _run(self) -> None:
        try:
            await let_loop_run()
            await self._compact()
        except _Skipped as skipped:
            self._skip(skipped.reason, str(skipped))
        except ConversationSealedError:
            self._skip("sealed", "Compaction abandoned: KT shuts down")
        except asyncio.CancelledError:
            self._skip("cancelled", "Compaction cancelled")
        except Exception as e:
            logger.error("Compact failed", error=str(e), exc_info=True)
            self._skip("error", "Compaction error")

    def _skip(self, reason: str, message: str) -> None:
        if self._ended:
            return
        self._ended = True
        if reason not in ("cancelled", "sealed"):
            self._manager.rest()
        logger.info("Compact skipped", agent=self._manager._agent_name, reason=reason)
        told = {"reason": reason, "round": self._number, **self._why, **self._written}
        self._manager.tell("compact_skipped", message, told)

    async def _compact(self) -> None:
        manager, messages, boundary = self._manager, self._messages, self._boundary
        plugins, recent = manager._plugins, manager.config.keep_recent_turns
        if plugins is not None and not await plugins.should_proceed(
            "on_compact_start",
            context_length=self._conversation.get_context_length(),
        ):
            raise _Skipped("plugin_veto", "Compaction vetoed by plugin")

        # A cut behind the newest message of the user puts that one back.
        keeps_user = (
            boundary > select_compact_boundary(messages, recent)
            or (latest_user_index(messages) or 0) < boundary
        )
        captured = await self._capture(
            live_turn_window(messages, boundary) if keeps_user else recent
        )
        text = await asyncio.to_thread(summary_input, captured)
        text += what_follows(messages[boundary:])
        summary = await self._summarize(text, captured)
        summary = await self._with_what_must_stay(summary, captured, keeps_user)

        await manager._controller.answer_stands.wait()
        # No await until the end is told: the change and its record are one step.
        self.splicing = True
        self._put_in_place(summary, captured, keeps_user)
        if manager._session_store is not None:
            await persist_compacted(
                manager._session_store,
                manager._agent_name,
                manager._agent,
                self._conversation,
                manager._compact_count,
                manager._last_compact_time,
            )
        logger.info(
            "Compact complete",
            agent=manager._agent_name,
            messages_compacted=boundary - 1,
            compact_round=self._number,
        )
        if plugins is not None:
            await plugins.notify(
                "on_compact_end", summary=summary, messages_removed=boundary - 1
            )

    async def _capture(self, live_turns: int) -> list:
        """What the summary covers, with the events behind it.

        A store replaced meanwhile numbers the events differently, in the messages
        too, so the capture repeats from those against the new one.
        """
        manager = self._manager
        while True:
            store = manager._session_store
            captured = self._messages[1 : self._boundary]
            try:
                metadata = await capture_compact_metadata(
                    store,
                    manager._agent_name,
                    manager._agent,
                    captured,
                    live_turns,
                    self._number,
                    newest_turn(self._messages),
                )
            except Exception:
                if store is manager._session_store:
                    raise
            else:
                if store is manager._session_store:
                    self._metadata = metadata
                    return captured
            self._messages = self._conversation.get_messages()

    async def _summarize(self, text: str, captured: list) -> str:
        """Have the summary written, and tell what that took and what went wrong.

        ``text`` is what ``captured`` says; the model that has read it may be asked.
        """
        manager, aim = self._manager, self._aim
        window = manager.config.max_tokens

        async def behind() -> FromCache | None:
            return aim.behind or await cheaper_from_cache(
                manager._controller,
                captured,
                self._messages[self._boundary :],
                text,
                aim.summary,
                window,
                manager.unfit,
            )

        writing = SummaryWriting(manager._llm, aim.summary, window, behind)
        why = "The model answered with nothing"
        try:
            if summary := await writing.write(text, aim.compact_model):
                return summary
        except Exception as e:
            also = ""
            if writing.failed:
                also = " ({model} before it: {error})".format(**writing.failed)
            refusal = refusal_of(e, manager._llm)
            why = f"{refusal.plain()}\n" if refusal else ""
            why += f"Summarization LLM call failed: {e}{also}"
        finally:
            self._written = writing.told()
            if writing.used:
                self._written |= count_beside(manager._agent, writing.used)
                self.used = writing.used
                if manager.on_used is not None:
                    manager.on_used(writing.used)
        logger.error("Summary failed", agent=manager._agent_name, error=why)
        said = "Summarization failed, the context is unchanged"
        if aim.because:
            # Nobody waits for it, and what the user does next works as before.
            self._written["error"] = why
            raise _Skipped("summary_failed", said)
        manager.tell(
            "processing_error",
            f"[CompactError] {said}",
            {"error_type": "CompactError", "error": why},
        )
        raise _Skipped("summary_failed", said)

    async def _with_what_must_stay(
        self, summary: str, captured: list, keeps_user: bool
    ) -> str:
        """The summary with exact values it left out and with the user's own words."""
        room = self._aim.carried
        summary = await asyncio.to_thread(
            carry_over, earlier_summary(captured), summary, room
        )
        if keeps_user and (kept := latest_user_index([None, *captured])):
            captured = [*captured[: kept - 1], *captured[kept:]]
        words = await asyncio.to_thread(words_in, captured)
        return await asyncio.to_thread(with_words, summary, words, room)

    def _put_in_place(self, summary: str, captured: list, keeps_user: bool) -> None:
        """Put the summary where its messages stood, and tell it."""
        manager, conversation = self._manager, self._conversation
        agent, controller = manager._agent, manager._controller
        # A sub-agent has no place of its own in the state of the session.
        if agent is None:
            read_known_files(controller)
        else:
            keep_known_files(agent)
        source_path = self._metadata["compact_source_path"]
        source_path = {tuple(pair) for pair in source_path} if source_path else None
        noted = with_notes(agent, summary, source_path, manager.config.max_tokens)
        if controller.conversation is not conversation or not splice_conversation(
            conversation,
            self._boundary,
            noted.text,
            self._number,
            expected_content=captured,
            retain_latest_user=keeps_user,
            source_path=source_path,
            result_event_ids=set(self._metadata["compact_result_event_ids"]),
            notes_chars=noted.added,
        ):
            raise _Skipped(
                "conversation_changed", "Conversation changed while summarizing"
            )
        manager.was_compacted(self._size)
        noted.mark_seen(agent)
        reset_context_tokens(agent)
        try:
            after_compact(controller, agent)
        except Exception as e:
            logger.warning("Kept messages not shortened", error=str(e), exc_info=True)
        self._ended = True
        manager.tell(
            "compact_complete",
            f"Context auto-compact done (round {self._number})",
            {
                **self._metadata,
                **self._why,
                "summary": noted.text,
                NOTES_CHARS: noted.added,
                **self._written,
                "context_tokens": 0,
            },
        )
