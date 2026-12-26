"""One inline ``<ui>`` block: validated, drawn, interactive while live, then frozen (D26).

A block is drawn in a light frame, and drawn anew when its state changes (``Node.draw``, so a
control keeps the keys and its caret); the frame's colour and note say whether it takes keys.
It takes input once it is closed and until it freezes: controls write its state (re-evaluating
``let`` values and redrawing), buttons send a message or set state. State is restored from and saved to the
agent's ``InlineUiStates`` (``inline_ui_state`` events), keyed by the reply's turn and branch
and the block id (source hash + occurrence), as the web client does.

Inline, the newest interactive block stays live at the bottom; it freezes (drawn
with its final values, static) when more of its reply or the next transcript entry comes, and
every block freezes when the view switches to inline. In full screen nothing freezes on a new
turn.
"""

import asyncio
import itertools
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from kohakutui import Event
from kohakutui.ui import Component, Frame, Node, Stack, Text

from kohakuterrarium.builtins.kt_ui.inline_state import block_hash
from kohakuterrarium.builtins.kt_ui.markup import convert_block
from kohakuterrarium.builtins.kt_ui.salvage import drawable
from kohakuterrarium.builtins.kt_ui.spec import ValidatedSpec, build_scope
from kohakuterrarium.modules.output.widgets.service import WidgetMessage
from kohakuterrarium.terminal.ktui.ui.components import mount
from kohakuterrarium.terminal.ktui.ui.mount import REPEATED, Box
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# tells the controls of one block from those of the others
_NUMBERS = itertools.count(1)
SAVE_DELAY = 0.4
# a second press this soon after the one that sent something is the same press
DOUBLED = 1.0
HINT_INLINE = "tab to use · ctrl+t full screen"
HINT_FULL = "tab or a click to use"
HINT_OLDER = "ctrl+↑ to use"
HINT_INSIDE = "esc leaves"
BUILDING = "… building UI …"
# a block of only these, without a title, stands in the text as it is, without a frame
BARE = frozenset(
    {
        "badge",
        "callout",
        "chart",
        "compare",
        "gallery",
        "kv",
        "progress",
        "stat",
        "steps",
        "timeline",
    }
)


def _places(node: Any, place: str = "0") -> dict[int, str]:
    """id → where each node of a spec stands in it, the same for the next version of it."""
    if not isinstance(node, dict):
        return {}
    places = {id(node): place}
    children = [*(node.get("children") or []), node.get("child")]
    for index, child in enumerate(children):
        places.update(_places(child, f"{place}.{index}"))
    return places


@dataclass(frozen=True)
class Control:
    """Something in a block that takes keys. ``keys``: what kind it is to the key line (the
    names in ``keys.table.BLOCK``); ``acts``: event kind → what it does."""

    block: "BlockView"
    keys: str
    acts: dict[str, Callable[[Any], None]]


class UiHost:
    """The controls of every block (one host per shell): their events, and which has the
    keys."""

    def __init__(self) -> None:
        # by the ``key`` each is drawn with
        self.controls: dict[tuple, Control] = {}
        # the control that has the keys, None: something else
        self._at: tuple | None = None
        # open widgets of tools: tab reaches them before the blocks of the transcript
        self._front: list["BlockView"] = []

    def register(self, key: tuple, control: Control) -> None:
        self.controls[key] = control

    def drop(self, keys: list[tuple]) -> None:
        for key in keys:
            self.controls.pop(key, None)

    def handle(self, ev: Event) -> bool:
        control = self.controls.get(ev.data.get("key"))
        if control is None or ev.kind not in ("change", "select", "submit"):
            return False
        act = control.acts.get(ev.kind)
        if act is not None:
            act(ev.value)
        return True

    # -- the keys -----------------------------------------------------------------------

    @property
    def inside(self) -> str:
        """The kind of the control that has the keys, empty when no block has them."""
        control = self.controls.get(self._at)
        return control.keys if control is not None else ""

    def has_keys(self, block: "BlockView") -> bool:
        control = self.controls.get(self._at)
        return control is not None and control.block is block

    def keys_at(self, key: tuple | None) -> None:
        """The node drawn with ``key`` has the keys now."""
        before = self.controls.get(self._at)
        self._at = key
        after = self.controls.get(key)
        for block in {c.block for c in (before, after) if c is not None}:
            block.refresh_hint()

    def in_front(self, block: "BlockView", shown: bool) -> None:
        """``block`` is a tool's widget that opens, or closes."""
        self._front = [b for b in self._front if b is not block]
        if shown:
            self._front.append(block)
        for other in {c.block for c in self.controls.values()}:
            other.refresh_hint()

    def is_behind(self, block: "BlockView") -> bool:
        """Whether tab reaches a tool's widget before ``block``."""
        return block not in self._front and any(b.interactive for b in self._front)


