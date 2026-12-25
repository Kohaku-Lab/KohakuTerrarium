"""What Accessibility says of a window and the parts in it, as lines to read."""

from kohakuterrarium.computer.macos.hand.system.access import Element

DEEPEST, MOST = 12, 400
SAID = ("AXRole", "AXSubrole", "AXIdentifier", "AXTitle", "AXValue", "AXEnabled")
MAY_BE_SET = ("AXSelected", "AXSelectedChildren", "AXFocused", "AXValue")


def of_program(process: int) -> str:
    lines: list[str] = []
    for window in Element.of(process).children("AXWindows"):
        _write(window, 0, lines)
    used = Element.of(process).child("AXFocusedUIElement")
    return "\n".join([*lines, "in use:", *_with_those_above(used)])


def at(process: int, x: float, y: float) -> str:
    """The part at a point of the monitor, and those around it."""
    return "\n".join(_with_those_above(Element.of(process).at(x, y)))


def _with_those_above(part: Element | None) -> list[str]:
    lines = []
    while part is not None and len(lines) < DEEPEST * 2:
        lines.append(_said(part))
        part = part.child("AXParent")
    return lines


def _write(part: Element, depth: int, lines: list[str]) -> None:
    lines.append("  " * depth + _said(part))
    if depth < DEEPEST and len(lines) < MOST:
        for one in part.children("AXChildren"):
            _write(one, depth + 1, lines)


def _said(part: Element) -> str:
    said = {name: part.get(name) for name in SAID}
    told = [f"{name[2:]}={str(it)[:60]!r}" for name, it in said.items() if it]
    settable = [name[2:] for name in MAY_BE_SET if part.can_set(name)]
    return f"{' '.join(told)} box={part.box} may set {settable}"
