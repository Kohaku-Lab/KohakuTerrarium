"""Fewer lines for the same page: what a line says twice, and rows and lists of plain parts.

``tidy`` works on a tree cleaned by ``snapshot.clean`` and returns a new one. Refs, roles
and names stay as they are; actions look for controls in the tree it was made from.
"""

import re
from dataclasses import dataclass, replace
from urllib.parse import unquote

from kohakuterrarium.browser.page.snapshot import (
    Node,
    collapse_wrappers,
    normalize,
    walk,
)

URL_SHOWN = 100
OPTIONS_SHOWN = 20
FOLDED_CHARS = 2000

CELL_ROLES = frozenset({"cell", "columnheader", "gridcell", "rowheader"})
# What such a control holds is its value, not a repetition of its name.
FIELD_ROLES = frozenset(
    {"combobox", "listbox", "searchbox", "slider", "spinbutton", "textbox"}
)
INLINE_ROLES = frozenset(
    {
        "code",
        "deletion",
        "emphasis",
        "generic",
        "insertion",
        "mark",
        "strong",
        "subscript",
        "superscript",
        "text",
        "time",
    }
)
_FOLDING_ROLES = (
    INLINE_ROLES
    | CELL_ROLES
    | {"blockquote", "button", "caption", "definition", "heading", "link", "listitem"}
    | {"note", "paragraph", "term"}
)
# Such a part without anything in it is not told.
_SILENT_ROLES = frozenset(
    {"generic", "paragraph", "superscript", "subscript", "strong", "emphasis", "log"}
)
# Letters of icon fonts and characters without a width.
_GLYPHS = re.compile(
    "[\u200b-\u200f\u2060-\u2064\ue000-\uf8ff\ufeff\U000f0000-\U0010fffd]"
)
_FOREIGN = re.compile(r"(?:%[89A-Fa-f][0-9A-Fa-f])+")
_NO_ADDRESS = re.compile(r"#?|(?i:javascript):.*", re.DOTALL)


def plain(text: str) -> str:
    """``text`` without icon letters, its white space collapsed."""
    return normalize(_GLYPHS.sub(" ", text))


@dataclass(frozen=True)
class Tidy:
    """``whole`` keeps every option and the end of long addresses; ``inline`` puts a link
    into the sentence it stands in, without its address."""

    whole: bool = False
    inline: bool = True


def tidy(nodes: list[Node], how: Tidy = Tidy()) -> list[Node]:
    """``nodes`` in fewer lines."""
    return collapse_wrappers(_tidy(nodes, how))


def _tidy(nodes: list[Node], how: Tidy) -> list[Node]:
    out = []
    for node in nodes:
        if node.kind == "opaque":
            out.append(node)
            continue
        if node.kind == "prop":
            node = _address(node, how.whole) if node.role == "/url" else node
        elif node.kind == "text":
            text = plain(node.value or "")
            node = replace(node, value=text) if text else None
        else:
            node = _element(node, how)
        if node is not None:
            out.append(node)
    return out


def _address(node: Node, whole: bool) -> Node | None:
    """The address a link leads to, ``None`` when it leads nowhere."""
    url = _FOREIGN.sub(_readable, node.value or "")
    if _NO_ADDRESS.fullmatch(url):
        return None
    if not whole and len(url) > URL_SHOWN:
        url = url[: URL_SHOWN - 1] + "…"
    return replace(node, value=url)


def _readable(encoded: re.Match) -> str:
    """Letters beyond ASCII as they are written, where they can be read."""
    try:
        text = unquote(encoded[0], errors="strict")
    except UnicodeDecodeError:
        return encoded[0]
    return text if text.isprintable() else encoded[0]


def _element(node: Node, how: Tidy) -> Node | None:
    if node.name:
        node = _without_echo(node)
    children = _tidy(node.children, how)
    value = node.value
    if value is not None and node.role not in FIELD_ROLES:
        value = plain(value) or None
        if value and node.name and value.casefold() in plain(node.name).casefold():
            value = None
    node = replace(node, value=value, children=children)
    if _is_empty(node):
        return None
    if node.role == "row":
        node = _row(node, how.inline)
    elif node.role in ("combobox", "listbox"):
        node = _options(node, how.whole)
    elif node.role in _FOLDING_ROLES and not node.name:
        node = _sentence(node, how.inline)
    return node


