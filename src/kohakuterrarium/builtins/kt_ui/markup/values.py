"""Reads one attribute of a component as the kind of value its prop wants.

A value is taken the way it is naturally written: ``"200"`` is a number, ``"a, b"`` a list,
``disabled="false"`` is false. A value that could mean something else raises
:class:`Unread`, and the component does without it. ``ktui/markup/values.js`` in the
frontend does the same.
"""

import json
import math
import re
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.builtins.kt_ui.components import Prop
from kohakuterrarium.builtins.kt_ui.expr import (
    ExprError,
    evaluate,
    free_names,
    parse,
    parse_loose,
    quote_source,
)
from kohakuterrarium.builtins.kt_ui.markup.inline import decode, guard
from kohakuterrarium.builtins.kt_ui.markup.lex import Attr, nested_end
from kohakuterrarium.builtins.kt_ui.markup.words import choice
from kohakuterrarium.builtins.kt_ui.values import number_text, to_display

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NAME = re.compile(r"[^\W\d]\w*")
_TRUE = frozenset({"true", "yes", "on", "1", ""})
_FALSE = frozenset({"false", "no", "off", "0", "none"})
_THOUSANDS = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?")
_NUMBER = re.compile(
    r"([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(?:px|%|rem|em|pt|sec|secs|seconds?|s)?"
)
_CLOCK = re.compile(r"(?:(\d{1,6}):)?(\d{1,3}):(\d{2})")
_SPAN = re.compile(r"(\d+(?:\.\d+)?)\s*(h|hours?|hrs?|m|min|mins|minutes?)")
_ASSIGN = re.compile(r"\s*([^\W\d]\w*)\s*([+\-*/]?)=(?!=)\s*(.+)", re.DOTALL)
_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_DOMAIN = re.compile(r"(?:www\.|[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}(?:[/?#:]|$))\S*")
_SCHEME = re.compile(r"[a-z][a-z0-9+.-]*:", re.IGNORECASE)
# Braces of a formula, which hold no expression: ``\frac{a}``, ``x^{2}``, ``x_{i}``.
_FORMULA = re.compile(r"(?:\\[A-Za-z]+(?:\{[^{}]*\})*|[\^_])$")
_SEPARATORS = ("\n", "|", "、", "，", ",", "；", ";")
_BULLET = re.compile(r"^\s*(?:[-*•]\s+|\d+[.)]\s+)")


class Unread(Exception):
    """A value that does not fit its prop; the message says why."""


@dataclass
class Expr:
    """An expression: its source, its tree and the names it reads."""

    source: str
    node: tuple
    names: set[str]


def unparse(node: tuple) -> str:
    """Expression source text for a parsed AST (fully parenthesized)."""
    match node[0]:
        case "lit":
            value = node[1]
            if isinstance(value, float):
                return number_text(value)
            return json.dumps(value, ensure_ascii=False)
        case "name":
            return node[1]
        case "list":
            return "[" + ", ".join(unparse(item) for item in node[1]) + "]"
        case "obj":
            parts = []
            for key, value in node[1]:
                plain_key = _IDENT.fullmatch(key)
                shown = key if plain_key else json.dumps(key, ensure_ascii=False)
                parts.append(f"{shown}: {unparse(value)}")
            return "{" + ", ".join(parts) + "}"
        case "call":
            return f"{node[1]}(" + ", ".join(unparse(a) for a in node[2]) + ")"
        case "member":
            return f"{unparse(node[1])}.{node[2]}"
        case "index":
            return f"{unparse(node[1])}[{unparse(node[2])}]"
        case "map":
            names = ", ".join(node[2])
            return f"{unparse(node[1])}.map(({names}) => {unparse(node[3])})"
        case "neg":
            return f"-({unparse(node[1])})"
        case "pos":
            return f"+({unparse(node[1])})"
        case "not":
            return f"not ({unparse(node[1])})"
        case "and" | "or":
            return f"({unparse(node[1])} {node[0]} {unparse(node[2])})"
        case "cond":
            return f"({unparse(node[1])} ? {unparse(node[2])} : {unparse(node[3])})"
        case _:
            return f"({unparse(node[2])} {node[1]} {unparse(node[3])})"


def read_expr(source: str) -> Expr:
    """The expression that ``source`` says; raises :class:`Unread`."""
    text = source.strip()
    try:
        node = parse(text)
        shown = text if "/*" not in text else _COMMENT.sub("", text).strip()
        return Expr(shown, node, free_names(node))
    except ExprError as error:
        strict = error
    for candidate in dict.fromkeys((text, decode(text))):
        try:
            node = parse_loose(candidate)
        except ExprError:
            continue
        return Expr(unparse(node), node, free_names(node))
    raise Unread(f"bad expression {quote_source(text)}: {strict}")


