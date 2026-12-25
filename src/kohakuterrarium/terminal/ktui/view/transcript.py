"""A conversation's document, and how much of it scrollback still lacks.

Inline, what a shown document holds goes to the terminal's scrollback; a document that grew in
full screen, or while another conversation was shown, has cells that never went there. Before
such a document is shown inline, :meth:`Transcript.trim` keeps only the last of them, so going
inline writes the recent part whatever the length of the conversation.
"""

from collections.abc import Callable, Collection

from kohakutui import App
from kohakutui.ui import Cell, Component, Node

# cells written at most when a conversation is shown inline again
CATCH_UP_CELLS = 24


class Transcript(Node):
    """A document whose cells not yet in scrollback are known while ``printing`` is off."""

    __slots__ = ("printing", "_printed", "_pending")

    def __init__(self, app: App, node_id: int, kind: str):
        super().__init__(app, node_id, kind)
        # shown inline: every cell goes to scrollback as it is finished
        self.printing = False
        self._printed = 0
        self._pending: list[tuple[Node, int]] = []

    @classmethod
    def create(cls, app: App) -> "Transcript":
        node = app.add_document()
        # tab goes from the input to the newest block, the one that says so
        node.update(tab_order="newest")
        return cls(app, node.id, node.kind)

    def add(self, spec: Component, turns: int | None = None, **where) -> Node:
        """As :meth:`Node.add`; without ``turns`` a user message counts as one turn."""
        node = super().add(spec, **where)
        if turns is None:
            turns = int(isinstance(spec, Cell) and spec.role == "user")
        self._record(node, turns)
        return node

    def add_mark(self, spec: Component, turns: int, index: int | None = None) -> Node:
        """A cell standing for ``turns`` turns that are not in the document."""
        if index is not None:
            return self.insert(spec, index, turns)
        node = super().add(spec)
        self._record(node, turns)
        return node

    def insert(self, spec: Component, index: int, turns: int = 0) -> Node:
        """A cell at a place that scrollback lacks; it counts as ``turns`` turns."""
        node = super().add(spec, index=index)
        self._pending.insert(index - self._printed, (node, turns))
        return node

    def replace(self, node: Node, spec: Component) -> Node | None:
        """A cell in the place of the finished ``node``; None when scrollback has that."""
        for at, (one, turns) in enumerate(self._pending):
            if one is node:
                with self.app.batch():
                    fresh = self.insert(spec, self._printed + at, turns)
                    self.discard(node)
                return fresh
        return None

    def place_of(self, node_id: int) -> int | None:
        """Where a cell stands; None when scrollback has a part of the document."""
        if self.printing or self._printed:
            return None
        ids = [node.id for node, _ in self._pending]
        return ids.index(node_id) if node_id in ids else None

    def printed(self, node: Node) -> bool:
        """Whether scrollback may have a part of a cell of this document."""
        return all(one is not node for one, _ in self._pending)

    def count_turns(self, turns: Collection[int]) -> None:
        """Have each of the cells ``turns`` count as one turn."""
        self._pending = [
            (node, 1 if node.id in turns else count) for node, count in self._pending
        ]

    def discard(self, node: Node) -> None:
        """Takes a cell that is not finished out again."""
        node.remove()
        kept = [entry for entry in self._pending if entry[0] is not node]
        self._printed -= len(kept) == len(self._pending)
        self._pending = kept

    def take(self, node: Node) -> None:
        """Moves a node from elsewhere (the live region) to the end of the document."""
        node.move(self)
        self._record(node, 0)

    def _record(self, node: Node, turns: int) -> None:
        if self.printing:
            self._printed += 1
        else:
            self._pending.append((node, turns))

    def set_printing(self, printing: bool) -> None:
        """The document is shown inline from now on, or no longer."""
        if printing:
            self._printed += len(self._pending)
            self._pending.clear()
        self.printing = printing

    def trim(
        self,
        unfinished: Collection[int],
        mark: Callable[[int, int], None],
        keep: int = CATCH_UP_CELLS,
    ) -> list[int]:
        """Removes all but the last ``keep`` cells scrollback lacks (from a turn's start when
        one is among them), except the ``unfinished``; returns the removed ids. ``mark(turns,
        index)`` puts a cell in their place."""
        if self.printing or len(self._pending) <= keep:
            return []
        cut = len(self._pending) - keep
        for i in range(cut, len(self._pending)):
            if self._pending[i][1]:
                cut = i
                break
        older, recent = self._pending[:cut], self._pending[cut:]
        held = [entry for entry in older if entry[0].id in unfinished]
        gone = [entry for entry in older if entry[0].id not in unfinished]
        if not gone:
            return []
        with self.app.batch():
            for node, _ in gone:
                node.remove()
            self._pending = held + recent
            mark(sum(turns for _, turns in gone), self._printed)
        return [node.id for node, _ in gone]
