"""The Work page: a list of everything that waits, runs, is planned or is done, and the entry
it is on beside it. The keys stay on the list; what they do follows the entry.
"""

from collections.abc import Coroutine
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Node

import kohakuterrarium.terminal.ktui.frame.data as data
from kohakuterrarium.terminal.ktui.board import stop_job
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.keys.stack import DETAIL, MAIN, Place
from kohakuterrarium.terminal.ktui.pages.frame import HEAD, ListDetail
from kohakuterrarium.terminal.ktui.pages.work.detail import (
    FarQuestion,
    Detail,
    Gone,
    Media,
    Program,
    Question,
    TraceDetail,
)
from kohakuterrarium.terminal.ktui.pages.work.goals import (
    RUN_ACTIONS,
    GoalDetail,
    Goals,
)
from kohakuterrarium.terminal.ktui.pages.work.items import (
    RUNS,
    Groups,
    groups,
    with_ended,
)
from kohakuterrarium.terminal.ktui.pages.work.memory import (
    NOTE_KINDS,
    Memory,
    NoteDetail,
)
from kohakuterrarium.terminal.ktui.pages.work.output import JobDetail
from kohakuterrarium.terminal.ktui.palette.entry import Entry
from kohakuterrarium.terminal.ktui.words import reason_of, say
from kohakuterrarium.terminal.rich.dialogs.drive.format import enabled_actions
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell
    from kohakuterrarium.terminal.ktui.view.state import Job

logger = get_logger(__name__)

WORK = "work"
STEPS = {"up": -1, "down": 1}
QUIET = "What runs, waits for your answer, is planned or is finished is listed here."


