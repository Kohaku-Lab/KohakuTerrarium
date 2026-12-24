"""Reads the tags of a ``<ui>`` block into a tree, whatever is wrong with them.

:func:`read_tree` gives a :class:`Tree`: the elements of the block, where it ends, and
whether something ended it. A tag, string or expression that is never closed ends where the
next thing visibly begins. ``ktui/markup/lex.js`` in the frontend does the same, and both run
``tests/fixtures/kt_ui_markup.json``.
"""

import re
from dataclasses import dataclass, field

from kohakuterrarium.builtins.kt_ui.components import COMPONENTS
from kohakuterrarium.builtins.kt_ui.expr import MAX_DEPTH, string_end
from kohakuterrarium.builtins.kt_ui.markup.words import (
    INLINE,
    PARTS,
    PROPS,
    kind_of,
    plain,
    short_name,
)

# The prop that the words inside a component stand for.
TEXT_CHILD = {
    "text": "value",
    "heading": "value",
    "badge": "value",
    "stat": "value",
    "button": "label",
    "callout": "value",
    "quote": "value",
    "link": "label",
    "quiz": "question",
}
# The same for components that take their content exactly as it is written.
RAW_CHILD = {
    "code": "value",
    "diagram": "source",
    "html": "source",
    "math": "value",
    "copy": "value",
}
# Components with no HTML meaning: written bare at a line start they open an implicit block.
IMPLICIT_COMPONENTS = (
    "accordion badge button callout card chart checkbox compare copy diagram each gallery "
    "grid heading kv let progress quiz radio rating slider stack stat state steps tabs "
    "text_input timeline timer toggle tree"
).split()
_NO_HTML = frozenset(IMPLICIT_COMPONENTS) - {"button", "progress", "text"}
IMPLICIT_START = re.compile(
    rf"<(?:(?:{'|'.join(IMPLICIT_COMPONENTS)})(?=[\s>/]|$)|table\s(?=[^>]*(?:columns|rows)=))"
)

_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]*")
_ATTR = re.compile(r"[:@]?[^\W\d][\w.:-]*")
_AFTER_NAME = re.compile(r"[\s/>]|$")
# What may follow the value of an attribute: the end of the tag, or more attributes.
_AFTER_VALUE = re.compile(
    r"\s*(?:/?>|$)|\s+(?:[\w.:@-]+\s+)*[\w.:@-]+\s*(?:=|/?>|$)|[A-Za-z_][\w-]*="
)
_BARE_VALUE = re.compile(r"(?:[^\s>/]|/(?!>))+")
_NESTED_CLOSE = {"{": "}", "[": "]", "(": ")"}
_MARK = re.compile(r"^ {0,3}(?:(</ui\s*>)|<ui(?=[\s>/]|$))", re.MULTILINE)
_UI_CLOSE = re.compile(r"</ui\s*>")
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
_LINE_TAG = re.compile(r"^[ \t]*<([A-Za-z][\w.:-]*)(?=[\s/>])", re.MULTILINE)
_CLOSE = re.compile(r"</([A-Za-z][\w.:-]*)\s*>")
# a tag of which only the beginning has arrived
_PARTIAL_TAG = re.compile(
    r"""(?:<(?:/|/?[A-Za-z][\w.:-]*"""
    r"""(?:\s+[\w:-]+=(?:"[^"]*"?|'[^']*'?|\{[^{}]*\}?)?)*(?:\s+[\w:-]*)?\s*/?)?)?\Z"""
)
_PARTIAL_CLOSE = re.compile(r"</[A-Za-z0-9_.:-]*\Z")
# what may still become the next component of an open block, or its end
_TAG_TO_COME = re.compile(r"\s*(?:</?[A-Za-z0-9_.:-]*\s*)?")
_BLANK = r"\n[ \t]*\n"
# Markdown that no component holds: a heading, a rule or a fence after an empty line.
_MARKDOWN = re.compile(
    rf"{_BLANK}(?=#{{1,6}} \S|(?:---+|\*\*\*+)[ \t]*(?:\n|$)|```|~~~)"
)
_PROSE_AFTER_TAG = re.compile(
    rf"^</[A-Za-z][^>\n]*>[ \t]*{_BLANK}(?=[^\W\d][^<>{{}};=\n]*(?:\n|$))", re.MULTILINE
)
_PROSE = re.compile(
    rf"{_BLANK}(?=[^\W\d][^<>{{}};=\n]* [^<>{{}};=\n]*[.。!！?？:：](?:\n|$))"
)
_FIRST_BLANK = re.compile(_BLANK)
_COMMENT = re.compile(r"<!--.*?-->|\{/\*.*?\*/\}", re.DOTALL)

