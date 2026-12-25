"""Older turns drawn into a document above those it shows already."""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Cell, Component, Node

from kohakuterrarium.terminal.ktui.view.transcript import Transcript

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.view.view import CreatureView


class PlaceAbove:
    """The place in ``doc`` right before the cell ``mark``: cells added stand there."""

    def __init__(self, doc: Transcript, mark: int, index: int) -> None:
        self.app, self.id = doc.app, doc.id
        self.doc, self.mark, self.index = doc, mark, index
        self.end = index
        self.turns: set[int] = set()

    def add(self, spec: Component, **where: Any) -> Node:
        node = self.doc.insert(spec, self.end)
        self.end += 1
        if isinstance(spec, Cell) and spec.role == "user":
            self.turns.add(node.id)
        return node

    def printed(self, node: Node) -> bool:
        return self.doc.printed(node)

    def discard(self, node: Node) -> None:
        self.doc.discard(node)
        self.end -= 1


class Above:
    """Draws into ``shown`` before its mark of older turns, through a view of its own."""

    def __init__(
        self, shown: "CreatureView", view: "CreatureView", place: PlaceAbove
    ) -> None:
        self.shown, self.view, self.place = shown, view, place

    def goes_on(self) -> bool:
        """Whether the place still is where it was."""
        place = self.place
        return self.shown.doc is place.doc and place.doc.place_of(place.mark) == (
            place.end
        )

    def done(self, older: int, unread: bool) -> None:
        """Everything is drawn; ``older`` turns are before it still, and more if some are
        ``unread``."""
        shown, view, place = self.shown, self.view, self.place
        view.render("status_off")
        place.doc.count_turns(place.turns)
        mark = shown.messages.pop(place.mark)
        place.doc.discard(mark.node)
        shown.messages = {**view.messages, **shown.messages}
        shown.artifacts = view.artifacts + shown.artifacts
        shown.take_open(view)
        shown.drawn.precede(view.drawn, older)
        shown.goes_back = unread
        if older or unread:
            shown.mark_older(older, place.index)
