"""Draws a kt.ui spec node with the handler of its type, and the children of a container.

``mount(parent, node, scope)`` adds ``node`` to ``parent`` (a :class:`Box`) with every prop
evaluated in ``scope`` (state plus computed values, see ``kt_ui.spec.build_scope``). The tree
this makes is drawn by its block at once. ``components`` fills ``HANDLERS``.
"""

from collections.abc import Callable
from typing import Any

from kohakutui.ui import Component, Stack, Text

from kohakuterrarium.builtins.kt_ui.components import INPUT_TYPES
from kohakuterrarium.builtins.kt_ui.fallback import node_text
from kohakuterrarium.builtins.kt_ui.settle import settled
from kohakuterrarium.terminal.ktui.ui.values import flag


class Box:
    """A component that handlers add to. ``ui``: the ``block.BlockUi`` of its block, None when
    nothing in it can be used."""

    def __init__(self, spec: Component, ui: Any):
        self.spec = spec
        self.ui = ui

    @property
    def kind(self) -> str:
        return self.spec.kind

    def add(self, spec: Component) -> "Box":
        self.spec.children.append(spec)
        return Box(spec, self.ui)


Handler = Callable[[Box, dict, dict], None]
HANDLERS: dict[str, Handler] = {}
# scope entry: the index in each ``each`` around a node (no expression can name it)
REPEATED = "#"

# kinds that stand together without a blank line when they follow each other
_FAMILIES = {
    **{name: "input" for name in INPUT_TYPES},
    **{name: "label" for name in ("badge", "link", "icon")},
    **{name: name for name in ("accordion", "button", "copy", "progress", "timer")},
}


def mount(parent: Box, node: Any, scope: dict[str, Any]) -> None:
    """Adds ``node`` (a validated spec node) under ``parent``."""
    if not isinstance(node, dict) or not _visible(node, scope):
        return
    node = settled(node, scope)
    HANDLERS.get(node.get("type", ""), _fallback)(parent, node, scope)


def mount_children(parent: Box, node: dict, scope: dict[str, Any], gap: int) -> None:
    """The children of ``node`` in a column of their own, ``gap`` rows apart; what belongs
    together (inputs, a heading and what it heads) has no gap."""
    shown = [
        child
        for child in node.get("children") or []
        if isinstance(child, dict) and _visible(child, scope)
    ]
    groups: list[list[dict]] = []
    for child in shown:
        if groups and _together(groups[-1][-1], child):
            groups[-1].append(child)
        else:
            groups.append([child])
    if len(groups) == 1:
        gap = 0
    box = parent.add(Stack(gap=gap, align_labels=True))
    for group in groups:
        inner = box
        if gap and len(group) > 1:
            inner = box.add(Stack(gap=0, align_labels=True))
        for child in group:
            mount(inner, child, scope)


def _visible(node: dict, scope: dict[str, Any]) -> bool:
    return "visible" not in node or flag(node["visible"], scope)


def _together(above: dict, below: dict) -> bool:
    kind, following = above.get("type"), below.get("type")
    if kind in ("heading", "divider") or following == "divider":
        return True
    if following == "text" and (below.get("muted") or below.get("size") == "sm"):
        return kind == "text"
    family = _FAMILIES.get(kind)
    return family is not None and family == _FAMILIES.get(following)


def _fallback(parent: Box, node: dict, scope: dict) -> None:
    shown = node_text(node, scope)
    if shown:
        parent.add(Text(shown))


__all__ = ["Box", "HANDLERS", "Handler", "REPEATED", "mount", "mount_children"]
