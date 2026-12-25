"""kt.ui ``table`` and ``tree``: rows to sort and filter, and an outline to open and close."""

from typing import Any

from kohakutui.ui import Field, Stack, Table, Text, Tree

from kohakuterrarium.builtins.kt_ui.fallback import format_cell, node_text
from kohakuterrarium.builtins.kt_ui.values import to_display
from kohakuterrarium.terminal.ktui.ui.mount import Box
from kohakuterrarium.terminal.ktui.ui.values import flag, is_number, items
from kohakuterrarium.terminal.ktui.words import say

NUMERIC = ("number", "percent", "currency")
TREE_ROWS = 12


def _table(parent: Box, node: dict, scope: dict) -> None:
    if "src" in node:
        parent.add(Text(node_text(node, scope)))
        return
    ui = parent.ui
    columns = [
        c if isinstance(c, dict) else {"key": c}
        for c in items(node.get("columns"), scope)
    ]
    rows = _rows(items(node.get("rows"), scope), columns)
    # {"q", "sort", "desc"}: what was typed, the column's index and its direction
    key = ui.key(node, scope) if ui is not None else ""
    view = ui.remembered(key, {}) if ui is not None else {}
    live = ui is not None and ui.live
    sortable = live and flag(node.get("sortable", False), scope)
    query, sort = view.get("q", ""), view.get("sort")
    shown = [r for r in rows if _matches(r, columns, query)]
    if sort is not None and sort < len(columns):
        shown = _sorted(shown, sort, view.get("desc", False))
    box = parent.add(Stack(gap=0))
    if live and flag(node.get("filter", False), scope):
        field = Field(control="text", value=query, placeholder=say("filter the rows"))
        drawn = box.add(field)
        ui.on_change(
            drawn.spec,
            key,
            lambda q: ui.remember(key, {**view, "q": q}, draw=True),
            "text",
        )
    table = box.add(
        Table(
            columns=[_head(c, i, rows) for i, c in enumerate(columns)],
            rows=[[format_cell(v, c) for v, c in zip(r, columns)] for r in shown],
            borders=False,
            sortable=sortable,
            sorted=None if sort is None else {"key": str(sort), "desc": view["desc"]},
        )
    )
    if len(shown) < len(rows):
        left = say(
            "{n} of {all} rows" if shown else "no rows match",
            n=len(shown),
            all=len(rows),
        )
        box.add(Text(f"{left} · “{query}”", tone="muted"))

    def pick(chosen: str) -> None:
        at = int(chosen)
        after = {**view, "sort": at, "desc": False}
        if at == sort:
            # up, down, then as it was given
            after = {**view, "sort": None if view["desc"] else at, "desc": True}
        ui.remember(key, after, draw=True)

    if sortable:
        ui.on_select(table.spec, key, pick, "table")


def _rows(raw: list, columns: list[dict]) -> list[list]:
    """Each row as its values in column order, as the web reads them."""
    out = []
    for row in raw:
        if isinstance(row, dict):
            got = [row.get(c.get("key")) for c in columns]
        elif isinstance(row, list):
            got = row
        else:
            got = [row]
        out.append((got + [None] * len(columns))[: len(columns)])
    return out


def _head(column: dict, index: int, rows: list[list]) -> dict[str, str]:
    values = [r[index] for r in rows if r[index] not in (None, "")]
    numeric = column.get("format") in NUMERIC or (
        bool(values) and all(map(is_number, values))
    )
    return {
        "key": str(index),
        "label": to_display(column.get("label", column.get("key"))),
        "align": column.get("align") or ("right" if numeric else "left"),
    }


def _matches(row: list, columns: list[dict], query: str) -> bool:
    needle = query.strip().lower()
    return not needle or any(
        needle in format_cell(v, c).lower() for v, c in zip(row, columns)
    )


def _sorted(rows: list[list], index: int, desc: bool) -> list[list]:
    """By one column, numbers before text and empty cells last."""

    def rank(row: list) -> tuple[int, Any]:
        value = row[index]
        if is_number(value):
            return 0, value
        return (2, "") if value in (None, "") else (1, to_display(value).lower())

    out = []
    for kind in range(3):
        same = [r for r in rows if rank(r)[0] == kind]
        out += sorted(same, key=lambda r: rank(r)[1], reverse=desc)
    return out


# -- tree ---------------------------------------------------------------------------------


def _nodes(raw: list, opened: bool, path: str = "") -> list[dict[str, Any]]:
    out = []
    for index, item in enumerate(raw):
        entry = item if isinstance(item, dict) else {"label": item}
        node = {
            "label": to_display(entry.get("label")),
            "value": f"{path}{index}",
            "detail": to_display(entry["badge"]) if entry.get("badge") else None,
        }
        children = entry.get("children")
        if isinstance(children, list) and children:
            node["open"] = bool(entry.get("open", opened))
            node["children"] = _nodes(children, opened, f"{path}{index}.")
        out.append(node)
    return out


def _count(nodes: list[dict]) -> int:
    return sum(1 + _count(n.get("children", [])) for n in nodes)


def _outline(nodes: list[dict], depth: int = 0) -> list[dict[str, Any]]:
    """Every entry on its own line, all of it open."""
    runs: list[dict[str, Any]] = []
    for node in nodes:
        children = node.get("children", [])
        mark = "▾ " if children else "  "
        runs.append({"text": "  " * depth + mark, "tone": "muted"})
        runs.append({"text": node["label"], "bold": bool(children)})
        detail = f"  {node['detail']}" if node["detail"] else ""
        runs.append({"text": f"{detail}\n", "tone": "muted"})
        runs += _outline(children, depth + 1)
    return runs


def _tree(parent: Box, node: dict, scope: dict) -> None:
    ui = parent.ui
    nodes = _nodes(items(node.get("items"), scope), flag(node.get("open", True), scope))
    if not nodes:
        return
    if ui is None or ui.over:
        runs = _outline(nodes)
        runs[-1]["text"] = runs[-1]["text"].rstrip("\n")
        parent.add(Text(spans=runs))
        return
    rows = _count(nodes)
    drawn = parent.add(
        Tree(items=nodes, height=TREE_ROWS if rows > TREE_ROWS else None)
    )
    ui.takes_keys(drawn.spec, ui.key(node, scope), "tree")


HANDLERS = {"table": _table, "tree": _tree}

__all__ = ["HANDLERS"]
