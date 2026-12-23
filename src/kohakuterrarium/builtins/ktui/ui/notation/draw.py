"""kt.ui ``diagram`` and ``math`` nodes."""

from kohakutui.ui import Code, Stack, Text

from kohakuterrarium.builtins.ktui.ui.links import browser_button
from kohakuterrarium.builtins.ktui.ui.notation import flowchart, latex
from kohakuterrarium.builtins.ktui.ui.slot import Slot
from kohakuterrarium.builtins.ktui.ui.values import text


def _source(box: Slot, source: str, lang: str) -> None:
    """What the block says, and the browser where it can be seen drawn."""
    box.add(Code(value=source.strip("\n"), lang=lang))
    browser_button(box)


def _diagram(parent: Slot, node: dict, scope: dict) -> None:
    box = parent.add(Stack(gap=0))
    title = text(node.get("title"), scope)
    if title:
        box.add(Text(title, bold=True))
    source = text(node.get("source"), scope)
    chart = flowchart.read(source)
    if chart is None:
        _source(box, source, "mermaid")
        return
    for line in flowchart.draw(chart):
        box.add(Text(spans=line))


def _math(parent: Slot, node: dict, scope: dict) -> None:
    source = str(node.get("value", ""))
    shown = latex.one_line(source)
    if shown is None:
        _source(parent.add(Stack(gap=0)), source, "latex")
        return
    lead = "  " if node.get("display") else ""
    parent.add(Text(f"{lead}{shown}"))


HANDLERS = {"diagram": _diagram, "math": _math}

__all__ = ["HANDLERS"]