@dataclass
class UiContext:
    """What a creature's blocks need from the shell."""

    host: UiHost
    send: Callable[[str], None]
    inline: Callable[[], bool]
    turn: Callable[[], tuple[int, int] | None]
    states: Any = None  # the agent's InlineUiStates, when it has one
    copy: Callable[[str], None] | None = None
    # opens a URL in the browser
    open: Callable[[str], Any] | None = None
    # this session's page in a browser, None when no server runs it
    web: Callable[[], str | None] | None = None
    # gives the keys back to the input box
    leave: Callable[[], None] | None = None


class BlockUi:
    """What the handlers of ``components`` use to read and write one block."""

    def __init__(self, block: "BlockView"):
        self.block = block
        self.live = block.live
        # complete, and it takes no input any more
        self.over = block.closed and not block.live
        # a tool's widget: buttons send named widget messages, not user messages
        self.widget = block.link is not None
        self.line = block.line
        ctx = block.ctx
        # where a browser shows this session, when a server runs it
        self.web = ctx.web() if ctx is not None and ctx.web is not None else None

    # -- the block's state --------------------------------------------------------------

    def value(self, name: Any) -> Any:
        return self.block.state.get(name) if isinstance(name, str) else None

    def bind(self, spec: Component, place: str, name: str, keys: str) -> None:
        def write(value: Any) -> None:
            self.block.set_state({name: value})

        self.on_change(spec, place, write, keys)

    def set_state(self, changes: dict[str, Any]) -> None:
        self.block.set_state(changes)

    # -- what the reader did, which is not state: the open tab, a sorted column -----------

    def key(self, node: dict, scope: dict[str, Any]) -> str:
        """The place of ``node`` in the block, each time it is repeated apart: its name in
        ``remember`` and for what is used in it."""
        place = self.block.places.get(id(node), "")
        return f"{node.get('type')}:{place}:{scope.get(REPEATED, ())}"

    def remembered(self, key: str, default: Any) -> Any:
        return self.block.view_state.get(key, default)

    def remember(self, key: str, value: Any, draw: bool = False) -> None:
        self.block.view_state[key] = value
        if draw:
            self.block.draw()

    def settle(self, note: str) -> None:
        """Says in the block's title line how it ended, once nothing in it takes keys."""
        self.block.settled = note

    # -- events -------------------------------------------------------------------------

    def on_change(
        self, spec: Component, place: str, act: Callable[[Any], None], keys: str
    ) -> None:
        """``submit`` is enter in a text field, which goes on to the next control."""
        go_on = {"submit": lambda _: self.block.next_after(spec.key)}
        self.block.listen(spec, place, keys, {"change": act, **go_on})

    def on_select(
        self,
        spec: Component,
        place: str,
        act: Callable[[Any], None],
        keys: str = "button",
    ) -> None:
        self.block.listen(spec, place, keys, {"select": act})

    def takes_keys(self, spec: Component, place: str, keys: str) -> None:
        """``spec`` is used with the keys, with nothing to be told about it."""
        self.block.listen(spec, place, keys, {})

    # -- the world outside --------------------------------------------------------------

    def doubled(self) -> bool:
        return self.block.doubled()

    def send(self, text: str) -> bool:
        return self.block.send(text)

    def message(self, name: str, data: dict[str, Any]) -> bool:
        return self.block.message(name, data)

    def copy(self, text: str) -> None:
        ctx = self.block.ctx
        if ctx is not None and ctx.copy is not None:
            ctx.copy(text)

    def opens(self, url: str) -> bool:
        """Whether ``open`` can open ``url``."""
        ctx = self.block.ctx
        return (
            ctx is not None
            and ctx.open is not None
            and url.lower().startswith(("http://", "https://"))
        )

    def open(self, url: str) -> None:
        if self.opens(url):
            self.block.ctx.open(url)


@dataclass
class WidgetLink:
    """A tool's kt.ui widget: where its messages and state go."""

    widget_id: str
    service: Any
    interactive: bool = True
    source: Any = None  # our output: the service does not echo our own state back to us


