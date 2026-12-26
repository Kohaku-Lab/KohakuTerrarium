"""The Debug page, with four views on one row:

* **logs**: KT's log, warnings and stray output; attached to a server on this machine, the
  server's log file too.
* **events**: what the session recorded for a creature, calls with their results.
* **prompt**: its system prompt as the model sees it now, by heading.
* **trace**: its tool calls only.

Each is a list, the newest at the end, and the record it is on in full beside it. The last
three are also there for an agent that a plugin runs beside a creature.
"""

import asyncio
import time
from itertools import islice
from typing import TYPE_CHECKING, Any

from kohakutui.ui import KV, Code, TabStrip, Text
from rich.cells import cell_len, set_cell_size

from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.frame.look import FRAME
from kohakuterrarium.terminal.ktui.keys.stack import DETAIL, MAIN, Place
from kohakuterrarium.terminal.ktui.logs.logtail import LogTail
from kohakuterrarium.terminal.ktui.pages.debug.beside import (
    Run,
    events_beside,
    runs_beside,
)
from kohakuterrarium.terminal.ktui.pages.debug.records import (
    Record,
    call_records,
    event_records,
    log_records,
    prompt_records,
)
from kohakuterrarium.terminal.ktui.pages.frame import HEAD, ListDetail
from kohakuterrarium.terminal.ktui.palette.entry import Entry as ListEntry
from kohakuterrarium.terminal.ktui.remote.servers import server_log, tail
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

logger = get_logger(__name__)

DEBUG = "debug"
LOGS, EVENTS, PROMPT, TRACE = VIEWS = ("logs", "events", "prompt", "trace")
# views of one creature
OF_A_CREATURE = (EVENTS, PROMPT, TRACE)
STEPS = {"up": -1, "down": 1}
LOG_SHOWN = 400
# the newest events that are read
EVENTS_READ = 1000
READ_EVERY = 1.0
# seconds between two readings of what an agent beside a creature did
RUN_READ_EVERY = 5.0
BODY_MAX = 40_000
# cells of a record's kind
KIND = 7
FIND = {
    LOGS: "Find in logs",
    EVENTS: "Find in events",
    PROMPT: "Find in prompt",
    TRACE: "Find in trace",
}

Groups = list[tuple[str, list[Record]]]


