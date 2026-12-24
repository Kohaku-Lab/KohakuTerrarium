"""A channel tab: one graph channel's traffic in a document of its own, and sending to it.

Opening the tab reads the end of what the session recorded of the channel, with a mark that
loads what is older, then follows ``CHANNEL_MESSAGE`` engine events for that channel. While
the tab is shown, the composer sends to the channel as ``human`` (the web's channel view does
the same).
"""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Cell, Markdown, Node, Text

from kohakuterrarium.builtins.ktui.format import said_at
from kohakuterrarium.builtins.ktui.remote_errors import RemoteError
from kohakuterrarium.builtins.ktui.transcript import CATCH_UP_CELLS, Transcript
from kohakuterrarium.builtins.ktui.view_inbound import answered_line
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.terrarium.events import EventFilter, EventKind
from kohakuterrarium.terrarium.service.dto import SentToChannel
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

HUMAN = "human"
# messages read at a time
PAGE = 200
# the action of the mark of older messages
OLDER = "channel:older"


def _row(message: Any) -> dict[str, Any]:
    """A message of the running channel in the form of a recorded one."""
    return {
        "sender": message.sender,
        "content": message.content,
        "message_id": message.message_id,
        "timestamp": message.timestamp,
        "quote": message.quote,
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


def _missing(sent: SentToChannel) -> str:
    """One sentence per outcome for the machines a message did not reach."""
    said = []
    if sent.held_for:
        where = ", ".join(sent.held_for)
        said.append(
            say(
                "not on {where} yet: the message arrives there once it is back",
                where=where,
            )
        )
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


def _older_than(page: dict[str, Any]) -> str | None:
    """Where the session goes on before ``page``; None at the channel's beginning."""
    place = page.get("history_page") or {}
    return place.get("before") if place.get("has_older") else None


class ChannelView:
    """Draws one channel into its own document; unread counts while another tab is shown."""

    def __init__(self, shell: "KtuiShell", name: str):
        self.shell = shell
        self.name = name
        self.graph_id = shell.focused.creature.graph_id
        self.focused = False
        self.unread = 0
        self.doc = Transcript.create(shell.app)
        # what was drawn, oldest first, and where the session goes on before it
        self._rows: list[dict[str, Any]] = []
        self._seen: set[str] = set()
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

    @staticmethod
    def names(engine: Any, entry: Any) -> list[str]:
        """:func:`open_channels` of the graph ``entry``'s creature is in (none when unknown)."""
        try:
            graph = engine.get_graph(entry.creature.graph_id)
        except (KeyError, AttributeError):
            return []
        return open_channels(graph)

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
                self._arrived(sum(self._add(row) for row in rows))
                return
            if not rows and self._rows:
                return
            before = len(self._rows)
            self._before = _older_than(page)
            self._show(rows)
            if before:
                self._arrived(len(rows))

    def _show(self, rows: list[dict[str, Any]], most: int = CATCH_UP_CELLS) -> None:
        """Draw ``rows`` in place of what is shown; inline only the last ``most``."""
        inline = self.focused and self.shell.mode == "inline"
        drawn = rows[-most:] if inline else rows
        with self.shell.app.batch():
            if self._rows:
                old, self.doc = self.doc, Transcript.create(self.shell.app)
                if self.focused:
                    self._put_on_screen()
                self.doc.set_printing(inline)
                old.remove()
            self._rows, self._seen, self._mark = [], set(), None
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
                self._put_above(older, place)
        self.shell.refresh()

    def _put_above(self, rows: list[dict[str, Any]], place: int) -> None:
        """Draw ``rows`` where the mark of older messages stands."""
        with self.shell.app.batch():
            self.doc.discard(self._mark)
            self._mark = None
            for at, row in enumerate(rows, start=place):
                self.doc.insert(self._cell(row), at, turns=1).seal()
            if self._before:
                self._mark_older(0, place)
        self._rows = rows + self._rows
        self._seen |= {_key(row) for row in rows}

    def _add(self, row: dict[str, Any]) -> bool:
        """Draw a message at the end; False when it is there already."""
        if _key(row) in self._seen:
            return False
        self._seen.add(_key(row))
        self._rows.append(row)
        self.doc.add(self._cell(row), turns=1).seal()
        return True

    @staticmethod
    def _cell(row: dict[str, Any]) -> Cell:
        sender = str(row.get("sender", ""))
        role = "user" if sender == HUMAN else "assistant"
        said: list[Any] = [Markdown(source=_text(row.get("content", "")))]
        if quote := row.get("quote"):
            line = answered_line(quote["sender"], quote["text"])
            said.insert(0, Text(line, tone="muted"))
        return Cell(
            role=role,
            title=(
                None
                if role == "user"
                else " · ".join(filter(None, (sender, _clock(row))))
            ),
            children=said,
        )

    async def _follow(self, events: Any) -> None:
        await self.read()
        async for ev in events:
            self._arrived(int(self._add(ev.payload or {})))

    def _arrived(self, count: int) -> None:
        if count and not self.focused:
            self.unread += count
            self.shell.chrome.channel_changed(self)

    async def send(self, text: str) -> None:
        channel = self._channel()
        if channel is None:
            self.shell.app.notify(say("#{name} is gone", name=self.name), "warning")
            return
        if self.focused and self.shell.mode == "fullscreen":
            self.shell.app.scroll_to(top=False)
        try:
            sent = await channel.send(ChannelMessage(sender=HUMAN, content=text))
        except RemoteError as exc:
            self.shell.app.notify(str(exc), "error")
            self.shell.back_to_input(text)
            return
        if missing := sent and _missing(sent):
            self.shell.app.notify(missing, "warning")

    def shown(self, shown: bool) -> None:
        """The channel's document is on screen from now on, or no longer."""
        self.focused = shown
        inline = self.shell.mode == "inline"
        if shown:
            self.unread = 0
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
        self.doc.remove()
