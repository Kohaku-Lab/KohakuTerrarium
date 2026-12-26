"""Read the event log as a conversation: who said what, which tools were called."""

import json
from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from kohakuterrarium.core.events import EventType
from kohakuterrarium.core.memory.model import SESSION
from kohakuterrarium.llm.message import content_display_text
from kohakuterrarium.session.history.assistant import project_assistant_rounds
from kohakuterrarium.session.given import WRITTEN_BY
from kohakuterrarium.session.history.branch_paths import index_parent_paths
from kohakuterrarium.session.pearls.made import PearlRef, pearls_by_call
from kohakuterrarium.session.store.events.digest import job_of
from kohakuterrarium.session.store.events.tally import event_failed
from kohakuterrarium.session.history.replay import (
    _clean_tool_name,
    compact_covered_event_ids,
    dedupe_adjacent_duplicate_events,
    select_live_event_ids,
)

USER = "user"
CREATURE = "creature"
UNKNOWN_SOURCE = "unknown"

_SOURCES = {
    "web": "chat",
    "chat": "chat",
    "cli": "cli",
    "tui": "cli",
    "mcp": "mcp",
    "mcp_feedback": "mcp",
    "programmatic": "programmatic",
}
# Folded input that no user wrote is recorded with the type of its event.
_NOT_FROM_USER = frozenset(
    {"trigger", "creature_output", "timer", "happening", "idle", "resume"}
)
# Arguments that say what a call is about, the most telling one first.
_MAIN_ARGUMENTS = (
    "command",
    "code",
    "pattern",
    "query",
    "url",
    "file_path",
    "path",
    "task",
    "message",
)
_PLACE = ("type", "event_id", "ts", "turn_index", "branch_id", "parent_branch_path")
# Never part of a record, and most of what a log weighs.
_HEAVY = frozenset({"output", "tool_metadata", "canvas_preview", "change", "summary"})
_READ_TYPES = frozenset(
    {
        "user_message",
        "user_input_injected",
        "inbound_message",
        "activity:wire_inbound",
        "trigger_fired",
        "text_chunk",
        "text",
        "assistant_round_start",
        "assistant_message",
        "tool_call",
        "tool_result",
        "subagent_call",
        "subagent_result",
        "slip",
        "memory_changed",
        "compact_replace",
        "compact_complete",
    }
)
_TEXT_ENDS = frozenset(
    {"processing_start", "processing_complete", "assistant_round_start"}
)
# Notices and full messages of others that still wait for their counterpart.
_WAITING = 64
_PROBE_CHARS = 200


@dataclass(frozen=True)
class ConversationRecord:
    """One event of a conversation, without any tool output.

    ``kind`` is ``message``, ``tool``, ``slip``, ``memory`` or ``compaction``.
    ``sender`` is ``user``, ``creature`` or the name of another creature, and
    empty for what nobody wrote, such as a timer. ``text`` is the message, the
    main argument of a tool, or the new text of a memory entry; ``name`` the
    tool, the entry or the key of the slip. ``source`` tells where a user's
    message came in (``chat``, ``cli``, ``mcp``, ``programmatic``), and is
    ``unknown`` in sessions that did not record it; of a slip it is the plugin or
    part of KT that added it, of a memory entry its place, ``session``, ``team``
    or ``kept``.
    ``visible`` tells whether the creature still has the
    event in its context. ``written_by`` names the person who wrote a user's message
    when that was somebody else, who gave the session. ``pearls`` are the versions that
    a call of a tool made.
    """

    event_id: int
    time: float
    turn: int
    kind: str
    sender: str = ""
    text: str = ""
    name: str = ""
    source: str = ""
    ok: bool = True
    visible: bool = True
    written_by: str = ""
    pearls: tuple[PearlRef, ...] = ()


def read_conversation(
    store: Any,
    agent: str,
    branch_view: Mapping[int, int] | None = None,
    made: Mapping[str, tuple[PearlRef, ...]] | None = None,
) -> list[ConversationRecord]:
    """The conversation ``agent`` recorded in ``store``, oldest first (blocking).

    ``made`` is what :func:`pearls_by_call` gives, for a ``store`` that is only a view.
    """
    rows = [_slim(event) for event in store.get_events(agent)]
    if made is None:
        made = pearls_by_call(store, agent, dict(branch_view) if branch_view else None)
    return conversation_records(rows, branch_view, made)