def json_value(value: Any) -> Any:
    """Whole-number floats as ints, recursively, as they are written in JSON."""
    if isinstance(value, float) and math.isfinite(value) and value == int(value):
        return int(value) if abs(value) < 2**53 else value
    if isinstance(value, list):
        return [json_value(v) for v in value]
    if isinstance(value, dict):
        return {k: json_value(v) for k, v in value.items()}
    return value


def constant(expr: Expr, scope: dict[str, Any] | None = None) -> Any:
    """The value of an expression that reads nothing but ``scope``."""
    try:
        return json_value(evaluate(expr.node, scope or {}))
    except ExprError as error:
        raise Unread(f"{quote_source(expr.source)}: {error}") from None


def display(value: Any) -> str:
    """A constant as the text it is shown as."""
    if isinstance(value, list):
        return ", ".join(display(v) for v in value)
    return to_display(float(value) if type(value) is int else value)


def number_of(text: str) -> int | float | None:
    """The number that ``text`` writes, with its unit or thousands left out."""
    text = text.strip()
    if _THOUSANDS.fullmatch(text):
        text = text.replace(",", "")
    found = _NUMBER.fullmatch(text)
    value = float(found.group(1)) if found else math.inf
    return json_value(value) if math.isfinite(value) else None


def seconds_of(text: str) -> int | float | None:
    """A duration such as ``25 min`` or ``25:00`` in seconds."""
    text = text.strip().lower()
    if clock := _CLOCK.fullmatch(text):
        hours, minutes, seconds = (int(part or 0) for part in clock.groups())
        return hours * 3600 + minutes * 60 + seconds
    if span := _SPAN.fullmatch(text):
        factor = 3600 if span.group(2).startswith("h") else 60
        return json_value(float(span.group(1)) * factor)
    return number_of(text)


def split_list(text: str) -> list[str]:
    """The entries of a list written as text."""
    text = text.strip()
    mark = next((mark for mark in _SEPARATORS if mark in text), None)
    parts = text.split(mark) if mark else [text]
    return [entry for part in parts if (entry := _BULLET.sub("", part).strip())]