# An open part that the next one of these ends, as in HTML.
_CELLS = frozenset({"td", "th"})
_ENDS = {
    "li": frozenset({"li"}),
    "td": _CELLS,
    "th": _CELLS,
    "tr": _CELLS | {"tr"},
    "tbody": _CELLS | {"tr", "thead", "tbody"},
    "tfoot": _CELLS | {"tr", "thead", "tbody"},
    "option": frozenset({"option"}),
    "dt": frozenset({"dt", "dd"}),
    "dd": frozenset({"dt", "dd"}),
}
_NESTED_RAW = frozenset({"html", "svg"})


@dataclass
class Attr:
    """One attribute: ``kind`` is ``str`` (quoted), ``expr`` (braced) or ``bare``."""

    name: str
    kind: str
    value: str = ""


@dataclass
class Words:
    """Text between tags."""

    text: str
    start: int
    end: int


@dataclass
class Element:
    """One tag with what is inside it. ``name`` is the plain name it was written with,
    ``kind`` the component it stands for (empty for a part or something unknown) and
    ``raw`` the content of a component that takes it as written."""

    name: str
    kind: str
    start: int
    attrs: list[Attr] = field(default_factory=list)
    children: list["Element | Words"] = field(default_factory=list)
    raw: str = ""
    end: int = 0
    # its content was still open when the text ended
    cut: bool = False


@dataclass
class Tree:
    """A block: ``root`` holds its attributes and elements, ``end`` is where it ends in the
    text, ``closed`` whether ``</ui>`` ended it and ``cut`` whether the text ended inside
    one of its parts. ``over`` says that another block or text follows."""

    root: Element
    end: int
    closed: bool = False
    cut: bool = False
    over: bool = False


@dataclass
class _Tag:
    name: str
    attrs: list[Attr]
    end: int
    alone: bool


class _Unfinished(Exception):
    """The text ends inside a tag."""


def nested_end(text: str, i: int, end: int, loose: bool = False) -> int:
    """Index just past the bracket that closes ``text[i]``, or -1. Strings are skipped.

    Brackets that stand deeper than an expression may be are none of one.
    """
    waiting: list[str] = []
    while i < end:
        ch = text[i]
        if ch in "\"'`":
            after = string_end(text, i, end, loose)
            if after < 0:
                return -1
            i = after
            continue
        if ch in _NESTED_CLOSE:
            waiting.append(_NESTED_CLOSE[ch])
            if len(waiting) > MAX_DEPTH:
                return -1
        elif waiting and ch == waiting[-1]:
            waiting.pop()
            if not waiting:
                return i + 1
        elif ch in ")]}" and waiting and waiting[0] == ch == "}":
            return i + 1
        i += 1
    return -1


def _quoted_end(text: str, i: int, end: int) -> int:
    """Index just past the string at ``text[i]``: a quote inside the words does not end it."""
    quote, first, j = text[i], -1, i + 1
    while (j := text.find(quote, j, end)) >= 0:
        first = first if first >= 0 else j
        if text[j - 1] != "\\" and _AFTER_VALUE.match(text, j + 1, end):
            return j + 1
        j += 1
    return first + 1 if first >= 0 else -1


