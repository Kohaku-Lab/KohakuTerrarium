"""Forms: several fields filled at once (add or edit a provider, a model, an MCP server, a
drive; a module's options). Full screen draws a form where the chat or a page's detail is: the
fields one under another (tab, ↓ or enter moves on, ←/→ changes a choice), then Save /
Cancel; esc cancels. Inline asks the fields one at a time at the input (enter keeps the shown value, esc
cancels).

A field is ``{"name", "label", "value", "control": "text" | "select", "options", "hint"}``; an option is
a value or ``{"label", "value"}``. ``"when"`` takes the values so far and says whether the field is
shown; one that is not shown is not in the answer.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from kohakutui import Event
from kohakutui.ui import Button, Cell, Field, Node, Picker, Prompt, Text
from rich.cells import cell_len, set_cell_size

from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

# takes the values and returns why some are refused, by field name ("" for the form as a
# whole); nothing: they are saved
Save = Callable[[dict[str, str]], Awaitable[dict[str, str]]]


def _shown(field: dict, values: dict[str, str]) -> bool:
    when = field.get("when")
    return when is None or when(values)


# a longer hint reads like a value inside an empty field; all of them are below the form
PLACEHOLDER_MAX = 40
# a shorter list has no row to filter it until something is typed
UNFILTERED = 10


def _placeholder(hint: str) -> str:
    return hint if cell_len(hint) <= PLACEHOLDER_MAX else say("(empty)")


def _choices(field: dict) -> list[dict]:
    """The options of a select, each with what is shown for it."""
    options = field.get("options") or []
    return [o if isinstance(o, dict) else {"label": o, "value": o} for o in options]


class Forms:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self._open: _Page | None = None

    @property
    def is_open(self) -> bool:
        """A form page has the keys."""
        return self._open is not None

    def cancel(self) -> None:
        """Closes the open form unsaved."""
        if self._open is not None:
            self._open.close(None)

    async def ask(
        self, title: str, fields: list[dict], save: Save | None = None
    ) -> dict | None:
        """The filled values (name → text), or None when cancelled. With ``save`` the form
        stays open, saying why, until its values are taken."""
        if self.shell.mode != "fullscreen":
            return await self._inline(title, fields, save)
        self.cancel()
        page = self._open = _Page(self.shell, title, fields, save)
        self.shell.refresh()
        page.first.focus()
        try:
            return await page.done
        finally:
            if self._open is page:
                self._open = None
                self.shell.chrome.restore_document()
            page.doc.remove()
            self.shell.refresh()

    def handle(self, ev: Event) -> bool:
        """The open form's events; True when taken."""
        return self._open is not None and self._open.handle(ev)

    # -- inline: one field at a time -------------------------------------

    async def _inline(
        self, title: str, fields: list[dict], save: Save | None
    ) -> dict | None:
        """The values once ``save`` took them; what it refuses is asked again."""
        values: dict[str, str] = {}
        asked = fields
        while asked:
            for f in asked:
                if not _shown(f, values):
                    continue
                answer = await self._field(title, f, values.get(f["name"]))
                if answer is None:
                    return None
                values[f["name"]] = answer
            wrong = await save(dict(values)) if save is not None else {}
            if not wrong:
                return values
            labels = {f["name"]: f["label"] for f in fields}
            for name, why in wrong.items():
                said = say(
                    "not saved: {name} {why}", name=labels.get(name, ""), why=why
                )
                self.shell.app.notify(said.replace("  ", " "), "error")
            asked = [f for f in fields if f["name"] in wrong]
        return None

    async def _field(self, title: str, f: dict, refused: str | None) -> str | None:
        """What is chosen or typed for one field; ``refused``: what was typed before."""
        hint = f.get("hint") or ""
        label = " · ".join(filter(None, (title, f["label"], hint)))
        current = str(f.get("value", "") or "") if refused is None else refused
        if f.get("control") == "select":
            items = [{**o, "current": o["value"] == current} for o in _choices(f)]
            filtered = None if len(items) > UNFILTERED else " "
            titled = one_line(label, self.shell.size[0] - 4)
            answer = await self.shell.panel(
                Picker(items=items, title=titled, placeholder=filtered)
            )
            return None if answer is None else str(answer)
        answer = await self.shell.panel(
            Prompt(question=label, placeholder=current or None, value=refused)
        )
        if answer is None:
            return None
        return str(answer) if str(answer).strip() else current