class WorkPage:
    def __init__(self, shell: "KtuiShell", drives: data.Drives):
        self.shell = shell
        self.drives = drives
        self.goals = Goals(shell)
        self.memory = Memory(shell)
        self.frame = ListDetail(shell, WORK)
        # the entry the list is on: ask:<id>, job|trace:<creature>:<job>, drive:<id>,
        # program:<id>,
        # note:<creature>:<name>, team: and kept: the same, art:<creature>:<number>, or none: while there is nothing
        self.at = ""
        self._groups: Groups = []
        self._detail: tuple[str, Detail] | None = None
        # what the list is on, as it was drawn last, and its call: both may be kept nowhere else
        self._last: Entry | None = None
        self._call: tuple[str, Job | None] = ("", None)

    # -- showing --------------------------------------------------------

    def show(self, place: Place) -> None:
        """On the entry of ``place``, else on the first (what needs the user, then what runs).
        Out of an entry the list stays on it."""
        self._read()
        actions = self._actions()
        if not (self.frame.inside and place.area != DETAIL and self.at in actions):
            self.at = place.item or actions[0]
        self.frame.show(inside=place.area == DETAIL and self.frame.narrow)
        self._draw()

    def hide(self) -> None:
        if self.frame.shown:
            self._close_detail()
            self._last, self._call = None, ("", None)
            self.frame.hide()
            self.shell.interactions.redraw()

    def place(self) -> Place:
        """The list on its entry; an entry read by itself is another place."""
        area = DETAIL if self.frame.inside else MAIN
        return Place(page=WORK, area=area, item=self.at)

    @property
    def _covered(self) -> bool:
        """A form is drawn in the detail's place (:meth:`resized` follows it)."""
        return self.shell.forms.is_open

    def refresh(self) -> None:
        """The list goes on from an entry that left; work that ended stays while the list is on
        it, so that a key meant for it reaches no other."""
        if not self.frame.shown:
            return
        if self._covered:
            self.frame.facts("")
            return
        before = self._actions()
        self._read()
        actions = self._actions()
        if self.at not in actions:
            # what took its place, else what is now last
            index = before.index(self.at) if self.at in before else 0
            self.at = actions[min(index, len(actions) - 1)]
        self._draw()

    def resized(self) -> None:
        """Laid out again for the terminal as it is now."""
        if self.frame.shown and not self._covered:
            self._close_detail()
            self.frame.show(inside=self.frame.inside and self.frame.narrow)
            self._draw()

    def reads(self, item: str) -> bool:
        """``item`` is on screen with all it says."""
        return self.frame.reading and self.at == item

    def told(self, item: str) -> Node | None:
        """What says what ``item`` is about, while it :meth:`reads` it."""
        if self.reads(item) and self._detail is not None and self._detail[0] == item:
            return self._detail[1].told
        return None

    def _read(self) -> None:
        self.drives.poll(self.shell.refresh)
        at, call = self._call
        read = call if at == self.at else None
        self._groups = groups(self.shell, self.drives.rows, self.at, read)
        last = self._last
        if (
            last is not None
            and last.action == self.at
            and self.at not in self._actions()
        ):
            if self.at.partition(":")[0] in RUNS:
                self._groups = with_ended(self._groups, last)

    def _actions(self) -> list[str]:
        return [e.action for _, entries in self._groups for e in entries]

    def _remember(self) -> None:
        listed = (e for _, entries in self._groups for e in entries)
        self._last = next((e for e in listed if e.action == self.at), None)
        kind, _, rest = self.at.partition(":")
        cid, _, job_id = rest.partition(":")
        entry = self.shell.entries.get(cid)
        if kind == "job" and entry is not None:
            job = entry.view.job(job_id)
            if job is not None:
                self._call = (self.at, job)

    def _draw(self) -> None:
        self._remember()
        self.frame.rows(self._groups, self.at)
        if not self.frame.reading:
            if self._detail is not None:
                self._close_detail()
                self.frame.detail(None)
                self.frame.facts("")
                self.shell.interactions.redraw()
        else:
            if self._detail is None or self._detail[0] != self.at:
                self._close_detail()
                made = self._make(self.at)
                self._detail = (self.at, made)
                self.frame.detail(made.doc, top=not made.follows)
                self.shell.interactions.redraw()
            detail = self._detail[1]
            if isinstance(detail, GoalDetail):
                row = self._drive(self.at.partition(":")[2])
                if row is not None:
                    detail.update(row)
            detail.refresh()
            self.frame.facts(detail.facts())

    def _close_detail(self) -> None:
        if self._detail is not None:
            self._detail[1].close()
            self._detail = None

    def _make(self, item: str) -> Detail:
        shell = self.shell
        kind, _, rest = item.partition(":")
        cid, _, job_id = rest.partition(":")
        entry = shell.entries.get(cid)
        match kind:
            case "ask":
                found = shell.interactions.find(rest)
                if found is not None:
                    return Question(shell, found)
            case "far":
                there = shell.elsewhere.find(rest)
                if there is not None:
                    return FarQuestion(shell, there)
            case "trace" if entry is not None:
                trace = entry.view.traces.get(job_id)
                if trace is not None:
                    return TraceDetail(shell, trace, entry.view)
            case "job" if entry is not None:
                at, call = self._call
                job = call if at == item else None
                if job is not None:
                    return JobDetail(shell, job, entry.view.name, cid)
            case "program":
                row = shell.left_running.find(rest)
                if row is not None:
                    return Program(shell, row)
            case "art" if entry is not None and job_id.isdigit():
                art = entry.view.artifacts
                if int(job_id) < len(art):
                    return Media(shell, art[int(job_id)], entry.view.media)
            case "note" | "team" | "kept" if (
                self.memory.find(cid, job_id, kind) is not None
            ):
                return NoteDetail(shell, self.memory, cid, job_id, kind)
            case "drive":
                row = self._drive(rest)
                if row is not None:
                    return GoalDetail(shell, self.goals, row)
            case "none":
                return Gone(shell, QUIET)
        return Gone(shell)

    def _drive(self, drive_id: str) -> dict | None:
        rows = self.drives.rows
        return next((r for r in rows if str(r["drive_id"]) == drive_id), None)

    # -- keys -----------------------------------------------------------

    def can(self) -> frozenset[str]:
        """What the keys do with the entry the list is on: ``read`` ``answer`` ``go_on`` ``menu``
        ``stop`` ``stop_holder`` ``background`` ``chat`` ``pause`` ``resume`` ``edit``
        ``new_goal`` ``scroll``.
        """
        kind, _, rest = self.at.partition(":")
        entry = self.shell.entries.get(rest.partition(":")[0])
        can = {"new_goal"} if self.goals.available else set()
        reading = self.frame.reading
        can.add("scroll" if reading else "read")
        if reading and kind == "ask":
            can |= {"answer"} if self.shell.interactions.find(rest) else set()
        elif reading and kind == "far":
            there = self.shell.elsewhere.find(rest)
            can |= {"go_on" if there.cut_off else "answer"} if there else set()
        elif reading and kind in ("drive", *NOTE_KINDS):
            can.add("menu")
        if kind in NOTE_KINDS:
            can.add("edit")
        if entry is not None:
            can.add("chat")
        if kind == "program" and self.shell.left_running.find(rest):
            can.add("stop")
        job = self._job()
        if job is not None:
            can.add("stop")
            if job.holder:
                can.add("stop_holder")
            if not (job.background or job.by_user):
                can.add("background")
        row = self._drive(rest) if kind == "drive" else None
        if row is not None:
            known = {a["id"] for a in enabled_actions(row)}
            can |= known.intersection(RUN_ACTIONS)
            if known - {"restart"}:
                can.add("edit")
        return frozenset(can)

    def _job(self) -> Any:
        """The running tool call or sub-agent the list is on."""
        kind, _, rest = self.at.partition(":")
        cid, _, job_id = rest.partition(":")
        entry = self.shell.entries.get(cid)
        if entry is None or kind not in ("job", "trace"):
            return None
        return entry.view.jobs.get(job_id)

    def focus(self) -> None:
        self.frame.focus()

    def owns(self, node_id: int) -> bool:
        return self.frame.is_list(node_id)

    def picked(self, node_id: int, value: str) -> None:
        """Enter, or a click on a row: the row the list is on acts, another one is gone to."""
        if value == self.at:
            self._enter()
        elif not value.startswith(HEAD):
            self._go(value)
            if self.frame.narrow:
                self._inside()
        else:
            # the list's own cursor went to a heading
            self.frame.show(inside=False)
            self._draw()

    def key(self, name: str) -> None:
        can, shell = self.can(), self.shell
        kind, _, rest = self.at.partition(":")
        cid = rest.partition(":")[0]
        match name:
            case "up" | "down":
                actions = self._actions()
                at = actions.index(self.at) if self.at in actions else 0
                self._go(actions[max(0, min(at + STEPS[name], len(actions) - 1))])
            case "stop" if "stop" in can and kind == "program":
                self._start(shell.left_running.end(rest))
            case "stop" if "stop" in can:
                self._stop(cid, self._job().job_id)
            case "stop_holder" if "stop_holder" in can:
                self._stop(cid, self._job().holder)
            case "background" if "background" in can:
                if not shell.entries[cid].agent._promote_handle(self._job().job_id):
                    text = say("this one cannot move to the background")
                    shell.app.notify(text, "warning")
            case "chat" if "chat" in can:
                shell.chrome.open(f"creature:{cid}")
            case "pause" if can.intersection(RUN_ACTIONS):
                self._start(self.goals.act(rest, "pause_resume"))
            case "edit" if "edit" in can and kind in NOTE_KINDS:
                self._start(self.memory.edit(cid, rest.partition(":")[2], kind))
            case "edit" if "edit" in can:
                self._start(self.goals.act(rest, "edit"))
            case "new_goal" if "new_goal" in can:
                self._start(self.new_goal())

    def _go(self, item: str) -> None:
        self.at = item
        self._draw()
        self.shell.refresh()

    def _inside(self) -> None:
        self.shell.chrome.go(Place(page=WORK, area=DETAIL, item=self.at))

    def _enter(self) -> None:
        can, shell = self.can(), self.shell
        kind, _, rest = self.at.partition(":")
        if "read" in can:
            self._inside()
        elif kind == "far" and can & {"answer", "go_on"}:
            self._start(shell.elsewhere.go(shell.elsewhere.find(rest)))
        elif "answer" in can:
            shell.interactions.open(shell.interactions.find(rest))
        elif "menu" in can and kind in NOTE_KINDS:
            cid, _, name = rest.partition(":")
            self._start(self.memory.menu(cid, name, kind))
        elif "menu" in can:
            self._start(self.goals.menu(rest, shell.chrome.place()))

    def _start(self, coro: Coroutine) -> None:
        self.shell.spawn(self._tried(coro))

    async def _tried(self, coro: Coroutine) -> None:
        """Runs an action; what goes wrong is said, and the list is read again."""
        try:
            await coro
        except Exception as exc:
            logger.warning("Work page action failed", error=str(exc))
            self.shell.app.notify(one_line(reason_of(exc), 300), "error")
        self.drives.again()
        self.shell.refresh()

    def _stop(self, cid: str, job_id: str) -> None:
        entry = self.shell.entries[cid]
        name = entry.view.job_name(job_id)
        stop_job(entry, job_id, name)
        self.shell.app.notify(say("stopping {name}", name=name), "info")

    async def new_goal(self) -> None:
        """For the creature of the conversation."""
        await self.goals.create(self.shell.focus_id)
        self.drives.again()