class Values:
    """Reads values against the names a block has declared."""

    def __init__(self, names: set[str], told: list[str]) -> None:
        self.names = names
        # what the creature is told about, see ``Reading.lost``
        self.told = told

    def within(self, *names: str) -> "Values":
        """The same, inside an ``each`` that names its item."""
        return Values(self.names | set(names), self.told)

    def expr(self, source: str) -> Expr:
        """An expression all of whose names are declared; raises :class:`Unread`."""
        found = read_expr(source)
        if unknown := sorted(found.names - self.names):
            raise Unread(f"unknown name {unknown[0]!r} in {quote_source(found.source)}")
        return found

    # -- text -----------------------------------------------------------------------------

    def template(self, text: str, cut: bool = False) -> str:
        """Text with ``{expr}`` as spec text with ``{{ expr }}``. Braces that hold nothing
        a block could show stay as they are; ``cut`` text leaves out an unfinished one.
        """
        if "{" not in text and "}}" not in text:
            return text
        out: list[str] = []
        i, n = 0, len(text)
        while i < n:
            if text.startswith("}}", i):
                out.append("}")
                i += 2
            elif text[i] != "{":
                out.append(text[i])
                i += 1
            else:
                end = nested_end(text, i, n)
                if end < 0:
                    if cut:
                        return "".join(out).rstrip()
                    out.append("{")
                    i += 1 + text.startswith("{{", i)
                    continue
                out.append(self.braces(text[i:end], text[:i]))
                i = end
        return "".join(out)

    def braces(self, written: str, before: str) -> str:
        """One ``{…}`` of a text as the spec has it."""
        double = written.startswith("{{") and written.endswith("}}")
        inner = written[2:-2] if double else written[1:-1]
        literal = guard("{" + inner + "}")
        if not inner.strip() or _FORMULA.search(before[-60:]):
            return guard(written) if not double else literal
        try:
            found = read_expr(inner)
        except Unread as error:
            if not double and any(name in self.names for name in _NAME.findall(inner)):
                self.told.append(str(error))
            return literal
        unknown = sorted(found.names - self.names)
        if unknown or (found.node[0] == "lit" and isinstance(found.node[1], float)):
            if unknown and self.names and not double:
                self.told.append(f"unknown name {unknown[0]!r} in {{{inner.strip()}}}")
            return literal
        if double and not found.names:
            return literal
        return "{{ " + found.source + " }}"

    def fill(self, value: Any) -> Any:
        """A constant whose texts may hold ``{name}`` of the block."""
        if isinstance(value, str):
            return self.filled(value)
        if isinstance(value, list):
            return [self.fill(v) for v in value]
        if isinstance(value, dict):
            return {k: self.fill(v) for k, v in value.items()}
        return value

    def filled(self, text: str) -> str:
        if "{" not in text:
            return text
        out, i = "", 0
        while (at := text.find("{", i)) >= 0:
            end = nested_end(text, at, len(text))
            inner = text[at + 1 : end - 1] if end > 0 else ""
            inner = inner.removeprefix("{").removesuffix("}")
            try:
                names = read_expr(inner).names if inner.strip() else set()
            except Unread:
                names = set()
            out += text[i:at]
            if names and names <= self.names and not _FORMULA.search(text[:at][-60:]):
                out += "{{ " + read_expr(inner).source + " }}"
                i = end
            else:
                stop = at + 1 + text.startswith("{{", at)
                out += guard(text[at:stop])
                i = stop
        return out + text[i:]

    # -- props ----------------------------------------------------------------------------

    def read(self, name: str, prop: Prop, attr: Attr) -> Any:
        """The value of ``attr`` for the prop ``name``; raises :class:`Unread`."""
        kind, value = prop.kind, attr.value
        inner = value.strip()
        if (
            attr.kind == "str"
            and kind not in ("text", "url", "literal")
            and inner.startswith("{")
            and nested_end(inner, 0, len(inner)) == len(inner)
        ):
            attr = Attr(
                attr.name, "expr", inner if kind in ("map", "setmap") else inner[1:-1]
            )
        reader = getattr(self, f"_{kind}", None)
        if reader is None:
            raise Unread("is set by child elements")
        return reader(name, prop, attr)

    def _dynamic(self, attr: Attr) -> tuple[Any, str]:
        """``(constant, "")``, or ``(None, template)`` for an expression that reads names."""
        found = self.expr(attr.value)
        if found.names:
            return None, "{{ " + found.source + " }}"
        return constant(found), ""

    def _text(self, name: str, prop: Prop, attr: Attr) -> str:
        if attr.kind == "bare":
            raise Unread("needs a value")
        if attr.kind == "str":
            return self.template(decode(attr.value))
        value, template = self._dynamic(attr)
        if template:
            return template
        if value is None:
            raise Unread("is null")
        return self.filled(value) if isinstance(value, str) else guard(display(value))

    def _literal(self, name: str, prop: Prop, attr: Attr) -> str:
        if attr.kind == "bare":
            raise Unread("needs a value")
        if attr.kind == "str":
            return attr.value
        return display(constant(self.expr(attr.value)))

    def _expr(self, name: str, prop: Prop, attr: Attr) -> str:
        if attr.kind == "bare":
            raise Unread("needs a value")
        return self.expr(attr.value).source

    def _bool(self, name: str, prop: Prop, attr: Attr) -> bool | str:
        if attr.kind == "bare":
            return True
        if attr.kind == "str":
            word = attr.value.strip().lower()
            if word in _TRUE or word == name:
                return True
            if word in _FALSE:
                return False
        value, template = self._dynamic(attr)
        if template:
            return template
        if isinstance(value, str) and value.strip().lower() in _FALSE:
            return False
        return bool(value)

    def _num(self, name: str, prop: Prop, attr: Attr) -> int | float | str:
        if attr.kind == "bare":
            raise Unread("needs a number")
        read = seconds_of if name == "seconds" else number_of
        value: Any = read(attr.value) if attr.kind == "str" else None
        if name == "columns" and value is None and (tracks := _tracks(attr.value)):
            value = tracks
        if value is None:
            try:
                value, template = self._dynamic(attr)
            except Unread:
                if attr.kind == "str":
                    raise Unread(f"is no number: {quote_source(attr.value)}") from None
                raise
            if template:
                return template
        if isinstance(value, str):
            value = read(value)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise Unread(f"is no number: {quote_source(attr.value)}")
        if prop.kind == "int":
            value = math.floor(value + 0.5)
        if prop.low is not None:
            value = max(value, prop.low)
        if prop.high is not None:
            value = min(value, prop.high)
        return value

    _int = _num

    def _enum(self, name: str, prop: Prop, attr: Attr) -> str:
        if attr.kind == "bare":
            raise Unread("needs a value")
        value: Any = attr.value.strip()
        if attr.kind == "expr":
            value, template = self._dynamic(attr)
            if template:
                return template
        found = choice(name, value, prop.choices)
        if found is None:
            shown = quote_source(display(value))
            if len(prop.choices) > 10:
                raise Unread(f"there is no {shown}")
            raise Unread(f"{shown} is none of {', '.join(prop.choices)}")
        return found

    def _var(self, name: str, prop: Prop, attr: Attr) -> str:
        value = re.sub(r"^(?:state\.|\$)", "", attr.value.strip().strip("\"'"))
        if attr.kind == "bare" or not _NAME.fullmatch(value):
            raise Unread(f"is no name: {quote_source(attr.value)}")
        return value

    def _src(self, name: str, prop: Prop, attr: Attr) -> str:
        return self._text(name, prop, attr).strip()

    _file = _src

    def _url(self, name: str, prop: Prop, attr: Attr) -> str:
        value = self._text(name, prop, attr).strip()
        if value.startswith("//"):
            return "https:" + value
        if not _SCHEME.match(value) and _DOMAIN.fullmatch(value):
            return "https://" + value
        return value

    def _list(self, name: str, prop: Prop, attr: Attr) -> Any:
        if attr.kind == "bare":
            raise Unread("needs a list")
        text = attr.value.strip()
        if attr.kind == "str" and text not in self.names:
            if not text.startswith(("[", "{")):
                return self.fill(split_list(decode(text)))
        try:
            found = self.expr(text)
        except Unread:
            # ``{"a", "b"}`` and ``{a: 1}`` with the list's own brackets forgotten
            found = self.expr(
                f"[{text}]" if not re.match(r"[\w\"']+\s*:", text) else f"{{{text}}}"
            )
        if found.names:
            return self.spread(found.node)
        value = constant(found)
        if isinstance(value, bool):
            raise Unread("needs a list")
        return self.fill(value)

    def spread(self, node: tuple) -> Any:
        """A list or object with a template for each value in it that reads a name, so that
        its entries can still be put right one by one."""
        if not free_names(node):
            return self.fill(constant(Expr("", node, set())))
        match node[0]:
            case "list":
                return [self.spread(item) for item in node[1]]
            case "obj":
                return {key: self.spread(value) for key, value in node[1]}
        return "{{ " + unparse(node) + " }}"

    def _map(self, name: str, prop: Prop, attr: Attr) -> Any:
        if attr.kind == "bare":
            raise Unread("needs {key: value, …}")
        text = attr.value.strip()
        try:
            found = self.expr(text)
        except Unread:
            found = self.expr(f"{{{text}}}")
        if found.names:
            return "{{ " + found.source + " }}"
        value = constant(found)
        if not isinstance(value, dict):
            raise Unread("needs {key: value, …}")
        return self.fill(value)

    def _setmap(self, name: str, prop: Prop, attr: Attr) -> dict[str, str]:
        text = decode(attr.value.strip())
        if attr.kind == "bare" or not text:
            raise Unread("needs {key: expression, …}")
        for candidate in (text, f"{{{text}}}"):
            try:
                found = read_expr(candidate)
            except Unread:
                continue
            if found.node[0] == "obj":
                return {key: self._assigned(value) for key, value in found.node[1]}
        assigned = {}
        for part in filter(None, map(str.strip, re.split(r"[;\n]", text.strip("{}")))):
            match = _ASSIGN.fullmatch(part)
            if match is None:
                raise Unread("needs {key: expression, …}")
            key, operator, source = match.groups()
            source = f"{key} {operator} ({source})" if operator else source
            assigned[key] = self.expr(source).source
        return assigned

    def _assigned(self, node: tuple) -> str:
        if unknown := sorted(free_names(node) - self.names):
            raise Unread(
                f"unknown name {unknown[0]!r} in {quote_source(unparse(node))}"
            )
        return unparse(node)


def _tracks(text: str) -> int:
    """How many columns a CSS ``grid-template-columns`` names."""
    if found := re.search(r"repeat\(\s*(\d{1,4})", text):
        return int(found.group(1))
    return (
        len(text.split())
        if re.fullmatch(r"[\s\d.a-z(),%]*\dfr[\s\d.a-z(),%]*", text)
        else 0
    )


__all__ = [
    "Expr",
    "Unread",
    "Values",
    "constant",
    "display",
    "json_value",
    "number_of",
    "read_expr",
    "seconds_of",
    "split_list",
    "unparse",
]
