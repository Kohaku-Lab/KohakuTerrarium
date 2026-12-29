"""The shell's input side, mixed into :class:`KtuiShell`: what the composer submits (a
message, a slash command, ``@name``, a channel post, an edited message), the message queue
while a creature works, and the composer's own requests (completions, attachments, the
external editor)."""

import asyncio
import uuid
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.given.carried import carried
from kohakuterrarium.terminal.ktui.guests import guest_of
from kohakuterrarium.terminal.ktui.remote.absence import absence_of
from kohakuterrarium.terminal.ktui.remote.files import files_of
from kohakuterrarium.terminal.ktui.shell.user_command import UserCommand
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import of_this_computer
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terrarium.creature.kept_inputs import (
    KeptInput,
    inject_typed,
    run_detached,
)
from kohakuterrarium.utils.wording.answered import split_answered

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry

# messages of which the typed text is kept until they are surely taken
KEEP_TYPED = 20
# seconds after which a message whose turn has not begun is shown as waiting
SHOWN_AFTER = 0.4


def _show_waiting(
    turn: asyncio.Task, target: "Entry", pending_id: str, content: Any, remote: bool
) -> None:
    """Shows a message in the queue when no turn has begun with it, or when a server
    (``remote``) does not have it yet."""
    command = isinstance(content, str) and content.startswith("/")
    if turn.done() or command:
        return
    target.output.hold(pending_id, of_this_computer(content) if remote else content)
    if remote:
        target.view.mark_sent(pending_id, False)


