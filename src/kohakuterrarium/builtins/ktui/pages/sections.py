""":class:`Sections`: titled lists of facts under one another."""

from typing import Any

from kohakutui.ui import KV, Node, Stack, Text

# a title, and (label, value) rows
Section = tuple[str, list[tuple[str, Any]]]


class Sections:
    """While the same titles are shown, their rows are updated in place."""

    def __init__(self, parent: Node, gap: bool = False):
        """``gap``: a blank line between them (a document already puts one there)."""
        self.parent = parent
        self._gap = gap
        # [title, its node, the rows' node, the rows]
        self._shown: list[list[Any]] = []

    def show(self, sections: list[Section]) -> None:
        if [title for title, _ in sections] != [s[0] for s in self._shown]:
            for shown in self._shown:
                shown[1].remove()
            self._shown = [self._add(i, title) for i, (title, _) in enumerate(sections)]
        for shown, (_, rows) in zip(self._shown, sections):
            if rows != shown[3]:
                shown[3] = rows
                fields = [
                    {"label": label, "value": str(value)} for label, value in rows
                ]
                shown[2].update(fields=fields)

    def _add(self, index: int, title: str) -> list[Any]:
        above = "\n" if self._gap and index else ""
        node = self.parent.add(Stack([Text(above + title, bold=True)]))
        return [title, node, node.add(KV(fields=[])), None]
