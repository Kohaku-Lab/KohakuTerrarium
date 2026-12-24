"""Approvals and questions from every creature: announced, then answered when asked for.

An interactive event (``confirm``, ``ask_text``, ``selection``, a replyable ``card``) never
takes the keys by itself; only ktui's own question at the very first start does. It is
announced by a notice above the input, which keeps the keys and the draft. F2 (or its entry in the board, inline in the active row) opens the announced one
as a dialog at the input; esc or "Later" closes that again with the agent still waiting. alt+j
announces the next one. When an item goes away the keys return to the input and the next one
is only announced. Answers go back to the waiting router as a ``UIReply``; a supersede or the
event's own timeout removes the item. A text typed for a question is there again when it is
opened again, and is shown in the conversation when the question goes without it.
"""

import asyncio
import shutil
import time
import uuid
from typing import TYPE_CHECKING, Any

from kohakutui import Event
from kohakutui.ui import Cell, Node, Text

from kohakuterrarium.builtins.ktui import asked
from kohakuterrarium.builtins.ktui.asked import LATER, OWN_WORDS, SHOW_ALL
from kohakuterrarium.builtins.ktui.pending import Pending, clip_rows
from kohakuterrarium.builtins.ktui.words import many, say
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.questions.model import NO
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell
    from kohakuterrarium.builtins.ktui.view import CreatureView

logger = get_logger(__name__)

# F2 this soon after the announced item changed by itself was meant for the one before
SETTLE_SECONDS = 0.5
NOTICE_ROWS = 5
# of a question its creature goes on without
GOES_ON_ROWS = 2


def away_at(pending: Pending) -> str:
    """The machine of who asks, while that is away; empty when it can be answered."""
    return getattr(pending.router, "away_at", "")


class LocalRouter:
    """Takes the reply to a question ktui itself asks."""

    def __init__(self) -> None:
        self.reply: asyncio.Future = asyncio.get_running_loop().create_future()

    def submit_reply(self, reply: UIReply) -> bool:
        if self.reply.done():
            return False
        self.reply.set_result(reply)
        return True