class DebugPage:
    def __init__(self, shell: "KtuiShell", logs: LogTail):
        self.shell = shell
        self.logs = logs
        views = TabStrip(tabs=_tabs(), active=0, look="page", background=FRAME)
        self.frame = ListDetail(shell, DEBUG, views)
        self.view = LOGS
        self.target = ""
        # the agent beside a creature that is shown in its place, and what it did
        self.run: Run | None = None
        self._run_events: list[dict] = []
        # whether what is recorded has come: of that agent, and of the creature
        self._run_is_read = self._is_read = True
        self._runs: list[Run] = []
        self._reading: asyncio.Task | None = None
        self._run_due = 0.0
        # the record each view is on; none: the newest, also when newer ones come
        self._at: dict[str, str] = {}
        self._as_json = False
        self._groups: Groups = []
        self._version: Any = None
        self._read_at = 0.0
        # the record that is drawn beside the list, and how
        self._drawn: tuple | None = None

    # -- showing --------------------------------------------------------

    def show(self, place: Place) -> None:
        """The view of ``place``, else the one shown last."""
        if not self.frame.shown:
            self.target = self.shell.focus_id
            self._version = None
            self._show_run(None)
            self._read_history()
            self.shell.spawn(self._asked(self._find_runs))
        if place.item in VIEWS and place.item != self.view:
            self.view, self._as_json, self._version = place.item, False, None
        self._lay_out(inside=place.area == DETAIL and self.frame.narrow)

    def hide(self) -> None:
        if self.frame.shown:
            self._drawn = None
            self.frame.hide()

    def place(self) -> Place:
        area = DETAIL if self.frame.inside else MAIN
        return Place(page=DEBUG, area=area, item=self.view)

    def focus(self) -> None:
        self.frame.focus()

    def resized(self) -> None:
        if self.frame.shown:
            self._lay_out(self.frame.inside and self.frame.narrow)

    def refresh(self) -> None:
        if self.frame.shown and self._read():
            self._draw()

    def relabel(self) -> None:
        """The language of the user changed: what is listed is read again."""
        self._version = None
        self.frame.head(tabs=_tabs())

    def _lay_out(self, inside: bool) -> None:
        with self.shell.app.batch():
            self._drawn = None
            self._read(now=True)
            self.frame.show(inside)
            self._draw()

    # -- reading --------------------------------------------------------

    def entry(self) -> "Entry":
        return self.shell.entries.get(self.target) or self.shell.focused

    def _read_history(self) -> None:
        """A session in a server: its events are the ones last asked for."""
        ask = getattr(self.entry().agent, "refresh_events", None)
        self._is_read = ask is None
        if ask is not None:
            self.shell.spawn(self._history_read(self.target, ask))

    async def _history_read(self, target: str, ask: Any) -> None:
        async def read() -> None:
            try:
                await ask()
            finally:
                if self.target == target:
                    self._is_read = True

        await self._asked(read)

    def _show_run(self, run: Run | None) -> None:
        self.run, self._run_events, self._run_is_read = run, [], False
        self._run_due = 0.0

    async def _find_runs(self) -> list[Run]:
        self._runs = await runs_beside(self.entry().agent)
        return self._runs

    def _follow_run(self) -> None:
        """Read what the agent did since, one reading at a time."""
        now = time.monotonic()
        is_reading = self._reading is not None and not self._reading.done()
        if not is_reading and now >= self._run_due:
            self._run_due = now + RUN_READ_EVERY
            self._reading = self.shell.spawn(self._read_run())

    async def _read_run(self) -> None:
        run, known = self.run, self._run_events
        if run is None:
            return
        try:
            events = await events_beside(self.entry().agent, run, known)
        except Exception as exc:
            logger.debug("record beside a creature not read", error=str(exc))
            return
        if self.run is run:
            self._run_events, self._run_is_read = events, True

    async def _asked(self, ask: Any) -> None:
        try:
            await ask()
        except Exception as exc:
            logger.debug("events not read", error=str(exc))
            return
        self._version = None
        self.refresh()

    def _read(self, now: bool = False) -> bool:
        """Reads the view again when it has something new; False when it has not."""
        since = time.monotonic() - self._read_at
        if not now and self.view in OF_A_CREATURE and since < READ_EVERY:
            return False
        self._read_at = time.monotonic()
        if self.run is not None and self.view in OF_A_CREATURE:
            self._follow_run()
        try:
            version = self._newest(), self._is_read
            if version == self._version:
                return False
            groups = self._records()
        except Exception as exc:
            logger.debug("debug view not read", view=self.view, error=str(exc))
            why = say("unavailable: {why}", why=one_line(str(exc), 200))
            version, groups = None, [(self._heading(), [Record("none", text=why)])]
        self._version, self._groups = version, groups
        return True

    def _newest(self) -> Any:
        """Changes when the view has something new."""
        agent = self.entry().agent
        if self.run is not None and self.view in OF_A_CREATURE:
            return self.view, self.run.id, len(self._run_events), self._run_is_read
        match self.view:
            case "logs":
                path = self._server_log()
                return self.view, self.logs.count, _changed_at(path)
            case "prompt":
                return self.view, id(agent), agent.get_system_prompt()
        store = agent.session_store
        newest = getattr(store, "agent_max_event_id", None)
        if newest is not None:
            return self.view, id(agent), newest(agent.config.name)
        events = store.get_events(agent.config.name) if store is not None else []
        return self.view, id(agent), len(events), events[-1:]

    def _records(self) -> Groups:
        match self.view:
            case "logs":
                return self._logs()
            case "prompt":
                records = prompt_records(self._prompt())
            case "events":
                records = event_records(self._events())
            case _:
                records = call_records(self._events())
        return [(self._heading(), records or [Record("none", text=self._nothing())])]

    def _nothing(self) -> str:
        """Why a view of a creature lists nothing."""
        here = self.view == PROMPT or self._is_read
        if not (here if self.run is None else self._run_is_read):
            return say("reading the records…")
        match self.view:
            case "events":
                return say("no events recorded")
            case "trace":
                return say("no tool calls yet")
        return say("it is empty")

    def _heading(self) -> str:
        if self.view not in OF_A_CREATURE:
            return say("this terminal")
        return self.run.label if self.run is not None else self.entry().view.name

    def _prompt(self) -> str:
        if self.run is None:
            return self.entry().agent.get_system_prompt()
        return next((e.get("system_prompt") or "" for e in self._run_events), "")

    def _logs(self) -> Groups:
        self.logs.unseen = 0
        lines, first = self.logs.numbered(LOG_SHOWN)
        own = log_records(lines, first) or [
            Record("none", text=say("no log lines yet"))
        ]
        groups = [(say("this terminal"), own)]
        path = self._server_log()
        if path is not None:
            lines = tail(path, LOG_SHOWN)
            theirs = log_records(lines, 0, "server")
            # what this terminal says about the session comes last, nearest to the newest
            groups.insert(0, (say("the KT server · {path}", path=path), theirs))
        return groups

    def _server_log(self) -> Any:
        """Attached to a server on this machine: its log file."""
        if not getattr(self.shell.engine, "keeps_running", False):
            return None
        return server_log(self.shell.engine.session.base_url)

    def _events(self) -> list[dict]:
        if self.run is not None:
            return self._run_events
        agent = self.entry().agent
        store, name = agent.session_store, agent.config.name
        if store is None:
            return []
        backwards = getattr(store, "iter_events_reversed", None)
        if backwards is None:
            return store.get_events(name)[-EVENTS_READ:]
        return list(islice(backwards(name), EVENTS_READ))[::-1]

    def _all(self) -> list[Record]:
        return [r for _, records in self._groups for r in records]

    def record(self) -> Record:
        """The one the list is on."""
        records = self._all()
        at = self._at.get(self.view)
        newest = records[0] if self.view == PROMPT else records[-1]
        return next((r for r in records if r.id == at), newest)

    # -- drawing --------------------------------------------------------

    def _draw(self) -> None:
        record = self.record()
        self.frame.head(tabs=_tabs(), active=VIEWS.index(self.view))
        self.frame.rows(
            [(title, [_row(r) for r in records]) for title, records in self._groups],
            record.id,
        )
        if not self.frame.reading:
            self._drawn = None
            self.frame.detail(None)
            return
        drawn = (self.view, record, self._as_json)
        if drawn == self._drawn:
            return
        self._drawn = drawn
        doc = self.shell.app.add_document()
        doc.add(Text(record.title, bold=True, tone=record.tone))
        if self._as_json and record.raw is not None:
            doc.add(Code(value=_cut(record.as_json()), lang="json"))
        else:
            if record.fields:
                rows = [
                    {"label": k, "value": one_line(v, 400)} for k, v in record.fields
                ]
                doc.add(KV(fields=rows))
            if record.body and record.body != record.title:
                doc.add(Text(_cut(record.body)))
        self.frame.detail(doc)

    # -- keys -----------------------------------------------------------

    def can(self) -> frozenset[str]:
        """What the keys do: ``view`` ``find`` ``whose`` ``scroll`` ``enter:<word>``."""
        can = {"view", "find"}
        if (self.shell.multi or self._runs) and self.view in OF_A_CREATURE:
            can.add("whose")
        if not self.frame.reading:
            can.add("enter:read")
        else:
            can.add("scroll")
            if self.record().raw is not None and self.view in (EVENTS, TRACE):
                can.add("enter:as text" if self._as_json else "enter:as JSON")
        return frozenset(can)

    def owns(self, node_id: int) -> bool:
        return self.frame.is_list(node_id) or self.frame.is_head(node_id)

    def picked(self, node_id: int, value: str) -> None:
        """A click on a view or a row; enter on the row the list is on."""
        if self.frame.is_head(node_id):
            self._turn_to(value)
        elif value == self.record().id:
            self._enter()
        elif value.startswith(HEAD):
            self.frame.show(inside=False)
            self._draw()
        else:
            self._go(value)
            if self.frame.narrow:
                self._inside()

    def key(self, name: str) -> None:
        match name:
            case "up" | "down":
                ids = [r.id for r in self._all()]
                at = ids.index(self.record().id) + STEPS[name]
                self._go(ids[max(0, min(at, len(ids) - 1))])
            case "left" | "right":
                at = VIEWS.index(self.view) + (1 if name == "right" else -1)
                self._turn_to(VIEWS[at % len(VIEWS)])
            case "find":
                self.shell.spawn(self._find())
            case "whose" if "whose" in self.can():
                if self._runs:
                    self.shell.spawn(self._pick_whose())
                    return
                cids = list(self.shell.entries)
                at = cids.index(self.entry().creature.creature_id)
                self._turn_to_records_of(cids[(at + 1) % len(cids)])

    async def _pick_whose(self) -> None:
        """Choose between the creatures and the agents that ran beside them."""

        async def read() -> list[ListEntry]:
            creatures = [
                ListEntry(entry.view.name, action=cid)
                for cid, entry in self.shell.entries.items()
            ]
            return [*creatures, *(run.entry() for run in await self._find_runs())]

        chosen = await self.shell.palette.pick(
            say("whose records"), say("reading the records…"), read
        )
        if not self.frame.shown:
            return
        self.frame.focus()
        if chosen in self.shell.entries:
            self._turn_to_records_of(chosen)
        elif run := next((one for one in self._runs if one.id == chosen), None):
            self._turn_to_records_of(self.target, run)

    def _turn_to_records_of(self, creature: str, run: Run | None = None) -> None:
        self.target = creature
        self._show_run(run)
        for view in OF_A_CREATURE:
            self._at.pop(view, None)
        if run is None:
            self._read_history()
        self._again()

    def _go(self, record_id: str) -> None:
        records = self._all()
        if record_id == records[-1].id and self.view != PROMPT:
            # from the newest on it follows what comes
            self._at.pop(self.view, None)
        else:
            self._at[self.view] = record_id
        self._draw()
        self.shell.refresh()

    def _turn_to(self, view: str) -> None:
        if view in VIEWS and view != self.view:
            self.view, self._as_json = view, False
            self.frame.inside = False
            self._again()

    def _again(self) -> None:
        self._version = None
        self._lay_out(self.frame.inside and self.frame.narrow)
        self.shell.refresh()

    def _enter(self) -> None:
        if not self.frame.reading:
            self._inside()
        elif any(c.startswith("enter:") for c in self.can()):
            self._as_json = not self._as_json
            self._draw()
            self.shell.refresh()

    def _inside(self) -> None:
        self.shell.chrome.go(Place(page=DEBUG, area=DETAIL, item=self.view))

    async def _find(self) -> None:
        newest = list(reversed(self._all()))
        found = await self.shell.palette.pick(
            say(FIND[self.view]), say("reading the records…"), lambda: _entries(newest)
        )
        if not self.frame.shown:
            return
        self.frame.focus()
        if found and any(r.id == found for r in self._all()):
            self._go(str(found))
            if self.frame.narrow and not self.frame.inside:
                self._inside()


def _tabs() -> list[dict]:
    return [{"label": say(view), "value": view} for view in VIEWS]


def _row(record: Record) -> ListEntry:
    kind = ""
    if record.kind:
        kind = set_cell_size(record.kind, max(KIND, cell_len(record.kind))) + " "
    name = f"{record.time}  {kind}{record.text}" if record.time else record.text
    return ListEntry(name, action=record.id, icon=record.icon, tone=record.tone)


def _entries(records: list[Record]) -> list[ListEntry]:
    """The records for the finder, which looks at all that is in them."""
    return [
        ListEntry(
            one_line(f"{r.time} {r.kind} {r.text}".strip(), 240) or r.id,
            action=r.id,
            icon=r.icon,
            tone=r.tone,
            words=r.words,
        )
        for r in records
    ]


def _cut(text: str) -> str:
    left = len(text) - BODY_MAX
    if left <= 0:
        return text
    more = many(left, "… {n} more character", "… {n} more characters")
    return f"{text[:BODY_MAX]}\n{more}"


def _changed_at(path: Any) -> float:
    try:
        return path.stat().st_mtime if path is not None else 0.0
    except OSError:
        return 0.0
