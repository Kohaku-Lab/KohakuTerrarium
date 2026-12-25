"""The Graph page: the focused graph as a picture that is edited in place, and beside it (in a
narrow terminal below it) the row and the column it is on in words.
"""

import time
from typing import TYPE_CHECKING

from kohakutui import Event
from kohakutui.ui import Cell, Divider, Field, Matrix, Node, Pane, Stack, Text

from kohakuterrarium.terminal.ktui.around.looks import Beside, change_look
from kohakuterrarium.terminal.ktui.frame.look import FRAME
from kohakuterrarium.terminal.ktui.frame.widths import about_columns, is_narrow
from kohakuterrarium.terminal.ktui.guests import guest_of
from kohakuterrarium.terminal.ktui.keys.stack import MAIN, Place
from kohakuterrarium.terminal.ktui.pages.graph import facts
from kohakuterrarium.terminal.ktui.pages.graph import picture
from kohakuterrarium.terminal.ktui.pages.graph.budding import (
    become_two,
    bud_of,
    take_back,
)
from kohakuterrarium.terminal.ktui.pages.graph.edits import GraphEdit
from kohakuterrarium.terminal.ktui.pages.graph.growth import growth
from kohakuterrarium.terminal.ktui.pages.graph.picture import runs
from kohakuterrarium.terminal.ktui.pages.graph.team import (
    CHANNEL,
    LISTEN,
    SEND,
    Spot,
    Team,
    read,
)
from kohakuterrarium.terminal.ktui.pages.sections import Sections
from kohakuterrarium.terminal.ktui.remote.absence import absence_of
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

GRAPH = "graph"
# the area where a new channel is named
NAME = "name"
DIRECTIONS = {"send": SEND, "listen": LISTEN}
# rows down, columns to the right
STEPS = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}


