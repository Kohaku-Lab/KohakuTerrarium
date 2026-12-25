"""Finding the one control an action or condition calls by role and name."""

import asyncio
import json
import re
from collections.abc import Iterator, Sequence
from difflib import SequenceMatcher
from typing import Protocol

from kohakuterrarium.browser.actions.kinds import NAME_SHOWN, Control
from kohakuterrarium.browser.actions.stand import View, row_of, same_control, stands
from kohakuterrarium.browser.errors import ActionFailedError, RefGoneError
from kohakuterrarium.browser.page.snapshot import (
    CONTAINER_ROLES,
    SUMMARY_ROLES,
    Node,
    is_interactive,
    normalize,
    summary,
)

LOOK_AGAIN_S = 0.25
# A digit, or a letter of a script that puts spaces around every word.
_LETTER = r"[\dA-Za-z\u00c0-\u052f\u1e00-\u1fff]"
# How long a control is looked for whose ref is gone.
GONE_LOOK_S = 1.0
SHOWN_CONTROLS = 5
ALIKE = 0.6
# What such a control shows is what stands in it, not what it is called.
_HOLDS_TEXT = frozenset({"combobox", "searchbox", "slider", "spinbutton", "textbox"})


class NotThereError(ActionFailedError):
    """What an action needs did not come; nothing was done."""


class Look(View):
    """The page as the model would be shown it, or an empty one while it loads."""


class Finder(Protocol):
    """What :func:`find` and :func:`control_holds` need from the session."""

    async def look(self) -> Look: ...

    def view_of(self, ref: str) -> View | None:
        """The page of the last result that showed ``ref``."""
        ...

    def show(self, nodes: Sequence[Node], *, told: bool = True) -> None:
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
    name, row = control.name.casefold(), _whole_words(control.row.casefold())
    return [
        one.node
        for one in stands(nodes)
        if (one.node.role == control.role if control.role else is_interactive(one.node))
        and (not name or called(one.node).casefold() == name)
        and (row is None or row.search(row_of(one).casefold()))
    ]


def _whole_words(text: str) -> re.Pattern[str] | None:
    """Finds ``text`` where no word or number goes on beside it, ``None`` for no text."""
    if not text:
        return None
    before = f"(?<!{_LETTER})" if re.match(_LETTER, text[0]) else ""
    after = f"(?!{_LETTER})" if re.match(_LETTER, text[-1]) else ""
    return re.compile(before + re.escape(text) + after)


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
            finder.show([chosen], told=False)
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
        shown = listed(look.nodes, found)
        if control.nth is None:
            refs = ", ".join(node.ref for node in found[:SHOWN_CONTROLS])
            more = " and more" if len(found) > SHOWN_CONTROLS else ""
            reason = (
                f"{len(found)} controls are called this ({refs}{more}); "
                "use one of these refs, or row"
            )
        else:
            reason = f"only {len(found)} called this within {seconds:g} s"
        raise ActionFailedError(reason, detail=f"called this: {shown}")
    near = _alike(look.nodes, control)
    finder.show(near)
    raise NotThereError(
        f"no control is called this within {seconds:g} s",
        detail=f"called alike: {listed(look.nodes, near)}" if near else "",
    )


async def find_again(ref: str, finder: Finder, gone: RefGoneError) -> str:
    """The ref that the control of a ref that is ``gone`` has now.

    ``ActionFailedError`` when none is surely the same; it names those that are called
    the same.
    """
    then = finder.view_of(ref)
    if then is None:
        raise gone
    clock = asyncio.get_running_loop().time
    until = clock() + GONE_LOOK_S
    while True:
        look = await finder.look()
        again = same_control(ref, then, look)
        if again.node is not None:
            finder.show([again.node])
            return again.node.ref
        if clock() >= until:
            break
        await finder.pause(LOOK_AGAIN_S)
    if not again.called:
        raise ActionFailedError(
            f"{gone.reason}, and nothing there is called the same", detail=gone.detail
        )
    finder.show(again.called[:SHOWN_CONTROLS])
    refs = ", ".join(node.ref for node in again.called[:SHOWN_CONTROLS])
    raise ActionFailedError(
        f"{gone.reason}, and which one it is now is not sure ({again.why}); "
        f"called the same: {refs}",
        detail=f"called the same: {listed(look.nodes, again.called)}",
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


def listed(nodes: list[Node], chosen: Sequence[Node]) -> str:
    """The first of ``chosen`` with their refs and where they stand, on one line."""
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
