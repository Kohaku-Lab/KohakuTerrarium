"""The Work page: a list of everything that waits, runs, is planned or is done, and the entry
it is on beside it. The keys stay on the list; what they do follows the entry.
"""

import time
from collections.abc import Coroutine
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker

import kohakuterrarium.builtins.ktui.frame.data as data
from kohakuterrarium.builtins.cli_rich.dialogs.drive.format import enabled_actions
from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.keys.stack import DETAIL, MAIN, Place
from kohakuterrarium.builtins.ktui.pages.frame import HEAD, ListDetail
from kohakuterrarium.builtins.ktui.pages.work.detail import (
    Detail,
    Figures,
    Gone,
    Media,
    Question,
    TraceDetail,
)
from kohakuterrarium.builtins.ktui.pages.work.facts import (
    creature_sections,
    session_sections,
)
from kohakuterrarium.builtins.ktui.pages.work.goals import GoalDetail, Goals
from kohakuterrarium.builtins.ktui.pages.work.items import Groups, groups
from kohakuterrarium.builtins.ktui.pages.work.output import JobDetail
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

WORK = "work"
STEPS = {"up": -1, "down": 1}


class WorkPage:
    def __init__(self, shell: "KtuiShell", drives: data.Drives):
        self.shell = shell
        self.drives = drives
        self.goals = Goals(shell)
        self.frame = ListDetail(shell)
        # the entry the list is on: ask:<id>, job|trace:<creature>:<job>, drive:<id>,
        # art:<creature>:<number>, facts:<creature>, or facts: for the session
        self.at = ""
        self._groups: Groups = []
        self._detail: tuple[str, Detail] | None = None
        self._started = time.monotonic()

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

    def _read(self) -> None:
        self.drives.poll(self.shell.refresh)
        self._groups = groups(self.shell, self.drives.rows)

    def _actions(self) -> list[str]:
        return [e.action for _, entries in self._groups for e in entries]

    def _draw(self) -> None:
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
            case "trace" if entry is not None:
                trace = entry.view.traces.get(job_id)
                if trace is not None:
                    name = entry.view.name
                    return TraceDetail(shell, trace, name, entry.view.traces)
            case "job" if entry is not None:
                job = entry.view.job(job_id)
                if job is not None:
                    return JobDetail(shell, job, entry.view.name, cid)
            case "art" if entry is not None and job_id.isdigit():
                art = entry.view.artifacts
                if int(job_id) < len(art):
                    return Media(shell, art[int(job_id)], entry.view.media)
            case "drive":
                row = self._drive(rest)
                if row is not None:
                    return GoalDetail(shell, self.goals, row)
            case "facts" if not cid:
                return Figures(shell, lambda: session_sections(shell, self._started))
            case "facts" if entry is not None:
                return Figures(shell, lambda: creature_sections(shell, cid))
        return Gone(shell)

    def _drive(self, drive_id: str) -> dict | None:
        rows = self.drives.rows
        return next((r for r in rows if str(r["drive_id"]) == drive_id), None)

    # -- keys -----------------------------------------------------------

    def can(self) -> frozenset[str]:
        """What the keys do with the entry the list is on: ``read`` ``answer`` ``menu``
        ``stop`` ``background`` ``chat`` ``pause`` ``resume`` ``edit`` ``new_goal`` ``scroll``.
        """
        kind, _, rest = self.at.partition(":")
        entry = self.shell.entries.get(rest.partition(":")[0])
        can = {"new_goal"} if self.goals.available else set()
        reading = self.frame.reading
        can.add("scroll" if reading else "read")
        if reading and kind == "ask":
            can.add("answer")
        elif reading and (kind == "drive" or (kind == "facts" and rest)):
            can.add("menu")
        if entry is not None:
            can.add("chat")
        job = self._job()
        if job is not None:
            can.add("stop")
            if not job.background:
                can.add("background")
        if kind == "facts" and entry is not None and self.shell.is_busy(entry):
            can.add("stop")
        row = self._drive(rest) if kind == "drive" else None
        if row is not None:
            known = {a["id"] for a in enabled_actions(row)}
            can |= known & {"pause", "resume"}
            if known:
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
            case "stop" if "stop" in can:
                self._stop(cid)
            case "background" if "background" in can:
                if not shell.entries[cid].agent._promote_handle(self._job().job_id):
                    text = "this one cannot move to the background"
                    shell.app.notify(text, "warning")
            case "chat" if "chat" in can:
                shell.chrome.open(f"creature:{cid}")
            case "pause" if can & {"pause", "resume"}:
                self._start(self.goals.act(rest, "pause_resume"))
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
        elif "answer" in can:
            shell.interactions.open(shell.interactions.find(rest))
        elif "menu" in can:
            menu = self.goals.menu(rest) if kind == "drive" else self._creature(rest)
            self._start(menu)

    def _start(self, coro: Coroutine) -> None:
        self.shell.spawn(self._tried(coro))

    async def _tried(self, coro: Coroutine) -> None:
        """Runs an action; what goes wrong is said, and the list is read again."""
        try:
            await coro
        except Exception as exc:
            logger.warning("Work page action failed", error=str(exc))
            self.shell.app.notify(one_line(str(exc), 90), "error")
        self.drives.again()
        self.shell.refresh()

    def _stop(self, cid: str) -> None:
        agent, job = self.shell.entries[cid].agent, self._job()
        name = job.name if job is not None else self.shell.entries[cid].view.name
        if job is not None:
            agent._cancel_job(job.job_id, job.name)
        else:
            agent.interrupt()
        self.shell.app.notify(f"stopping {name}", "info")

    async def new_goal(self) -> None:
        """For the creature the list is on, else for the one of the conversation."""
        kind, _, cid = self.at.partition(":")
        on_creature = self.frame.shown and kind == "facts" and cid
        await self.goals.create(cid if on_creature else self.shell.focus_id)
        self.drives.again()

    async def _creature(self, cid: str) -> None:
        """Its conversation, its model, and whether it runs at all."""
        shell = self.shell
        entry = shell.entries[cid]
        alive = getattr(entry.agent, "_running", True)
        switch = "stop" if alive else "start"
        items = [
            {"label": "open its conversation", "value": "chat"},
            {"label": "switch the model…", "value": "model"},
            {"label": f"{switch} the creature", "value": switch},
        ]
        picked = await shell.panel(Picker(items=items, title=entry.view.name))
        match picked:
            case "chat":
                shell.chrome.open(f"creature:{cid}")
            case "model":
                await shell.settings.pick_model(entry)
            case "stop":
                await shell.engine.stop(cid)
            case "start":
                await shell.engine.start(cid)
