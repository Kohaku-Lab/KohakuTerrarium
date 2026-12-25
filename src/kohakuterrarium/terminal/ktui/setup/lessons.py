"""The tutorial in ktui: one waiting question per lesson, above the input."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from kohakutui.ui import Card

from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.texts import text
from kohakuterrarium.terminal.ktui.format import literal
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.wording.language import system_language

run = deferred_module("kohakuterrarium.studio.setup.tutorial.run")

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

ACT, NEXT, LEAVE = "act", "next", "leave"
START, CONNECT, STAY = "start", "connect", "stay"
# the ways on after the last lesson, in their order
_AFTER = ("own_folder", "gem", "phone", "more")
# how often a lesson looks whether it happened
CHECK_SECONDS = 0.5


class Lessons:
    """Leads through the lessons while the practice session is open here."""

    def __init__(
        self,
        shell: "KtuiShell",
        flow: SetupFlow,
        leave_for: Callable[[str], None],
        connect: Callable[[], Awaitable[None]],
    ) -> None:
        self._shell = shell
        self._flow = flow
        self._leave_for = leave_for
        self._connect = connect
        # this session is the practice session
        self.practising = False

    @property
    def _lang(self) -> str:
        return system_language()

    async def lead(self) -> bool:
        """Whether this is the practice session; returns once its lessons ended."""
        shell = self._shell
        if getattr(shell.engine, "keeps_running", False):
            return False
        lessons = run.Tutorial(LocalTerrariumService(shell.engine))
        if lessons.guide() is not shell.focused.creature:
            return False
        self.practising = True
        view = await lessons.view(self._lang)
        if view["demo_text"]:
            shell.app.notify(view["demo_text"]["text"], "info")
        if view["lesson"] and view["lesson"]["step"] == "session" and self._resumed():
            await asyncio.to_thread(run.finish, "session")
        chosen = not self._resumed()
        while (view := await lessons.view(self._lang))["lesson"]:
            choice = await self._offer(lessons, view, chosen)
            chosen = choice == NEXT
            if choice == ACT:
                try:
                    if await self._act(lessons):
                        return True
                    chosen = view["lesson"]["step"] == "creature"
                except (KTError, OSError) as error:
                    shell.app.notify(str(error), "error")
            elif choice == NEXT:
                await asyncio.to_thread(run.go_on)
                if view["lesson"]["last"]:
                    await self._after(view)
            elif choice == LEAVE:
                await asyncio.to_thread(run.leave)
        return True

    def _resumed(self) -> bool:
        agent = self._shell.focused.agent
        return any(
            message.role == "user"
            for message in agent.controller.conversation.get_messages()
        )

    async def _offer(
        self, lessons: "run.Tutorial", view: dict[str, Any], chosen: bool
    ) -> str | None:
        """The chosen id; None once the lesson moved on by itself.

        A lesson the user has just ``chosen`` opens at once, any other waits.
        """
        shell = self._shell
        now = view["lesson"]
        ahead = view["texts"]["finish" if now["last"] else "next"]["text"]
        items = [{"id": NEXT, "label": ahead}, {"id": LEAVE, "label": _leave(view)}]
        if not now["done"]:
            items.insert(0, {"id": ACT, "label": now["action"]["text"]})
        elif now["last"]:
            items.pop()
        title = f"{now['number']}/{now['total']}  {now['title']['text']}"
        asking = asyncio.create_task(
            shell.interactions.ask(
                title,
                items,
                about=now["say"]["text"],
                question_id=f"ktui:{uuid4().hex[:8]}",
                opened=chosen and not (shell.dialogs or shell.composing.has_draft),
            )
        )
        try:
            while not asking.done() and _same(now, await lessons.view(self._lang)):
                await asyncio.wait({asking}, timeout=CHECK_SECONDS)
            return asking.result() if asking.done() else None
        finally:
            asking.cancel()
            await asyncio.gather(asking, return_exceptions=True)

    async def _act(self, lessons: "run.Tutorial") -> bool:
        """Carry out the step; True when this session closes for it."""
        shell = self._shell
        now = (await lessons.view(self._lang))["lesson"]
        if now["step"] == "session":
            store = shell.focused.agent.session_store
            if store is None:
                await asyncio.to_thread(run.finish, now["id"])
                return False
            shell.next_session = str(store.path)
            shell.exit()
            return True
        todo = await lessons.act(self._lang)
        if todo["open"]:
            await shell.panel(self._card(todo["card"]))
            await asyncio.to_thread(run.finish, now["id"])
        elif todo["send"]:
            guide = shell.entries[lessons.guide().creature_id]
            shell.focus(guide.creature.creature_id)
            shell.send(guide, todo["send"])
            while shell.is_busy(guide):
                await asyncio.sleep(CHECK_SECONDS)
        return False

    def _card(self, card: dict[str, Any]) -> Card:
        """What the guide is made of."""
        return Card(
            title=card["title"],
            body="\n\n".join(literal(line) for line in card["lines"]),
            actions=[{"id": "close", "label": self._text("ktui.back")}],
        )

    async def _after(self, view: dict[str, Any]) -> None:
        """Say where to go from here: the first session of their own, or a model for it."""
        said = [
            f"**{self._text(f'ktui.after.{way}.title')}**\n"
            + self._text(f"ktui.after.{way}.detail")
            for way in _AFTER
        ]
        creature = await self._flow.first_creature() if self._flow.answers() else ""
        name = creature.rstrip("/").rsplit("/", 1)[-1]
        actions = [{"id": STAY, "label": self._text("ktui.stay")}]
        if creature:
            label = self._text("ktui.start", creature=name)
            actions.insert(0, {"id": START, "label": label})
        elif not self._flow.answers():
            actions.insert(0, {"id": CONNECT, "label": self._text("view.title")})
        card = Card(
            title=view["texts"]["title"]["text"],
            body="\n\n".join(said),
            actions=actions,
        )
        picked = await self._shell.panel(card)
        if picked == START:
            self._leave_for(creature)
        elif picked == CONNECT:
            await self._connect()

    def _text(self, key: str, **values: Any) -> str:
        return text(key, self._lang, **values)


def _same(now: dict[str, Any], view: dict[str, Any]) -> bool:
    later = view["lesson"]
    return bool(later) and all(now[k] == later[k] for k in ("id", "step", "done"))


def _leave(view: dict[str, Any]) -> str:
    return view["texts"]["leave"]["text"]


__all__ = ["Lessons"]
