"""Finds the ``<ui>`` blocks of a reply: :func:`split_message` cuts it into Markdown and
blocks.

``ktui/markup/split.js`` in the frontend does the same, and both run
``tests/fixtures/kt_ui_markup.json``.
"""

import re
from typing import Any

from kohakuterrarium.builtins.kt_ui.markup.lex import (
    FENCE,
    IMPLICIT_COMPONENTS,
    IMPLICIT_START,
    Element,
    Tree,
    read_run,
    read_tree,
)

_BLOCK = re.compile(r"<ui(?=[\s>/]|$)")
_STRAY = re.compile(r"</ui\s*>[ \t]*$")
# ``<ui>`` after words, with a component right behind it.
_LATE = re.compile(r"<ui(?:\s[^<>\n]*)?>\s*(?=<[a-z])")
_PARTIAL = re.compile(r" {0,3}</?[a-z_]*$")
_TAGS = ("ui", "/ui", "table", *IMPLICIT_COMPONENTS)


def may_have_markup(text: str) -> bool:
    """A cheap look: whether :func:`split_message` could find a block in ``text``."""
    return "<" in text and any(f"<{name}" in text for name in _TAGS)


def may_open_block(line: str) -> bool:
    """Whether ``line`` opens a block, or may do so once it is complete."""
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > 3:
        return False
    if _BLOCK.match(stripped) or IMPLICIT_START.match(stripped):
        return True
    if not _PARTIAL.match(line):
        return stripped.startswith("<table ") and ">" not in stripped
    return any(name.startswith(stripped[1:]) for name in _TAGS)


class _Splitter:
    def __init__(self, text: str, final: bool) -> None:
        self.text = text
        self.final = final
        self.segments: list[dict[str, Any]] = []
        # where the Markdown that is not yet cut off begins
        self.said = 0

    def markdown(self, end: int, following: int) -> None:
        """Cuts off the Markdown before ``end``; the rest goes on at ``following``."""
        if end > self.said:
            self.segments.append(
                {"kind": "markdown", "text": self.text[self.said : end]}
            )
        self.said = following

    def block(self, start: int, tree: Tree, source: str) -> int:
        if not _holds(tree.root) and tree.over:
            # nothing but words in it: they are the reply
            self.markdown(start, tree.end)
            return tree.end
        closed = tree.closed or (tree.over and self.final)
        self.markdown(start, tree.end)
        self.segments.append({"kind": "ui", "source": source, "closed": closed})
        return tree.end

    def opened(self, at: int, start: int) -> int:
        """The block that ``<ui`` opens at ``start``; ``at`` is where its line begins."""
        tree = read_tree(self.text, start, final=self.final)
        return self.block(at, tree, self.text[start : tree.end])

    def run(self, at: int, start: int) -> int:
        """The bare components from ``start``, as if ``<ui>`` stood around them."""
        tree = read_run(self.text, start, final=self.final)
        parts = [c for c in tree.root.children if isinstance(c, Element)]
        ends = [part.end for part in parts[:-1]] + [tree.end]
        source = "\n".join(
            self.text[part.start : end].rstrip() for part, end in zip(parts, ends)
        )
        if not parts or not (tree.closed or tree.over):
            source = self.text[start:]
        source = f"<ui>\n{source}\n</ui>" if tree.closed else f"<ui>\n{source}"
        return self.block(at, tree, source)

    def split(self) -> list[dict[str, Any]]:
        text, size = self.text, len(self.text)
        i = 0
        fence, fresh = "", True
        while i < size:
            line_end = text.find("\n", i)
            line_end = size if line_end < 0 else line_end
            line = text[i:line_end]
            stripped = line.lstrip(" ")
            start = i + len(line) - len(stripped)
            marker = FENCE.match(line)
            if not fresh or start - i > 3:
                pass
            elif fence:
                shuts = marker is not None and marker.group(1).startswith(fence)
                if shuts and not line[marker.end() :].strip():
                    fence = ""
            elif marker:
                fence = marker.group(1)
            elif _BLOCK.match(stripped):
                i, fresh = self.opened(i, start), False
                continue
            elif IMPLICIT_START.match(stripped):
                i, fresh = self.run(i, start), False
                continue
            elif _STRAY.match(stripped):
                self.markdown(i, min(size, line_end + 1))
            if not fence and "<ui" in line and (late := self.late(i, line_end)) >= 0:
                self.markdown(late, late)
                i, fresh = self.opened(late, late), False
                continue
            i, fresh = line_end + 1, True
        if self.said < size:
            self.markdown(size, size)
        return self.segments

    def late(self, i: int, line_end: int) -> int:
        """A block that opens at the end of a line of words, or -1."""
        at = self.text.find("<ui", i, line_end)
        while at >= 0:
            before = self.text[i:at]
            spoken = before.strip() and before.count("`") % 2 == 0
            if spoken and _LATE.match(self.text, at):
                return at
            at = self.text.find("<ui", at + 1, line_end)
        return -1


def _holds(root: Element) -> bool:
    return any(isinstance(child, Element) for child in root.children)


def split_message(text: str, *, final: bool = True) -> list[dict[str, Any]]:
    """Cut a reply into ``markdown`` and ``ui`` segments (``source``, ``closed``).

    A block starts with ``<ui`` at the start of a line (up to three spaces of indent)
    outside fenced code, and ends with ``</ui>``; one that is never closed ends after its
    last component. A line that starts with a component that has no HTML meaning
    (``callout``, ``stat``, …) opens an implicit block holding that run of components.
    ``final=False`` is a reply that still streams.
    """
    if not may_have_markup(text):
        return [{"kind": "markdown", "text": text}] if text else []
    return _Splitter(text, final).split()


__all__ = ["may_have_markup", "may_open_block", "split_message"]
