"""The record of a sub-agent run in the session of its creature."""

import asyncio
import time
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.locator import is_user_turn_message
from kohakuterrarium.core.jobs.durable import commit_records
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.message import Message, create_message, saved_message
from kohakuterrarium.modules.subagent.result import SubAgentResult
from kohakuterrarium.session.conversation.line import LOST
from kohakuterrarium.session.history.speaker import said_in
from kohakuterrarium.session.output.line import pieces_of, saved_row
from kohakuterrarium.session.store.records.conversation.lines import (
    LineRow,
    begins_anew,
)
from kohakuterrarium.session.store.records.conversation.runs import NOT_COMPACTED
from kohakuterrarium.session.store.records.conversation.snapshot import compact_state
from kohakuterrarium.session.store.records.run_facts import (
    BY_USER,
    INHERITED_COUNT,
    UNREAD,
    WRITER,
    line_of,
    with_line,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.modules.subagent.base import SubAgent

logger = get_logger(__name__)

RUNNING = "running"
_CUT_OFF = "KT ended while this sub-agent was at work."
_PREVIEW_CHARS = 500


def way_on(meta: dict[str, Any]) -> str:
    """What the user can do with a side conversation now.

    ``stop`` while it works, ``more`` when it can go on beyond the money limit that
    ended it, else ``ask`` it something further.
    """
    if meta.get("status") == RUNNING:
        return "stop"
    return "more" if (meta.get("stop_parts") or {}).get("more") else "ask"


def as_read(meta: dict[str, Any]) -> dict[str, Any]:
    """The saved ``meta`` of a run that nobody runs now: one still open was cut off."""
    if meta.get("status") == RUNNING:
        cut = {"status": "cancelled", "success": False, "error": _CUT_OFF}
        meta = {**meta, **cut}
    if meta.get("audience") == "user":
        meta = {**meta, "way_on": way_on(meta)}
    return meta


def _status(result: SubAgentResult | None) -> str:
    if result is None:
        return RUNNING
    if result.stopped:
        return "cancelled"
    return "done" if result.success else "error"


def as_said(messages: list[dict[str, Any]], meta: Any, *, runs: bool) -> Conversation:
    """The saved ``messages`` of a run as a conversation.

    In one that was cut off, so not one that ``runs``, each open call reads as cut off.
    """
    if runs or not isinstance(meta, dict) or meta.get("status") != RUNNING:
        return Conversation.of([saved_message(one) for one in messages])
    answered = {one.get("tool_call_id") for one in messages if one["role"] == "tool"}
    whole: list[dict[str, Any]] = []
    waiting: list[str] = []
    for message in [*messages, None]:
        if message is None or message["role"] != "tool":
            whole += [
                {"role": "tool", "tool_call_id": call, "content": LOST}
                for call in waiting
            ]
            waiting = []
        if message is not None:
            whole.append(message)
            calls = [call["id"] for call in message.get("tool_calls") or ()]
            waiting += [call for call in calls if call not in answered]
    return Conversation.of([saved_message(one) for one in whole])


def as_shown(
    conversation: Conversation, inherited: int, *, open_calls: bool = False
) -> list[dict[str, Any]]:
    """The messages of a run for the user, where ``by`` is who wrote one with the role
    ``user``; it is missing where nobody knows.

    ``inherited`` is how many are of its creature. ``open_calls`` keeps calls that have
    no answer yet.
    """
    rows = conversation.to_messages(
        preserve_pending_tail=open_calls, include_metadata=True
    )
    for at, row in enumerate(rows):
        known = row.pop("metadata", {})
        if row["role"] != "user":
            continue
        by = known.get(WRITER)
        if at < inherited:
            by = BY_USER if _is_typed(row["content"], known) else None
        if by:
            row["by"] = by
    return rows


def _is_typed(content: Any, metadata: dict[str, Any]) -> bool:
    """Whether the user wrote this message of a creature."""
    message = create_message("user", content, metadata=metadata)
    return (
        is_user_turn_message(message) and said_in(render_content_text(content)).by_user
    )


class RunRecord:
    """Writes one run down: every change of its conversation, and what is known of it.

    ``place`` gives the session and the name of the creature in it, which may both
    change while the sub-agent runs; the run then goes on where its creature is.
    """

    def __init__(
        self,
        child: "SubAgent",
        job_id: str,
        place: Callable[[], tuple[Any, str]],
        run: int | None = None,
    ) -> None:
        self._child = child
        self._job_id = job_id
        self._place = place
        self._started_at = time.time()
        self._ended_at: float | None = None
        self.run = run
        # The messages as the last row has them, with the place and the row itself.
        self._known: list[Message] = []
        self._at: tuple[Any, str] | None = None
        self._row: Future[int] | None = None
        self._sent: dict[str, Any] | None = None
        # What is known of the run as it was written last, but for the time it took.
        self._facts: dict[str, Any] | None = None
        self._last: Future[Any] | None = None
        self._result: SubAgentResult | None = None
        self._begun = asyncio.Event()
        # Of the thread of the store: where the run has its number.
        self._numbered: tuple[Any, str] | None = None
        # The name of its rows there.
        self._line = job_id

    def save(self, result: SubAgentResult | None = None) -> None:
        """Write what is known of the run, when that is something else than before."""
        self._result = result = result or self._result
        conversation = self._child.conversation
        if conversation.watcher != self._changed:
            conversation.watch(self._changed)
        if (meta := self._new_facts()) is not None:
            self._write(meta)
        self._begun.set()

    async def end(self, result: SubAgentResult) -> None:
        """Write the run down with its ``result``; it is in the session then."""
        self.save(result)
        if self._last is not None:
            await asyncio.wait({asyncio.wrap_future(self._last)})

    async def begun(self, run: asyncio.Task[Any]) -> None:
        """Wait until the first words of the task ``run`` are in the file, or it ended."""
        begins = asyncio.ensure_future(self._begun.wait())
        try:
            await asyncio.wait({begins, run}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            begins.cancel()
        await self.keep()

    async def keep(self) -> None:
        """Have all that was said by now in the file."""
        self.save()
        await commit_records(self._place()[0])

    def _changed(self) -> None:
        """Write how the conversation goes on, and what is not read any more with it."""
        conversation = self._child.conversation
        messages = conversation.get_messages()
        self._child.words_are_read()
        if (place := self._place()) != self._at:
            self._at, self._known, self._row, self._facts = place, [], None, None
        if place[0] is None:
            return
        pieces = pieces_of(messages, self._known)
        if self._row is not None and pieces == [(0, len(self._known))]:
            return
        if begins_anew(pieces, len(self._known)):
            pieces = messages
        sent = conversation.sent and asdict(conversation.sent)
        if sent:
            sent.pop("at")
        told = {} if sent == self._sent else {"sent": sent or {}}
        self._known, self._sent = messages, sent
        self._write(self._new_facts(), (pieces, messages, told))

    def _new_facts(self) -> dict[str, Any] | None:
        """What is known of the run now; None when it was written like that."""
        meta = self.meta(self._result)
        facts = {key: value for key, value in meta.items() if key != "duration"}
        if facts == self._facts:
            return None
        self._facts = facts
        return meta

    def _write(self, meta: dict[str, Any] | None, step: tuple | None = None) -> None:
        store, parent = place = self._place()
        if store is None:
            return
        manager = self._child.compact_manager
        compact = compact_state(manager) if manager is not None else None
        before = self._row
        try:
            done = store.submit(self._in_store, place, meta, step, before, compact)
        except Exception as e:
            logger.warning("Sub-agent run not saved", error=str(e), exc_info=True)
            return
        self._last = done
        if step is not None:
            self._row = done

    def _in_store(
        self,
        place: tuple[Any, str],
        meta: dict[str, Any] | None,
        step: tuple | None,
        before: "Future[int] | None",
        compact: dict[str, Any] | None,
    ) -> int:
        """Write a step of the conversation and ``meta`` as one; the row it stands at."""
        store, parent = place
        name, row = self._child.config.name, before.result() if before else 0
        try:
            with store.as_one():
                if place != self._numbered:
                    self.run, self._line = self._number(store, parent, name)
                if step is not None:
                    row = self._add_row(store, parent, row, step, compact)
                if meta is not None:
                    meta = {**meta, "run": self.run, **self._title(store, parent)}
                    meta = with_line(meta, self._line)
                    store.save_subagent(parent, name, self.run, meta)
        except Exception as e:
            logger.warning(
                "Sub-agent run not saved", subagent=name, error=str(e), exc_info=True
            )
            return 0
        self._numbered = place
        return row

    def _add_row(
        self, store: Any, parent: str, before: int, step: tuple, compact: Any
    ) -> int:
        pieces, messages, told = step
        lines, name = store.run_lines, self._line
        if not before:
            # The first one here, or the one before it did not reach the session.
            creature = parent if self._child.snapshot is not None else ""
            said = [saved_row(one) for one in messages]
            return lines.follow(name, said, creature, compact, told.get("sent"))
        rows = [saved_row(one) if isinstance(one, Message) else one for one in pieces]
        state = compact or NOT_COMPACTED
        return lines.add(name, LineRow(before, rows, [], 0, state, **told))

    def _number(self, store: Any, parent: str, name: str) -> tuple[int, str]:
        """The number of the run in ``store``, which may know it, and of its rows
        the name."""
        row = None
        if self.run is not None or self._numbered is not None:
            row = store.find_subagent_run(self._job_id, parent=parent)
        if row is not None:
            return row["run"], line_of(row["meta"])
        line = store.run_lines.a_name_like(self._job_id)
        return store.free_subagent_run(parent, name).run, line

    def _title(self, store: Any, parent: str) -> dict[str, Any]:
        """The title of a side conversation, which is refined in the saved record."""
        if (side := self._child.side) is None:
            return {}
        name = self._child.config.name
        saved = store.load_subagent_meta(parent, name, self.run) or {}
        return {
            "title": saved.get("title") or side.title,
            "title_source": saved.get("title_source", "heuristic"),
            "title_at_turn": saved.get("title_at_turn", 0),
        }

    def meta(self, result: SubAgentResult | None = None) -> dict[str, Any]:
        """What is known of the run; ``result`` once it is over."""
        child, so_far = self._child, result or self._child.build_result()
        if result is not None and self._ended_at is None:
            self._ended_at = time.time()
        source = child.snapshot.provenance if child.snapshot else None
        meta = {
            "job_id": self._job_id,
            "name": child.config.name,
            "run": self.run,
            "task": child.task_text,
            "audience": child.audience,
            INHERITED_COUNT: child.inherited_message_count,
            "source": source,
            **so_far.facts(),
            **child.runs_on(),
            "status": _status(result),
            "started_at": self._started_at,
            "ended_at": self._ended_at if result else None,
            "success": result.success if result else None,
            "error": result.error if result else None,
            "interrupted": so_far.interrupted,
            "cancelled": so_far.cancelled,
            "limit_reached": so_far.metadata.get("limit_reached"),
            "stop_parts": so_far.metadata.get("stop_parts"),
            "output_preview": so_far.output[:_PREVIEW_CHARS],
        }
        if child.unread:
            meta[UNREAD] = list(child.unread)
        if (side := child.side) is None:
            return meta
        store, parent = self._place()
        known = store is not None and self.run is not None
        title = self._title(store, parent) if known else {"title": side.title}
        about = {"side_turn": side.turn, "way_on": way_on(meta)}
        return side.total(meta) | title | about


__all__ = ["RUNNING", "RunRecord", "as_read", "as_said", "as_shown", "way_on"]
