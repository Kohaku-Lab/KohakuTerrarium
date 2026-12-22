"""A page's frame: a list on the left and what it is on on the right. In a narrow terminal one
of them is shown at a time.
"""

from typing import TYPE_CHECKING

from kohakutui.ui import Cell, Node, Pane, Text, Tree

from kohakuterrarium.builtins.ktui.frame.widths import is_narrow, list_columns
from kohakuterrarium.builtins.ktui.palette.entry import Entry, row

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

HEAD = "head:"
# the tab strip above and the key line below a list
AROUND = 2


class ListDetail:
    """The list, and the document its page draws the detail in. The page decides which row it
    is on; the keys stay on the list."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.shown = False
        # narrow: the detail is what is shown
        self.inside = False
        self._pane: Node | None = None
        self._in_pane: Node | None = None
        self._list_doc: Node | None = None
        self._in_doc: Node | None = None
        self._detail: Node | None = None
        # under the detail: what it is about, always in sight
        self._facts: Node | None = None
        self._said = ""
        self._drawn: tuple = ()

    # -- geometry -------------------------------------------------------

    @property
    def narrow(self) -> bool:
        return is_narrow(self.shell.size[0])

    @property
    def reading(self) -> bool:
        """The detail is on screen."""
        return self.shown and (self.inside or not self.narrow)

    def width(self) -> int:
        """The cells of a row."""
        columns = self.shell.size[0]
        return columns - 4 if self.narrow else list_columns(columns) - 2

    # -- showing --------------------------------------------------------

    def beside(self, columns: int) -> int:
        """The columns the list takes from everything else: its divider, and a column of air."""
        return 0 if is_narrow(columns) else list_columns(columns) + 2

    def show(self, inside: bool) -> None:
        self._build()
        self.shown, self.inside, self._drawn = True, inside, ()
        self._pane.update(hidden=self.narrow, width=list_columns(self.shell.size[0]))
        if not self.reading:
            self.shell.app.show_document(self._list_doc)
        self.focus()

    def hide(self) -> None:
        self.shown = False
        self.detail(None)
        self.facts("")
        if self._pane is not None:
            self._pane.update(hidden=True)

    def focus(self) -> None:
        tree = self._in_doc if self.narrow else self._in_pane
        if tree is not None:
            tree.focus()

    def _build(self) -> None:
        if self._pane is not None:
            return
        app = self.shell.app
        self._pane = app.panels.add(Pane(side="left", min=30, width=40))
        self._in_pane = self._pane.add(Tree(items=[]))
        self._list_doc = app.add_document()
        self._in_doc = self._list_doc.add(Cell(role="output")).add(Tree(items=[]))
        self._facts = app.live.add(Text("", tone="muted"))
        self._facts.update(hidden=True)

    def is_list(self, node_id: int) -> bool:
        return any(
            t is not None and t.id == node_id for t in (self._in_pane, self._in_doc)
        )

    # -- content --------------------------------------------------------

    def rows(self, groups: list[tuple[str, list[Entry]]], at: str) -> None:
        """Draws the list, on the entry whose action is ``at``."""
        width = self.width()
        items: list[dict] = []
        for title, entries in groups:
            items.append({"label": title, "value": HEAD + title, "tone": "faint"})
            for e in entries:
                item = row(e, e.action, width, chosen=e.action == at)
                if e.action == at:
                    # its background may have the tone's own colour
                    item["tone"] = None
                items.append(item)
        height = max(3, self.shell.size[1] - AROUND)
        drawn = (items, at, height, self.narrow)
        if drawn != self._drawn:
            self._drawn = drawn
            tree = self._in_doc if self.narrow else self._in_pane
            tree.update(items=items, selected=at, height=height)

    def detail(self, doc: Node | None, top: bool = True) -> None:
        """Shows ``doc`` in place of the last detail, which is given up."""
        before, self._detail = self._detail, doc
        if doc is not None:
            self.shell.app.show_document(doc, top=top)
        if before is not None:
            before.remove()

    def facts(self, text: str) -> None:
        if self._facts is not None and text != self._said:
            self._said = text
            self._facts.update(value=text, hidden=not text)
