"""What holds up all creatures of the server, over the input until it is over."""

from typing import TYPE_CHECKING

from kohakutui.ui import Node, Text

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.own_node import OwnNode
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell


class NodeRow:
    """``KtuiShell.node_row``."""

    def __init__(self, shell: "KtuiShell") -> None:
        self._shell = shell
        self._row: Node | None = None
        self._shown = ""

    @property
    def node(self) -> "OwnNode | None":
        """The process of the creatures; None when they run in ktui itself."""
        engine = self._shell.engine
        there = getattr(engine, "keeps_running", False)
        return engine.session.node if there else None

    @property
    def stands(self) -> str:
        """``hangs`` or ``stopped`` while a key starts it again, else nothing."""
        return self.node.stands if self.node is not None else ""

    def build(self) -> None:
        self._row = self._shell.app.bottom.add(Text("", tone="attention"))
        self._row.update(hidden=True)

    def refresh(self) -> None:
        text = self.node.sentence if self.node is not None else ""
        if self._row is not None and text != self._shown:
            self._shown = text
            self._row.update(value=text, hidden=not text)

    def start_again(self) -> None:
        if self.node is not None:
            self._shell.spawn(self.node.start_again())
