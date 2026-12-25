"""What reaches a creature from elsewhere: the messages of other creatures in its transcript,
and the rows of the live region that say what still waits for it. Messages that were taken
together, or wait together, are one cell that opens to them. Mixed into ``CreatureView``, which
owns the document, the queued input (``_queued``) and the focus.
"""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import groupby
from typing import Any

from kohakutui import App
from kohakutui.ui import Cell, Node, Text
from rich.cells import cell_len

from kohakuterrarium.terminal.ktui.format import one_line, said_line, waiting_line
from kohakuterrarium.terminal.ktui.view.transcript import Transcript
from kohakuterrarium.terminal.ktui.room.lines import called
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.llm.message import content_display_text

# rows of the live region that say what waits for the creature
WAITING_ROWS = 6
# a message this long, or of several lines, is folded
LINE_MAX = 100
# kinds of waiting events that are words of another creature
MESSAGES = ("message", "wire", "channel")
_NOTE = re.compile(
    r"(?P<line>^|\n)\[Note: the sender (?:finished this turn without a written answer"
    r"|did not finish this turn\. It (?P<how>failed|was stopped|was interrupted)"
    r"(?:: (?P<why>[^\n]*?))?)\.?\]\s*$"
)


@dataclass(frozen=True)
class Inbound:
    """A message of another creature, sent directly or to a ``channel``; ``answers`` names
    who wrote the message it answers, and ``quote`` is how that one begins."""

    sender: str
    channel: str
    text: str
    answers: str = ""
    quote: str = ""

    @property
    def place(self) -> str:
        return f"#{self.channel}" if self.channel else say("direct")

    @property
    def source(self) -> str:
        if not self.channel:
            return self.sender
        return f"{self.place} · {self.sender}" if self.sender else self.place

    @property
    def quoted(self) -> str:
        """The line above an answer, with its line end; empty for another message."""
        return f"{answered_line(self.answers, self.quote)}\n" if self.answers else ""


def answered_line(sender: str, text: str) -> str:
    """``↳ bob: how it begins``, the message that another one answers."""
    begins = f"↳ {sender}: "
    return begins + said_line(text, max(1, LINE_MAX - cell_len(begins)))


def readable_note(text: str) -> str:
    """``text`` with what KT added about its sender's turn in the language of the reader."""
    note = _NOTE.search(text)
    if not note:
        return text
    why = note["why"] or ""
    match note["how"]:
        case None:
            told = say("(finished without a written answer)")
        case "failed":
            told = say("(did not finish: {why})", why=why)
        case "was stopped":
            told = say("(was stopped: {why})", why=why)
        case _:
            told = say("(was interrupted)")
    return text[: note.start()] + note["line"] + told


def _answered(data: dict) -> tuple[str, str]:
    quote = data.get("quote") or {}
    return called(quote), str(quote.get("text", "") or "")


def inbound_of(data: dict) -> Inbound:
    """The message a ``wire_inbound`` or a channel's ``trigger_fired`` tells of."""
    channel = str(data.get("channel", "") or "")
    if channel:
        text = content_display_text(data.get("content", ""))
        sender = called(data)
        return Inbound(sender, channel, text, *_answered(data))
    text = readable_note(str(data.get("content_preview", "") or ""))
    return Inbound(str(data.get("from", "") or ""), "", text)


def heading(messages: list[Inbound]) -> str:
    """``alice · 6 messages`` or ``4 messages · alice ×3, carol ×1``."""
    if len(messages) == 1:
        return messages[0].source
    senders = Counter(m.sender or m.place for m in messages)
    count = many(len(messages), "{n} message", "{n} messages")
    if len(senders) == 1:
        return f"{next(iter(senders))} · {count}"
    return f"{count} · " + ", ".join(f"{who} ×{n}" for who, n in senders.items())


def listing(messages: list[Inbound]) -> str:
    """Every message in full, in the order it came, after where it was sent."""
    if len(messages) == 1:
        return messages[0].quoted + messages[0].text
    several = len({m.sender or m.place for m in messages}) > 1
    marks = [f"{m.sender}  {m.place}" if several else m.place for m in messages]
    width = max(map(cell_len, marks)) + 2
    return "\n".join(
        mark
        + " " * (width - cell_len(mark))
        + (m.quoted + m.text.strip()).replace("\n", "\n" + " " * width)
        for mark, m in zip(marks, messages)
    )


def _folded(messages: list[Inbound]) -> dict[str, Any]:
    last = messages[-1]
    mark = f"↳ {last.answers} · " if last.answers else ""
    return {
        "title": heading(messages),
        "collapsed": True,
        "summary": mark + said_line(last.text, LINE_MAX),
    }


@dataclass
class _Taken:
    """The open cell of the messages the creature takes at one step."""

    cell: Node
    body: Node
    messages: list[Inbound] = field(default_factory=list)


@dataclass
class _Row:
    """A row of the live region; ``body`` is the text inside a folded one."""

    key: tuple[str, bool]
    node: Node
    body: Node | None


