"""Finding the one control an action or condition calls by role and name."""

import asyncio
import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Protocol

from kohakuterrarium.browser.actions.kinds import NAME_SHOWN, Control
from kohakuterrarium.browser.errors import ActionFailedError
from kohakuterrarium.browser.snapshot import (
    CONTAINER_ROLES,
    SUMMARY_ROLES,
    Node,
    is_interactive,
    normalize,
    summary,
)

LOOK_AGAIN_S = 0.25
SHOWN_CONTROLS = 5
ALIKE = 0.6
# What such a control shows is what stands in it, not what it is called.
_HOLDS_TEXT = frozenset({"combobox", "searchbox", "slider", "spinbutton", "textbox"})


class NotThereError(ActionFailedError):
    """What an action needs did not come; nothing was done."""


@dataclass(frozen=True)
class Look:
    """The page as the model would be shown it; ``cut`` when its end is missing."""

    nodes: list[Node]
    cut: bool = False


class Finder(Protocol):
    """What :func:`find` and :func:`control_holds` need from the session."""

    async def look(self) -> Look: ...

    def show(self, nodes: Sequence[Node]) -> None:
        """Let the refs of ``nodes`` be used, as if a result had shown them."""
        ...

    async def pause(self, seconds: float) -> None: ...


def called(node: Node) -> str:
    """What the page calls ``node``: its name, or the text it consists of."""
    text = node.name
    if not text and node.role not in _HOLDS_TEXT:
        text = node.value
    return normalize(text or "")


def matches(nodes: list[Node], control: Control) -> list[Node]:
    """The nodes called exactly so, in page order; case and spacing do not count."""
    name = control.name.casefold()
    return [
        node
        for node, _ in _named(nodes)
        if (node.role == control.role if control.role else is_interactive(node))
        and (not name or called(node).casefold() == name)
    ]


async def find(
    control: Control, finder: Finder, seconds: float, until: float | None = None
) -> str:
    """The ref of the one control called so, waiting up to ``seconds`` for it.

    ``until`` is the loop time at which they are over, when they run already.
    ``ActionFailedError`` when none is there, when several are and ``nth`` does not
    choose, and when it stays disabled.
    """
    clock = asyncio.get_running_loop().time
    until, several = clock() + seconds if until is None else until, False
    while True:
        look = await finder.look()
        found = [node for node in matches(look.nodes, control) if node.ref]
        chosen = _chosen(found, control)
        if chosen is not None and not chosen.has_attr("disabled"):
            finder.show([chosen])
            return chosen.ref
        if chosen is None and len(found) > 1 and control.nth is None:
            if several:
                break
            several = True
        elif clock() >= until:
            break
        await finder.pause(LOOK_AGAIN_S)
    if chosen is not None:
        raise NotThereError(f"it is there but stayed disabled for {seconds:g} s")
    if found:
        finder.show(found[:SHOWN_CONTROLS])
        shown = _listed(look.nodes, found)
        if control.nth is None:
            refs = ", ".join(node.ref for node in found[:SHOWN_CONTROLS])
            more = " and more" if len(found) > SHOWN_CONTROLS else ""
            reason = (
                f"{len(found)} controls are called this ({refs}{more}); "
                "use one of these refs, or nth"
            )
        else:
            reason = f"only {len(found)} called this within {seconds:g} s"
        raise ActionFailedError(reason, detail=f"called this: {shown}")
    near = _alike(look.nodes, control)
    finder.show(near)
    raise NotThereError(
        f"no control is called this within {seconds:g} s",
        detail=f"called alike: {_listed(look.nodes, near)}" if near else "",
    )


async def control_holds(control: Control, gone: bool, finder: Finder) -> bool:
    """Whether the control can be used now, or cannot when ``gone``.

    A disabled control cannot be used. On a page that is still empty, or whose end is
    missing, nothing counts as gone.
    """
    look = await finder.look()
    found = [
        node for node in matches(look.nodes, control) if not node.has_attr("disabled")
    ]
    there = len(found) >= (control.nth or 1)
    return not there and bool(look.nodes) and not look.cut if gone else there


def _chosen(found: list[Node], control: Control) -> Node | None:
    if control.nth is not None:
        return found[control.nth - 1] if len(found) >= control.nth else None
    return found[0] if len(found) == 1 else None


def _alike(nodes: list[Node], control: Control) -> list[Node]:
    """Controls the caller may have meant, the likeliest first."""
    name = control.name.casefold()

    def likeness(node: Node) -> float:
        other = called(node).casefold()
        if not name or not other:
            return float(node.role == control.role)
        if name in other or other in name:
            return 1.0
        return SequenceMatcher(None, name, other).ratio()

    scored = [
        (likeness(node), node)
        for node, _ in _named(nodes)
        if node.ref and is_interactive(node)
    ]
    close = [pair for pair in scored if pair[0] >= ALIKE]
    close.sort(key=lambda pair: -pair[0])
    return [node for _, node in close[:SHOWN_CONTROLS]]


def _listed(nodes: list[Node], chosen: list[Node]) -> str:
    places = {id(node): place for node, place in _named(nodes)}
    lines = []
    for number, node in enumerate(chosen[:SHOWN_CONTROLS], 1):
        state = " [disabled]" if node.has_attr("disabled") else ""
        place = places[id(node)]
        lines.append(
            f"{number}. {node.role} {_quoted(called(node))} [ref={node.ref}]{state}"
            + (f" in {place}" if place else "")
        )
    more = len(chosen) - SHOWN_CONTROLS
    return "; ".join(lines) + (f"; and {more} more" if more > 0 else "")


def _named(nodes: list[Node], place: str = "") -> Iterator[tuple[Node, str]]:
    """Every element in page order, with the nearest part of the page that has a name."""
    stack = [(node, place) for node in reversed(nodes)]
    while stack:
        node, inside = stack.pop()
        if node.kind == "element":
            yield node, inside
        here = _place(node) or inside
        stack.extend((child, here) for child in reversed(node.children))


def _place(node: Node) -> str:
    if node.role in CONTAINER_ROLES and node.name:
        return f"{node.role} {_quoted(node.name)}"
    if node.role in SUMMARY_ROLES and (text := node.name or summary(node)):
        return f"{node.role} {_quoted(text)}"
    return ""


def _quoted(text: str) -> str:
    text = normalize(text)
    if len(text) > NAME_SHOWN:
        text = text[: NAME_SHOWN - 1] + "…"
    return json.dumps(text, ensure_ascii=False)
