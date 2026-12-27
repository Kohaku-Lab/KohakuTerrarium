"""Message actions, as the web's message toolbar: copy, edit and re-run, retry, versions.

In full screen a message is picked with ctrl+↑ (then ↑↓) or a click; its keys are listed on
the bottom row: ``c`` copy, ``a`` answer (the next message quotes it), ``e`` edit (the text
goes to the composer; enter re-runs from that message, esc or an empty message cancels), ``r``
retry (a new reply to that message), and on a turn with several versions ``[`` / ``]`` to switch between them.

Edit and retry start a new branch of that turn, as the web does: the transcript is redrawn
from the session's history up to that message, then the new reply streams in below it and
the message says which version it is.
Switching versions redraws the whole transcript on the chosen branch.
"""

from functools import partial
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terminal.ktui.remote.absence import absence_of, place_of
from kohakuterrarium.terminal.ktui.view.drawn import Recorded
from kohakuterrarium.terminal.ktui.notices import EDIT, tell_about
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.pages.graph.budding import bud_of
from kohakuterrarium.terminal.ktui.history.replay import draw, draw_above
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import MediaPlace
from kohakuterrarium.terminal.ktui.history.spent import Usage
from kohakuterrarium.terminal.ktui.history.turns import (
    ALL_TURNS,
    RESUME_TURNS,
    current_part,
    in_background,
    is_open,
    part_beside,
    shown_branches,
    versions_at,
)
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.answered import part_of_quote, quote_of

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell
    from kohakuterrarium.terminal.ktui.view.state import Message

logger = get_logger(__name__)


