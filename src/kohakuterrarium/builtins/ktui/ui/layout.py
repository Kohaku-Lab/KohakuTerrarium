"""kt.ui containers: rows, grids, cards, sections, tabs, accordions and repeats."""

from typing import Any

from kohakutui.ui import Button, Cell, Columns, Divider, Frame, Stack, Tabs, Text

from kohakuterrarium.builtins.kt_ui.expr import ExprError, evaluate
from kohakuterrarium.builtins.kt_ui.salvage import LEFT_OUT
from kohakuterrarium.builtins.ktui.ui.links import ICONS
from kohakuterrarium.builtins.ktui.ui.mount import REPEATED, mount, mount_children
from kohakuterrarium.builtins.ktui.ui.slot import Slot
from kohakuterrarium.builtins.ktui.ui.values import (
    day,
    flag,
    number,
    rich,
    text,
    tone_of,
)
from kohakuterrarium.builtins.ktui.words import say

MAX_EACH = 50
# kinds that take one row, so entries of them need no gap
ONE_ROW = frozenset({"text", "badge", "icon", "link", "progress", "button"})


def _gap(node: dict) -> int:
    return 1 if node.get("gap", "md") in ("md", "lg") else 0


def _stack(parent: Slot, node: dict, scope: dict) -> None:
    if node.get("direction") != "row":
        mount_children(parent, node, scope, _gap(node))
        return
    row = parent.add(Columns(gap=2, pack=True))
    for child in node.get("children") or []:
        mount(row, child, scope)


def _grid(parent: Slot, node: dict, scope: dict) -> None:
    count = number(node.get("columns", 2), scope)
    row = parent.add(Columns(count=int(count) if count and count >= 1 else 2, gap=3))
    for child in node.get("children") or []:
        mount(row, child, scope)


def _card(parent: Slot, node: dict, scope: dict) -> None:
    tone = tone_of(node)
    box = parent.add(Frame(bar=True, tone=tone) if tone else Stack(gap=0))
    title = [*rich(text(node.get("title"), scope), bold=True)]
    if glyph := ICONS.get(node.get("icon", "")):
        title.insert(0, {"text": f"{glyph} ", "tone": tone or "muted"})
    subtitle = text(node.get("subtitle"), scope)
    if subtitle:
        title.append({"text": f"   {subtitle}", "tone": "muted"})
    if "".join(run["text"] for run in title):
        box.add(Text(spans=title))
    mount_children(box, node, scope, 0)


def _section(parent: Slot, node: dict, scope: dict) -> None:
    box = parent.add(Stack(gap=0))
    title = text(node.get("title"), scope)
    if title:
        box.add(Divider(label=title, heading=True))
    mount_children(box, node, scope, 0)


def _tabs(parent: Slot, node: dict, scope: dict) -> None:
    tabs = [t for t in node.get("children") or [] if isinstance(t, dict)]
    ui = parent.ui
    if ui is None or ui.over:
        # every pane: what is behind a tab could no longer be reached
        for tab in tabs:
            _section(parent, {**tab, "title": tab.get("label")}, scope)
        return
    key = ui.key(node, scope)
    drawn = parent.add(
        Tabs(
            labels=[text(t.get("label"), scope) or "·" for t in tabs],
            active=ui.remembered(key, 0),
        )
    )
    ui.on_change(drawn.node, lambda at: ui.remember(key, at), "tabs")
    for tab in tabs:
        mount_children(drawn, tab, scope, 1)


def _accordion(parent: Slot, node: dict, scope: dict) -> None:
    ui = parent.ui
    title = text(node.get("title"), scope)
    if node.get("date"):
        title = f"{title} · {day(node['date'], scope)}"
    box = parent.add(Stack(gap=0))
    if ui is not None and ui.line and ui.over:
        box.add(Text(title, tone="muted"))
        return
    if ui is None or ui.over:
        # open: what it holds could no longer be reached
        box.add(Text(spans=[{"text": "▾ ", "tone": "muted"}, *rich(title)]))
    else:
        key = ui.key(node, scope)
        opened = ui.remembered(key, flag(node.get("open", False), scope))
        label = f"{'▾' if opened else '▸'} {title}"
        tone = "muted" if ui.line else "text"
        head = box.add(Button(segments=[label], separator=" ", tone=tone))
        ui.on_select(head.node, lambda _: ui.remember(key, not opened, draw=True))
        if not opened:
            return
    # a cell without a mark: its content is indented
    mount_children(box.add(Cell(role="system", icon=" ")), node, scope, 0)


def _each(parent: Slot, node: dict, scope: dict) -> None:
    try:
        entries: Any = evaluate(node.get("items", "[]"), scope)
    except ExprError:
        entries = []
    if not isinstance(entries, list):
        return
    child = node.get("child") or {}
    if child.get("type") == LEFT_OUT:
        entries = entries[:1]
    # the entries of a grid or a row are its children
    if parent.kind != "columns":
        parent = parent.add(Stack(gap=0 if child.get("type") in ONE_ROW else 1))
    name = node.get("as", "item")
    for index, item in enumerate(entries[:MAX_EACH]):
        at = (*scope.get(REPEATED, ()), index)
        mount(parent, child, {**scope, name: item, "index": index, REPEATED: at})
    if len(entries) > MAX_EACH:
        parent.add(Text(say("… {n} more", n=len(entries) - MAX_EACH), tone="muted"))


HANDLERS = {
    "stack": _stack,
    "grid": _grid,
    "tab": _stack,
    "card": _card,
    "section": _section,
    "tabs": _tabs,
    "accordion": _accordion,
    "divider": lambda parent, node, scope: parent.add(Divider()),
    "each": _each,
}

__all__ = ["HANDLERS"]
