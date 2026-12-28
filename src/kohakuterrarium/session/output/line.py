"""Record what becomes of a conversation, change by change."""

from collections.abc import Callable, Iterator
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import asdict
from typing import Any

from kohakuterrarium.llm.message import Message
from kohakuterrarium.core.conversation.mend import normalize_tool_names
from kohakuterrarium.session.store.records.conversation.lines import (
    LineRow,
    Piece,
    begins_anew,
)
from kohakuterrarium.session.store.records.conversation.snapshot import (
    branch_path,
    compact_state,
    snapshot_tag,
)


def pieces_of(messages: list[Message], known: list[Message]) -> list[Any]:
    """``messages`` as ranges of ``known`` and as messages that are not in it."""
    count = len(known)
    if messages[:count] == known and all(
        map(lambda one, other: one is other, messages, known)
    ):
        return ([(0, count)] if count else []) + messages[count:]
    places = {id(message): at for at, message in enumerate(known)}
    found: list[Any] = []
    for message in messages:
        at = places.get(id(message))
        if at is None:
            found.append(message)
        elif found and isinstance(found[-1], tuple) and found[-1][1] == at:
            found[-1] = found[-1][0], at + 1
        else:
            found.append((at, at + 1))
    return found


def saved_row(message: Message) -> dict[str, Any]:
    """``message`` as a row of a conversation has it."""
    row = normalize_tool_names([message.to_dict()])[0]
    return {**row, "metadata": dict(message.metadata)} if message.metadata else row


class LineOutputMixin:
    """Write a row for every change of the conversation, behind the events it holds."""

    _agent: Any
    _store: Any
    _event_key_prefix: str
    _submit_store_write: Callable[..., Future]
    _assistant_round_anchor: Future | None

    def _init_line(self) -> None:
        # The messages as the last row left them, and the row.
        self._line_known: list[Message] = []
        self._line_row: Future | None = None
        self._line_sent: dict[str, Any] | None = None
        # The newest event from before the messages that are being written.
        self._before_written: Future | None = None

    def _go_on_from(self, messages: list[Message], number: int) -> None:
        """``messages`` are what the row ``number`` says."""
        self._line_known = list(messages)
        self._line_row = Future()
        self._line_row.set_result(number)
        self._line_sent = None

    @contextmanager
    def writing_messages(self) -> Iterator[None]:
        """Messages are being written that the conversation has only afterwards.

        A row written meanwhile, as for a compaction, does not claim to have what the
        log says of them.
        """
        self._before_written = self._submit_store_write(
            self._store.agent_max_event_id, self._event_key_prefix
        )
        try:
            yield
        finally:
            self._before_written = None

    def _rebind_written(self, event_id: Callable[[int], int | None] | None) -> None:
        """Name the event before the messages that are being written as the copy does."""
        before, self._before_written = self._before_written, None
        if before is None or before.exception() is not None or event_id is None:
            return
        if (number := event_id(before.result())) is not None:
            self._before_written = Future()
            self._before_written.set_result(number)

    def line_renumbered(self) -> None:
        """The messages have changed as the rows of the store have; no row says it."""
        if self._line_row is not None:
            self._line_known = self._agent.controller.conversation.get_messages()

    def line_changed(self) -> None:
        """Note how the conversation goes on from the last row."""
        agent = self._agent
        conversation = agent.controller.conversation
        messages = conversation.get_messages()
        comes_back = conversation.origin is not None
        if comes_back:
            self._go_on_from(*conversation.origin)
            conversation.origin = None
        pieces = pieces_of(messages, self._line_known)
        known = len(self._line_known)
        is_same = pieces == ([(0, known)] if known else [])
        if is_same and not comes_back:
            return
        starts = self._line_row is None and all(
            one.role == "system" for one in messages
        )
        if starts:
            # A prompt that nothing follows is told with the first message.
            return
        # What the model has said so far of an open answer is not in the conversation.
        opened = getattr(self, "_assistant_round_anchor", None)
        last = pieces[-1] if pieces else None
        is_answer = isinstance(last, Message) and last.role == "assistant"
        if is_answer or not agent.loop.asks:
            opened = None
        if begins_anew(pieces, known):
            pieces = messages
        # One that has not started yet has no count of its own.
        manager = getattr(agent, "compact_manager", None)
        compact = manager and compact_state(manager)
        if all(message.role == "system" for message in messages):
            compact = {"compact_count": 0, "last_compact_time": 0.0}
        sent = conversation.sent and asdict(conversation.sent)
        at = sent.pop("at") if sent else None
        self._line_known = messages
        self._line_row = self._submit_store_write(
            self._write_line,
            self._store,
            self._event_key_prefix,
            self._line_row,
            pieces,
            messages,
            opened,
            self._before_written,
            is_same,
            is_told=sent == self._line_sent,
            path=branch_path(tag := snapshot_tag(agent)) or [],
            compact=compact,
            cutoff=tag["context_cutoff_event_id"],
            sent=sent or {},
            sent_at=at,
        )
        self._line_sent = sent

    def _write_line(
        self,
        store: Any,
        name: str,
        before: Future | None,
        pieces: list[Any],
        messages: list[Message],
        opened: Future | None,
        before_written: Future | None,
        is_same: bool,
        *,
        is_told: bool,
        **fields: Any,
    ) -> int:
        try:
            goes_on = before.result() if before is not None else 0
        except Exception:
            # The row before did not reach the store: this one holds everything.
            goes_on = 0
        if not goes_on:
            pieces, is_same = messages, False
        if is_same and goes_on == store.lines.last(name):
            # It came back to where the session stands.
            return goes_on
        if is_told and pieces is not messages:
            fields["sent"] = None
        rows: list[Piece] = [
            saved_row(one) if isinstance(one, Message) else one for one in pieces
        ]
        upto = store.agent_max_event_id(name)
        after = opened.result()[1] - 1 if opened else upto
        if before_written is not None and not before_written.exception():
            after = min(after, before_written.result())
        if not fields["compact"]:
            fields["compact"] = store.lines.compact_at(name, goes_on)
        row = LineRow(of=goes_on, pieces=rows, after=after, upto=upto, **fields)
        return store.lines.add(name, row)


__all__ = ["LineOutputMixin", "pieces_of", "saved_row"]