class MessageActions:
    """Acts on the message cell an ``action`` event names."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        # the message being edited in the composer: (creature id, turn)
        self.editing: tuple[str, int] | None = None
        # what that message answers
        self._edited_quote: dict[str, Any] | None = None
        # creatures whose older turns are being loaded
        self._loading: set[str] = set()

    @property
    def answered(self) -> dict[str, Any] | None:
        """What the text in the composer answers."""
        if self.editing is not None:
            return self._edited_quote
        return self.shell.composing.quote

    def _answer(self, entry: "Entry", msg: "Message") -> None:
        """The next message to the creature answers ``msg``."""
        shell, view = self.shell, entry.view
        self.cancel_edit()
        shell.focus(entry.creature.creature_id)
        shell.composing.follow_conversation()
        mine = [m for m in view.messages.values() if m is msg or m.kind == "user"]
        before = mine[: mine.index(msg)][-1:]
        quote = quote_of(
            "user" if msg.kind == "user" else "creature",
            msg.text,
            msg.turn,
            name=msg.by,
            after=before[0].text if before else "",
        )
        shell.composing.answer(quote)
        shell.composer.focus()
        shell.refresh()

    def find(self, node_id: Any) -> "tuple[Entry, Message] | None":
        for entry in self.shell.entries.values():
            msg = entry.view.messages.get(node_id)
            if msg is not None:
                return entry, msg
        return None

    def handle(self, name: str, node_id: Any) -> bool:
        """``msg:*`` actions; False for other actions."""
        if not name.startswith("msg:"):
            return False
        found = self.find(node_id)
        if found is None:
            return True
        entry, msg = found
        shell = self.shell
        match name.removeprefix("msg:"):
            case "older":
                self.shell.spawn(self.load_older(entry))
            case "copy":
                shell.app.copy(msg.text)
            case "answer":
                self._answer(entry, msg)
            case "edit" if self._ready(entry, msg):
                shell.focus(entry.creature.creature_id)
                shell.composing.follow_conversation()
                shell.composing.begin_edit()
                self.editing = (entry.creature.creature_id, msg.turn)
                self._edited_quote = msg.quote
                shell.composer.update(value=msg.text)
                shell.composer.focus()
                tell_about(
                    shell.app,
                    EDIT,
                    say("editing · enter re-runs from this message · esc cancels"),
                    ttl=6,
                )
                shell.refresh()
            case "retry" if self._ready(entry, msg):
                shell.spawn(self.retry(entry, msg.turn))
            case "prev" | "next" as step if msg.turn is not None and self._there(entry):
                shell.spawn(self.switch(entry, msg.turn, 1 if step == "next" else -1))
        return True

    async def load_older(self, entry: "Entry", everything: bool = False) -> None:
        """As many turns again as are shown, or ``everything``: above them, or inline all
        of them anew."""
        view, cid = entry.view, entry.creature.creature_id
        if not any(m.kind == "older" for m in view.messages.values()):
            self.shell.app.notify(say("no older turns than these"), "info")
            return
        if cid in self._loading:
            return
        self._loading.add(cid)
        try:
            more = ALL_TURNS if everything else max(RESUME_TURNS, view.turns_shown)
            if (read_back := getattr(entry.agent, "read_back", None)) is not None:
                await read_back(view.turns_shown + more)
            if view.begins is not None and view.above() is not None:
                part = await part_beside(entry.agent, turns=more, before=view.begins)
                if part.events:
                    beside = in_background(entry.agent, view.jobs)
                    await draw_above(view, part, beside)
                    self.shell.refresh()
                    return
            await _fresh(entry.agent)
            self._redraw(entry, turns=2 * more, running=is_open(entry.agent))
        finally:
            self._loading.discard(cid)

    def begin_as_recorded(self, entry: "Entry") -> None:
        """Show what a bud that joined while ktui runs knows, once it has its record."""
        store, view = getattr(entry.agent, "session_store", None), entry.view
        if view.saved or store is None or not bud_of(entry.creature):
            return
        view.saved = True
        at = partial(place_of, entry.agent)
        view.media = MediaPlace(session_path=store.path, works_at=at)
        self._redraw(entry, running=is_open(entry.agent))

    def _there(self, entry: "Entry") -> bool:
        """Whether the creature's machine can be asked; says so when it is away."""
        away = absence_of(entry.creature)
        if away is not None:
            self.shell.app.notify(away.why, "warning")
        return away is None

    def _ready(self, entry: "Entry", msg: "Message") -> bool:
        shell = self.shell
        if not self._there(entry):
            return False
        if msg.turn is None or entry.agent.session_store is None:
            shell.app.notify(say("this message cannot be re-run"), "warning")
            return False
        if shell.is_busy(entry):
            shell.app.notify(
                say("wait for the turn to finish (ctrl+c stops it)"), "warning"
            )
            return False
        return True

    def cancel_edit(self) -> bool:
        if self.editing is None:
            return False
        self.editing = None
        self.shell.composing.end_edit()
        tell_about(self.shell.app, EDIT, say("edit cancelled"))
        return True

    async def submit_edit(self, text: str) -> bool:
        """The composer's text while editing: re-runs from the edited message."""
        if self.editing is None:
            return False
        cid, turn = self.editing
        entry = self.shell.entries.get(cid)
        if entry is not None and text.strip() and not self._there(entry):
            self.shell.composer.update(value=text)
            return True
        self.editing = None
        self.shell.composing.end_edit()
        if entry is None or not text.strip():
            tell_about(self.shell.app, EDIT, say("edit cancelled"))
            return True
        self.shell.spawn(self._rerun_edited(entry, turn, text, self._edited_quote))
        return True

    def _edit_again(
        self, entry: "Entry", turn: int, text: str, quote: dict | None
    ) -> None:
        """What was edited did not go out: it is in the input again, still being edited."""
        shell, cid = self.shell, entry.creature.creature_id
        if (
            self.editing is not None
            or cid != shell.focus_id
            or shell.composing.has_draft
        ):
            shell.back_to_input(text, quote)
            return
        shell.composing.begin_edit()
        self.editing, self._edited_quote = (cid, turn), quote
        shell.composing.set_text(text)
        tell_about(
            shell.app, EDIT, say("not sent: the server does not answer"), "warning"
        )
        shell.refresh()

    async def _rerun_edited(
        self, entry: "Entry", turn: int, text: str, quote: dict | None
    ) -> None:
        agent = entry.agent
        reached = getattr(agent, "reached", None)
        if reached is not None and not await reached():
            self._edit_again(entry, turn, text, quote)
            return
        await _fresh(agent)
        self._redraw(entry, until=(turn, False))
        content: Any = text
        if quote:
            content = [part_of_quote(quote), {"type": "text", "text": text}]
        await self._run(
            entry,
            turn,
            agent.edit_and_rerun(
                0, content, turn_index=turn, branch_view=shown_branches(agent) or None
            ),
        )

    async def retry(self, entry: "Entry", turn: int) -> None:
        agent = entry.agent
        await _fresh(agent)
        self._redraw(entry, until=(turn, True))
        await self._run(
            entry,
            turn,
            agent.regenerate_last_response(
                turn_index=turn, branch_view=shown_branches(agent) or None
            ),
        )

    async def rerun_elsewhere(self, entry: "Entry", turn: int) -> None:
        """Another client has ``turn`` answered again: the transcript up to its message,
        or inline that message as it is now."""
        agent, until = entry.agent, (turn, True)
        await _fresh(agent)
        if self.shell.mode == "fullscreen":
            self._redraw(entry, until=until)
            return
        recorded = Recorded(Usage())
        draw(recorded, current_part(agent, turns=1, until=until))
        said = [args for method, args in recorded.calls if method == "user_message"]
        for text, _pending_id, _turn, *beside in said[-1:]:
            entry.view.render("user_message", text, None, turn, *beside)
        self.shell.refresh()

    async def switch(self, entry: "Entry", turn: int, step: int) -> None:
        agent = entry.agent
        branches, current = versions_at(agent, turn)
        if len(branches) < 2:
            return
        at = branches.index(current) if current in branches else len(branches) - 1
        target = branches[max(0, min(len(branches) - 1, at + step))]
        if target == current:
            return
        result = await agent._try_slash_command_text(f"/branch {turn} {target}")
        if getattr(result, "error", None):
            self.shell.app.notify(str(result.error), "error")
            return
        self._redraw(entry)

    def branch_selected(self, entry: "Entry") -> None:
        """Full screen: the transcript again after a typed ``/branch``."""
        if self.shell.mode == "fullscreen":
            self._redraw(entry)

    def _redraw(
        self,
        entry: "Entry",
        until: tuple[int, bool] | None = None,
        turns: int = RESUME_TURNS,
        running: bool = False,
    ) -> None:
        """The creature's transcript again from history, on the branch now selected: its
        last ``turns``, or those before a re-run message."""
        view = entry.view
        used, view.usage = view.usage, Usage(
            model=view.usage.model, given=view.usage.given
        )
        part = current_part(entry.agent, turns=turns, until=until)
        with self.shell.app.batch():
            view.reset(self.shell.chrome.chatting)
            beside = in_background(entry.agent, view.jobs)
            draw(view, part, running=running, background=beside)
        entry.output.follow_machine()
        # What was used stays; what fills the context is that of the branch.
        if used.tokens_in or used.tokens_out:
            used.last_prompt = view.usage.last_prompt
            view.usage = used
        self.shell.refresh()

    async def _run(self, entry: "Entry", turn: int, coro: Any) -> None:
        shell = self.shell
        cid = entry.creature.creature_id
        shell._sending[cid] = shell._sending.get(cid, 0) + 1
        shell.refresh()
        failed = ""
        try:
            await coro
        except Exception as exc:
            logger.warning("ktui rerun failed", error=str(exc), exc_info=True)
            told = isinstance(exc, RemoteError)
            failed = str(exc) if told else f"{type(exc).__name__}: {exc}"
        finally:
            shell._sending[cid] = max(0, shell._sending.get(cid, 1) - 1)
        # the new version is the one shown now: drop the choices from this turn on
        view = getattr(entry.agent, "_branch_view", None)
        if isinstance(view, dict):
            for t in [t for t in view if t >= turn]:
                view.pop(t)
        if shell.mode == "fullscreen" and cid in shell.entries:
            await _fresh(entry.agent)
            if failed:
                # what was taken away for the new version
                self._redraw(entry)
            else:
                entry.view.mark_versions(current_part(entry.agent, turns=1).versions)
        if failed:
            entry.view.render("error", failed)
        shell.refresh()


async def _fresh(agent: Any) -> None:
    """A session in a server: its history read again before it is redrawn."""
    refresh = getattr(agent, "refresh_events", None)
    if refresh is not None:
        await refresh()
