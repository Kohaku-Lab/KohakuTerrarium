"""Approvals and questions from every creature: announced, then answered when asked for.

An interactive event (``confirm``, ``ask_text``, ``selection``, a replyable ``card``) is
announced by a notice above the input, which keeps the keys and the draft. F2 (or its entry in
the board, inline in the active row; or enter in an empty input) opens the announced one as a
dialog at the input; one that only just came up takes no key for a moment. Esc or "Later"
closes the dialog again with the agent still waiting. alt+j announces the next one.

After an answer the oldest one that waits opens by itself, unless a message is begun in the
input; for a moment it takes no key. So does one that arrives shortly after the answer, unless
something was pressed since. Nothing else takes the keys by itself but ktui's own
question at the very first start: when an item goes without an answer from here, the keys
return to the input and the next one is only announced.

Answers go back to the waiting router as a ``UIReply``; a supersede or the event's own timeout
removes the item. A text typed for a question is there again when it is opened again, and is
shown in the conversation when the question goes without it.
"""

import asyncio
import time
import uuid
from collections.abc import Collection
from typing import TYPE_CHECKING, Any

from kohakutui import Event
from kohakutui.ui import Cell, Component, Node, Picker, Prompt, Text

from kohakuterrarium.builtins.plugins.permgate import asking
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.questions.model import NO
from kohakuterrarium.terminal.ktui.asked import card as asked
from kohakuterrarium.terminal.ktui.asked.card import (
    LATER,
    OWN_WORDS,
    LEAVE_OUT,
    REMARK,
    REPLACED,
    SHOW_ALL,
    Former,
)
from kohakuterrarium.terminal.ktui.asked.fitting import Fitting
from kohakuterrarium.terminal.ktui.asked.pending import Pending
from kohakuterrarium.terminal.ktui.view.calls.change import drawn
from kohakuterrarium.terminal.ktui.view.signs import ASKS
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell
    from kohakuterrarium.terminal.ktui.view.view import CreatureView

logger = get_logger(__name__)

# F2 this soon after the announced item changed by itself may be meant for the one before
SETTLE_SECONDS = 0.5
# a key this soon after a question opened that nobody saw coming is not for it
UNSEEN_SECONDS = 0.3
# a question that arrives this soon after an answer follows it like one that waited
FOLLOWS_SECONDS = 2.0
# enter that follows another one this soon is held down or pressed twice
AGAIN_SECONDS = 0.8


def away_at(pending: Pending) -> str:
    """The machine of who asks, while that is away and gets the answer later; else empty."""
    return getattr(pending.router, "away_at", "")


def after(pending: Pending) -> str:
    """What the user is told of the time after the answer: that its machine gets it later,
    or where the rest is done; else empty."""
    if machine := away_at(pending):
        return say("{machine} gets the answer once it is back", machine=machine)
    return getattr(pending.router, "then", "")


def machine_of(pending: Pending) -> str:
    """The machine of who asks, when that is not the server's own; else empty."""
    return getattr(pending.router, "machine", "")


