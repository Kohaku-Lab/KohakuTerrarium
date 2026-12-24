"""Turns one ``<ui>`` block into a ``kt.ui`` v1 spec that can be drawn.

:func:`read_block` never refuses a block. What is written in another way than the component
table says is read the way it is meant; a component that cannot be drawn leaves its words;
and :attr:`Reading.lost` names, for the creature, what did not reach the user.
``ktui/markup/convert.js`` in the frontend does the same, and both run
``tests/fixtures/kt_ui_markup.json``.
"""

import re
from dataclasses import dataclass, field
from typing import Any

import kohakuterrarium.builtins.kt_ui.markup.finish as finish
from kohakuterrarium.builtins.kt_ui.components import (
    COMMON_PROPS,
    COMPONENTS,
    ICONS,
    LEFT_OUT,
)
from kohakuterrarium.builtins.kt_ui.markup.inline import (
    clean,
    decode,
    guard,
    markdown,
    text_node,
)
from kohakuterrarium.builtins.kt_ui.markup.lex import (
    RAW_CHILD,
    TEXT_CHILD,
    Attr,
    Element,
    Words,
    read_tree,
)
from kohakuterrarium.builtins.kt_ui.markup.values import (
    Expr,
    Unread,
    Values,
    constant,
    number_of,
    read_expr,
)
from kohakuterrarium.builtins.kt_ui.markup.words import (
    ABOVE,
    BELOW,
    COMMON_PROPS_WORDS,
    IGNORED,
    IGNORED_STARTS,
    PARTS,
    PROPS,
    TAG_PROPS,
    choice,
    plain,
)
from kohakuterrarium.builtins.kt_ui.spec import LAYOUTS, valid_name

_DECLARATIONS = ("state", "let")
_BOOLEAN_INPUTS = frozenset({"toggle", "checkbox"})
_NUMBER_INPUTS = frozenset({"slider", "number", "rating"})
TOO_DEEP = "it nests too deeply and was shown as its source"


@dataclass
class Reading:
    """What a block says: its spec (without ``root`` when nothing is in it), what of it was
    ``lost``, and whether the text ended inside one of its parts (``cut``)."""

    spec: dict[str, Any]
    lost: list[str] = field(default_factory=list)
    cut: bool = False