class GraphPage:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.edits = GraphEdit(shell)
        self.shown = False
        self.naming = False
        self.at = Spot()
        self._team = Team()
        self._started = time.monotonic()
        self._matrix: Node | None = None
        # where a new channel is named, while it is
        self._field: Node | None = None
        self._new: Node | None = None
        self._drawn: dict = {}
        self._told: tuple = ()
        # paragraphs below the picture when it was last brought into view; None: something
        # else had the keys since
        self._around: int | None = None

    # -- showing --------------------------------------------------------

    def show(self, place: Place) -> None:
        """On what it was on last, at first on the creature of the conversation."""
        self._build()
        opened, self.shown = not self.shown, True
        self._name(place.area == NAME)
        self._read()
        if not self._team.has(self.at):
            self._go(Spot(None, self.shell.focus_id))
        if opened:
            self.shell.asks.forget()
            self.shell.app.show_document(self._doc, top=True)
        self._lay_out()
        self._draw()
        self.focus()

    def hide(self) -> None:
        if self.shown:
            self.shown = False
            self._name(False)
            self._pane.update(hidden=True)
            self._below.update(hidden=True)

    def resized(self) -> None:
        """Laid out again for the terminal as it is now, also after a form in its place."""
        if self.shown and not self.shell.forms.is_open:
            self.shell.app.show_document(self._doc)
            self._lay_out()
            self._draw()

    def refresh(self) -> None:
        if self.shown:
            self._read()
            self._draw()

    def focus(self) -> None:
        if self._matrix is not None:
            (self._field if self.naming else self._matrix).focus()

    def beside(self, columns: int) -> int:
        """The columns the words take, with their divider and a column of air."""
        taken = about_columns(columns)
        return taken + 2 if taken else 0

    def place(self) -> Place:
        return Place(page=GRAPH, area=NAME if self.naming else MAIN)

    def _build(self) -> None:
        if self._matrix is not None:
            return
        app = self.shell.app
        self._doc = app.add_document()
        cell = self._doc.add(Cell(role="output"))
        self._matrix = cell.add(Matrix(report_cursor=True))
        self._legend = self._doc.add(Text("", tone="muted"))
        self._session = Sections(self._doc)
        self._pane = app.panels.add(
            Pane(side="right", min=30, width=42, background=FRAME)
        )
        self._sentence = self._pane.add(Text("", bold=True))
        self._picture = Beside(self.shell, self._pane)
        self._about = Sections(self._pane, gap=True)
        self._below = app.live.add(Stack([Divider()]))
        self._brief = [self._below.add(Text("", bold=True)), self._below.add(Text(""))]

    def _lay_out(self) -> None:
        columns = self.shell.size[0]
        narrow = is_narrow(columns)
        self._pane.update(hidden=narrow, width=about_columns(columns) or None)
        self._below.update(hidden=not narrow)
        self._told = ()

    # -- content --------------------------------------------------------

    def _read(self) -> None:
        """The graph as it is now; what it is on may be gone."""
        before, self._team = self._team, read(self.shell)
        if self.at != Spot() and not self._team.has(self.at):
            self._go(self._team.nearest(self.at, before))

    def _go(self, spot: Spot) -> None:
        self.at = spot
        self._drawn.pop("selected", None)

    def _draw(self) -> None:
        team, at = self._team, self.at
        self._show(
            columns=picture.columns(self.shell, team),
            rows=picture.rows(team, at),
            selected={"row": at.row, "column": at.column},
        )
        self._legend.update(value=picture.legend(team))
        self._session.show(facts.session(self.shell, team, self._started))
        self._tell()
        self._keep_in_view()

    def _keep_in_view(self) -> None:
        """What takes rows from the document scrolls it: the picture is shown again."""
        shell = self.shell
        if shell.dialogs or shell.palette.is_open or shell.forms.is_open:
            self._around = None
            return
        around = sum(map(bool, self._told))
        if around != self._around:
            self._around = around
            self.focus()

    def _show(self, **props: object) -> None:
        changed = {k: v for k, v in props.items() if self._drawn.get(k) != v}
        if changed:
            self._drawn.update(changed)
            self._matrix.update(**changed)

    def _tell(self) -> None:
        """The words, on the side or below."""
        team, at = self._team, self.at
        said = facts.sentence(team, at)
        if self.naming:
            said = say(
                "A new channel: type its name. Everyone here sends and listens at first."
            )
        if is_narrow(self.shell.size[0]):
            told = (said, *([] if self.naming else facts.brief(self.shell, team, at)))
            if told != self._told:
                self._told = told
                self._brief[0].update(value=said, hidden=not said)
                self._brief[1].update(value="\n".join(told[1:]), hidden=not told[1:])
            return
        if (said,) != self._told:
            self._told = (said,)
            self._sentence.update(value=f"{said}\n", hidden=not said)
        entry = self.shell.entries.get(at.column or at.direct or "")
        self._picture.show(entry.creature if entry and not self.naming else None)
        self._about.show([] if self.naming else facts.about(self.shell, team, at))

    # -- keys -----------------------------------------------------------

    def can(self) -> frozenset[str]:
        """What the keys do where it is: ``send`` ``listen`` ``name`` ``add`` ``remove``
        ``edit`` ``limits`` ``model`` ``before`` ``look`` ``two`` ``back`` ``stop``
        ``start`` ``undo`` ``invite`` ``scroll``.
        """
        at, can = self.at, {"name", "add", "invite", "scroll"}
        if at.channel is not None and at.column is not None:
            can |= {"send", "listen"}
            if self._team.does(at.column, LISTEN, at.channel):
                can.add("edit")
        if at.row is None and at.column is not None:
            entry = self.shell.entries[at.column]
            if (away := absence_of(entry.creature)) is not None:
                # what its machine is told once it is back
                if away.stop_waits:
                    can.add("start")
                elif runs(entry):
                    can.add("stop")
            # an agent outside KT has a model and a life of its own
            elif guest_of(entry.creature) is None:
                can |= {"model", "before", "stop" if runs(entry) else "start"}
            if absence_of(entry.creature) is None:
                can.add("look")
                if guest_of(entry.creature) is None:
                    can.add("two")
                if bud_of(entry.creature) is not None:
                    can.add("back")
            if growth(entry.creature) is not None:
                can.add("limits")
            if len(self.shell.entries) > 1:
                can.add("remove")
        if at.channel is not None and at.column is None:
            can |= {"remove", "edit"}
        if self.edits.changes:
            can.add("undo")
        return frozenset(can)

    def key(self, name: str) -> None:
        if name in STEPS:
            self._go(self._team.step(self.at, *STEPS[name]))
            self._draw()
            # what it is on comes into view
            self._matrix.focus()
            self.shell.refresh()
        if name == "switch":
            name = "stop" if "stop" in self.can() else "start"
        if name == "change":
            name = "edit" if "edit" in self.can() else "limits"
        if name not in self.can() or self.naming:
            return
        at, edits, shell = self.at, self.edits, self.shell
        match name:
            case "send" | "listen":
                edits.start(edits.toggle(at.column, at.channel, DIRECTIONS[name]))
            case "name":
                shell.chrome.go(Place(page=GRAPH, area=NAME))
            case "add":
                edits.start(edits.add_creature())
            case "remove" if at.channel is not None:
                on = [self._team.on(at.channel, d) for d in (SEND, LISTEN)]
                members = ", ".join(dict.fromkeys(on[0] + on[1])) or say(facts.NOBODY)
                edits.start(edits.remove_channel(at.channel, members))
            case "remove":
                edits.start(edits.remove_creature(at.column, self._team))
            case "edit" if at.column is not None:
                edits.start(edits.edit_listener(at.column, at.channel))
            case "edit":
                edits.start(edits.edit_channel(at.channel))
            case "limits":
                edits.start(edits.limit_creature(at.column, self._team))
            case "model":
                shell.spawn(shell.settings.pick_model(shell.entries[at.column]))
            case "before":
                shell.spawn(shell.asks.open(shell.entries[at.column]))
            case "look":
                shell.spawn(change_look(shell, shell.entries[at.column]))
            case "two":
                edits.start(become_two(shell, at.column))
            case "back":
                edits.start(take_back(shell, at.column))
            case "stop":
                edits.start(edits.stop_creature(at.column))
            case "start":
                edits.start(edits.start_creature(at.column))
            case "invite":
                shell.spawn(shell.guests.open())
            case "undo":
                edits.start(edits.undo())

    def owns(self, node_id: int) -> bool:
        nodes = (self._matrix, self._field) if self._matrix else ()
        return any(node is not None and node.id == node_id for node in nodes)

    def handle(self, ev: Event) -> None:
        """An event of the picture or of the field a channel is named in."""
        if ev.id != self._matrix.id:
            if ev.kind == "submit":
                self._create(str(ev.value or ""))
        elif not isinstance(ev.value, dict):
            return
        elif ev.kind == "select":
            self._open(Spot(ev.value.get("row"), ev.value.get("column")))
        elif ev.kind == "change" and "cursor" in ev.value:
            to = ev.value["cursor"]
            self.at = Spot(to.get("row"), to.get("column"))
            # the picture is there already
            self._drawn["selected"] = {"row": self.at.row, "column": self.at.column}
            self._draw()
            self.shell.refresh()

    def _open(self, at: Spot) -> None:
        """The conversation of the channel, else of the creature."""
        chrome = self.shell.chrome
        if at.channel is not None:
            chrome.open(CHANNEL + at.channel)
        else:
            chrome.open(f"creature:{at.column or at.direct}")

    # -- a new channel --------------------------------------------------

    def _name(self, naming: bool) -> None:
        if naming == self.naming:
            return
        self.naming = naming
        if naming:
            self._new = self._doc.add(Cell(role="output"), index=1)
            field = Field(label="#", placeholder=say("the channel's name"))
            self._field = self._new.add(field)
        else:
            self._new.remove()
            self._new = self._field = None

    def _create(self, typed: str) -> None:
        name = "-".join(typed.strip().lstrip("#").split())
        if not name:
            return
        graph = self._team
        if name in graph.channels:
            self.shell.app.notify(say("#{name} is there already", name=name), "warning")
            return
        self.shell.chrome.back()
        self.edits.start(self._created(name))

    async def _created(self, name: str) -> None:
        await self.edits.add_channel(name)
        self._read()
        who = self.at.column or self.shell.focus_id
        spot = Spot(CHANNEL + name, who)
        if self._team.has(spot):
            self._go(spot)
