"""A page's frame: a list, and beside it what it is on. A narrow terminal shows one of them at
a time.
"""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Component, Node, Text, Tree

from kohakuterrarium.terminal.ktui.frame.areas import VIEWS, is_narrow
from kohakuterrarium.terminal.ktui.frame.look import FRAME
from kohakuterrarium.terminal.ktui.palette.entry import MIN_NAME, Entry, row
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

HEAD = "head:"


class ListDetail:
    """The list, and the document its page draws the detail in. The page decides which row it
    is on; the keys stay on the list."""

    def __init__(
        self,
        shell: "KtuiShell",
        page: str,
        head: Component | None = None,
        least: int = MIN_NAME,
    ):
        """``head``: drawn above the list. ``least``: what of a name stays in a short row."""
        self.shell = shell
        self.page = page
        self._head, self._least = head, least
        self._said_head: dict = {}
        self.shown = False
        # narrow: the detail is what is shown
        self.inside = False
        self._tree: Node | None = None
        self._above: Node | None = None
        self._detail: Node | None = None
        # under the detail: what it is about, always in sight
        self._facts: Node | None = None
        self._said = ""
        self._drawn: tuple = ()
        # which row of the list it is on
        self._row = 0

    @property
    def narrow(self) -> bool:
        return is_narrow(self.shell.size[0])

    @property
    def reading(self) -> bool:
        """The detail is on screen."""
        return self.shown and (self.inside or not self.narrow)

    # -- showing --------------------------------------------------------

    def show(self, inside: bool) -> None:
        self.shown, self.inside, self._drawn = True, inside, ()
        self._build()
        background = None if self.narrow else FRAME
        for name in (self.page, *([VIEWS] if self._above is not None else [])):
            self.shell.app.area(name).update(background=background)
        self.shell.chrome.lay_out()
        self.focus()

    def hide(self) -> None:
        self.shown = False
        self.detail(None)
        self.facts("")

    def focus(self) -> None:
        if self._tree is not None:
            self._tree.focus()

    def _build(self) -> None:
        if self._tree is not None:
            return
        app = self.shell.app
        self._tree = app.area(self.page).add(Tree(items=[], label_min=self._least))
        if self._head is not None:
            self._above = app.area(VIEWS).add(self._head)
        self._facts = app.live.add(Text("", tone="muted"))
        self._facts.update(hidden=True)

    def is_list(self, node_id: int) -> bool:
        return self._tree is not None and self._tree.id == node_id

    def is_head(self, node_id: int) -> bool:
        return self._above is not None and self._above.id == node_id

    # -- content --------------------------------------------------------

    def head(self, **props: Any) -> None:
        """Changes what is drawn above the list."""
        if self._above is not None and props != self._said_head:
            self._said_head = props
            self._above.update(**props)

    def rows(self, groups: list[tuple[str, list[Entry]]], at: str) -> None:
        """Draws the list, on the entry whose action is ``at``."""
        items: list[dict] = []
        for title, entries in groups:
            items.append({"label": say(title), "value": HEAD + title, "tone": "faint"})
            for e in entries:
                item = row(e, e.action, chosen=e.action == at)
                if e.action == at:
                    # its background may have the tone's own colour
                    item["tone"] = None
                items.append(item)
        if (items, at) != self._drawn:
            row_at = next((i for i, item in enumerate(items) if item["value"] == at), 0)
            moved = not self._drawn or self._row != row_at
            self._drawn, self._row = (items, at), row_at
            self._tree.update(items=items, selected=at)
            if moved:
                self._tree.reveal()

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