class Block:
    """Reads the elements of one block; ``finish.py`` holds what single components need."""

    def __init__(self, streaming: bool = False) -> None:
        # the reply still comes: what has only begun is not drawn yet
        self.streaming = streaming
        self.state: dict[str, Any] = {}
        self.computed: dict[str, str] = {}
        self.told: list[str] = []
        self.inputs = 0
        # the names the creature declared itself
        self.declared: set[str] = set()

    def tell(self, what: str) -> None:
        self.told.append(what)

    # -- declarations ---------------------------------------------------------------------

    def declare(self, root: Element) -> set[str]:
        """Takes every ``<state>`` and ``<let>`` of the block; gives the names declared."""
        lets: dict[str, Attr] = {}
        for node in _taken(root):
            attrs = _named_pair(node.attrs)
            for attr in attrs:
                name = attr.name.replace("-", "_")
                if not valid_name(name) or name.startswith("__"):
                    self.tell(f"<{node.kind} {name}>: no name for a value")
                elif node.kind == "let":
                    lets[name] = attr
                else:
                    self.set_state(name, attr)
        for attr in root.attrs:
            if plain(attr.name) == "state" and attr.kind == "expr":
                self.state.update(self.object_of(attr))
        self.resolve(lets)
        self.declared = {*self.state, *self.computed}
        return set(self.declared)

    def object_of(self, attr: Attr) -> dict[str, Any]:
        try:
            value = constant(read_expr(attr.value))
        except Unread:
            return {}
        return value if isinstance(value, dict) else {}

    def set_state(self, name: str, attr: Attr) -> None:
        if attr.kind == "bare":
            self.state[name] = True
            return
        text = attr.value.strip()
        if attr.kind == "str" and not text.startswith(("[", "{")):
            value = decode(attr.value)
            self.state[name] = {"true": True, "false": False}.get(value.lower(), value)
            return
        try:
            scope = {k: v for k, v in self.state.items()}
            self.state[name] = constant(read_expr(text), scope)
        except Unread as error:
            if attr.kind == "str":
                self.state[name] = attr.value
                return
            self.state[name] = None
            self.tell(f"<state {name}>: a state value is a constant ({error})")

    def resolve(self, lets: dict[str, Attr]) -> None:
        """Keeps every computed value whose names are all declared, whatever their order."""
        waiting: dict[str, Expr] = {}
        for name, attr in lets.items():
            try:
                found = read_expr(attr.value if attr.kind != "bare" else "true")
            except Unread as error:
                if attr.kind == "str":
                    self.state[name] = decode(attr.value)
                else:
                    self.tell(f"<let {name}>: {error}")
                continue
            waiting[name] = found
        known = {*self.state, *waiting}
        for name, found in list(waiting.items()):
            if attr_is_words(lets[name], found, known):
                self.state[name] = decode(lets[name].value)
                del waiting[name]
        for name in waiting:
            self.state.pop(name, None)
        kept: set[str] = set(self.state)
        while ready := [n for n, e in waiting.items() if e.names <= kept]:
            for name in ready:
                kept.add(name)
                waiting.pop(name)
                self.computed[name] = ""
        for name, found in waiting.items():
            unknown = sorted(found.names - kept - set(waiting))
            why = f"unknown name {unknown[0]!r}" if unknown else "it needs itself"
            self.tell(f"<let {name}>: {why}")
        # in the order they were written
        self.computed = {
            name: read_expr(attr.value if attr.kind != "bare" else "true").source
            for name, attr in lets.items()
            if name in self.computed
        }

    # -- the tree -------------------------------------------------------------------------

    def nodes(self, children: list, values: Values) -> list[dict[str, Any]]:
        """The spec nodes of what stands inside a container."""
        out: list[dict[str, Any]] = []
        bullets: list[Element] = []
        for child in [*children, None]:
            if (
                isinstance(child, Element)
                and child.name in ("li", "item")
                and not child.kind
            ):
                bullets.append(child)
                continue
            if bullets and not (isinstance(child, Words) and not child.text.strip()):
                out += self.bullets(bullets, values, ordered=False)
                bullets = []
            if isinstance(child, Words):
                text = clean(markdown(child.text))
                if text and (shown := values.template(text)):
                    out.append(text_node(shown))
            elif child is not None:
                out += self.element(child, values)
        return out

    def element(self, node: Element, values: Values) -> list[dict[str, Any]]:
        if node.kind in ("", "ui"):
            return self.unknown(node, values)
        return self.component(node, values)

    def unknown(self, node: Element, values: Values) -> list[dict[str, Any]]:
        """Something that is no component: what is in it, or what its attributes say."""
        inside = self.nodes(node.children, values)
        said = []
        for attr in node.attrs:
            if attr.kind == "bare" or _ignored(attr.name):
                continue
            try:
                text = values.read("", COMMON_PROPS["alt"], attr)
            except Unread:
                continue
            if plain(attr.name) in ABOVE:
                inside.insert(0, text_node(f"**{text}**"))
            elif _is_prose(text) or not node.children:
                said.append(f"{attr.name}: {text}")
        if said:
            inside.append(text_node("\n".join(said)))
        if not inside or said:
            self.tell(f"<{node.name}>: there is no such component")
        return inside

    def component(self, node: Element, values: Values) -> list[dict[str, Any]]:
        kind = node.kind
        if self.streaming and node.cut and kind == "diagram":
            return []
        out: dict[str, Any] = {"type": kind}
        above: list[dict] = []
        below: list[dict] = []
        rest = self.props(node, out, values, above, below)
        if kind == "each":
            values = values.within(out.get("as") or "item", "index")
        after = self.content(node, out, values, rest)
        for key, value in TAG_PROPS.get(node.name, {}).items():
            out.setdefault(key, value)
        drawn = finish.finish(self, node, out, rest, values)
        if drawn is None:
            drawn = self.left(node, out, "it says nothing that can be drawn")
        drawn = [*above, *drawn, *below]
        if (above or below) and drawn:
            around = {"type": "stack", "gap": "sm", "children": drawn}
            if "visible" in out:
                around["visible"] = out.pop("visible")
            drawn = [around]
        return [*drawn, *after]

    def props(
        self, node: Element, out: dict, values: Values, above: list, below: list
    ) -> dict[str, Attr]:
        """Reads the attributes into ``out``; gives those that only one component knows."""
        kind = node.kind
        if kind == "html" and node.name != "html":
            return {}
        props = {**COMMON_PROPS, **COMPONENTS[kind].props}
        names = [_prop_name(kind, attr.name, props) for attr in node.attrs]
        given = {name for name, sure in names if sure}
        rest: dict[str, Attr] = {}
        for attr, (name, sure) in zip(node.attrs, names):
            if not name or (not sure and (name in given or name in out)):
                self.extra(node, attr, values, rest, above, below)
                continue
            if props[name].choices == ICONS and not attr.value.isascii():
                rest["emoji"] = attr
                continue
            try:
                out[name] = values.read(name, props[name], attr)
            except Unread as error:
                if attr.kind == "bare" or plain(attr.name) == "type":
                    continue
                if props[name].choices == ICONS and not props[name].required:
                    # the title beside it says the same
                    continue
                self.tell(f"<{node.name} {attr.name}>: {error}")
        return rest

    def extra(
        self,
        node: Element,
        attr: Attr,
        values: Values,
        rest: dict[str, Attr],
        above: list,
        below: list,
    ) -> None:
        """An attribute that is no prop of its component: shown when it has words for the
        reader."""
        short = plain(attr.name)
        known = PROPS.get(node.kind, {}).get(short, short)
        if known == "hidden" or known in finish.EXTRA.get(node.kind, ()):
            rest[known] = attr
            return
        if attr.kind == "bare" or _ignored(attr.name):
            return
        try:
            text = values.read("", COMMON_PROPS["alt"], attr)
        except Unread:
            return
        if short in ABOVE and text:
            above.append({"type": "text", "value": f"**{text}**", "size": "sm"})
        elif short in BELOW or _is_prose(text):
            below.append({"type": "text", "value": text, "size": "sm", "muted": True})
        else:
            self.tell(f"<{node.name}> has no {attr.name!r}")

    def content(
        self, node: Element, out: dict, values: Values, rest: dict[str, Attr]
    ) -> list[dict[str, Any]]:
        """Reads what is inside an element into ``out``; gives what has to follow it."""
        kind = node.kind
        props = COMPONENTS[kind].props
        if kind in RAW_CHILD:
            raw = (
                ""
                if self.streaming and node.cut and kind == "html"
                else clean(node.raw)
            )
            if raw:
                target = RAW_CHILD[kind]
                if "&lt;" in raw and "<" not in raw or kind == "math":
                    raw = decode(raw)
                out[target] = guard(raw) if props[target].kind == "text" else raw
            elif node.raw and RAW_CHILD[kind] not in out:
                out[RAW_CHILD[kind]] = ""
            return []
        children = self.named_parts(node, out, values)
        if kind in TEXT_CHILD:
            return self.words(node, children, out, values)
        kinds = {prop.kind for prop in props.values()}
        if "children" in kinds or "tabs" in kinds:
            out["children"] = self.nodes(children, values)
            return []
        if "child" in kinds:
            inside = self.nodes(children, values)
            if len(inside) == 1:
                out["child"] = inside[0]
            elif inside:
                out["child"] = {"type": "stack", "gap": "sm", "children": inside}
            return []
        lists = [name for name, prop in props.items() if prop.kind == "list"]
        if lists and _filled(children):
            return finish.list_children(self, node, children, out, values)
        inside = self.nodes(children, values)
        words = [n["value"] for n in inside if n.get("type") == "text"]
        label = next(
            (k for k in ("label", "title", "alt") if k in props and k not in out), ""
        )
        if words and label:
            out[label] = " ".join(words)
            inside = [n for n in inside if n.get("type") != "text"]
        return inside

    def named_parts(self, node: Element, out: dict, values: Values) -> list:
        """Takes the elements that give a prop its value, as ``<title>`` in a card."""
        kind, props = node.kind, COMPONENTS[node.kind].props
        kept = []
        for child in node.children:
            if isinstance(child, Element) and child.name in PARTS and not child.attrs:
                name, _ = _prop_name(kind, child.name, props)
                plain_words = all(isinstance(c, Words) for c in child.children)
                wanted = (
                    name and name not in out and props[name].kind in ("text", "literal")
                )
                if wanted and plain_words:
                    out[name] = self.words_of(child, values)
                    continue
            kept.append(child)
        return kept

    def words(
        self, node: Element, children: list, out: dict, values: Values
    ) -> list[dict[str, Any]]:
        """The words of a text component, and the components that stand among them."""
        kind, target = node.kind, TEXT_CHILD[node.kind]
        if kind == "quiz":
            children = finish.quiz_children(self, children, out, values)
        said, after = [], []
        for child in children:
            if isinstance(child, Words):
                said.append(child.text)
            elif child.kind in ("text", "heading") or not child.kind:
                said.append(f"\n\n{self.words_of(child, values, raw=True)}\n\n")
            else:
                after += self.element(child, values)
        # a tag of its own name that was never closed
        again = re.compile(rf"</?{re.escape(node.name)}(?:\s[^<>]*)?>", re.IGNORECASE)
        text = clean(markdown(again.sub("\n\n", "".join(said))))
        shown = values.template(text, node.cut) if text else ""
        if not shown:
            return after
        if target not in out or out[target] in shown:
            out[target] = shown
        elif out[target] != shown:
            second = {"stat": "hint", "quiz": "explain"}.get(kind, target)
            if second in out:
                out[second] = f"{out[second]}\n\n{shown}"
            else:
                out[second] = shown
        return after

    def words_of(self, node: Element, values: Values, raw: bool = False) -> str:
        """All words inside an element, whatever stands around them."""
        parts = [node.raw]
        for child in node.children:
            if isinstance(child, Words):
                parts.append(child.text)
            else:
                parts.append(self.words_of(child, values, raw=True))
        if not any(part.strip() for part in parts):
            named = [
                a.value
                for a in node.attrs
                if plain(a.name) in _SPOKEN and a.kind == "str"
            ]
            parts = named[:1]
        text = "".join(parts)
        if raw:
            return text
        return values.template(clean(markdown(text)))

    def bullets(
        self, items: list[Element], values: Values, ordered: bool
    ) -> list[dict]:
        """``<li>`` elements as a list, or as Markdown when more than words is in them."""
        lines = []
        rich = False
        for item in items:
            text, marked = self.bullet(item, values, 0)
            rich = rich or marked
            lines.append(text)
        lines = [line for line in lines if line]
        if not lines:
            return []
        if not rich:
            node = {"type": "list", "items": lines}
            return [{**node, "ordered": True} if ordered else node]
        marks = [f"{i + 1}. " if ordered else "- " for i in range(len(lines))]
        body = "\n".join(
            mark + line.replace("\n", "\n" + " " * len(mark))
            for mark, line in zip(marks, lines)
        )
        return [text_node(body)]

    def bullet(self, item: Element, values: Values, depth: int) -> tuple[str, bool]:
        """The Markdown of one entry, and whether it is more than plain words."""
        out, rich = "", False
        for child in item.children:
            if isinstance(child, Words):
                out += child.text
            elif child.kind == "list" and depth < 6:
                inner = [c for c in child.children if isinstance(c, Element)]
                ordered = child.name == "ol"
                rich = True
                for i, entry in enumerate(inner):
                    mark = f"{i + 1}. " if ordered else "- "
                    text = self.bullet(entry, values, depth + 1)[0]
                    out = out.rstrip() + "\n" + mark + text.replace("\n", "\n  ")
            else:
                out += self.words_of(child, values, raw=True)
        if not out.strip():
            return self.words_of(item, values), False
        text = clean(markdown(out))
        return values.template(text), rich or any(mark in text for mark in _MARKS)

    def left(self, node: Element, out: dict, why: str) -> list[dict[str, Any]]:
        """What stands for a component that cannot be drawn: its words, or a note."""
        kind = out["type"]
        self.tell(f"<{kind}>: {why}")
        said = [out[k] for k in _SPOKEN if isinstance(out.get(k), str) and out[k]]
        if said:
            return [text_node("\n\n".join(said))]
        if self.streaming and node.cut:
            # what it says may still come
            return []
        return [{"type": LEFT_OUT, "what": kind, "why": why}]

    # -- inputs ---------------------------------------------------------------------------

    def bound(self, node: Element, out: dict, rest: dict[str, Attr]) -> None:
        """Gives an input the state it sets, declared by the block or not."""
        kind, name = out["type"], out.get("bind")
        if not isinstance(name, str) or not valid_name(name) or name.startswith("__"):
            self.inputs += 1
            name = f"{kind}_{self.inputs}"
        out["bind"] = name
        if name in self.computed:
            # an input sets it, so it is a value and not computed
            self.tell(f"<{node.name} bind={name}>: a <let> cannot be set")
            self.inputs += 1
            name = out["bind"] = f"{kind}_{self.inputs}"
        if name not in self.declared and self.state.get(name) is None:
            self.state[name] = self.initial(kind, out, rest)
        value = self.state[name]
        if kind in _NUMBER_INPUTS and isinstance(value, str):
            self.state[name] = number_of(value)
        elif kind in _BOOLEAN_INPUTS and isinstance(value, str):
            self.state[name] = value not in ("", "0", "no", "off")

    def initial(self, kind: str, out: dict, rest: dict[str, Attr]) -> Any:
        """What an input holds before it is touched."""
        attr = rest.get("value")
        if attr is not None and attr.kind == "bare":
            return True
        if attr is not None:
            if attr.kind == "str":
                return attr.value
            try:
                return constant(read_expr(attr.value), self.state)
            except Unread:
                pass
        if kind in _BOOLEAN_INPUTS:
            return False
        low = out.get("min")
        if kind == "slider":
            return low if isinstance(low, (int, float)) else 0
        return {"rating": 0, "text_input": "", "date": ""}.get(kind)

    # -- the whole ------------------------------------------------------------------------

    def read(self, root: Element) -> dict[str, Any]:
        spec: dict[str, Any] = {}
        values = Values(self.declare(root), self.told)
        self.predeclare(root, values)
        for attr in root.attrs:
            name = plain(attr.name)
            if name == "title" or name in ("heading", "label"):
                try:
                    spec["title"] = values.read("title", COMMON_PROPS["alt"], attr)
                except Unread:
                    continue
            elif name == "layout":
                layout = choice("layout", attr.value.strip().strip("\"'"), LAYOUTS)
                if layout is not None:
                    spec["layout"] = layout
        body = finish.tabs_in(self.nodes(root.children, values))
        if self.state:
            spec["state"] = self.state
        if self.computed:
            spec["computed"] = self.computed
        if len(body) == 1:
            spec["root"] = body[0]
        elif body:
            spec["root"] = {"type": "stack", "gap": "md", "children": body}
        return spec

    def predeclare(self, root: Element, values: Values) -> None:
        """Declares what an input binds before any expression that reads it is met."""
        for child in root.children:
            if not isinstance(child, Element):
                continue
            component = COMPONENTS.get(child.kind)
            if component is not None and component.group == "input":
                for attr in child.attrs:
                    if plain(attr.name) == "bind":
                        try:
                            name = values.read("bind", component.props["bind"], attr)
                        except Unread:
                            continue
                        if valid_name(name) and name not in values.names:
                            values.names.add(name)
                            self.state.setdefault(name, None)
            self.predeclare(child, values)