class InboundCells:
    app: App
    doc: Transcript
    focused: bool
    _queued: dict[str, tuple[str, Node | None]]

    def _init_inbound(self) -> None:
        self._taken: _Taken | None = None
        # events from elsewhere that wait for the creature, and their rows
        self._waiting: list[dict] = []
        self._waiting_rows: list[_Row] = []

    # -- taken ------------------------------------------------------------

    def _inbound(self, message: Inbound) -> None:
        if self._taken is None:
            self._assistant_end()
            cell = self.doc.add(Cell(role="system", icon="←"))
            self._taken = _Taken(cell, cell.add(Text("")))
        taken = self._taken
        taken.messages.append(message)
        if len(taken.messages) == 1 and one_line(message.text, LINE_MAX) == (
            message.text.strip()
        ):
            line = {
                "text": f"{message.source}: {said_line(message.text, LINE_MAX)}",
                "tone": "attention",
            }
            quote = {"text": message.quoted, "tone": "muted"}
            taken.body.update(spans=[quote, line] if message.quoted else [line])
            return
        taken.body.update(value=listing(taken.messages), tone="muted", spans=None)
        taken.cell.update(tone="attention", **_folded(taken.messages))

    def _inbound_end(self) -> None:
        """What follows stands under these messages: a later one starts a new cell."""
        taken, self._taken = self._taken, None
        if taken is not None:
            taken.cell.seal()

    # -- waiting ----------------------------------------------------------

    def wait_for(self, waiting: list[dict]) -> None:
        """Shows what waits in the creature's queue beside the messages sent from here."""
        self._waiting = list(waiting)
        self._waiting_draw()

    def waiting_elsewhere(self) -> list[dict]:
        return [w for w in self._waiting if str(w.get("id", "")) not in self._queued]

    @property
    def waiting_ids(self) -> set[str]:
        return {str(w.get("id", "")) for w in self._waiting}

    @property
    def unsent(self) -> list[dict]:
        """The user's messages that a restart left unsent."""
        return [w for w in self._waiting if w.get("unsent")]

    def take_unsent(self) -> dict | None:
        """Forgets the newest of :attr:`unsent` and returns it (the caller cancels it in KT)."""
        taken = self.unsent[-1:]
        self.wait_for([w for w in self._waiting if w not in taken])
        return taken[0] if taken else None

    def _waiting_draw(self) -> None:
        """A row whose place did not change is updated, so an opened one stays open."""
        if not self.focused:
            self._waiting_clear()
            return
        rows = list(_waiting_rows(self.waiting_elsewhere()))
        more = sum(len(items) for items in rows[WAITING_ROWS:])
        kept = 0
        for items, row in zip(rows[:WAITING_ROWS], self._waiting_rows):
            if row.key != _key(items):
                break
            kept += 1
        self._waiting_clear(kept)
        for items, row in zip(rows, self._waiting_rows):
            if row.body is not None:
                messages = _messages(items)
                row.node.update(**_folded(messages))
                row.body.update(value=listing(messages))
        self._waiting_rows += [self._waiting_row(r) for r in rows[kept:WAITING_ROWS]]
        if more:
            text = Text(say("  … {more} more queued", more=more), tone="faint")
            node = self.app.live.add(text)
            self._waiting_rows.append(_Row(("more", False), node, None))

    def _waiting_row(self, items: list[dict]) -> _Row:
        if len(items) == 1:
            line, tone = waiting_line(items[0])
            node, body = self.app.live.add(Text(line, tone=tone)), None
        else:
            messages = _messages(items)
            spec = Cell(
                role="system", detail=_waits(items), tone="faint", **_folded(messages)
            )
            node = self.app.live.add(spec)
            body = node.add(Text(listing(messages), tone="faint"))
        return _Row(_key(items), node, body)

    def _waiting_clear(self, keep: int = 0) -> None:
        for row in self._waiting_rows[keep:]:
            row.node.remove()
        del self._waiting_rows[keep:]


def _waiting_rows(waiting: Iterable[dict]) -> Iterable[list[dict]]:
    """The events of each row: messages that follow each other share one, those that are
    read later another."""

    def together(item: dict) -> tuple[bool, bool]:
        return item.get("kind") in MESSAGES, bool(item.get("later"))

    for (messages, _later), items in groupby(waiting, together):
        if messages:
            yield list(items)
        else:
            yield from ([item] for item in items)


def _key(items: list[dict]) -> tuple[str, bool]:
    return str(items[0].get("id", "")), len(items) > 1


def _waits(items: list[dict]) -> str:
    return say("reads later") if items[0].get("later") else say("queued")


def _messages(items: list[dict]) -> list[Inbound]:
    return [
        Inbound(
            str(w.get("from", "") or ""),
            str(w.get("channel", "") or ""),
            str(w.get("preview", "") or ""),
            *_answered(w),
        )
        for w in items
    ]