class BlockView:
    """One ``<ui>`` segment of a reply, or (with ``link``) a widget a tool opened."""

    def __init__(
        self,
        holder: Node,
        ctx: UiContext | None,
        turn: tuple[int, int] | None,
        link: WidgetLink | None = None,
        title: str | None = None,
    ):
        self.holder = holder
        self.ctx = ctx
        # tab reaches a newer block first (full screen)
        self.quiet = False
        self.turn = turn
        self.link = link
        self._number = next(_NUMBERS)
        # it has a line above and beside it
        self._framed = False
        # a tool's title for its widget, in place of the spec's own
        self.title = title
        self.source = ""
        self.closed = False
        self.lines = -1
        self.validated: ValidatedSpec | None = None
        self.state: dict[str, Any] = {}
        self.view_state: dict[str, Any] = {}
        self.places: dict[int, str] = {}
        self.settled = ""
        self._shown: dict[str, Any] = {}
        self.block_id: str | None = None
        self.frozen = False
        self.live = False
        # when it last sent something
        self.sent_at = float("-inf")
        self._listening: list[tuple] = []
        self._save: asyncio.TimerHandle | None = None

    # -- streaming --------------------------------------------------------------------------

    def update(self, source: str, closed: bool, occurrence: int) -> None:
        if source == self.source and closed == self.closed:
            return
        self.source, self.closed = source, closed
        lines = source.count("\n")
        if not closed and lines == self.lines:
            return  # redraw once per completed line while streaming
        self.lines = lines
        spec = convert_block(source, streaming=not closed)
        self.validated = drawable(spec)
        if self.validated is None:
            # one that is too large to draw is shown as it was written
            written = source if "root" in spec else ""
            self._draw_text(written if closed else say(BUILDING), "muted")
            return
        self.places = _places(self.validated.spec.get("root"))
        self.state = dict(self.validated.spec.get("state") or {})
        if closed:
            self.block_id = f"{block_hash(source)}.{occurrence}"
            self.state.update(self._restored())
        self.draw()

    def show(self, validated: ValidatedSpec, state: dict[str, Any]) -> None:
        """A widget's spec (already validated) with its state."""
        self.validated, self.closed = validated, True
        self.places = _places(validated.spec.get("root"))
        self.state = {**(validated.spec.get("state") or {}), **state}
        self.draw()

    def merge_state(self, state: dict[str, Any]) -> None:
        """State set elsewhere (the tool, another client)."""
        self.state.update(state)
        self.draw()

    # -- drawing ----------------------------------------------------------------------------

    def draw(self) -> None:
        if self.validated is None:
            return
        self._drop_listeners()
        self.settled = ""
        self.live = self.closed and not self.frozen and self.ctx is not None
        if self.link is not None and not self.link.interactive and not self.line:
            self.live = False
        root = self.validated.spec.get("root")
        scope = build_scope(self.validated, self.state)
        self._framed = not self._bare(root)
        inner = Box(Stack(), BlockUi(self))
        if self._framed:
            title = self.title or self.validated.spec.get("title")
            inner.spec = Frame(title=str(title) if title else None, align_labels=True)
        mount(inner, root, scope)
        if not self.closed:
            inner.add(Text(say(BUILDING), tone="muted", italic=True))
        if self._framed:
            # what is in it says whether it takes keys
            self._shown = self._look()
            inner.spec = replace(inner.spec, **self._shown)
        self.holder.draw(inner.spec)

    @property
    def line(self) -> bool:
        """One small, muted line beside the conversation (the ``line`` layout)."""
        return self.validated is not None and self.validated.layout == "line"

    def _bare(self, root: dict) -> bool:
        if self.line:
            return True
        if self.link is not None or self.validated.spec.get("title"):
            return False
        parts = root.get("children") if root.get("type") == "stack" else [root]
        return bool(parts) and all(part.get("type") in BARE for part in parts)

    def _draw_text(self, text: str, tone: str) -> None:
        self._drop_listeners()
        self._framed = False
        self.holder.draw(Text(text, tone=tone, italic=tone == "muted"))

    def _look(self) -> dict[str, Any]:
        """The frame says whether something in it takes keys, and how they get there."""
        if not self.interactive:
            note = say(self.settled) if self.settled else None
            return {"tone": "border", "note": note, "note_tone": "muted"}
        # full screen keeps older blocks usable, as the web does
        if self.ctx.host.has_keys(self):
            note = HINT_INSIDE
        elif self.ctx.inline():
            note = HINT_INLINE
        else:
            older = self.quiet or self.ctx.host.is_behind(self)
            note = HINT_OLDER if older else HINT_FULL
        return {"tone": "accent", "note": say(note), "note_tone": "accent"}

    def refresh_hint(self) -> None:
        """The keys went into the block or out of it."""
        if self._framed and self._look() != self._shown:
            self.draw()

    @property
    def interactive(self) -> bool:
        return self.live and bool(self._listening)

    def freeze(self) -> None:
        """Static from now on, drawn with the final values."""
        if self.frozen:
            return
        self.frozen = True
        self.draw()

    # -- input ------------------------------------------------------------------------------

    def listen(
        self,
        spec: Component,
        place: str,
        keys: str,
        acts: dict[str, Callable[[Any], None]],
    ) -> None:
        """``spec`` can be used; it gets the key it is found by when it is drawn again."""
        if self.ctx is None:
            return
        name = (self._number, place, spec.kind)
        before = sum(key[:3] == name for key in self._listening)
        spec.key = (*name, before)
        self.ctx.host.register(spec.key, Control(self, keys, acts))
        self._listening.append(spec.key)

    def next_after(self, key: tuple) -> None:
        """Gives the keys to the control drawn after ``key``, when there is one."""
        after = self._listening[self._listening.index(key) + 1 :]
        node = self.holder.app.node(after[0]) if after else None
        if node is not None:
            node.focus()

    def _drop_listeners(self) -> None:
        if self.ctx is not None:
            self.ctx.host.drop(self._listening)
        self._listening = []

    def set_state(self, changes: dict[str, Any]) -> None:
        if not self.live:
            return
        self.state.update(changes)
        self.draw()
        self._schedule_save()

    def doubled(self) -> bool:
        """Whether a press now comes right after one that sent something."""
        return time.monotonic() - self.sent_at < DOUBLED

    def send(self, text: str) -> bool:
        """Says ``text`` as the user and gives the keys back to the input."""
        if not (self.live and text.strip()):
            return False
        self.sent_at = time.monotonic()
        self.ctx.send(text)
        if self.ctx.leave is not None:
            self.ctx.leave()
        return True

    def message(self, name: str, data: dict[str, Any]) -> bool:
        if not (self.live and self.link is not None):
            return False
        msg = WidgetMessage(self.link.widget_id, name, data, origin="renderer")
        try:
            status = self.link.service.submit_message(msg)
        except RuntimeError as exc:
            logger.warning("kt.ui widget message not sent", error=str(exc))
            return False
        self.sent_at = time.monotonic()
        logger.debug("kt.ui widget message", widget=self.link.widget_id, status=status)
        return True

    # -- persistence ------------------------------------------------------------------------

    def _restored(self) -> dict[str, Any]:
        states = self.ctx.states if self.ctx is not None else None
        if states is None or self.turn is None or self.block_id is None:
            return {}
        try:
            stored = states.get(self.turn[0], self.turn[1], self.block_id) or {}
        except Exception as exc:  # restoring is a nicety, never a failure
            logger.debug("inline ui state restore failed", error=str(exc))
            return {}
        declared = self.validated.spec.get("state") or {}
        return {k: v for k, v in stored.items() if k in declared}

    def _schedule_save(self) -> None:
        if self.link is not None:  # a widget's state lives in the widget service
            try:
                self.link.service.submit_state(
                    self.link.widget_id, dict(self.state), source=self.link.source
                )
            except RuntimeError as exc:
                logger.warning("kt.ui widget state not saved", error=str(exc))
            return
        states = self.ctx.states if self.ctx is not None else None
        if states is None or self.turn is None or self.block_id is None:
            return
        if self._save is not None:
            self._save.cancel()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            self._save_now()
            return
        self._save = loop.call_later(SAVE_DELAY, self._save_now)

    def _save_now(self) -> None:
        self._save = None
        declared = self.validated.spec.get("state") or {} if self.validated else {}
        state = {k: v for k, v in self.state.items() if k in declared}
        try:
            result = self.ctx.states.submit(
                self.turn[0], self.turn[1], self.block_id, state
            )
        except Exception as exc:
            logger.debug("inline ui state save failed", error=str(exc))
            return
        if result != "accepted":
            logger.debug(
                "inline ui state not saved", result=result, block=self.block_id
            )


__all__ = ["BlockUi", "BlockView", "Control", "UiContext", "UiHost", "WidgetLink"]