# The props of a component that say something by themselves.
_SPOKEN = (
    "title",
    "label",
    "question",
    "value",
    "source",
    "message",
    "subtitle",
    "hint",
    "name",
    "alt",
)
_MARKS = ("**", "`", "](", "\n", "$")


def attr_is_words(attr: Attr, found: Expr, known: set[str]) -> bool:
    """Whether a quoted ``<let>`` is a text: it reads names that nothing declares."""
    return attr.kind == "str" and not found.names <= known


def _taken(root: Element) -> list[Element]:
    """Every declaration under ``root``, taken out of where it stands."""
    found: list[Element] = []
    kept = []
    for child in root.children:
        if isinstance(child, Element) and child.kind in _DECLARATIONS:
            found.append(child)
            found += _taken(child)
            kept += [c for c in child.children if isinstance(c, Element)]
            continue
        if isinstance(child, Element):
            found += _taken(child)
        kept.append(child)
    root.children = kept
    return found


def _named_pair(attrs: list[Attr]) -> list[Attr]:
    """``name="x" value={1}`` as ``x={1}``."""
    by_name = {plain(attr.name): attr for attr in attrs}
    named = by_name.get("name") or by_name.get("key") or by_name.get("var")
    value = next(
        (by_name[k] for k in ("value", "initial", "default", "expr") if k in by_name),
        None,
    )
    if not (named and named.kind == "str" and named.value.strip()):
        return attrs
    if len(attrs) == 2 and value:
        return [Attr(named.value.strip(), value.kind, value.value)]
    return attrs