def _braced_end(text: str, i: int, end: int) -> int:
    strict = nested_end(text, i, end)
    if strict >= 0 and _AFTER_VALUE.match(text, strict, end):
        return strict
    loose = nested_end(text, i, end, loose=True)
    if loose >= 0 and _AFTER_VALUE.match(text, loose, end):
        return loose
    return strict


def _value_stop(text: str, i: int, end: int) -> int:
    """Where a value that is never closed ends: before the end of its tag."""
    for stop in (re.compile(r"\s*/>"), re.compile(r"\s*>[ \t]*(?:\n|<|$)")):
        found = stop.search(text, i, end)
        if found:
            return found.start()
    line = text.find("\n", i, end)
    return line if line >= 0 else end


class _Reader:
    def __init__(self, text: str, final: bool) -> None:
        self.text = text
        self.size = len(text)
        self.final = final

    # -- where things end -----------------------------------------------------------------

    def mark(self, i: int) -> tuple[int, bool]:
        """The next line that opens or closes a block, and whether it closes one."""
        found = _MARK.search(self.text, i)
        if found is None:
            return self.size, False
        return found.start(), found.group(1) is not None

    def line_start(self, i: int) -> bool:
        start = self.text.rfind("\n", 0, i) + 1
        return not self.text[start:i].strip()

    def own_close(self, name: str, i: int, end: int) -> int:
        found = re.compile(rf"</{re.escape(name)}\s*>", re.IGNORECASE).search(
            self.text, i, end
        )
        return found.start() if found else -1

    def balanced_close(self, name: str, i: int) -> int:
        tag = re.compile(rf"<(/?){re.escape(name)}(?=[\s>/])[^>]*>", re.IGNORECASE)
        depth = 1
        for found in tag.finditer(self.text, i):
            if found.group(1):
                depth -= 1
                if depth == 0:
                    return found.start()
            elif not found.group(0).endswith("/>"):
                depth += 1
        return -1

    def words_end(self, tag: _Tag, kind: str) -> tuple[int, bool]:
        """Where the words of a text component end, and whether its own tag ends them."""
        text, i = self.text, tag.end
        end, _ = self.mark(i)
        own = self.own_close(tag.name, i, end)
        again = re.compile(rf"^[ \t]*<{re.escape(tag.name)}(?=[\s>/])", re.MULTILINE)
        if own >= 0 and not again.search(text, i, own):
            return own, True
        if (inline := _UI_CLOSE.search(text, i, end)) is not None:
            end = inline.start()
        for found in _LINE_TAG.finditer(text, i, end):
            if kind_of(found.group(1)) or short_name(found.group(1)) in PARTS:
                end = found.start(1) - 1
                break
        for found in _CLOSE.finditer(text, i, end):
            if kind_of(found.group(1)) or short_name(found.group(1)) in PARTS:
                end = found.start()
                break
        if (markdown := _MARKDOWN.search(text, i, end)) is not None:
            end = markdown.start()
        return end, False

    def raw_end(self, tag: _Tag, kind: str) -> tuple[int, bool]:
        """The same for a component that takes its content as written. It may hold
        ``</ui>`` itself, when both its own tag and one more ``</ui>`` follow."""
        text, i = self.text, tag.end
        end, closes = self.mark(i)
        nested = short_name(tag.name) in _NESTED_RAW
        own = (
            self.balanced_close(tag.name, i)
            if nested
            else self.own_close(tag.name, i, self.size)
        )
        if own >= 0 and (own <= end or self._holds_marks(i, own)):
            return own, True
        if (inline := _UI_CLOSE.search(text, i, end)) is not None:
            end, closes = inline.start(), True
        for found in _LINE_TAG.finditer(text, i, end):
            if found.group(1) in _NO_HTML:
                return found.start(1) - 1, False
        if closes:
            return end, False
        signals = [_MARKDOWN]
        if self.final:
            signals.append(_PROSE_AFTER_TAG if kind == "html" else _PROSE)
        stops = [found.end() for s in signals if (found := s.search(text, i, end))]
        return min([end, *stops]), False

    def _holds_marks(self, i: int, own: int) -> bool:
        depth, opens = 0, False
        for found in _MARK.finditer(self.text, i, own):
            depth += -1 if found.group(1) else 1
            opens = opens or not found.group(1)
        if opens and depth != 0:
            return False
        after = _UI_CLOSE.search(self.text, own)
        following, closes = self.mark(own)
        return after is not None and (closes or after.start() < following)

    # -- one tag --------------------------------------------------------------------------

    def tag(self, i: int, limit: int) -> _Tag:
        """The open tag at ``i``. Raises :class:`_Unfinished` when the text ends in it."""
        text = self.text
        name = _NAME.match(text, i + 1).group(0)
        closed_at = _UI_CLOSE.search(text, i, limit)
        hard = closed_at.start() if closed_at else limit
        ended = closed_at is not None or limit < self.size
        attrs: list[Attr] = []
        j = i + 1 + len(name)
        while True:
            while j < hard and (text[j] in ' \t\r\n,;"' or text[j] == "'"):
                j += 1
            if j >= hard:
                if not ended:
                    raise _Unfinished
                return _Tag(name, attrs, hard, False)
            if text.startswith("/>", j):
                return _Tag(name, attrs, j + 2, True)
            if text[j] == ">":
                return _Tag(name, attrs, j + 1, False)
            if text[j] == "<" and self.is_tag(j):
                return _Tag(name, attrs, j, False)
            if text[j] == "{":
                after = nested_end(text, j, hard)
                j = after if after >= 0 else j + 1
                continue
            found = _ATTR.match(text, j)
            if found is None:
                if j + 1 >= hard and not ended:
                    raise _Unfinished
                j += 1
                continue
            j = self.attr(found, hard, ended, attrs)

    def attr(self, found: re.Match, hard: int, ended: bool, attrs: list[Attr]) -> int:
        """Reads the value of the attribute ``found``; gives the index after it."""
        text, name, k = self.text, found.group(0), found.end()
        bound = name.startswith((":", "v-bind:"))
        name = name.removeprefix("v-bind:").removeprefix(":")
        while k < hard and text[k] in " \t\r\n":
            k += 1
        if k >= hard and not ended:
            raise _Unfinished
        if text[k : k + 1] != "=" or k >= hard:
            attrs.append(Attr(name, "bare"))
            return found.end()
        k += 1
        while k < hard and text[k] in " \t\r\n":
            k += 1
        if k >= hard:
            if not ended:
                raise _Unfinished
            return k
        if text[k] in "\"'":
            end = _quoted_end(text, k, hard)
            if end < 0:
                if not ended:
                    raise _Unfinished
                end = _value_stop(text, k + 1, hard)
                value = text[k + 1 : end]
            else:
                value = text[k + 1 : end - 1]
            value = value.replace("\\" + text[k], text[k])
            attrs.append(Attr(name, "expr" if bound else "str", value))
            return end
        if text[k] in "{[":
            braced = text[k] == "{"
            end = _braced_end(text, k, hard)
            if end < 0:
                if not ended:
                    raise _Unfinished
                end = _value_stop(text, k + 1, hard)
                value = text[k + braced : end]
            else:
                value = text[k + 1 : end - 1] if braced else text[k:end]
            attrs.append(Attr(name, "expr", value))
            return end
        if text[k] == "<" and self.is_tag(k):
            return k
        bare = _BARE_VALUE.match(text, k, hard)
        if bare is None:
            return k
        attrs.append(Attr(name, "str", bare.group(0)))
        return bare.end()

    def is_tag(self, i: int) -> bool:
        """Whether ``text[i]`` starts a tag of any name."""
        at = i + 1 + self.text.startswith("/", i + 1)
        name = _NAME.match(self.text, at)
        return name is not None and _AFTER_NAME.match(self.text, name.end()) is not None

    # -- the tree -------------------------------------------------------------------------

    def children(
        self, i: int, limit: int, stack: list[Element], words: bool, run: bool = False
    ) -> tuple[int, str]:
        """Reads into ``stack[-1]`` up to ``limit``; gives the end and what ended it.

        ``words`` reads the content of a text component, where a tag only counts when it is
        whole. ``run`` stops after the last of the bare components that follow each other.
        """
        text, said = self.text, i
        base = len(stack)

        def say(end: int) -> None:
            if end >= self.size and not self.final:
                end = max(said, _PARTIAL_TAG.search(text, said).start())
            if end > said:
                stack[-1].children.append(Words(text[said:end], said, end))

        while i < limit:
            ch = text[i]
            if ch in "`~" and (after := self.code_end(i, limit)) > i:
                i = after
                continue
            if ch in "<{" and (comment := _COMMENT.match(text, i, limit)):
                say(i)
                i = said = comment.end()
                continue
            if ch != "<" or not self.is_tag(i):
                i += 1
                continue
            if text[i + 1] == "/":
                close = _CLOSE.match(text, i, limit)
                if close is None:
                    if text.find(">", i, limit) < 0 and not words:
                        say(i)
                        return limit, "unfinished"
                    i += 1
                    continue
                name = short_name(close.group(1))
                if name == "ui" and not words:
                    say(i)
                    return close.end(), "closed"
                if name in INLINE or not (words or self.closes(stack, base, name)):
                    if name in INLINE or not (kind_of(name) or name in PARTS):
                        i = close.end()
                        continue
                say(i)
                i = said = close.end()
                if at := self.closes(stack, base, name):
                    while len(stack) > at:
                        stack.pop().end = i
                    if run and len(stack) == base and not self.more(i):
                        return i, "run"
                continue
            name = _NAME.match(text, i + 1).group(0)
            if (after := self.inline_end(name, i, limit, words)) > i:
                i = after
                continue
            if name == "ui" and not words:
                if self.line_start(i) and not run:
                    say(i)
                    return i, "opened"
                if run:
                    say(i)
                    return i, "run"
            if not self.counts(name, i, limit, words, stack):
                i += 1
                continue
            try:
                tag = self.tag(i, limit)
            except _Unfinished:
                say(i)
                return limit, "unfinished"
            say(i)
            i = said = self.element(i, tag, limit, stack, base, words)
            if run and len(stack) == base and not self.more(i):
                return i, "run"
        say(limit)
        return limit, "ended"

    def closes(self, stack: list[Element], base: int, name: str) -> int:
        """The height of the stack once ``</name>`` has closed its element, or 0."""
        kind = kind_of(name)
        for at in range(len(stack) - 1, base - 1, -1):
            if stack[at].name == name or (kind and stack[at].kind == kind):
                return at
        return 0

    def more(self, i: int) -> bool:
        while i < self.size and self.text[i] in " \t\r\n":
            i += 1
        return IMPLICIT_START.match(self.text, i) is not None

    def code_end(self, i: int, limit: int) -> int:
        """The end of the Markdown code that starts at ``i``, or ``i``."""
        text = self.text
        fence = FENCE.match(text, text.rfind("\n", 0, i) + 1)
        if fence and fence.start(1) == i:
            shut = re.compile(rf"^ {{0,3}}{fence.group(1)}+[ \t]*$", re.MULTILINE)
            found = shut.search(text, fence.end(), limit)
            end, closes = self.mark(i)
            if found and (found.start() < end or self._holds_marks(i, found.start())):
                return found.end()
            return i + 3 if closes else min(end, limit)
        if text[i] == "~":
            return i
        ticks = re.compile("`+").match(text, i).group(0)
        line = text.find("\n", i, limit)
        found = re.compile(rf"(?<!`){ticks}(?!`)").search(
            text, i + len(ticks), limit if line < 0 else line
        )
        return found.end() if found else i + len(ticks)

    def inline_end(self, name: str, i: int, limit: int, words: bool) -> int:
        """The end of a ``code``, ``a`` or ``img`` that stands in a sentence, or ``i``. It is
        written as Markdown there, see ``inline.py``."""
        if name.lower() not in ("code", "a", "img"):
            return i
        text = self.text
        line = text.find("\n", i, limit)
        stop = limit if line < 0 else line
        at = text.find(">", i, stop) if name == "img" else self.own_close(name, i, stop)
        if at < 0:
            return i
        end = text.find(">", at) + 1
        before = text[text.rfind("\n", 0, i) + 1 : i].rstrip()
        after = text[end:stop].lstrip()
        among = (before and before[-1] != ">") or (after and after[0] != "<")
        return end if words or among else i

    def counts(
        self, name: str, i: int, limit: int, words: bool, stack: list[Element]
    ) -> bool:
        """Whether the open tag at ``i`` is an element; else it is text that looks like one."""
        short = plain(name)
        if short in INLINE:
            return False
        known = bool(kind_of(name)) or short in PARTS
        if known and not words:
            return True
        whole = self.own_close(name, i, limit) >= 0
        if not whole:
            try:
                tag = self.tag(i, limit)
            except _Unfinished:
                return False
            told = bool(tag.attrs) or not self.final
            whole = tag.alone or (not known and told and not words)
        return whole and (known or not words)

    def element(
        self,
        i: int,
        tag: _Tag,
        limit: int,
        stack: list[Element],
        base: int,
        words: bool,
    ) -> int:
        """Adds the element whose open tag is ``tag``; gives the index to go on from."""
        kind = kind_of(tag.name)
        node = Element(short_name(tag.name), kind, i, tag.attrs, end=tag.end)
        if node.name == "ui":
            return tag.end
        self.make_room(node, stack, base)
        stack[-1].children.append(node)
        if tag.alone:
            return tag.end
        if kind in RAW_CHILD or kind in TEXT_CHILD:
            target = RAW_CHILD.get(kind) or TEXT_CHILD[kind]
            measure = self.raw_end if kind in RAW_CHILD else self.words_end
            end, own = measure(tag, kind)
            end = min(end, limit)
            if not own and any(plain(a.name) == target for a in tag.attrs):
                return tag.end
            node.cut = not own and end >= self.size
            if node.cut and (partial := _PARTIAL_CLOSE.search(self.text, tag.end)):
                end = partial.start()
            if kind in RAW_CHILD:
                source = i if node.name in _OUTER else tag.end
                node.raw = self.text[source:end]
                if node.name in _OUTER and own:
                    node.raw += f"</{tag.name}>"
            else:
                self.children(tag.end, end, [node], words=True)
            close = _CLOSE.match(self.text, end) if own else None
            node.end = close.end() if close else end
            return node.end
        if self.holds(tag, kind, limit):
            stack.append(node)
        return tag.end

    def make_room(self, node: Element, stack: list[Element], base: int) -> None:
        """Closes what a new ``node`` cannot be inside of."""
        ends = _ENDS.get(node.name, frozenset())
        while len(stack) > base and stack[-1].name in ends:
            stack.pop().end = node.start
        if node.kind == "tab":
            for at in range(len(stack) - 1, base - 1, -1):
                if stack[at].kind == "tabs":
                    break
                if stack[at].kind == "tab":
                    while len(stack) > at:
                        stack.pop().end = node.start
                    break

    def holds(self, tag: _Tag, kind: str, limit: int) -> bool:
        """Whether something may be inside this element."""
        props = COMPONENTS[kind].props if kind in COMPONENTS else {}
        if not kind or any(
            p.kind in ("children", "tabs", "child") for p in props.values()
        ):
            return True
        end, _ = self.mark(tag.end)
        if self.own_close(tag.name, tag.end, min(end, limit)) >= 0:
            return True
        if not self.final and end >= self.size:
            lists = {key for key, prop in props.items() if prop.kind == "list"}
            words = PROPS.get(kind, {})
            given = {words.get(plain(a.name), plain(a.name)) for a in tag.attrs}
            # its entries may still come
            return bool(lists) and lists.isdisjoint(given)
        following = re.compile(r"\s*<([A-Za-z]\w*)").match(self.text, tag.end, limit)
        return following is not None and _is_part_only(following.group(1))