def conversation_records(
    events: Iterable[dict[str, Any]],
    branch_view: Mapping[int, int] | None = None,
    made: Mapping[str, tuple[PearlRef, ...]] | None = None,
) -> list[ConversationRecord]:
    """What happened on the live branch of ``events``, oldest first.

    ``made`` has the pearls that calls made, by the id of the call.
    """
    rows = dedupe_adjacent_duplicate_events(events)
    view = dict(branch_view) if branch_view else None
    paths = index_parent_paths(rows)
    live = select_live_event_ids(rows, branch_view=view, parent_paths=paths)
    covered = compact_covered_event_ids(rows, view, parent_paths=paths)
    cleared = max(
        (
            row["event_id"]
            for row in rows
            if row.get("type") == "context_cleared" and row.get("event_id") in live
        ),
        default=0,
    )
    builder = _Builder(covered, cleared, made or {})
    for row in project_assistant_rounds(rows, live):
        if row.get("event_id") in live:
            builder.add(row)
    builder.end_text()
    return [r for r in builder.records if r.kind != "message" or r.text.strip()]


def main_argument(args: Any) -> str:
    """The argument that tells most about a call; the whole of ``args`` without one."""
    if not isinstance(args, Mapping):
        return "" if args is None else str(args)
    for name in _MAIN_ARGUMENTS:
        value = args.get(name)
        if isinstance(value, str) and value:
            return value
    for value in args.values():
        if isinstance(value, str) and value:
            return value
    return json.dumps(dict(args), ensure_ascii=False, default=str) if args else ""


def _slim(event: dict[str, Any]) -> dict[str, Any]:
    """``event`` without what no record needs."""
    if event.get("type") in _READ_TYPES:
        return {key: value for key, value in event.items() if key not in _HEAVY}
    return {key: event[key] for key in _PLACE if key in event}