def _is_empty(node: Node) -> bool:
    bare = not node.name and node.value is None and not node.attrs
    return bare and not node.children and node.role in _SILENT_ROLES


def _said(node: Node) -> str | None:
    """The text of a part that only says something; ``None`` when there is more to it."""
    piece = _piece(replace(node, role="generic"), False)
    return piece[0] if piece else None


def _without_echo(node: Node) -> Node:
    """``node`` without the parts whose text already stands in its name."""
    name = plain(node.name or "").casefold()
    kept = []
    for child in node.children:
        texts = _texts(child)
        if texts is None or not all(text.casefold() in name for text in texts):
            kept.append(child)
    return node if len(kept) == len(node.children) else replace(node, children=kept)


def _texts(node: Node) -> list[str] | None:
    """Every text in ``node``; ``None`` when something in it can be used by its ref."""
    if node.kind in ("prop", "opaque"):
        return None
    found = []
    for part, _, _ in walk([node]):
        if part.kind in ("prop", "opaque") or part.ref:
            return None
        found.extend(plain(text) for text in (part.name, part.value) if text)
    return found


def _row(node: Node, inline: bool) -> Node:
    """A row of cells that hold text and links as one line, ``Anna | 41 | Tokyo``."""
    cells = node.children
    if node.name or node.value is not None or len(cells) < 2:
        return node
    if any(c.role not in CELL_ROLES or c.name and c.children for c in cells):
        return node
    pieces = [_piece(replace(cell, role="generic"), inline) for cell in cells]
    text = " | ".join(piece[0] for piece in pieces if piece).rstrip()
    if None in pieces or len(text) > FOLDED_CHARS or not text.strip(" |"):
        return node
    inside = tuple(each for _, refs in pieces for each in refs)
    return replace(node, value=text, children=[], inline=inside)


def _options(node: Node, whole: bool) -> Node:
    """The options of a native choice as one line; they are chosen by label, without refs."""
    options = [child for child in node.children if child.role == "option"]
    if not options or any(option.ref or option.children for option in options):
        return node
    said, left = [], 0
    for place, option in enumerate(options):
        states = [key for key, _ in option.attrs]
        if not whole and place >= OPTIONS_SHOWN and "selected" not in states:
            left += 1
            continue
        state = f" ({', '.join(states)})" if states else ""
        said.append((option.name or option.value or "(blank)") + state)
    if left:
        said.append(f"… {left} more")
    line = Node(kind="prop", role="/options", value=" | ".join(said))
    rest = [child for child in node.children if child.role != "option"]
    return replace(node, children=[*rest, line])


def _sentence(node: Node, inline: bool) -> Node:
    """A part that consists of pieces of text, and links between them, as one text."""
    parts = [child for child in node.children if child.kind != "prop"]
    links = inline and node.ref is None and any(part.kind == "text" for part in parts)
    if len(parts) < 2 or (joined := _joined(parts, links)) is None:
        return node
    text, inside = joined
    if not text or len(text) > FOLDED_CHARS:
        return node
    props = [child for child in node.children if child.kind == "prop"]
    if not props:
        return replace(node, value=text, children=[], inline=inside)
    line = Node(kind="text", role="text", value=text, inline=inside)
    return replace(node, children=[*props, line])


def _joined(parts: list[Node], links: bool) -> tuple[str, tuple[Node, ...]] | None:
    """``parts`` as one text with the links in it; two blocks in a row get a bar between."""
    text, inside = "", ()
    for place, part in enumerate(parts):
        piece = _piece(part, links)
        if piece is None:
            return None
        blocks = place and parts[place - 1].role == part.role == "generic"
        text += (
            " | " if blocks and text and piece[0] else " " if text else ""
        ) + piece[0]
        inside += piece[1]
    return text, inside


def _piece(node: Node, links: bool) -> tuple[str, tuple[Node, ...]] | None:
    """The text of one piece of a sentence and the links in it, ``None`` for anything else."""
    if node.kind == "text":
        return node.value or "", node.inline
    if links and node.role == "link" and [key for key, _ in node.attrs] == ["ref"]:
        inner = [child for child in node.children if child.role != "/url"]
        said = _said(replace(node, attrs=(), children=inner))
        return (f'"{said}" [ref={node.ref}]', (node,)) if said else None
    if node.role not in INLINE_ROLES or node.attrs:
        return None
    if not node.children:
        return " ".join(part for part in (node.name, node.value) if part), node.inline
    return None if node.name else _joined(node.children, links)