class _Page:
    """A form drawn in a document of its own."""

    def __init__(
        self, shell: "KtuiShell", title: str, fields: list[dict], save: Save | None
    ):
        self.shell, self._save, self._fields = shell, save, fields
        self.done: asyncio.Future = asyncio.get_running_loop().create_future()
        self.values = {f["name"]: str(f.get("value", "") or "") for f in fields}
        self.doc: Node = shell.app.add_document()
        self.doc.add(Text(title, bold=True))
        self._names: dict[int, str] = {}
        self._nodes: dict[int, Node] = {}
        # the values of a select, by what is shown for them
        self._values: dict[int, dict[str, str]] = {}
        # each field's cell ("" the buttons'), where why its value is not taken is said
        self._cells: dict[str, Node] = {}
        self._notes: list[Node] = []
        width = max(cell_len(f["label"]) for f in fields)
        for f in fields:
            self._add(f, width)
        buttons = Button(
            segments=[
                {"label": say("Save"), "value": "save"},
                {"label": say("Cancel"), "value": "cancel"},
            ],
            focused_hint=say("  ←→ choose · enter"),
        )
        self._cells[""] = self.doc.add(Cell(role="output"))
        self._buttons = self._cells[""].add(buttons)
        # what each field is for, below the form: beside it there is no room
        self._hints = self.doc.add(Text("", tone="faint"))
        self._arrange()
        shell.app.show_document(self.doc, top=True)

    def _add(self, f: dict, width: int) -> None:
        select = f.get("control") == "select"
        value, values = self.values[f["name"]], {}
        if select:
            values = {o["label"]: o["value"] for o in _choices(f)}
            value = next((shown for shown, v in values.items() if v == value), value)
        spec = Field(
            control="select" if select else "text",
            label=set_cell_size(f["label"], width),
            value=value,
            options=list(values) if select else None,
            placeholder=None if select else _placeholder(f.get("hint") or ""),
        )
        # in a cell a document draws which control has the keys
        cell = self._cells[f["name"]] = self.doc.add(Cell(role="output"))
        node = cell.add(spec)
        self._names[node.id] = f["name"]
        self._nodes[node.id] = node
        self._values[node.id] = values
        if len(self._names) == 1:
            self.first = node

    def _arrange(self) -> None:
        """Draw the fields that the values ask for, with their hints."""
        asked = [f for f in self._fields if _shown(f, self.values)]
        self._asked = {f["name"] for f in asked}
        for name, cell in self._cells.items():
            if name:
                cell.update(hidden=name not in self._asked)
        lines = [f"{f['label']}: {f['hint']}" for f in asked if f.get("hint")]
        text = "\n" + "\n".join(lines) if lines else ""
        self._hints.update(value=text, hidden=not lines)

    def close(self, values: dict | None) -> None:
        if not self.done.done():
            self.done.set_result(values)

    def handle(self, ev: Event) -> bool:
        if ev.id in self._names:
            if ev.kind == "change" and ev.value is not None:
                typed = str(ev.value)
                self.values[self._names[ev.id]] = self._values[ev.id].get(typed, typed)
                with self.shell.app.batch():
                    self._arrange()
            elif ev.kind == "submit":
                self._next(ev.id)
            return True
        if ev.id == self._buttons.id and ev.kind == "select":
            if ev.value == "save":
                self.shell.spawn(self._submit())
            else:
                self.close(None)
            return True
        if ev.kind == "action" and ev.data.get("name") == "escape":
            self.close(None)
            return True
        return False

    def _next(self, node_id: int) -> None:
        """Enter in a field: on to the next one, out of the last one saves."""
        ids = [i for i, name in self._names.items() if name in self._asked]
        at = ids.index(node_id) + 1
        if at < len(ids):
            self._nodes[ids[at]].focus()
        else:
            self.shell.spawn(self._submit())

    async def _submit(self) -> None:
        values = {k: v for k, v in self.values.items() if k in self._asked}
        wrong = await self._save(values) if self._save is not None else {}
        if not wrong:
            self.close(values)
            return
        with self.shell.app.batch():
            for note in self._notes:
                note.remove()
            self._notes = [
                self._cells[name].add(Text(f"  {why}", tone="error"))
                for name, why in wrong.items()
            ]
        # the first one to put right has the keys
        for node_id, name in self._names.items():
            if name in wrong:
                self._nodes[node_id].focus()
                break