class Interactions:
    """The queue of pending interactive events, the notice announcing one of them and the
    dialog answering it."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.app = shell.app
        self.items: list[Pending] = []
        # the announced item; the one F2 opens
        self.current: Pending | None = None
        self._changed = 0.0
        self._notice: Node | None = None
        self._clipped = False
        self._open: tuple[Pending, asyncio.Task] | None = None
        self._timers: dict[str, asyncio.TimerHandle] = {}
        # answered here, until it is known which answer counted
        self._sent: dict[str, tuple[Pending, str, dict]] = {}
        self._tasks: set[asyncio.Task] = set()

    @property
    def count(self) -> int:
        return len(self.items)

    @property
    def answerable(self) -> int:
        """How many can be answered now: not those of a machine that is away."""
        return sum(not away_at(p) for p in self.items)

    def find(self, item_id: str) -> Pending | None:
        return next((p for p in self.items if p.id == item_id), None)

    # -- the queue ------------------------------------------------------

    def add(self, event: OutputEvent, router: Any, view: "CreatureView") -> None:
        if not event.id or any(p.id == event.id for p in self.items):
            return
        pending = Pending(event, router, view)
        self._place(pending)
        pending.hold_call(True)
        if event.timeout_s:
            loop = asyncio.get_running_loop()
            self._timers[pending.id] = loop.call_later(
                event.timeout_s, self.supersede, pending.id, say("timed out")
            )
        self.app.bell()
        first = self.current is None or (
            pending.waits and not self.current.waits and self._open is None
        )
        if first:
            self._announce(pending)
        else:
            self.redraw()
        self.shell.refresh()

    def _place(self, pending: Pending) -> None:
        """Those a creature waits with stand before those it goes on without."""
        waiting = sum(p.waits for p in self.items)
        at = waiting if pending.waits else len(self.items)
        self.items.insert(at, pending)

    def goes_on(self, event_id: str) -> None:
        """The creature waits no longer for the answer to a question that stays open."""
        pending = self.find(event_id)
        if pending is None or pending.spec is None:
            return
        pending.spec["wait"] = False
        self.items.remove(pending)
        self._place(pending)
        if self.current is pending and self._open is None:
            self._announce(self.items[0])
        self.redraw()
        self.shell.refresh()

    def hold(
        self,
        view: "CreatureView",
        router: Any,
        questions: list[OutputEvent],
        read_at: float | None = None,
    ) -> None:
        """All that a creature asks with ``ask``, as it was at ``read_at``."""
        ids = {event.id for event in questions}
        for pending in list(self.items):
            over = pending.view is view and pending.spec and pending.id not in ids
            if over and (read_at is None or pending.created < read_at):
                self.supersede(pending.id)
        for event in questions:
            self.add(event, router, view)
            pending = self.find(str(event.id))
            if pending is not None and (since := event.payload.get("asked_at")):
                pending.created = time.monotonic() - max(0.0, time.time() - since)

    async def ask(
        self,
        title: str,
        options: list[dict],
        *,
        about: str = "",
        question_id: str = "",
        opened: bool = False,
    ) -> str | None:
        """A question of ktui's own, waiting its turn like a creature's; the chosen id.

        ``about`` is what its notice says instead of the choices. ``opened`` shows its
        dialog at once.
        """
        router = LocalRouter()
        event = OutputEvent(
            type="selection",
            interactive=True,
            id=question_id or f"ktui:{uuid.uuid4().hex[:8]}",
            payload={"prompt": title, "options": options, "about": about},
        )
        self.add(event, router, self.shell.focused.view)
        if opened:
            self.open(self.find(event.id))
        try:
            reply = await router.reply
        finally:
            pending = self.find(event.id)
            if pending is not None:
                self._drop(pending)
        return reply.values.get("selected")

    def supersede(
        self, event_id: str | None, reason: str = say("answered elsewhere")
    ) -> None:
        self._sent.pop(str(event_id), None)
        pending = self.find(str(event_id))
        if pending is None:
            return
        self._drop(pending)
        pending.view.render("notice", f"{pending.title} · {say(reason)}", "muted", None)
        self._show_unsent(pending)

    def answered(self, event_id: str, action_id: str, values: dict) -> None:
        """A question has its answer; one that was not given here is shown."""
        sent, *given = self._sent.pop(event_id, (None,))
        pending = self.find(event_id)
        shown = pending or sent
        if shown is None or given == [action_id, values]:
            return
        said = say(
            "answered elsewhere: {answer}", answer=shown.answer(action_id, values)
        )
        shown.view.render("notice", f"{shown.title} · {said}", "muted", None)
        if pending is not None:
            self._drop(pending)
            self._show_unsent(pending)

    def left(self, view: "CreatureView") -> None:
        """Lets go what a creature asked that is no longer in the session."""
        for pending in [p for p in self.items if p.view is view]:
            if not isinstance(pending.router, LocalRouter):
                self._drop(pending)
                self._show_unsent(pending, self.shell.focused.view)

    def _show_unsent(
        self, pending: Pending, view: "CreatureView | None" = None
    ) -> None:
        """Writes what was typed for a question that went without it, to be copied."""
        text, pending.typed = pending.typed or "", None
        if text.strip():
            said = say("not sent: {text}", text=text)
            (view or pending.view).render("notice", said, "warning", None)

    def _drop(self, pending: Pending) -> None:
        if pending not in self.items:
            return
        index = self.items.index(pending)
        self.items.remove(pending)
        pending.hold_call(False)
        timer = self._timers.pop(pending.id, None)
        if timer is not None:
            timer.cancel()
        if self._open is not None and self._open[0] is pending:
            self._close_dialog()
        if self.current is pending:
            following = self.items[index:] or self.items
            self._announce(following[0] if following else None)
        else:
            self.redraw()
        self.shell.refresh()

    # -- the notice -----------------------------------------------------

    def _announce(self, pending: Pending | None) -> None:
        self.current = pending
        self._changed = time.monotonic()
        self.redraw()

    def machines_changed(self) -> None:
        """A machine left or is back: what can be answered now is announced first."""
        if self.current is not None and self._open is None and away_at(self.current):
            ready = next((p for p in self.items if not away_at(p)), self.current)
            self._announce(ready)
        else:
            self.redraw()

    def redraw(self) -> None:
        """The notice, fitted to the screen: the question, what it is about, how to answer."""
        if self._notice is not None:
            self._notice.remove()
            self._notice = None
        pending = self.current
        if pending is None or not self.app.running:
            return
        if self.shell.chrome.reads(f"ask:{pending.id}"):
            # the Work page shows all of it
            self._clipped = False
            return
        opened = self._open is not None and self._open[0] is pending
        width, rows = self._room(opened)
        if not (pending.waits or opened):
            rows = min(rows, GOES_ON_ROWS)
        body, hidden = clip_rows(pending.body, width, rows)
        self._clipped = hidden > 0
        lines = [Text(body)] if body else []
        if hidden:
            more = many(hidden, "… {n} more line", "… {n} more lines")
            lines.append(Text(more, tone="muted"))
        lines.append(Text(self._hint(pending, opened), tone="muted"))
        place = say("{at} of {n}", at=self.items.index(pending) + 1, n=self.count)
        spec = Cell(
            role="system",
            icon="!",
            title=pending.title,
            detail=" · ".join(
                p for p in (pending.view.name, place if self.count > 1 else "") if p
            )
            or None,
            tone="attention",
            children=lines,
        )
        self._notice = self.app.live.add(spec, index=0)

    def _hint(self, pending: Pending, opened: bool) -> str:
        machine = away_at(pending)
        if machine:
            said = [say("answer once {machine} is back", machine=machine)]
        else:
            said = [say("answer below") if opened else say("F2 to answer")]
            if not pending.waits:
                said.append(say("it goes on without the answer"))
        if self.count > 1 and not opened:
            said.append(say("alt+j the next one"))
        if not machine and (until := pending.deadline()):
            said.append(say("answer by {time}", time=until))
        return " · ".join(said)

    def _room(self, opened: bool) -> tuple[int, int]:
        """The cells and rows the notice's body may take: what the live region surely shows
        beside the side panels, the question and the hints."""
        columns, lines = shutil.get_terminal_size((100, 30))
        if self.shell.mode == "fullscreen":
            width, rows = (
                columns - self.shell.chrome.beside_chat(columns),
                lines // 3 - 4,
            )
            width -= 4
        else:
            width, rows = columns - 6, lines // 2 - 4
        rows = max(2, rows)
        return max(24, width), rows if opened else min(NOTICE_ROWS, rows)

    # -- answering ------------------------------------------------------

    def open_current(self) -> None:
        """F2: the announced item's dialog."""
        if self._open is not None:
            return
        if self.current is None:
            self.app.notify(say("nothing is waiting for you"), "info")
        elif time.monotonic() - self._changed < SETTLE_SECONDS:
            self.app.notify(say("that one just came up · F2 again opens it"), "info")
        else:
            self.open(self.current)

    def open(self, pending: Pending | None) -> None:
        """Opens ``pending``'s dialog in place of the open one."""
        if pending is None or pending not in self.items:
            return
        if away_at(pending):
            self.app.notify(self._hint(pending, False), "info")
            return
        self._close_dialog()
        self.current = pending
        task = asyncio.create_task(self._ask(pending))
        self._open = (pending, task)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        self.redraw()

    def next(self) -> None:
        """alt+j: announces the item after the current one (an open dialog closes)."""
        if self.current is None:
            self.app.notify(say("nothing is waiting for you"), "info")
            return
        self._close_dialog()
        at = self.items.index(self.current)
        self.current = self.items[(at + 1) % len(self.items)]
        self.redraw()

    def close(self) -> None:
        """Leaves every item unanswered and takes the dialog and the notice away."""
        self._close_dialog()
        for timer in self._timers.values():
            timer.cancel()
        self._timers.clear()
        self.items.clear()
        self.current = None
        self.redraw()

    def _close_dialog(self) -> None:
        if self._open is not None:
            _, task = self._open
            self._open = None
            task.cancel()

    async def _ask(self, pending: Pending) -> None:
        answer: Any = SHOW_ALL
        spec = pending.spec or {}
        more = any(map(spec.get, ("show", "ran", "undo")))
        # a question with nothing to pick and nothing more to read is answered at once
        pending.in_words = asked.only_words(spec) and not (more or self._clipped)

        def typed(event: Event) -> None:
            if "draft" in (event.value or {}):
                pending.typed = str(event.value["draft"])

        def opened(node: Node) -> None:
            self.app.on("change", node)(typed)

        try:
            while answer in (SHOW_ALL, OWN_WORDS):
                shown = pending.dialog(self._clipped or more)
                answer = await self.shell.dialog(shown, on_open=opened)
                if answer == SHOW_ALL:
                    if self.shell.mode == "fullscreen":
                        # read there, answered from there
                        self.shell.chrome.choose(f"ask:{pending.id}")
                        answer = LATER
                    elif pending.spec is not None:
                        await self._show_parts(pending, pending.spec)
                    else:
                        self._show_all(pending)
                elif answer == OWN_WORDS:
                    pending.in_words = True
        finally:
            self.app.off(typed)
            if self._open is not None and self._open[1] is asyncio.current_task():
                self._open = None
        if pending not in self.items:
            return
        if away_at(pending) and answer not in (None, LATER):
            self.app.notify(self._hint(pending, False), "warning")
            if pending.in_words or (
                pending.event.type == "ask_text" and pending.spec is None
            ):
                pending.typed = str(answer)
            answer = LATER
        if answer is None or answer == LATER:
            self.redraw()
            return
        if pending.spec is not None:
            self._answer_asked(pending, str(answer))
            return

        match pending.event.type:
            case "ask_text":
                pending.typed = str(answer)
                self._reply(pending, "submit", {"text": pending.typed})
            case "selection":
                # like the web and kt-cli: a list for multi-select, one id otherwise
                selected = (
                    [str(a) for a in answer]
                    if isinstance(answer, list)
                    else str(answer)
                )
                self._reply(pending, "submit", {"selected": selected})
            case _:
                self._reply(pending, str(answer), {"action_id": str(answer)})

    def _answer_asked(self, pending: Pending, answer: str) -> None:
        if pending.in_words:
            pending.typed = answer
            self._reply(pending, "submit", {"text": answer})
            return
        action_id, values = asked.reply_of(answer)
        self._reply(pending, action_id, values)
        if action_id == NO and not pending.waits:
            text = f"{pending.title} · {pending.answer(action_id, values)}"
            pending.view.render("notice", text, "muted", None)

    async def _show_parts(self, pending: Pending, spec: dict[str, Any]) -> None:
        """Writes the question with its files into the conversation on screen."""
        parts = await asked.whole(spec, pending.view, self.shell)
        self.shell.chrome.to_chat()
        self.shell.focused.view.render("parts_notice", pending.title, parts)

    def _show_all(self, pending: Pending) -> None:
        """Writes the whole question into the conversation on screen."""
        body = pending.body
        if pending.event.type != "card":
            fence = "```"
            while fence in body:
                fence += "`"
            body = f"{fence}\n{body}\n{fence}"
        self.shell.chrome.to_chat()
        view = self.shell.focused.view
        view.render("markdown_notice", pending.title, body, False)

    def _reply(self, pending: Pending, action_id: str, values: dict) -> None:
        self._drop(pending)
        router = pending.router
        if router is None:
            logger.warning("ktui reply without a router", event_id=pending.id)
            return
        reply = UIReply(event_id=pending.id, action_id=action_id, values=values)
        if not isinstance(router, LocalRouter):
            self._sent[pending.id] = (pending, action_id, values)
        try:
            submit = getattr(router, "submit_reply_with_status", None)
            if callable(submit):
                accepted, status = submit(reply)
            else:
                accepted, status = bool(router.submit_reply(reply)), "unknown"
            if not accepted:
                self._sent.pop(pending.id, None)
                self.app.notify(
                    say(
                        "{title} · too late ({status})",
                        title=pending.title,
                        status=status,
                    ),
                    "warning",
                )
                self._show_unsent(pending)
        except Exception as exc:
            logger.warning(
                "ktui reply failed", event_id=pending.id, error=str(exc), exc_info=True
            )
            self._show_unsent(pending)