class ShellInput:
    """Mixed into ``KtuiShell``; uses its ``entries``, ``focused``, ``app`` and tasks."""

    def is_busy(self, entry: "Entry") -> bool:
        """Working, or a message from here has not finished its turn yet."""
        if entry.view.processing or self._sending.get(entry.creature.creature_id):
            return True
        return bool(getattr(entry.agent, "in_turn", False))

    def last_command(self, entry: "Entry") -> UserCommand | None:
        """The ``!`` command of ``entry`` that runs last: no turn began after it."""
        view = entry.view
        running = [job for job in view.jobs.values() if job.by_user]
        if not running:
            return None
        turn = self.is_busy(entry)
        if turn and not (view.processing and running[-1].started > view.turn_began):
            return None
        return running[-1].by_user

    def _run_command(self, line: str) -> None:
        if line:
            self.spawn(UserCommand(self, self.focused, line).run())

    async def _submit(self, value: Any) -> None:
        if isinstance(value, dict):
            text, now = str(value.get("text", "")), bool(value.get("now"))
        else:
            text, now = str(value or ""), False
        self.interactions.enter_pressed(sent=True)
        self.composing.submitted()
        self.history.add(text)
        if await self.messages.submit_edit(text):
            return
        text = text.strip()
        if not text:
            return
        if text.startswith("/"):
            self.spawn(self.command(text))
            return
        if text == "?":
            self.spawn(self.show_help())
            return
        if text.startswith("!") and len(text) > 1:
            self._run_command(text[1:].strip())
            return
        if await self.chrome.submit(text):
            return

        target, typed = self.focused, text
        name, _, rest = text[1:].partition(" ")
        match = self._by_name(name)
        if text.startswith("@") and match is None and self.splits.open(name, rest):
            return
        if text.startswith("@") and self.multi:
            if match is None:
                self.app.notify(
                    say("no creature named @{name} · not sent", name=name), "error"
                )
                self.back_to_input(text, self.composing.quote)
                return
            target, text = match, rest.strip()
            if not text:
                self.focus(target.creature.creature_id)
                return
        self.send(target, text, now, typed)

    async def submit_command(self, text: str) -> None:
        """The command under the input box, sent as if enter had been typed there."""
        self.composing.set_text("")
        self.palette.close()
        await self._submit(text)
        self.remember(text)

    def remember(self, text: str) -> None:
        """Puts what was sent without the input box among what ↑ brings back."""
        self.history.add(text)
        self.composer.update(history=self.history.recall(text))

    def send(
        self, target: "Entry", text: str, now: bool = False, typed: str = ""
    ) -> None:
        """Sends a message; while the agent works it is queued (``now``: the turn makes
        way for it, and what is queued goes on waiting).
        ``typed`` is what stood in the input box."""
        try:
            if self.setup.hold(target, text):
                return
            content = self.composing.content(text, target)
        except OSError as exc:
            self.app.notify(say("not sent: {why}", why=exc), "error")
            self.composing.set_text(typed or text)
            return
        if target is self.focused and self.mode == "fullscreen":
            self.app.scroll_to(top=False)
        self.deliver(target, text, content, now, typed=typed or text)

    def back_to_input(self, text: str, quote: dict | None = None) -> None:
        """Puts a message that was not sent where it was typed, with the ``quote`` it
        answers; beside another draft it is what ↑ brings back."""
        if self.composing.has_draft:
            self.composer.update(history=self.history.recall(text))
            self.app.notify(say("not sent · ↑ brings it back"), "info")
        else:
            self.composing.set_text(text)
            self.composing.answer(quote)

    def give_back(self, pending_id: str) -> None:
        """The server did not take a message."""
        for entry in self.entries.values():
            entry.view.unqueue(pending_id)
        text, quote = self._typed.pop(pending_id, ("", None))
        if text:
            self.back_to_input(text, quote)
        self.refresh()

    async def _inject(
        self,
        target: "Entry",
        content: Any,
        pending_id: str,
        answered: Callable[[], None],
    ) -> None:
        """Hand it to a creature of this program; what is attached goes along to the place
        its tools work at."""
        files = files_of(target.agent)
        if files is not None and files.needed(content):
            content = await files.brought(content)
        await inject_typed(target.creature, content, "cli", pending_id, answered)

    def deliver(
        self,
        target: "Entry",
        text: str,
        content: Any,
        now: bool = False,
        pending_id: str = "",
        typed: str = "",
    ) -> None:
        """Hands a message to the creature; ``text`` is what the queue shows of it.

        ``pending_id`` is given for one that is in the session file already.
        """
        pending_id = pending_id or uuid.uuid4().hex
        busy = self.is_busy(target)
        remote = getattr(self.engine, "keeps_running", False)
        if busy or remote:
            # a server names it by this id when it does not take it
            self._typed[pending_id] = (typed or text, split_answered(content)[0])
            for old in list(self._typed)[:-KEEP_TYPED]:
                del self._typed[old]
        if busy:
            if now:
                target.agent.interrupt(send_now=pending_id)
            beside = carried(content)
            files = len(beside.get("files", ()))
            target.view.queue(pending_id, text, files, beside.get("quote"))
        cid = target.creature.creature_id
        self._sending[cid] = self._sending.get(cid, 0) + 1
        waits = True

        def answered() -> None:
            nonlocal waits
            if not waits:
                return
            waits = False
            late.cancel()
            self._sending[cid] = max(0, self._sending.get(cid, 1) - 1)
            self.refresh()

        # a server writes down by itself what it is sent
        turn = self.spawn(
            target.agent.inject_input(content, source="cli", pending_id=pending_id)
            if remote
            else self._inject(target, content, pending_id, answered)
        )
        self._turns.add(turn)
        # a session file that is locked holds the turn up for some seconds
        late = asyncio.get_running_loop().call_later(
            SHOWN_AFTER, _show_waiting, turn, target, pending_id, content, remote
        )

        def _sent(task: asyncio.Task) -> None:
            self._turns.discard(task)
            if remote:
                target.view.mark_sent(pending_id)
                if pending_id in self._typed and absence_of(target.creature):
                    # it waits at the server until the machine is back
                    target.output.hold(pending_id, of_this_computer(content))
            if guest_of(target.creature):
                # whether it heard that, now and not at the next look
                self.spawn(self.engine.session.follow_members())
            answered()

        turn.add_done_callback(_sent)
        self.refresh()

    async def show_help(self) -> None:
        """``?``, F1 or ``/keys``: every key, in a list at the input."""
        await self.keys.help()

    def _send_queued(self) -> None:
        """What is typed goes now and alone, else the newest queued message; the others
        go on waiting."""
        if text := self.composing.draft.strip():
            # The key was pressed before the input box knew of the draft.
            self.composing.set_text("")
            self.spawn(self._submit({"text": text, "now": True}))
            return
        if pending_id := self.focused.view.last_queued:
            self.focused.agent.interrupt(send_now=pending_id)
            self.refresh()

    def _unqueue(self) -> None:
        entry = self.focused
        pending_id = entry.view.unqueue_last()
        cancel = getattr(entry.agent, "cancel_pending", None)
        if pending_id is None:
            unsent = entry.view.take_unsent()
            if unsent is None:
                self.app.notify(say("nothing queued"), "info")
            elif callable(cancel) and cancel(unsent["id"]):
                if not getattr(self.engine, "keeps_running", False):
                    kept = KeptInput(entry.creature, unsent["id"])
                    run_detached(kept.withdraw())
                self.composing.replace(unsent.get("text", unsent["preview"]))
                self.composing.answer(unsent.get("quote"))
            self.refresh()
            return
        held = self.setup.forget(pending_id)
        if held or (callable(cancel) and cancel(pending_id)):
            if not held and not getattr(self.engine, "keeps_running", False):
                run_detached(KeptInput(entry.creature, pending_id).withdraw())
            self.app.notify(say("queued message cancelled"), "info")
        else:
            self.app.notify(say("too late: the creature already took it"), "warning")
        self.refresh()

    def _by_name(self, name: str) -> "Entry | None":
        name = name.lower()
        for entry in self.entries.values():
            if (
                entry.creature.name.lower() == name
                or entry.creature.creature_id == name
            ):
                return entry
        return None
