"""Keyed redraws of an inline ``<ui>`` block: nodes are updated in place, not rebuilt.

A block is drawn by calling ``slot.add(spec)`` the way one would call ``Node.add``. A
:class:`Slot` keeps the nodes it added last time, in order. On the next pass a node at the
same position with the same kind gets the props that changed (so a focused control keeps its
focus and caret, and a list its open entries, while the numbers around it change); from the
first child that differs, the rest of that container is drawn anew.
"""

import dataclasses
from typing import Any

from kohakutui.ui import Node


@dataclasses.dataclass
class _Drawn:
    node: Node
    kind: str
    props: dict[str, Any]
    data: Any = None
    children: list["_Drawn"] = dataclasses.field(default_factory=list)


def _props(spec: Any) -> dict[str, Any]:
    return {
        f.name: getattr(spec, f.name)
        for f in dataclasses.fields(spec)
        if f.name != "children"
    }


class Slot:
    """A node to draw into, with what was drawn into it on the previous pass."""

    def __init__(
        self,
        node: Node,
        ui: Any,
        previous: list[_Drawn] | None = None,
        own: _Drawn | None = None,
    ):
        self.node = node
        self.ui = ui
        self._own = own
        self._previous = previous or []
        self._drawn: list[_Drawn] = []
        self._slots: list["Slot"] = []
        self._diverged = False

    @property
    def kind(self) -> str:
        """The kind of node this is ("" for the outermost)."""
        return self._own.kind if self._own is not None else ""

    def add(self, spec: Any, data: list | None = None) -> "Slot":
        """Draws ``spec`` as the next child: the previous node when it still fits. ``data``
        is appended to it piece by piece, again only when it changed."""
        index = len(self._drawn)
        old = None if self._diverged else self._take(index)
        props = _props(spec)
        if old is not None and old.kind == spec.kind:
            changed = {k: v for k, v in props.items() if v != old.props[k]}
            stale = data != old.data
            if stale:
                changed["clear"] = True
            if changed:
                old.node.update(**changed)
            drawn = _Drawn(old.node, spec.kind, props, data)
            slot = Slot(old.node, self.ui, old.children, drawn)
        else:
            if old is not None:
                self._diverge(index)
            stale = True
            drawn = _Drawn(self.node.add(spec), spec.kind, props, data)
            slot = Slot(drawn.node, self.ui, None, drawn)
        if stale:
            for piece in data or ():
                drawn.node.append(piece)
        drawn.children = slot._drawn
        self._drawn.append(drawn)
        self._slots.append(slot)
        return slot

    def update(self, **props: Any) -> None:
        """Changes the node between two passes."""
        changed = {k: v for k, v in props.items() if v != self._own.props.get(k)}
        self._own.props.update(changed)
        if changed:
            self.node.update(**changed)

    def finish(self) -> None:
        """Removes what the previous pass drew beyond this one, here and in every child."""
        for slot in self._slots:
            slot.finish()
        self._diverge(len(self._drawn))

    def _take(self, index: int) -> _Drawn | None:
        return self._previous[index] if index < len(self._previous) else None

    def _diverge(self, index: int) -> None:
        # everything from here on is drawn anew, after the nodes kept so far
        for old in self._previous[index:]:
            old.node.remove()
        self._previous = self._previous[:index]
        self._diverged = True

    @property
    def drawn(self) -> list[_Drawn]:
        return self._drawn


__all__ = ["Slot"]