def _outsider(pending: Pending) -> str:
    """The name of who asks when they are not in the session on screen, else empty."""
    outside = getattr(pending.view, "is_outside", False)
    return pending.view.name if outside else ""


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
        self.fitting = Fitting(shell)
        self.items: list[Pending] = []
        # the one ktui came to this session for: it opens by itself
        self.wanted = ""
        # the announced item; the one F2 opens
        self.current: Pending | None = None
        self._changed = 0.0
        # the keys the notice names
        self._told_keys = ""
        # when enter was last pressed in the input
        self._entered = 0.0
        self._notice: Node | None = None
        # what shows what the announced one is about: in the notice, or on the Work page
        self._told: Node | None = None
        self._clipped = False
        self._open: tuple[Pending, asyncio.Task] | None = None
        # its dialog as it is drawn, what of that follows the terminal and the queue (None: it
        # is another dialog on the way to the answer), and whether it takes the keys
        self._dialog: Node | None = None
        self._form: dict[str, Any] | None = None
        self._plain: str | None = None
        self._takes_keys = False
        # the one that opened by itself after an answer
        self._followed: Pending | None = None
        # when the last answer was given here, None once something was pressed after it, and
        # whether the Work page showed what it answered
        self._answered_at: float | None = None
        self._on_page = False
        # how many were answered here since the queue was empty
        self._answered = 0
        self._timers: dict[str, asyncio.TimerHandle] = {}
        # answered here, until it is known which answer counted
        self._sent: dict[str, tuple[Pending, str, dict]] = {}
        # the newest version seen of each question of ``ask``, by the id of the question
        self._newest: dict[str, Former] = {}
        self._tasks: set[asyncio.Task] = set()

    @property
    def count(self) -> int:
        return len(self.items)

    @property
    def _standing(self) -> int:
        """How many a creature stands still for."""
        return sum(p.waits for p in self.items)

    def find(self, item_id: str) -> Pending | None:
        return next((p for p in self.items if p.id == item_id), None)

    def sent(self, event_id: str) -> bool:
        """Whether it was answered here and nothing was heard of that yet."""
        return event_id in self._sent

    # -- the queue ------------------------------------------------------

    def add(self, event: OutputEvent, router: Any, view: "CreatureView") -> None:
        if not event.id or any(p.id == event.id for p in self.items):
            return
        pending = Pending(event, router, view)
        if self.sent(event.id) and away_at(pending):
            return
        if since := (event.payload or {}).get("asked_at"):
            pending.created -= max(0.0, time.time() - since)
        if pending.spec is not None:
            self._follow_up(pending, pending.spec)
        self._queue(pending)
        if event.timeout_s:
            loop = asyncio.get_running_loop()
            self._timers[pending.id] = loop.call_later(
                event.timeout_s, self.supersede, pending.id, say("timed out")
            )
        if not isinstance(router, LocalRouter):
            self.shell.attention.asked(pending.title)
        first = self.current is None or (
            pending.waits and not self.current.waits and self._open is None
        )
        # The question, its call and the live row are never seen without each other.
        with self.app.batch():
            pending.hold_call(True)
            if first:
                self._announce(pending)
            else:
                self.redraw()
            self.shell.refresh()
        if pending.id == self.wanted:
            self.wanted = ""
            self.shell.spawn(self._open_first(pending))
            return
        at = self._answered_at
        if at is None or isinstance(router, LocalRouter) or self._open is not None:
            return
        if not pending.waits:
            return
        if time.monotonic() - at < FOLLOWS_SECONDS:
            self._go_on()

    async def _open_first(self, pending: Pending) -> None:
        await self.shell.mounted.wait()
        self.open(pending)

    def _follow_up(self, pending: Pending, spec: dict[str, Any]) -> None:
        """Remembers the version, and which one it takes the place of."""
        question, former = str(spec["question_id"]), None
        known = self._newest.get(question)
        if known is not None and known.spec.get("number") != spec.get("number"):
            former = known
        self._newest[question] = Former(spec)
        pending.former = former

    def pressed(self) -> None:
        """The user does something else: what arrives from now on is only announced."""
        self._answered_at = None

    def _queue(self, pending: Pending) -> None:
        """Those a creature waits with stand before those it goes on without."""
        at = self._standing if pending.waits else len(self.items)
        self.items.insert(at, pending)

    def goes_on(self, event_id: str) -> None:
        """The creature waits no longer for the answer to a question that stays open."""
        pending = self.find(event_id)
        if pending is None or pending.spec is None:
            return
        pending.spec["wait"] = False
        self.items.remove(pending)
        self._queue(pending)
        if self.current is pending and self._open is None:
            self._announce(self.items[0])
        self.redraw()
        self.shell.refresh()

    def remarked(self, event_id: str, said: list[dict[str, str]]) -> None:
        """A manager said something to a question, which stays open."""
        pending = self.find(event_id)
        if pending is not None and pending.spec is not None:
            pending.spec["said"] = said
            self.redraw()
            self.shell.refresh()

    def hold(
        self,
        view: "CreatureView",
        router: Any,
        questions: list[OutputEvent],
        read_at: float | None = None,
    ) -> None:
        """All that a creature asks with ``ask``, as it was at ``read_at``; one whose
        machine is away goes on asking what it asked."""
        ids = {event.id for event in questions}
        asks = {event.payload["question_id"] for event in questions}
        for pending in list(self.items):
            over = pending.view is view and pending.spec and pending.id not in ids
            over = over and not away_at(pending)
            if over and (read_at is None or pending.created < read_at):
                newer = pending.spec["question_id"] in asks
                self.supersede(pending.id, *([REPLACED] if newer else []))
        for event in questions:
            self.add(event, router, view)

    def answered_already(
        self, view: "CreatureView", event_ids: Collection[str]
    ) -> None:
        """The server holds answers to these for the machine of their creature."""
        for pending in [p for p in self.items if p.view is view and p.id in event_ids]:
            self.supersede(pending.id)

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

    def answered(
        self, event_id: str, action_id: str, values: dict, own: bool = False
    ) -> None:
        """A question has its answer; one that was given elsewhere is shown. ``own``: it
        was typed here as a message."""
        sent, *given = self._sent.pop(event_id, (None,))
        pending = self.find(event_id)
        if pending is not None and values.get(asking.LET_THROUGH):
            # an answer given here may settle the one after it too
            following = self._open if pending is self._followed else None
            self._drop(pending)
            if following is not None:
                # once its dialog is closed
                following[1].add_done_callback(lambda _: self._go_on())
            return
        shown = pending or sent
        if shown is None or given == [action_id, values]:
            return
        said = shown.answer(action_id, values)
        if not own and not shown.view.unqueue_text(str(values.get("text") or "")):
            said = say("answered elsewhere: {answer}", answer=said)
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
        text = asked.unsent({"text": pending.typed, "remarks": pending.remarks})
        pending.typed, pending.remarks = None, []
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
        if not self._standing:
            self._answered = 0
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

    def redraw(self) -> None:
        """The notice, fitted to the screen, and the open dialog with it, in one frame."""
        with self.app.batch():
            if self._notice is not None:
                self._notice.remove()
            self._notice = self._told = None
            if self.current is not None and self.app.running:
                self._draw_notice(self.current)
                self._reshape()

    def _draw_notice(self, pending: Pending) -> None:
        """The question, what it is about, how to answer."""
        item = f"ask:{pending.id}"
        if self.shell.chrome.reads(item):
            # the Work page shows all of it
            self._clipped = False
            self._told = self.shell.chrome.told(item)
            return
        opened = self._open is not None and self._open[0] is pending
        if opened and self.fitting.alone:
            self._clipped = not self.fitting.says_all(pending)
            return
        told = self.fitting.told(pending, opened)
        self._clipped = not told.is_whole
        beside = [self._who(pending), self._place(pending)]
        more = told.hidden and many(told.hidden, "… {n} more line", "… {n} more lines")
        answering = opened and self._takes_keys
        keys = say("answer below") if answering else say(self._keys())
        hints = self._hints(pending)
        below: list[str] = []
        if self.fitting.is_short:
            notes = [*beside, *hints, more or ""]
            beside = self.fitting.beside(pending, notes, "" if answering else keys)
        else:
            below = [more or "", " · ".join([keys, *hints])]
        self._told_keys = self._keys()
        spec = Cell(
            role="system",
            icon=ASKS,
            title=pending.title,
            detail=" · ".join(filter(None, beside)) or None,
            tone="attention",
        )
        self._notice = self._told = self.app.live.add(spec, index=0)
        # what it is about is a node of its own, which the dialog names
        rest = 0 if pending.runs_on else pending.rest
        if told.lines[:rest]:
            self._notice.add(drawn(told.lines[:rest]))
        about = told.lines[rest:]
        shows = self._notice.add(drawn(about)) if about else None
        if pending.gist[0]:
            self._told = shows
        for note in filter(None, below):
            self._notice.add(Text(note, tone="muted"))

    def _who(self, pending: Pending) -> str:
        """Who asks, where that can be more than one, and on which other machine."""
        name = pending.view.name if self.shell.multi else _outsider(pending)
        return " · ".join(filter(None, (name, machine_of(pending))))

    def _place(self, pending: Pending) -> str:
        """Such as "2 of 3" among those answered since the queue was empty and those that
        a creature stands still for."""
        whole = self._answered + self._standing
        if not pending.waits or whole < 2:
            return ""
        at = self._answered + self.items.index(pending) + 1
        return say("{at} of {n}", at=at, n=whole)

    def _head(self, pending: Pending) -> str:
        """What is asked, by whom, and which one of how many it is."""
        return pending.head(self._who(pending), self._place(pending))

    def _shaped(self, pending: Pending, spec: Component) -> Component:
        """The dialog ``spec`` as there is room for it now."""
        self._plain = getattr(spec, "placeholder", None)
        head = self._head(pending)
        self._form = self.fitting.form(
            pending, spec.kind, head, self._plain, self._told
        )
        for name, value in self._form.items():
            setattr(spec, name, value)
        return spec

    def _reshape(self) -> None:
        """The open dialog follows the size of the terminal and the queue; what is chosen and
        typed in it stays."""
        if self._dialog is None or self._open is None or self._form is None:
            return
        pending, kind = self._open[0], self._dialog.kind
        head, told = self._head(pending), self._told
        form = self.fitting.form(pending, kind, head, self._plain, told)
        changed = {k: v for k, v in form.items() if v != self._form.get(k)}
        if changed:
            self._form = form
            self._dialog.update(**changed)

    def _hints(self, pending: Pending) -> list[str]:
        """What there is to know of the answer besides how to give it."""
        opened = self._open is not None and self._open[0] is pending
        said = []
        if then := after(pending):
            said.append(then)
        elif not pending.waits:
            said.append(say("it goes on without the answer"))
        if self.count > 1 and not (opened and self._takes_keys):
            said.append(say("alt+j the next one"))
        if until := pending.deadline():
            said.append(say("answer by {time}", time=until))
        return said

    def _keys(self) -> str:
        """Which keys open it; enter sends what is written."""
        drafted = self.shell.composing.has_draft
        return "F2 to answer" if drafted else "enter or F2 to answer"

    def follow_draft(self) -> None:
        """The input got its first letter or lost its last one."""
        if self._notice is not None and self._told_keys != self._keys():
            self.redraw()

    # -- answering ------------------------------------------------------

    def open_current(self, focus: Any = None) -> None:
        """F2: the announced item's dialog; with none here, a drive that stopped, what a
        restart cut off or what waits in other sessions. ``focus``: the id of the control
        that had the keys."""
        if self._open is not None:
            if focus and self._dialog is not None and focus != self._dialog.id:
                self._open_again()
            return
        elsewhere = self.shell.elsewhere
        if self.current is None and (elsewhere.items or elsewhere.here):
            self.shell.spawn(elsewhere.choose())
        elif self.current is None:
            self.app.notify(say("nothing is waiting for you"), "info")
        else:
            fresh = time.monotonic() - self._changed < SETTLE_SECONDS
            self.open(self.current, UNSEEN_SECONDS if fresh else 0.0)

    def enter_pressed(self, sent: bool = False) -> None:
        """Enter in the input: in an empty one it opens what waits, unless it repeats the one
        that ``sent`` a message."""
        now = time.monotonic()
        again, self._entered = now - self._entered < AGAIN_SECONDS, now
        if sent or again or self.current is None:
            return
        if self._open is not None:
            self._open_again()
        elif not self.shell.dialogs:
            self.open_current()

    def _open_again(self) -> None:
        """A key came from below the open dialog: it was put off just before. It opens
        anew once that is through."""
        pending, task = self._open

        def put_off(_: asyncio.Task) -> None:
            if self.current is pending:
                self.open_current()

        task.add_done_callback(put_off)

    @property
    def one_in_sight(self) -> bool:
        """Whether nothing waits but the one whose notice is on screen."""
        return self.count == 1 and self._notice is not None

    def open(self, pending: Pending | None, unseen: float = 0.0) -> None:
        """Opens ``pending``'s dialog in place of the open one; for ``unseen`` seconds it
        takes no key."""
        if pending is None or pending not in self.items:
            return
        self._close_dialog()
        self.current = pending
        task = asyncio.create_task(self._ask(pending, unseen))
        self._open = (pending, task)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        self.redraw()

    def _go_on(self) -> None:
        """After an answer: opens the oldest one that a creature stands still for, unless a
        message is begun. The Work page goes on to it if it showed the answered one."""
        ready = next((p for p in self.items if p.waits), None)
        if ready is None or self.shell.dialogs or self.shell.composing.has_draft:
            return
        if self._on_page:
            self.shell.chrome.choose(f"ask:{ready.id}")
        self.open(ready, UNSEEN_SECONDS)
        self._followed = ready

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
        self._answered = 0
        self.current = None
        self.redraw()

    def _close_dialog(self) -> None:
        if self._open is not None:
            _, task = self._open
            self._open = self._dialog = self._followed = None
            self._takes_keys = False
            task.cancel()

    async def _ask(self, pending: Pending, unseen: float = 0.0) -> None:
        answer: Any = SHOW_ALL
        spec = pending.spec or {}
        more = any(map(spec.get, ("show", "ran", "undo")))
        # a question with nothing to pick and nothing more to read is answered at once
        pending.in_words = asked.only_words(spec) and not (more or self._clipped)
        # an option whose remark is typed now
        picked = ""

        def typed(event: Event) -> None:
            if "draft" in (event.value or {}):
                pending.typed = str(event.value["draft"])
                if self._dialog is not None and self._dialog.kind == "card":
                    # its line for words is there as long as something stands in it
                    pending.in_words = bool(pending.typed)

        def opened(node: Node) -> None:
            self._dialog = node
            self._reshape()
            self.app.on("change", node)(typed)
            if not self._takes_keys:
                self._takes_keys = True
                self.redraw()

        def dialog_now() -> Component:
            clipped, short = self._clipped or more, self.fitting.is_short
            return self._shaped(pending, pending.dialog(clipped, short))

        def following(answer: Any) -> Component | None:
            """The line for words, which stays while nothing stands in it, or the one
            for the remark an option asks for, which may stay empty."""
            nonlocal picked
            if picked:
                return None
            option = asked.words_with(spec, str(answer))
            if option is not None and not pending.in_words:
                picked = str(answer)
                self._form = None
                title = f"{pending.title} · {option['label']}"
                wanted = {"placeholder": option["remark"]}
                return asked.words_dialog(title, wanted, pending.typed)
            if answer == OWN_WORDS:
                pending.in_words = True
            elif str(answer).strip() or pending.spec is None or pending.remarks:
                return None
            return dialog_now()

        try:
            while answer in (SHOW_ALL, REMARK, LEAVE_OUT):
                shown = dialog_now()
                answer = await self.shell.dialog(shown, opened, unseen, following)
                unseen = 0.0
                if answer == SHOW_ALL:
                    if self.shell.mode == "fullscreen":
                        # read there, answered from there
                        self.shell.chrome.choose(f"ask:{pending.id}")
                        answer = LATER
                    elif pending.spec is not None:
                        await self._show_parts(pending, pending.spec)
                    else:
                        self._show_all(pending)
                elif answer in (REMARK, LEAVE_OUT):
                    ask = self._remark if answer == REMARK else self._leave_out
                    async with self.shell.keys_held(pending.title):
                        await ask(pending)
        finally:
            self.app.off(typed)
            if self._open is not None and self._open[1] is asyncio.current_task():
                self._open = self._dialog = self._followed = None
                self._takes_keys = False
        if pending not in self.items:
            return
        if answer is None or answer == LATER:
            self.redraw()
            return
        if pending.spec is not None:
            if picked:
                pending.typed = str(answer)
                self._answer_asked(pending, picked, pending.typed.strip())
            else:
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

    async def _remark(self, pending: Pending) -> None:
        """Choose a line of the shown files and say something to it; kept until the answer."""
        rows = await asked.places(pending.spec or {}, pending.view, self.shell)
        if not rows:
            self.app.notify(say("the files cannot be read here"), "warning")
            return
        self._dialog = None
        title, back = say("Which line?"), say("back")
        place = await self.shell.dialog(
            Picker(dock="input", items=rows, title=title, max_visible=12, esc=back)
        )
        if not place:
            return
        said = await self.shell.dialog(Prompt(dock="input", question=place, esc=back))
        if said and str(said).strip():
            pending.remarks.append({"place": place, "text": str(said).strip()})
            self.redraw()
            self.shell.refresh()

    async def _leave_out(self, pending: Pending) -> None:
        """Choose a part that a yes shall not take, or take it in again."""
        rows = await asked.parts(pending.spec or {}, pending.view, self.shell)
        out = {one["place"]: one for one in pending.remarks if one.get("out")}
        for row in rows:
            if row["value"] in out:
                row["label"] = f"✗ {row['label']}"
        self._dialog = None
        title, back = say("Which part to leave out?"), say("back")
        place = await self.shell.dialog(
            Picker(dock="input", items=rows, title=title, max_visible=12, esc=back)
        )
        if not place:
            return
        if place in out:
            pending.remarks.remove(out[place])
        else:
            pending.remarks.append(asked.left_out(place))
        self.redraw()
        self.shell.refresh()

    def _answer_asked(self, pending: Pending, answer: str, words: str = "") -> None:
        remarks = {"remarks": pending.remarks} if pending.remarks else {}
        if pending.in_words:
            pending.typed = answer
            self._reply(pending, "submit", {"text": answer, **remarks})
            return
        action_id, values = asked.reply_of(answer)
        values |= remarks | ({"text": words} if words else {})
        self._reply(pending, action_id, values)
        if action_id == NO and not pending.waits and not after(pending):
            text = f"{pending.title} · {pending.answer(action_id, values)}"
            pending.view.render("notice", text, "muted", None)

    async def _show_parts(self, pending: Pending, spec: dict[str, Any]) -> None:
        """Writes the question with its files into the conversation on screen."""
        parts = await asked.whole(spec, pending.view, self.shell, pending.former)
        parts += map(Text, asked.said_lines(spec))
        self.shell.chrome.to_chat()
        self.shell.focused.view.render("parts_notice", pending.title, parts)

    def _show_all(self, pending: Pending) -> None:
        """Writes the whole question into the conversation on screen."""
        body = "\n".join(text for text, _ in pending.lines())
        if pending.event.type != "card":
            fence = "```"
            while fence in body:
                fence += "`"
            body = f"{fence}\n{body}\n{fence}"
        self.shell.chrome.to_chat()
        view = self.shell.focused.view
        view.render("markdown_notice", pending.title, body, False)

    def _reply(self, pending: Pending, action_id: str, values: dict) -> None:
        self._on_page = self.shell.chrome.reads(f"ask:{pending.id}")
        self._answered += pending.waits
        if pending.spec is not None:
            question = str(pending.spec["question_id"])
            self._newest[question].said = pending.answer(action_id, values)
        self._drop(pending)
        if then := after(pending):
            answer = pending.answer(action_id, values)
            said = filter(None, (_outsider(pending), pending.title, answer, then))
            text = " · ".join(said)
            pending.view.render("notice", text, "muted", None)
        self._send(pending, action_id, values)
        if asking.is_never_again(pending.id, action_id):
            chosen = next(o for o in pending.options() if o.get("id") == action_id)
            reach = str(chosen.get("reach") or asking.ALL)
            self.shell.asks.ended(pending.view, pending.id, reach)
        if not isinstance(pending.router, LocalRouter):
            self._answered_at = time.monotonic()
            self._go_on()

    def _send(self, pending: Pending, action_id: str, values: dict) -> None:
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