def _prop_name(kind: str, name: str, props: dict) -> tuple[str, bool]:
    """The prop an attribute stands for, and whether that is its own name."""
    short = plain(name)
    if short == "send" and "message" in props:
        return "message", True
    if name != "type":
        if name in props:
            return name, True
        for prop in props:
            if prop != "type" and plain(prop) == short:
                return prop, True
    known = PROPS.get(kind, {}).get(short)
    if known == "send":
        known = "message"
    if known in props:
        return known, False
    known = COMMON_PROPS_WORDS.get(short)
    return (known, False) if known in props else ("", False)


def _ignored(name: str) -> bool:
    return plain(name) in IGNORED or name.lower().startswith(IGNORED_STARTS)


def _is_prose(text: str) -> bool:
    """Whether a value is words for a reader and no setting."""
    said = text.strip()
    if ":" in said and ";" in said:
        return False
    return " " in said or any(ord(ch) > 0x2E7F for ch in said)


def _filled(children: list) -> bool:
    return any(isinstance(c, Element) or c.text.strip() for c in children)


def read_block(source: str, *, streaming: bool = False) -> Reading:
    """The spec of one ``<ui>`` block. While it is ``streaming``, what has arrived of it is
    read, without what has only begun."""
    block = Block(streaming)
    start = len(source) - len(source.lstrip())
    if not source.startswith("<ui", start):
        return Reading({}, ["a block starts with <ui>"])
    try:
        tree = read_tree(source, start, final=not streaming)
        spec = block.read(tree.root)
    except RecursionError:
        written = {"type": "code", "value": guard(source.strip()), "lang": "html"}
        return Reading({"root": written}, [TOO_DEEP])
    return Reading(spec, list(dict.fromkeys(block.told)), tree.cut)


def convert_block(source: str, *, streaming: bool = False) -> dict[str, Any]:
    """The spec of one ``<ui>`` block, see :func:`read_block`."""
    return read_block(source, streaming=streaming).spec


__all__ = ["Block", "Reading", "convert_block", "read_block"]
