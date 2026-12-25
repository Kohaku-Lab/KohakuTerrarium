"""Where a control stands on a page, and whether one of a later page is the same.

A page that loads again gives every element a new ref. The control that a ref named is
told by its role, its name and the whole text of the rows it stands in; where that
leaves any doubt, there is no answer.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.browser.page.refs import frame_prefix
from kohakuterrarium.browser.page.snapshot import SUMMARY_ROLES, Node, normalize, walk

FRAME_ROLE = "iframe"


@dataclass(frozen=True)
class View:
    """One reading of a page; ``docs`` names the document in each of its frames.

    ``cut`` when the end of the page is missing.
    """

    url: str
    nodes: list[Node]
    docs: dict[str, Any] = field(default_factory=dict)
    cut: bool = False


@dataclass(frozen=True)
class Stand:
    """A control and what it stands in, the nearest first, the frame not included."""

    node: Node
    inside: tuple[Node, ...]
    framed: bool

    @property
    def rows(self) -> tuple[str, ...]:
        """The whole text of every row it stands in, the nearest first."""
        return tuple(
            whole_text(node) for node in self.inside if node.role in SUMMARY_ROLES
        )


@dataclass(frozen=True)
class Again:
    """The same control on a later page, or why none can be told to be it.

    ``called`` are the controls there with its role and name.
    """

    node: Node | None = None
    why: str = ""
    called: Sequence[Node] = ()


def stands(nodes: list[Node]) -> Iterator[Stand]:
    """Every element in page order with what it stands in."""
    stack: list[tuple[Node, tuple[Node, ...], bool]] = [
        (node, (), False) for node in reversed(nodes)
    ]
    while stack:
        node, inside, framed = stack.pop()
        if node.kind == "element":
            yield Stand(node, inside, framed)
        if node.role == FRAME_ROLE:
            within, below = (), True
        else:
            within, below = (node, *inside), framed
        stack.extend((child, within, below) for child in reversed(node.children))


def texts(nodes: list[Node]) -> list[str]:
    """Every name and text of a page or a part of it, in order."""
    found = []
    for node, _, _ in walk(nodes):
        if node.kind == "opaque":
            found.append(normalize(node.raw))
        elif node.kind != "prop":
            found += [normalize(part) for part in (node.name, node.value) if part]
    return [text for text in found if text]


def whole_text(node: Node) -> str:
    return " ".join(texts([node]))


def row_of(stand: Stand) -> str:
    """The text of the nearest row that says more than the control does.

    Outside of any row it is what the nearest part of the page with more text says.
    """
    own = whole_text(stand.node)
    for rows_only in (True, False):
        for node in stand.inside:
            if rows_only and node.role not in SUMMARY_ROLES:
                continue
            if (text := whole_text(node)) != own:
                return text
    return ""


def same_control(ref: str, then: View, now: View) -> Again:
    """The control that ``ref`` named on ``then``, as it stands on ``now``.

    In a list of rows the whole text of its rows decides, under headings that all
    stood there before. One that was alone on its page counts only while the page
    shows nothing that it did not show then.
    """
    old = next((one for one in stands(then.nodes) if one.node.ref == ref), None)
    if old is None:
        return Again()
    alike = [one for one in stands(now.nodes) if _called(one, old)]
    called = [one.node for one in alike if one.node.ref]
    if then.url != now.url:
        return Again(why="the page is another one", called=called)
    if then.cut or now.cut:
        return Again(why="the page is too long to be sure", called=called)
    before = [one for one in stands(then.nodes) if _called(one, old)]
    alike = [one for one in alike if _same_frame(one, old, now, then)]
    before = [one for one in before if _same_frame(one, old, then, then)]
    if sum(one.rows == old.rows for one in before) > 1:
        return Again(why="more than one read like it", called=called)
    found = [one for one in alike if one.rows == old.rows]
    known = _nothing_new if len(before) == 1 else _same_headings
    if found and not known(then, now):
        return Again(why="the page says something else now", called=called)
    if len(found) == 1 and found[0].node.ref:
        return Again(found[0].node, called=called)
    if found:
        return Again(why="more than one reads like it", called=called)
    why = "its row is gone or reads differently" if old.rows else "it is gone"
    return Again(why=why, called=called)


def _called(one: Stand, other: Stand) -> bool:
    return one.node.fingerprint == other.node.fingerprint


def _same_frame(one: Stand, other: Stand, view: View, others: View) -> bool:
    if not one.framed and not other.framed:
        return True
    if one.framed != other.framed:
        return False
    here = view.docs.get(frame_prefix(one.node.ref or ""))
    return here is not None and here == others.docs.get(
        frame_prefix(other.node.ref or "")
    )


def _same_headings(then: View, now: View) -> bool:
    """Whether every heading of ``now`` outside its rows stood on ``then`` already."""
    return _headings(now) <= _headings(then)


def _headings(view: View) -> set[str]:
    return {
        whole_text(one.node)
        for one in stands(view.nodes)
        if one.node.role == "heading" and not one.rows
    }


def _nothing_new(then: View, now: View) -> bool:
    """Whether every text of ``now`` stood on ``then`` already, in the same order."""
    earlier = iter(texts(then.nodes))
    return all(text in earlier for text in texts(now.nodes))
