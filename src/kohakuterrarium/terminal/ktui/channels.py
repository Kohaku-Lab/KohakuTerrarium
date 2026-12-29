"""A channel tab: one graph channel's traffic in a document of its own, and sending to it.

Opening the tab reads the end of what the session recorded of the channel, with a mark that
loads what is older, then follows ``CHANNEL_MESSAGE`` engine events for that channel. While
the tab is shown, the composer sends to the channel as ``human`` (the web's channel view does
the same). A message that was picked with ctrl+↑ has keys to answer it, to mark it as a
decision, to copy it and, where some read it later, to have them read it now. What is new
and what was decided the session knows (``room/``).
"""

import asyncio
from collections.abc import Iterable, Iterator
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Cell, Component, Markdown, Node, Text
from rich.cells import cell_len

from kohakuterrarium.terminal.ktui.format import said_at
from kohakuterrarium.terminal.ktui.keys.stack import CHAT
from kohakuterrarium.terminal.ktui.models.called import model_name
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.room.called import call_lines
from kohakuterrarium.terminal.ktui.room.lines import (
    HUMAN,
    by_user,
    called,
    came_and_went,
    day_line,
    day_of,
    new_line,
)
from kohakuterrarium.terminal.ktui.room.later import (
    Readers,
    later_line,
    readers,
    shown_under,
)
from kohakuterrarium.terminal.ktui.view.transcript import CATCH_UP_CELLS, Transcript
from kohakuterrarium.terminal.ktui.view.inbound import answered_line
from kohakuterrarium.terminal.ktui.view.state import named
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.session.store.records.rooms import is_decision, to_user
from kohakuterrarium.terrarium.events import EventFilter, EventKind
from kohakuterrarium.terrarium.graph.topology import Attendance
from kohakuterrarium.terrarium.service.dto import SentToChannel
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

# messages read at a time
PAGE = 200
# messages shown above one that was looked for
BEFORE_FOUND = 2
# the action of the mark of older messages
OLDER = "channel:older"
ACTIONS = [
    {"key": "r", "label": "answer", "value": "channel:answer"},
    {"key": "d", "label": "decision", "value": "channel:decide"},
    {"key": "c", "label": "copy", "value": "channel:copy"},
]
READ_NOW = {"key": "n", "label": "read it now", "value": "channel:now"}


def _row(message: Any) -> dict[str, Any]:
    """A message of the running channel in the form of a recorded one."""
    return {
        "sender": message.sender,
        "sender_id": message.sender_id,
        "content": message.content,
        "message_id": message.message_id,
        "timestamp": message.timestamp,
        "quote": message.quote,
        "model": message.model,
        "metadata": message.metadata,
    }


def _key(row: dict[str, Any]) -> str:
    return str(row.get("message_id") or f"{said_at(row)} {row.get('sender', '')}")


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [p.get("text", "") for p in content if isinstance(p, dict)]
        return "\n".join(p for p in parts if p) or str(content)
    return str(content)


def _waits_for(machines: Iterable[str]) -> str:
    where = ", ".join(machines)
    return say(
        "not on {where} yet: the message arrives there once it is back", where=where
    )


def _missing(sent: SentToChannel) -> str:
    """One sentence per outcome for the machines a message did not reach."""
    said = []
    if sent.held_for:
        said.append(_waits_for(sent.held_for))
    if sent.not_delivered_to:
        where = ", ".join(sent.not_delivered_to)
        said.append(
            say(
                "not delivered to {where}: nobody there hears this channel", where=where
            )
        )
    return " · ".join(said)


def _clock(row: dict[str, Any]) -> str | None:
    """HH:MM of a message, None when that is unknown."""
    at = said_at(row)
    return at.strftime("%H:%M") if at is not None else None


def open_channels(graph: Any) -> list[str]:
    """The graph's channels by name, without the direct ones: a channel that only stands for
    messaging one creature is not a conversation of its own."""
    return sorted(name for name, info in graph.channels.items() if not info.direct)