class _Builder:
    """Turns live events, in order, into records."""

    def __init__(
        self,
        covered: set[int],
        cleared: int,
        made: Mapping[str, tuple[PearlRef, ...]],
    ) -> None:
        self.records: list[ConversationRecord] = []
        self._covered = covered
        self._cleared = cleared
        self._made = made
        self._calls: dict[str, int] = {}
        self._text: list[str] = []
        self._text_row: dict[str, Any] = {}
        # Record of the reply being read, the text it showed, and whether it called.
        self._reply = -1
        self._shown: list[str] = []
        self._called = False
        # Records of what others sent: short notices, and messages in full.
        self._notices: deque[int] = deque(maxlen=_WAITING)
        self._messages: deque[int] = deque(maxlen=_WAITING)

    def add(self, row: dict[str, Any]) -> None:
        kind = row.get("type")
        if kind in ("text_chunk", "text"):
            self._add_text(row)
            return
        if kind in _TEXT_ENDS or kind in _READ_TYPES:
            self.end_text()
        match kind:
            case "user_message" | "user_input_injected":
                self._add_input(row)
            case "assistant_message":
                self._add_reply(row)
            case "assistant_round_display":
                self._shown.append(str(row.get("content") or ""))
            case "assistant_round_end":
                self._end_reply()
            case "inbound_message":
                sender = str(row.get("from") or "")
                self._add_message(row, sender, _text_of(row.get("content")))
            case "activity:wire_inbound":
                sender = str(row.get("from") or "")
                self._add_notice(row, sender, _text_of(row.get("content_preview")))
            case "trigger_fired":
                sender = str(row.get("sender") or "")
                self._add_notice(row, sender, _text_of(row.get("content")))
            case "tool_call":
                text = main_argument(row.get("args"))
                self._add_call(row, _clean_tool_name(row), text)
            case "subagent_call":
                self._add_call(
                    row, str(row.get("name") or ""), str(row.get("task") or "")
                )
            case "tool_result" | "subagent_result":
                self._end_call(row)
            case "slip":
                self._put(
                    row,
                    "slip",
                    text=str(row.get("slip_text") or ""),
                    name=str(row.get("key") or ""),
                    source=str(row.get("source") or ""),
                )
            case "memory_changed":
                self._put(
                    row,
                    "memory",
                    sender=str(row.get("by") or CREATURE),
                    text=str(row.get("text") or ""),
                    name=str(row.get("note") or ""),
                    source=str(row.get("where") or SESSION),
                )
            case "compact_replace":
                self._put(row, "compaction")

    def end_text(self) -> None:
        """Record the streamed text of a reply that has no complete message."""
        text = "".join(self._text)
        self._text.clear()
        if text.strip():
            self._put(self._text_row, "message", sender=CREATURE, text=text)

    def _add_text(self, row: dict[str, Any]) -> None:
        if not self._text:
            self._text_row = row
        self._text.append(str(row.get("content") or ""))

    def _add_input(self, row: dict[str, Any]) -> None:
        text = _text_of(row.get("content"))
        origin = str(row.get("source") or "")
        if origin in _NOT_FROM_USER:
            self._add_message(row, "", text)
            return
        if not text:
            return
        if not origin and self._fill_notice("", text, by_name=True):
            return
        source = _SOURCES.get(origin, origin) or UNKNOWN_SOURCE
        index = self._put(
            row,
            "message",
            sender=USER,
            text=text,
            source=source,
            written_by=str(row.get(WRITTEN_BY) or ""),
        )
        if not origin:
            self._messages.append(index)

    def _add_reply(self, row: dict[str, Any]) -> None:
        message = row.get("message")
        if not row.get("_assistant_projected") or not isinstance(message, dict):
            return
        content = message.get("content")
        self._shown.clear()
        self._called = False
        index = self._put(row, "message", sender=CREATURE, text=_text_of(content))
        written_out = isinstance(content, str) and not message.get("tool_calls")
        self._reply = index if written_out else -1

    def _end_reply(self) -> None:
        """Leave out the calls a reply wrote into its text."""
        shown = "".join(self._shown)
        if self._reply >= 0 and (shown or self._called):
            self.records[self._reply] = replace(self.records[self._reply], text=shown)
        self._reply = -1

    def _add_message(self, row: dict[str, Any], sender: str, text: str) -> None:
        """A message of another creature or a trigger, with its full text."""
        if not text:
            return
        if self._fill_notice(sender, text):
            return
        wired = row.get("event_type") == EventType.CREATURE_OUTPUT
        if not (wired and self._replace_notice(sender, text, row.get("turn_index"))):
            self._messages.append(self._put(row, "message", sender=sender, text=text))

    def _fill_notice(self, sender: str, text: str, *, by_name: bool = False) -> bool:
        """Give the notice of this message its full text, if there is one."""
        for at in self._notices:
            notice = self.records[at]
            if _announces(notice, sender, text, by_name=by_name):
                self._notices.remove(at)
                self.records[at] = replace(
                    notice, sender=sender or notice.sender, text=text
                )
                return True
        return False

    def _replace_notice(self, sender: str, text: str, turn: Any) -> bool:
        """Put what the creature read in place of a notice that shows other words.

        Wiring with a prompt of its own may leave out what the notice shows. A
        delivery waits for the next turn at most.
        """
        for at in self._notices:
            notice = self.records[at]
            if notice.sender == sender and notice.turn >= (turn or 0) - 1:
                self._notices.remove(at)
                self.records[at] = replace(notice, text=text)
                return True
        return False

    def _add_notice(self, row: dict[str, Any], sender: str, text: str) -> None:
        """A shortened notice of a message that may also be recorded in full."""
        if not text:
            return
        index = self._put(row, "message", sender=sender, text=text)
        for at in self._messages:
            message = self.records[at]
            as_user = message.sender == USER
            known = "" if as_user else message.sender
            if _announces(self.records[index], known, message.text, by_name=as_user):
                self._messages.remove(at)
                self.records.pop()
                self.records[at] = replace(message, sender=known or sender, source="")
                return
        self._notices.append(index)

    def _add_call(self, row: dict[str, Any], name: str, text: str) -> None:
        job = job_of(row)
        index = self._put(
            row,
            "tool",
            sender=CREATURE,
            text=text,
            name=name,
            pearls=self._made.get(job, ()),
        )
        self._called = True
        if job:
            self._calls[job] = index

    def _end_call(self, row: dict[str, Any]) -> None:
        index = self._calls.get(job_of(row))
        if index is None:
            return
        self.records[index] = replace(self.records[index], ok=not event_failed(row))

    def _put(self, row: dict[str, Any], kind: str, **fields: Any) -> int:
        event_id = row["event_id"]
        turn = row.get("turn_index")
        if not isinstance(turn, int):
            # Such as a change of a kept note, which belongs to no turn of a branch.
            turn = self.records[-1].turn if self.records else 0
        self.records.append(
            ConversationRecord(
                event_id=event_id,
                time=float(row.get("ts") or 0.0),
                turn=turn,
                kind=kind,
                visible=event_id > self._cleared and event_id not in self._covered,
                **fields,
            )
        )
        return len(self.records) - 1


def _text_of(content: Any) -> str:
    return content_display_text(content) if isinstance(content, (str, list)) else ""


def _announces(
    notice: ConversationRecord, sender: str, text: str, *, by_name: bool
) -> bool:
    """Whether ``notice`` announces the message ``text`` of ``sender``.

    ``by_name`` asks for a text that names the notice's sender, as messages do
    that sessions without sources recorded like the user's own.
    """
    if by_name and (not notice.sender or notice.sender not in text):
        return False
    if sender and notice.sender and sender != notice.sender:
        return False
    start = notice.text.partition("\n")[0].partition("…")[0][:_PROBE_CHARS].strip()
    return bool(start) and start in text


__all__ = [
    "ConversationRecord",
    "conversation_records",
    "main_argument",
    "read_conversation",
]