# Elements that are HTML by themselves: their own tag belongs to the source.
_OUTER = frozenset({"svg", "canvas", "style", "script", "iframe"})


def _is_part_only(name: str) -> bool:
    return short_name(name) in PARTS and not kind_of(name)


def _last_element(node: Element) -> Element | None:
    return next((c for c in reversed(node.children) if isinstance(c, Element)), None)


def _open_end(text: str, stack: list[Element], end: int, settled: bool) -> int:
    """Where a block without ``</ui>`` ends. ``stack`` is what is still open in it."""
    inner = stack[-1]
    last = inner.children[-1] if inner.children else None
    before = _last_element(inner)
    if not isinstance(last, Words):
        return last.end if last is not None else inner.end or end
    if len(stack) == 1:
        # directly in the block, the words after the last component are the reply again
        return before.end if before is not None else inner.end
    if not settled:
        return end
    signal = (_FIRST_BLANK if before is not None else _MARKDOWN).search(
        text, last.start, last.end
    )
    return signal.start() if signal else end


def read_tree(text: str, start: int = 0, *, final: bool = True) -> Tree:
    """The block that ``<ui`` opens at ``start``. ``final`` says that no more text comes."""
    reader = _Reader(text, final)
    try:
        tag = reader.tag(start, len(text))
    except _Unfinished:
        return Tree(Element("ui", "ui", start, end=len(text)), len(text), cut=True)
    root = Element("ui", "ui", start, tag.attrs, end=tag.end)
    if tag.alone:
        return Tree(root, tag.end, closed=True)
    return _finish(reader, root, tag.end, run=False)