def follow_names(opened: "dict[str, ChannelView]", graph: Any) -> None:
    """The ``opened`` channels of the graph go by the names they have now."""
    for name, info in graph.channels.items():
        for former in reversed(info.former):
            if former in opened and former not in graph.channels:
                tab = opened.pop(former)
                if name not in opened:
                    opened[name] = tab
                    tab.renamed(name)


def _place_in(rows: list[dict[str, Any]], message_id: str) -> int:
    """Which message of ``rows`` it is, counted from one; 0 when it is none of them."""
    ids = (at for at, row in enumerate(rows, 1) if row.get("message_id") == message_id)
    return next(ids, 0)


def _older_than(page: dict[str, Any]) -> str | None:
    """Where the session goes on before ``page``; None at the channel's beginning."""
    place = page.get("history_page") or {}
    return place.get("before") if place.get("has_older") else None


class ChannelView:
    """Draws one channel into its own document."""

    def __init__(self, shell: "KtuiShell", name: str):
        self.shell = shell
        self.name = name
        self.graph_id = shell.focused.creature.graph_id
        self.focused = False
        self.doc = Transcript.create(shell.app)
        # what was drawn, oldest first, and where the session goes on before it
        self._rows: list[dict[str, Any]] = []
        # full screen: those of them, the oldest, that the document leaves out
        self._cut: list[dict[str, Any]] = []
        self._seen: set[str] = set()
        # the drawn messages by id
        self._drawn: dict[str, tuple[Node, dict[str, Any]]] = {}
        # who came and went is drawn up to this time
        self._told = 0.0
        # the day over the first message shown
        self._top: Node | None = None
        # the first message that was new when the user came, and the line above it
        self._new_id = ""
        self._new: Node | None = None
        self.came_back = False
        # the message that was looked for last
        self._found = ""
        # who reads a message later, under the messages where that is said, and inline in
        # a row of its own
        self._later: Readers = {}
        # message id -> what it waits for: machines that have not got it yet, and what
        # became of it for those it calls from outside the team
        self._held: dict[str, list[str]] = {}
        self._later_row: Node | None = None
        # the message that the next one answers
        self.answering: dict[str, Any] | None = None
        self._before: str | None = None
        self._mark: Node | None = None
        self._reading = asyncio.Lock()
        self._task: asyncio.Task = self._follows()

    def _follows(self) -> asyncio.Task:
        # subscribed before the history is read, so nothing falls between (dupes are dropped)
        events = self.shell.engine.subscribe(
            EventFilter(
                kinds={EventKind.CHANNEL_MESSAGE},
                graph_ids={self.graph_id},
                channels={self.name},
            )
        )
        return self.shell.spawn(self._follow(events))

    def renamed(self, name: str) -> None:
        """The channel is called ``name`` from now on; what is drawn stays."""
        self.name = name
        self._task.cancel()
        self._task = self._follows()

    def _channel(self) -> Any:
        try:
            return self.shell.engine.channel(self.graph_id, self.name)
        except KeyError:
            return None

    def _empty(self) -> str:
        try:
            graph = self.shell.engine.get_graph(self.graph_id)
        except KeyError:
            return say("no messages on #{name} yet", name=self.name)
        names = {cid: e.view.name for cid, e in self.shell.entries.items()}
        listen = [
            names.get(c, c) for c, chs in graph.listen_edges.items() if self.name in chs
        ]
        send = [
            names.get(c, c) for c, chs in graph.send_edges.items() if self.name in chs
        ]
        info = graph.channels.get(self.name)
        lines = [f"**#{self.name}**"]
        if info is not None and info.description:
            lines.append(f"*{info.description}*")
        lines.append(
            say(
                "listen: {listen} · send: {send}",
                listen=", ".join(listen) or "—",
                send=", ".join(send) or "—",
            )
        )
        lines.append(say("type below to send to the channel"))
        return "\n\n".join(lines)

    async def _page(self, before: str | None = None) -> dict[str, Any]:
        engine = self.shell.engine
        if not hasattr(engine, "channel_history_page"):
            engine = LocalTerrariumService(engine)
        return await engine.channel_history_page(
            self.graph_id, self.name, limit=PAGE, before=before
        )

    async def read(self) -> None:
        """Draw what the session has of the channel and is not shown yet."""
        async with self._reading:
            try:
                page = await self._page()
            except (KeyError, ValueError, RemoteError) as exc:
                logger.debug("Channel not read", channel=self.name, error=str(exc))
                page = {}
            rows = list(page.get("messages") or [])
            recorded = {_key(row) for row in rows}
            running = [_row(m) for m in getattr(self._channel(), "history", None) or []]
            # The record can lack the newest messages, never older ones.
            known = [i for i, row in enumerate(running) if _key(row) in recorded]
            rows += running[known[-1] + 1 if known else 0 :]
            if self._rows and any(_key(row) in self._seen for row in rows):
                for row in rows:
                    self._add(row)
                return
            if not rows and self._rows:
                return
            self._before = _older_than(page)
            self._show(rows)

    def _show(
        self, rows: list[dict[str, Any]], most: int = CATCH_UP_CELLS, first: int = 0
    ) -> None:
        """Draw ``rows`` in place of what is shown; inline only the last ``most``, else
        those from ``first`` on."""
        inline = self.focused and self.shell.mode == "inline"
        drawn = rows[-most:] if inline else rows[first:]
        self._cut = [] if inline else rows[:first]
        with self.shell.app.batch():
            if self._rows:
                old, self.doc = self.doc, Transcript.create(self.shell.app)
                if self.focused:
                    self._put_on_screen()
                self.doc.set_printing(inline)
                old.remove()
            self._rows, self._seen, self._mark = [], set(), None
            self._drawn = {}
            self._top = self._new = None
            self._told = 0.0
            if self._before or len(drawn) < len(rows):
                self._mark_older(0)
            if not rows:
                self.doc.add(
                    Cell(role="system", children=[Markdown(source=self._empty())])
                ).seal()
            for row in drawn:
                self._add(row)
        self._rows = rows
        self._seen = {_key(row) for row in rows}

    async def load_older(self) -> None:
        """More of the channel: above what is shown, or inline all of it anew."""
        if self._mark is None:
            self.shell.app.notify(say("no older messages than these"), "info")
            return
        if self._reading.locked():
            return
        place = self.doc.place_of(self._mark.id)
        if self._cut and place is not None:
            below = self._rows[len(self._cut)]
            rows, self._cut = self._cut[-PAGE:], self._cut[:-PAGE]
            self._put_above(rows, place, below)
            self.shell.refresh()
            return
        async with self._reading:
            older: list[dict[str, Any]] = []
            before = None
            if self._before:
                try:
                    page = await self._page(self._before)
                    if page["history_page"]["reset_required"]:
                        page = await self._page()
                        self._before = _older_than(page)
                        self._show(list(page["messages"]))
                        return
                except (KeyError, ValueError, RemoteError) as exc:
                    said = say(
                        "history of {name} not read: {why}",
                        name=f"#{self.name}",
                        why=exc,
                    )
                    self.shell.app.notify(said, "warning")
                    return
                older = page["messages"]
                before = _older_than(page)
            older = [row for row in older if _key(row) not in self._seen]
            place = self.doc.place_of(self._mark.id)
            self._before = before
            if place is None:
                rows = older + self._rows
                self._show(rows, most=len(rows))
            else:
                below = self._rows[0]
                self._rows = older + self._rows
                self._seen |= {_key(row) for row in older}
                self._put_above(older, place, below)
        self.shell.refresh()

    def _put_above(
        self, rows: list[dict[str, Any]], place: int, below: dict[str, Any]
    ) -> None:
        """Draw ``rows`` where the mark of older messages stands, above ``below``."""
        with self.shell.app.batch():
            self.doc.discard(self._mark)
            self._mark = None
            if self._top is not None:
                self.doc.discard(self._top)
                self._top = None
            at, last = place, None
            for row in rows:
                for line in self._above(last, row):
                    node = self.doc.insert(line, at)
                    node.seal()
                    at += 1
                    if last is None:
                        self._top = node
                self._draw(row, self.doc.insert(self._cell(row), at, turns=1))
                at, last = at + 1, row
            for line in self._above(last, below) if last else ():
                self.doc.insert(line, at).seal()
                at += 1
            if self._before or self._cut:
                self._mark_older(0, place)

    def _add(self, row: dict[str, Any]) -> bool:
        """Draw a message at the end; False when it is there already."""
        if _key(row) in self._seen:
            return False
        self._seen.add(_key(row))
        last = self._rows[-1] if self._rows else None
        self._rows.append(row)
        at = said_at(row)
        if last is not None and at is not None:
            self._come_and_go(at.timestamp())
        for line in self._above(last, row, comings=False):
            node = self.doc.add(line, turns=0)
            node.seal()
            if last is None:
                self._top = node
        if self._new_id and row.get("message_id") == self._new_id:
            self._new = self.doc.add(new_line(), turns=0)
            self._new.seal()
        self._draw(row, self.doc.add(self._cell(row), turns=1))
        if at is not None:
            self._told = max(self._told, at.timestamp())
        return True

    def _draw(self, row: dict[str, Any], node: Node) -> None:
        node.seal()
        if message_id := str(row.get("message_id") or ""):
            self._drawn[message_id] = node, row

    # -- between the messages -------------------------------------------

    def _above(
        self, last: dict[str, Any] | None, row: dict[str, Any], comings: bool = True
    ) -> Iterator[Component]:
        """What stands between ``last`` and ``row``: who came and went, and a new day."""
        at, before = said_at(row), said_at(last) if last else None
        if at is None or (last is not None and before is None):
            return
        if before is not None and comings:
            moved = came_and_went(
                self._attendance(), before.timestamp(), at.timestamp()
            )
            if moved is not None:
                yield moved
        if before is None or before.date() != at.date():
            yield day_line(at.date())

    def _attendance(self) -> Iterable[Attendance]:
        try:
            graph = self.shell.engine.get_graph(self.graph_id)
        except KeyError:
            return ()
        return getattr(graph.channels.get(self.name), "attendance", None) or ()

    def _come_and_go(self, until: float = float("inf")) -> None:
        """Draw at the end who joined and left since the last line there."""
        lines = [one for one in self._attendance() if self._told < one.ts <= until]
        if not lines:
            return
        moved = came_and_went(lines, self._told, until)
        self._told = max(one.ts for one in lines)
        if moved is not None:
            self.doc.add(moved, turns=0).seal()

    def refresh(self) -> None:
        """Bring what stands under the last message up to date."""
        if self._rows and not self._reading.locked():
            self._come_and_go()
            self._show_later()
            self._show_held()

    def _show_later(self) -> None:
        """Say under the messages who reads them later, and no longer who has."""
        inline, before = self.shell.mode == "inline", self._later
        waiting = readers(self.shell, self.name)
        names = sorted({one for found in waiting.values() for one in found})
        self._draw_later_row(names if inline and self.focused else [])
        self._later = {} if inline else shown_under(self._rows, waiting)
        if self._later == before:
            return
        with self.shell.app.batch():
            for message_id in before.keys() | self._later.keys():
                if self._later.get(message_id) != before.get(message_id):
                    self._draw_again(message_id)

    def _show_held(self) -> None:
        """Say under the messages which machines have not got them yet, and what those
        do whom one calls from outside the team."""
        state = self.shell.chrome.rooms.states.get(self.name) or {}
        before, self._held = self._held, call_lines(state)
        for message_id, machines in (state.get("waits_for") or {}).items():
            self._held.setdefault(message_id, []).append(_waits_for(machines))
        if self._held == before:
            return
        with self.shell.app.batch():
            for message_id in before.keys() | self._held.keys():
                if self._held.get(message_id) != before.get(message_id):
                    self._draw_again(message_id)

    def _draw_later_row(self, names: list[str]) -> None:
        line = f"  {later_line(names)} · {say('/now has them read it now')}"
        if not names and self._later_row is not None:
            self._later_row.remove()
            self._later_row = None
        elif names and self._later_row is None:
            self._later_row = self.shell.app.live.add(Text(line, tone="faint"))
        elif names:
            self._later_row.update(value=line)

    def _draw_again(self, message_id: str) -> None:
        node, row = self._drawn.get(message_id, (None, None))
        if node and (fresh := self.doc.replace(node, self._cell(row))):
            self._draw(row, fresh)

    @property
    def on_screen(self) -> bool:
        """The user sees the channel now."""
        shell = self.shell
        return self.focused and shell.chrome.page == CHAT and not shell.attention.away

    def begin_new(self, message_id: str) -> None:
        """The line over the first message that is new to who comes to the channel."""
        self.came_back = False
        self._new_id = message_id
        if self._new is not None and self.doc.place_of(self._new.id) is not None:
            self.doc.discard(self._new)
        self._new = None
        node, _ = self._drawn.get(message_id, (None, None))
        place = self.doc.place_of(node.id) if node is not None else None
        if place is not None:
            self._new = self.doc.insert(new_line(), place)
            self._new.seal()

    # -- a message ------------------------------------------------------

    @staticmethod
    def _settles(row: dict[str, Any]) -> bool:
        """Whether it is a decision: what the session says of it, else its writer."""
        decided = row.get("decided")
        return is_decision(row) if decided is None else bool(decided)

    def _model(self, row: dict[str, Any], title: str | None) -> str | None:
        """The model that wrote it, where it has room beside ``title``."""
        model = model_name(str(row.get("model") or ""), [])
        taken = cell_len(f"● {title}  {model}")
        return model if model and taken <= self.shell.chat_columns() else None

    def _cell(self, row: dict[str, Any], day: bool = False) -> Cell:
        """``day``: say also on which day it was said."""
        mine, at = by_user(row), said_at(row)
        when = _clock(row)
        if day and at is not None:
            when = f"{day_of(at.date())} {when}"
        said: list[Any] = [Markdown(source=_text(row.get("content", "")))]
        if quote := row.get("quote"):
            line = answered_line(called(quote), quote["text"])
            said.insert(0, Text(line, tone="muted"))
        if self._settles(row):
            said.insert(0, Text(f"✓ {say('decision')}", tone="success"))
        later = self._later.get(str(row.get("message_id") or ""))
        if later:
            said.append(Text(later_line(later), tone="faint"))
        for line in self._held.get(str(row.get("message_id") or ""), ()):
            said.append(Text(line, tone="faint"))
        tone = "warning" if to_user(row) else None
        title = None if mine else " · ".join(filter(None, (called(row), when)))
        return Cell(
            role="user" if mine else "assistant",
            title=title,
            detail=self._model(row, title),
            children=said,
            tone="accent" if row.get("message_id") == self._found else tone,
            actions=named([READ_NOW, *ACTIONS] if later else ACTIONS),
        )

    def decisions_changed(self, decided: set[str]) -> None:
        """Mark the messages the session has as decisions now, and no others."""
        with self.shell.app.batch():
            for row in self._rows:
                message_id = row.get("message_id")
                if self._settles(row) == (message_id in decided):
                    continue
                row["decided"] = message_id in decided
                self._draw_again(message_id)

    def act(self, action: str, node_id: Any) -> None:
        """A key on the message ``node_id``."""
        shell, rows = self.shell, (
            r for n, r in self._drawn.values() if n.id == node_id
        )
        row = next(rows, None)
        match action:
            case "older":
                shell.spawn(self.load_older())
            case "copy" if row:
                shell.app.copy(_text(row.get("content", "")))
            case "decide" if row:
                message_id = str(row["message_id"])
                decided = not self._settles(row)
                shell.spawn(shell.chrome.rooms.decide(self.name, message_id, decided))
            case "now":
                shell.spawn(shell.chrome.rooms.read_now(self.name))
            case "answer" if row:
                self.answering = row
                shell.composer.focus()
                shell.refresh()

    def drop_answer(self) -> None:
        self.answering = None

    async def jump(self, found: dict[str, Any]) -> None:
        """Go to a message, however far back; inline it is shown again at the end."""
        message_id = str(found["message_id"])
        if self.shell.mode == "inline":
            _node, row = self._drawn.get(message_id, (None, None))
            row = row or {**found, "content": found["text"]}
            self.doc.add(self._cell(row, day=True), turns=0).seal()
            return
        async with self._reading:
            rows, before = self._rows, self._before
            while not (at := _place_in(rows, message_id)) and before:
                try:
                    page = await self._page(before)
                except (KeyError, ValueError, RemoteError) as exc:
                    logger.debug("Channel not read", channel=self.name, error=str(exc))
                    break
                if page["history_page"]["reset_required"]:
                    break
                rows, before = page["messages"] + rows, _older_than(page)
            if not at:
                said = say("that message is not here any more")
                self.shell.app.notify(said, "warning")
                return
            self._before, self._found = before, message_id
            self._show(rows, first=max(0, at - 1 - BEFORE_FOUND))
        self.shell.app.scroll_to(top=True)

    async def _follow(self, events: Any) -> None:
        await self.read()
        async for ev in events:
            self._add(ev.payload or {})

    async def send(self, text: str) -> None:
        channel = self._channel()
        if channel is None:
            self.shell.app.notify(say("#{name} is gone", name=self.name), "warning")
            return
        if self.focused and self.shell.mode == "fullscreen":
            self.shell.app.scroll_to(top=False)
        answered, self.answering = self.answering, None
        message = ChannelMessage(sender=HUMAN, content=text)
        if answered is not None:
            message.reply_to = str(answered["message_id"])
            self.shell.refresh()
        try:
            sent = await channel.send(message)
        except RemoteError as exc:
            self.shell.app.notify(str(exc), "error")
            self.answering = answered
            self.shell.back_to_input(text)
            return
        if missing := sent and _missing(sent):
            self.shell.app.notify(missing, "warning")

    def shown(self, shown: bool) -> None:
        """The channel's document is on screen from now on, or no longer."""
        self.focused = shown
        inline = self.shell.mode == "inline"
        if not shown:
            self._draw_later_row([])
        if shown:
            self.came_back = True
            self._new_id = self.shell.chrome.rooms.first_new(self.name)
            self.shell.chrome.rooms.again()
            if inline:
                self.catch_up()
            self._put_on_screen()
        self.doc.set_printing(shown and inline)

    def _put_on_screen(self) -> None:
        self.shell.app.show_document(self.doc, f"── #{self.name} ──")

    def catch_up(self) -> None:
        """Before the document is shown inline: only the last messages scrollback lacks stay."""
        self.doc.trim((), self._mark_older)

    def _mark_older(self, turns: int, index: int | None = None) -> None:
        """The mark where the shown part begins: its key loads what is before it."""
        spec = Cell(
            role="system",
            icon="↑",
            title=say("older messages not shown"),
            detail=say("/older (or a click, or ctrl+↑ then l) loads more"),
            actions=[{"key": "l", "label": say("load older"), "value": OLDER}],
        )
        self._mark = self.doc.add_mark(spec, turns, index)
        self._mark.seal()

    def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None
        self._draw_later_row([])
        self.doc.remove()
