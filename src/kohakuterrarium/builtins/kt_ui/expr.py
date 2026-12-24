"""The ``kt.ui`` expression language: a small pure language, parsed without ``eval``.

Values are JSON values; every number is a float, as in JavaScript, so this
module and ``ktui/expr.js`` in the frontend give the same results. Errors carry
a ``code`` (``syntax``, ``unknown_name``, ``unknown_function``, ``type``,
``zero_division``, ``domain``, ``arity``, ``limit``) shared by both sides.
"""

import math
import re
from typing import Any

from kohakuterrarium.builtins.kt_ui.functions import (
    ALIASES,
    FUNCTIONS,
    MAX_RANGE,
    METHODS,
)
from kohakuterrarium.builtins.kt_ui.values import (
    ExprError,
    equal,
    finite,
    is_num,
    normalize,
    number_text,
    numeric,
    power,
    to_display,
    truthy,
    type_name,
)

# a table or a chart written out as one list is an expression too
MAX_EXPR_CHARS = 64 * 1024
MAX_QUOTED_CHARS = 80
MAX_STEPS = 100_000
MAX_DEPTH = 64
# how deep the tree of an expression may be: a sum of n parts is n deep
MAX_HEIGHT = 200

# the key of a value whose own key was forgotten, see ``parse_loose``
UNNAMED = ""
KEYWORDS = frozenset({"true", "false", "null", "and", "or", "not"})
_TWO_CHAR_OPS = ("**", "==", "!=", "<=", ">=", "=>")
_ONE_CHAR_OPS = "+-*/%<>?:()[]{},.!"
_WORD_OPS = {"&&": "and", "||": "or"}
_WORDS = {"True": "true", "False": "false", "None": "null", "undefined": "null"}
_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "\\": "\\",
    '"': '"',
    "'": "'",
    "`": "`",
    "/": "/",
}
_CODE_POINT = re.compile(r"u([0-9a-fA-F]{4})")
# what may follow the closing quote of a string in an expression
_AFTER_STRING = re.compile(r"\s*(?:[,\]})?:+\-*/%<>=!&|.]|$|(?:and|or)\b)")
_OPENS = {"(": ")", "[": "]", "{": "}"}
_CMP_OPS = ("==", "!=", "<", "<=", ">", ">=")
_INTERP = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)


# ── tokens ──────────────────────────────────────────────────────────────


def _digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def string_end(text: str, i: int, end: int, loose: bool = False) -> int:
    """Index just past the string that starts at ``text[i]`` (a quote), or -1.

    ``loose`` takes a quote inside the words for one of them: it ends the string only
    where the expression can go on.
    """
    quote, j = text[i], i + 1
    while j < end:
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == quote and (
            not loose or quote == "`" or _AFTER_STRING.match(text, j + 1, end)
        ):
            return j + 1
        j += 1
    return -1


