"""One streamed assistant reply cut into Markdown and inline ``<ui>`` blocks.

``ReplyStream.feed`` takes the reply chunk by chunk. The text is split with
``kt_ui.markup.split_message`` (re-run only when a line completes, because a block can
only start at a line start); each segment gets a view in the reply's cell, in order:

- Markdown streams into a ``Markdown(streaming=True)`` node as before. A line that may still
  turn out to open a block (``<ui``, ``<callout``, …) is held back until that is decided, so
  nothing is ever drawn as text and then taken back.
- A ``<ui>`` block is a ``block.BlockView``: validated and drawn through ``draw``. While
  it streams it shows what has arrived plus "building UI…"; what could not be drawn the
  ``ui.declarative`` plugin tells the model on its next call. Closed blocks with controls take input until they freeze (D26).
"""

import re

from collections.abc import Callable
from typing import Any

from kohakutui import App
from kohakutui.ui import Markdown, Node, Stack, Text

from kohakuterrarium.builtins.kt_ui.inline_state import block_hash
from kohakuterrarium.builtins.kt_ui.markup import may_open_block, split_message
from kohakuterrarium.terminal.ktui.ui.block import BlockView, UiContext
from kohakuterrarium.utils.page_links import links_as_words

_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")


def _safe_prefix(text: str) -> str:
    """``text`` up to the first line that might still open a block (held until decided)."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if may_open_block(line):
            return "".join(kept + "\n" for kept in lines[:i])
    return text


def _last_block(text: str) -> int:
    """Where the last block of Markdown begins: after the last blank line that is not in a
    code block."""
    begins = at = 0
    fence = ""
    for line in text.splitlines(keepends=True):
        at += len(line)
        mark = _FENCE.match(line)
        if fence:
            if mark and mark[1].startswith(fence) and not mark[2].strip():
                fence = ""
        elif mark:
            fence = mark[1]
        elif not line.strip():
            begins = at
    return begins


class _MarkdownView:
    def __init__(self, node: Node):
        self.node = node
        self.shown = ""

    def update(self, text: str, final: bool) -> None:
        safe = text if final else _safe_prefix(text)
        target = links_as_words(safe, final=final)
        if target.startswith(self.shown):
            if len(target) > len(self.shown):
                self.node.append(target[len(self.shown) :])
        else:  # never expected: the split moved inside drawn text; redraw it whole
            self.node.update(source=target)
        self.shown = target
        if final:
            self.node.update(streaming=False)


class ReplyStream:
    """The views of one assistant reply inside its transcript cell.

    A cell that scrollback has a part of takes no more children: ``next_cell`` closes it and
    gives the one the reply goes on in, or None while the cell is still whole.
    """

    def __init__(
        self,
        app: App,
        cell: Node,
        ctx: UiContext | None = None,
        turn=None,
        next_cell: Callable[[], Node | None] = lambda: None,
    ):
        self.app = app
        self.cell = cell
        self._next_cell = next_cell
        self.ctx = ctx
        # the reply's turn and branch, which key its blocks' saved state
        self.turn = (
            turn if turn is not None else (ctx.turn() if ctx is not None else None)
        )
        self.text = ""
        self.segments: list[dict[str, Any]] = []
        self.views: list[_MarkdownView | BlockView | None] = []
        # what each view stands on in the cell, a blank line before it included
        self.nodes: list[list[Node]] = []

    def feed(self, chunk: str) -> None:
        self.text += chunk
        if "\n" in chunk or not self.segments:
            self.segments = split_message(self.text, final=False)
        else:  # the last segment grew within its last line
            last = self.segments[-1]
            last["text" if last["kind"] == "markdown" else "source"] += chunk
        self._sync(final=False)

    def cut(self) -> str:
        """Takes the block that is being written out again, and returns its text."""
        last = self.segments[-1] if self.segments else {"kind": "", "closed": True}
        if last["kind"] == "markdown":
            whole = last["text"]
            rest = whole[_last_block(whole) :]
        else:
            rest = "" if last["closed"] else last["source"]
        # what a split leaves out of its segments stays where it is
        if not rest.strip() or not self.text.endswith(rest):
            return ""
        self.text = self.text.removesuffix(rest)
        self.close()
        return rest

    def close(self) -> None:
        """The reply is complete: every segment is final."""
        self.segments = split_message(self.text)
        self._sync(final=True)

    @property
    def interactive(self) -> bool:
        """A block of this reply still takes input."""
        return any(isinstance(v, BlockView) and v.interactive for v in self.views)

    def refresh_hints(self, quiet: bool = False) -> None:
        """Redraws the blocks' key hints, which name ctrl+t only inline (``quiet``: a newer
        reply is the one hinted in full screen)."""
        for view in self.views:
            if isinstance(view, BlockView):
                view.quiet = quiet
                view.refresh_hint()

    def freeze(self) -> None:
        with self.app.batch():
            for view in self.views:
                if isinstance(view, BlockView):
                    view.freeze()

    def _sync(self, final: bool) -> None:
        seen: dict[str, int] = {}
        with self.app.batch():
            self._drop_from(len(self.segments))
            for i, segment in enumerate(self.segments):
                done = final or i < len(self.segments) - 1
                kind = _MarkdownView if segment["kind"] == "markdown" else BlockView
                if i < len(self.views) and not isinstance(
                    self.views[i], (kind, type(None))
                ):
                    self._drop_from(i)
                if i == len(self.views):
                    self.views.append(None)
                    self.nodes.append([])
                view: Any = self.views[i]
                if kind is _MarkdownView:
                    shown = segment["text"] if done else _safe_prefix(segment["text"])
                    if view is None and not shown.strip():
                        continue  # nothing visible yet (blank, or held back): no view
                    if view is None:
                        self._freeze_before(i)
                        node = self._place(i, Markdown(streaming=True))
                        view = self.views[i] = _MarkdownView(node)
                    view.update(segment["text"].lstrip("\n"), done)
                else:
                    closed = segment["closed"] or done
                    digest = block_hash(segment["source"])
                    occurrence = seen.get(digest, 0)
                    if closed:
                        seen[digest] = occurrence + 1
                    if view is None:
                        self._freeze_before(i)
                        holder = self._place(i, Stack())
                        view = self.views[i] = BlockView(holder, self.ctx, self.turn)
                    view.update(segment["source"], closed, occurrence)

    def _place(self, index: int, node: Any) -> Node:
        """Adds what a view stands on, one blank line after what is already there."""
        if any(view is not None for view in self.views):
            if (cell := self._next_cell()) is not None:
                self.cell = cell
            else:
                self.nodes[index].append(self.cell.add(Text("")))
        self.nodes[index].append(self.cell.add(node))
        return self.nodes[index][-1]

    def _drop_from(self, index: int) -> None:
        """Takes away the views from ``index`` on: the reply is cut in another way than it
        was before its last chunk."""
        for view, nodes in zip(self.views[index:], self.nodes[index:]):
            if isinstance(view, BlockView):
                view.freeze()
            for node in nodes:
                node.remove()
        del self.views[index:], self.nodes[index:]

    def _freeze_before(self, index: int) -> None:
        """Inline, what precedes a new part of the reply goes to scrollback: its blocks stop
        taking input."""
        if self.ctx is None or not self.ctx.inline():
            return
        for view in self.views[:index]:
            if isinstance(view, BlockView):
                view.freeze()