def read_run(text: str, start: int, *, final: bool = True) -> Tree:
    """The run of bare components that begins at ``start``."""
    reader = _Reader(text, final)
    return _finish(reader, Element("ui", "ui", start, end=start), start, run=True)


def _finish(reader: _Reader, root: Element, i: int, run: bool) -> Tree:
    text, stack = reader.text, [root]
    end, how = reader.children(i, len(text), stack, words=False, run=run)
    if how == "run" and _is_cut(root):
        return Tree(root, end, cut=True)
    if how in ("closed", "run"):
        for node in stack[1:]:
            node.end = end
        return Tree(root, end, closed=True)
    settled = reader.final or how == "opened"
    if not settled:
        for node in stack[1:]:
            node.cut = True
    if how == "unfinished":
        return Tree(root, end, cut=True)
    stop = _open_end(text, stack, end, settled)
    if not settled and _TAG_TO_COME.fullmatch(text, stop):
        stop = len(text)
    if not settled and _last_element(root) is None:
        return Tree(root, len(text), cut=True)
    over = bool(text[stop:].strip())
    cut = not over and _is_cut(stack[-1])
    return Tree(root, stop, cut=cut, over=over)


def _is_cut(inner: Element) -> bool:
    last = _last_element(inner)
    return last is not None and last.cut


__all__ = [
    "Attr",
    "Element",
    "FENCE",
    "IMPLICIT_COMPONENTS",
    "IMPLICIT_START",
    "RAW_CHILD",
    "TEXT_CHILD",
    "Tree",
    "Words",
    "nested_end",
    "read_run",
    "read_tree",
]