def _unescape(body: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(body):
        following = body[i + 1 : i + 2]
        if body[i] != "\\" or not following:
            out.append(body[i])
            i += 1
        elif point := _CODE_POINT.match(body, i + 1):
            out.append(chr(int(point.group(1), 16)))
            i += 6
        else:
            # an escape of nothing known is a backslash that was meant
            out.append(_ESCAPES.get(following, "\\" + following))
            i += 2
    return "".join(out)


def _tokenize(text: str, loose: bool = False) -> list[tuple[str, Any]]:
    tokens: list[tuple[str, Any]] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in " \t\r\n":
            i += 1
        elif text.startswith("/*", i):
            shut = text.find("*/", i + 2)
            i = n if shut < 0 else shut + 2
        elif _digit(ch) or (ch == "." and i + 1 < n and _digit(text[i + 1])):
            j = i
            while j < n and _digit(text[j]):
                j += 1
            if j < n and text[j] == "." and j + 1 < n and _digit(text[j + 1]):
                j += 1
                while j < n and _digit(text[j]):
                    j += 1
            if j < n and text[j] in "eE":
                k = j + 1
                if k < n and text[k] in "+-":
                    k += 1
                if k < n and _digit(text[k]):
                    j = k
                    while j < n and _digit(text[j]):
                        j += 1
            tokens.append(("num", finite(float(text[i:j]))))
            i = j
        elif ch in "\"'`":
            j = string_end(text, i, n, loose)
            if j < 0:
                raise ExprError("syntax", "unterminated string")
            body = text[i + 1 : j - 1]
            if ch == "`" and "${" in body:
                tokens += _joined(body)
            else:
                tokens.append(("str", _unescape(body)))
            i = j
        elif ch.isalpha() or ch == "_":
            j = i
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word = _WORDS.get(text[i:j], text[i:j])
            tokens.append(("kw" if word in KEYWORDS else "name", word))
            i = j
        elif text[i : i + 3] in ("===", "!=="):
            tokens.append(("op", text[i : i + 2]))
            i += 3
        elif text[i : i + 2] in _WORD_OPS:
            tokens.append(("kw", _WORD_OPS[text[i : i + 2]]))
            i += 2
        elif text[i : i + 2] in _TWO_CHAR_OPS:
            tokens.append(("op", text[i : i + 2]))
            i += 2
        elif ch in _ONE_CHAR_OPS:
            tokens.append(("op", ch))
            i += 1
        else:
            raise ExprError("syntax", f"unexpected character {ch!r}")
    tokens.append(("end", None))
    return tokens


def _joined(body: str) -> list[tuple[str, Any]]:
    """The tokens of a ```…${expr}…``` string: its parts, added up."""
    tokens: list[tuple[str, Any]] = [("op", "("), ("str", "")]
    for i, part in enumerate(re.split(r"\$\{([^{}]*)\}", body)):
        if i % 2:
            inner = _tokenize(part)[:-1]
            tokens += [("op", "+"), ("op", "("), *inner, ("op", ")")]
        elif part:
            tokens += [("op", "+"), ("str", _unescape(part))]
    return [*tokens, ("op", ")")]


def _balanced(tokens: list[tuple[str, Any]]) -> list[tuple[str, Any]]:
    """``tokens`` with the brackets that were forgotten, and without those too many."""
    out: list[tuple[str, Any]] = []
    waiting: list[str] = []
    for kind, value in tokens:
        if kind == "op" and value in _OPENS:
            waiting.append(_OPENS[value])
        elif kind == "op" and value in _OPENS.values():
            if value not in waiting:
                continue
            while waiting[-1] != value:
                out.append(("op", waiting.pop()))
            waiting.pop()
        elif kind == "end":
            out += [("op", close) for close in reversed(waiting)]
        out.append((kind, value))
    return out


# ── parser ──────────────────────────────────────────────────────────────


class _Parser:
    def __init__(self, tokens: list[tuple[str, Any]], loose: bool = False) -> None:
        self.tokens = tokens
        self.loose = loose
        self.pos = 0
        self.depth = 0

    def peek(self) -> tuple[str, Any]:
        return self.tokens[self.pos]

    def take(self) -> tuple[str, Any]:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def at(self, kind: str, value: Any = None) -> bool:
        tk, tv = self.peek()
        return tk == kind and (value is None or tv == value)

    def expect(self, kind: str, value: Any = None) -> tuple[str, Any]:
        if not self.at(kind, value):
            raise ExprError("syntax", f"expected {value or kind}")
        return self.take()

    def enter(self) -> None:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise ExprError("limit", "expression nests too deeply")

    def ternary(self) -> tuple:
        self.enter()
        cond = self.or_()
        if self.at("op", "?"):
            self.take()
            yes = self.ternary()
            self.expect("op", ":")
            no = self.ternary()
            cond = ("cond", cond, yes, no)
        self.depth -= 1
        return cond

    def or_(self) -> tuple:
        left = self.and_()
        while self.at("kw", "or"):
            self.take()
            left = ("or", left, self.and_())
        return left

    def and_(self) -> tuple:
        left = self.not_()
        while self.at("kw", "and"):
            self.take()
            left = ("and", left, self.not_())
        return left

    def not_(self) -> tuple:
        if self.at("kw", "not"):
            self.take()
            self.enter()
            node = ("not", self.not_())
            self.depth -= 1
            return node
        return self.cmp()

    def cmp(self) -> tuple:
        left = self.add()
        tk, tv = self.peek()
        if tk == "op" and tv in _CMP_OPS:
            self.take()
            left = ("bin", tv, left, self.add())
        return left

    def add(self) -> tuple:
        left = self.mul()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            left = ("bin", op, left, self.mul())
        return left

    def mul(self) -> tuple:
        left = self.unary()
        while self.peek()[0] == "op" and self.peek()[1] in ("*", "/", "%"):
            op = self.take()[1]
            left = ("bin", op, left, self.unary())
        return left

    def unary(self) -> tuple:
        if self.at("op", "!"):
            self.take()
            self.enter()
            node = ("not", self.unary())
            self.depth -= 1
            return node
        if self.peek()[0] == "op" and self.peek()[1] in ("-", "+"):
            op = self.take()[1]
            self.enter()
            node = ("neg" if op == "-" else "pos", self.unary())
            self.depth -= 1
            return node
        return self.power()

    def power(self) -> tuple:
        base = self.postfix()
        if self.at("op", "**"):
            self.take()
            self.enter()
            base = ("bin", "**", base, self.unary())
            self.depth -= 1
        return base

    def postfix(self) -> tuple:
        node = self.primary()
        while True:
            if self.at("op", "."):
                self.take()
                tk, tv = self.take()
                if tk not in ("name", "kw"):
                    raise ExprError("syntax", "expected a key after '.'")
                if tv == "map" and self.at("op", "("):
                    self.take()
                    node = ("map", node, *self.arrow())
                elif tv in METHODS and self.at("op", "("):
                    self.take()
                    node = ("call", METHODS[tv], [node, *self.items(")")])
                else:
                    node = ("member", node, tv)
            elif self.at("op", "["):
                self.take()
                index = self.ternary()
                self.expect("op", "]")
                node = ("index", node, index)
            else:
                return node

    def arrow(self) -> tuple[tuple[str, ...], tuple]:
        """The names and the body of ``x => …`` or ``(x, i) => …`` up to its ``)``."""
        if self.at("op", "("):
            self.take()
            names = [self.expect("name")[1]]
            while self.at("op", ","):
                self.take()
                names.append(self.expect("name")[1])
            self.expect("op", ")")
        else:
            names = [self.expect("name")[1]]
        self.expect("op", "=>")
        body = self.ternary()
        self.expect("op", ")")
        return tuple(names[:2]), body

    def primary(self) -> tuple:
        tk, tv = self.take()
        match tk:
            case "num":
                return ("lit", tv)
            case "str":
                return ("lit", tv)
            case "kw" if tv in ("true", "false", "null"):
                return ("lit", {"true": True, "false": False, "null": None}[tv])
            case "name":
                if tv == "Math" and self.at("op", "."):
                    self.take()
                    tv = self.expect("name")[1]
                if not self.at("op", "("):
                    return ("name", tv)
                called = tv if tv in FUNCTIONS else ALIASES.get(tv)
                if called is None:
                    raise ExprError("unknown_function", f"unknown function {tv}")
                self.take()
                return ("call", called, self.items(")"))
            case "op" if tv == "(":
                inner = self.ternary()
                self.expect("op", ")")
                return inner
            case "op" if tv == "[":
                return ("list", self.items("]"))
            case "op" if tv == "{":
                return ("obj", self.entries())
        raise ExprError("syntax", "unexpected token")

    def entries(self) -> list[tuple[str, tuple]]:
        entries: dict[str, tuple] = {}
        while not self.at("op", "}"):
            tk, key = self.take()
            if tk == "num":
                key = number_text(key)
            elif tk not in ("name", "kw", "str"):
                raise ExprError("syntax", "an object key is a name or a string")
            if self.loose and tk == "str" and not self.at("op", ":"):
                # a value whose key was forgotten
                entries[UNNAMED] = ("lit", key)
            else:
                self.expect("op", ":")
                entries[key] = self.ternary()
            if self.at("op", ","):
                self.take()
            elif not self.at("op", "}"):
                raise ExprError("syntax", "expected ',' or '}'")
        self.take()
        return list(entries.items())

    def items(self, close: str) -> list[tuple]:
        items: list[tuple] = []
        while not self.at("op", close):
            items.append(self.ternary())
            while (
                self.loose
                and self.at("op", ",")
                and self.tokens[self.pos + 1]
                == (
                    "op",
                    ",",
                )
            ):
                self.take()
            if self.at("op", ","):
                self.take()
            elif not self.at("op", close):
                raise ExprError("syntax", f"expected ',' or '{close}'")
        self.take()
        return items


def quote_source(text: str) -> str:
    """``text`` quoted for an error message, cut to :data:`MAX_QUOTED_CHARS`."""
    if len(text) > MAX_QUOTED_CHARS:
        text = text[: MAX_QUOTED_CHARS - 1] + "…"
    return repr(text)


def parse(text: str) -> tuple:
    """Parse an expression into an AST; raise :class:`ExprError` on bad input."""
    if not isinstance(text, str):
        raise ExprError("syntax", "expression must be a string")
    if len(text) > MAX_EXPR_CHARS:
        raise ExprError("limit", f"expression longer than {MAX_EXPR_CHARS} chars")
    return _whole(_Parser(_tokenize(text)))


def parse_loose(text: str) -> tuple:
    """As :func:`parse`, and where that fails, with quotes inside words, forgotten brackets
    and forgotten keys put right."""
    try:
        return parse(text)
    except ExprError as strict:
        if strict.code != "syntax":
            raise
        try:
            return _whole(_Parser(_balanced(_tokenize(text, loose=True)), loose=True))
        except ExprError:
            raise strict from None


def _whole(parser: _Parser) -> tuple:
    try:
        node = parser.ternary()
    except RecursionError:
        raise ExprError("limit", "expression nests too deeply") from None
    if not parser.at("end"):
        raise ExprError("syntax", "unexpected token after the expression")
    if len(parser.tokens) > MAX_HEIGHT and _is_higher(node, MAX_HEIGHT):
        raise ExprError("limit", "expression nests too deeply")
    return node


def _is_higher(node: tuple, limit: int) -> bool:
    """Whether the tuples and lists of a tree stand more than ``limit`` deep in one another."""
    level: list[Any] = [node]
    for _ in range(limit):
        level = [
            part for one in level for part in one if isinstance(part, (tuple, list))
        ]
        if not level:
            return False
    return True


def free_names(node: tuple) -> set[str]:
    """Names an AST reads from its scope (function names excluded)."""
    match node[0]:
        case "name":
            return {node[1]}
        case "lit":
            return set()
        case "call":
            return set().union(*(free_names(a) for a in node[2])) if node[2] else set()
        case "list":
            return set().union(*(free_names(a) for a in node[1])) if node[1] else set()
        case "obj":
            return (
                set().union(*(free_names(v) for _, v in node[1])) if node[1] else set()
            )
        case "member":
            return free_names(node[1])
        case "map":
            return free_names(node[1]) | (free_names(node[3]) - set(node[2]))
    return set().union(*(free_names(c) for c in node[1:] if isinstance(c, tuple)))


# ── evaluation ──────────────────────────────────────────────────────────


class _Eval:
    def __init__(self, scope: dict[str, Any], max_steps: int) -> None:
        self.scope = scope
        self.steps = 0
        self.max_steps = max_steps

    def step(self, count: int = 1) -> None:
        self.steps += count
        if self.steps > self.max_steps:
            raise ExprError("limit", "expression takes too many steps")

    def run(self, node: tuple) -> Any:
        self.step()
        match node[0]:
            case "lit":
                return node[1]
            case "name":
                if node[1] not in self.scope:
                    raise ExprError("unknown_name", f"unknown name {node[1]}")
                return self.scope[node[1]]
            case "list":
                return [self.run(item) for item in node[1]]
            case "obj":
                return {key: self.run(value) for key, value in node[1]}
            case "neg" | "pos":
                value = numeric(self.run(node[1]))
                if value is None:
                    raise ExprError("type", "expected number, got text")
                return -value if node[0] == "neg" else value
            case "not":
                return not truthy(self.run(node[1]))
            case "and":
                left = self.run(node[1])
                return self.run(node[2]) if truthy(left) else left
            case "or":
                left = self.run(node[1])
                return left if truthy(left) else self.run(node[2])
            case "cond":
                return (
                    self.run(node[2])
                    if truthy(self.run(node[1]))
                    else self.run(node[3])
                )
            case "member":
                return _member(self.run(node[1]), node[2])
            case "index":
                return _index(self.run(node[1]), self.run(node[2]))
            case "call":
                args = [self.run(arg) for arg in node[2]]
                return FUNCTIONS[node[1]](self, *args)
            case "map":
                return self.map(self.run(node[1]), node[2], node[3])
            case "bin":
                return _binary(node[1], self.run(node[2]), self.run(node[3]))
        raise ExprError("syntax", "bad expression node")

    def map(self, items: Any, names: tuple[str, ...], body: tuple) -> Any:
        """The value of ``body`` for each of ``items``; ``names`` are the item and its index."""
        if items is None:
            return None
        if not isinstance(items, list):
            raise ExprError("type", f"cannot map {type_name(items)}")
        outer, out = self.scope, []
        self.scope = dict(outer)
        for i, item in enumerate(items):
            self.scope.update(zip(names, (item, float(i))))
            out.append(self.run(body))
        self.scope = outer
        return out


def _member(obj: Any, key: str) -> Any:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(key)
    if key == "length" and isinstance(obj, (list, str)):
        return float(len(obj))
    raise ExprError("type", f"cannot read .{key} of {type_name(obj)}")


def _index(obj: Any, index: Any) -> Any:
    if obj is None:
        return None
    if isinstance(obj, (list, str)):
        if not is_num(index) or index != math.floor(index):
            raise ExprError("type", "list index must be a whole number")
        i = int(index)
        if i < 0:
            i += len(obj)
        return obj[i] if 0 <= i < len(obj) else None
    if isinstance(obj, dict):
        if not isinstance(index, str):
            raise ExprError("type", "object key must be a string")
        return obj.get(index)
    raise ExprError("type", f"cannot index {type_name(obj)}")


def _binary(op: str, a: Any, b: Any) -> Any:
    match op:
        case "==":
            return equal(a, b)
        case "!=":
            return not equal(a, b)
        case "<" | "<=" | ">" | ">=":
            left, right = a, b
            if not (isinstance(a, str) and isinstance(b, str)):
                left, right = numeric(a), numeric(b)
            if left is None or right is None:
                raise ExprError(
                    "type", f"cannot compare {type_name(a)} and {type_name(b)}"
                )
            return {
                "<": left < right,
                "<=": left <= right,
                ">": left > right,
                ">=": left >= right,
            }[op]
        case "+" if isinstance(a, list) and isinstance(b, list):
            return a + b
        case "+" if isinstance(a, str) or isinstance(b, str):
            if not any(isinstance(v, (list, dict)) for v in (a, b)):
                return to_display(a) + to_display(b)
            raise ExprError("type", f"cannot add {type_name(a)} and {type_name(b)}")
    left, right = numeric(a), numeric(b)
    if left is None or right is None:
        if op == "+":
            raise ExprError("type", f"cannot add {type_name(a)} and {type_name(b)}")
        raise ExprError("type", f"'{op}' needs numbers")
    a, b = left, right
    match op:
        case "+":
            return finite(a + b)
        case "-":
            return finite(a - b)
        case "*":
            return finite(a * b)
        case "/":
            if b == 0:
                raise ExprError("zero_division", "division by zero")
            return finite(a / b)
        case "%":
            if b == 0:
                raise ExprError("zero_division", "modulo by zero")
            return finite(a - b * math.floor(a / b))
    return power(a, b)


def evaluate(
    expr: "str | tuple", scope: dict[str, Any] | None = None, max_steps: int = MAX_STEPS
) -> Any:
    """Evaluate an expression (text or parsed AST) against ``scope``."""
    node = parse(expr) if isinstance(expr, str) else expr
    return _Eval(normalize(dict(scope or {})), max_steps).run(node)


def template_expression(text: str) -> str | None:
    """The inner expression when ``text`` is exactly one ``{{ expr }}``, else ``None``."""
    match = re.fullmatch(r"\s*\{\{(.*?)\}\}\s*", text, re.DOTALL)
    if match is None or "}}" in match.group(1) or "{{" in match.group(1):
        return None
    return match.group(1)


def template_expressions(text: str) -> list[str]:
    """Every ``{{ expr }}`` inside ``text``, in order."""
    return [m.group(1) for m in _INTERP.finditer(text)]


def interpolate(text: str, scope: dict[str, Any] | None = None) -> Any:
    """Resolve ``{{ expr }}`` in ``text``.

    A string that is exactly one ``{{ expr }}`` keeps the value's type;
    otherwise each part is replaced by its display text. Errors propagate.
    """
    whole = template_expression(text)
    if whole is not None:
        return evaluate(whole, scope)
    if "{{" not in text:
        return text
    return _INTERP.sub(lambda m: to_display(evaluate(m.group(1), scope)), text)


__all__ = [
    "ExprError",
    "FUNCTIONS",
    "KEYWORDS",
    "MAX_EXPR_CHARS",
    "MAX_RANGE",
    "MAX_STEPS",
    "UNNAMED",
    "evaluate",
    "free_names",
    "interpolate",
    "normalize",
    "number_text",
    "parse",
    "parse_loose",
    "quote_source",
    "string_end",
    "template_expression",
    "template_expressions",
    "to_display",
    "truthy",
]
