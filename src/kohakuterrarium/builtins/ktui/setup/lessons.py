"""The tutorial in ktui: one waiting question per lesson, above the input."""

import asyncio
from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from kohakutui.ui import Card

from kohakuterrarium.builtins.ktui.models.items import model_id
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.start import practice_folder
from kohakuterrarium.studio.setup.texts import text
from kohakuterrarium.studio.setup.tutorial import run
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

ACT, NEXT, LEAVE = "act", "next", "leave"
# how often a lesson looks whether it happened
CHECK_SECONDS = 0.5


class Lessons:
    """Leads through the lessons while the practice session is open here."""

    def __init__(
        self,
        shell: "KtuiShell",
        flow: SetupFlow,
        lang: str,
        leave_for: Callable[[str], None],
    ) -> None:
        self._shell = shell
        self._flow = flow
        self._lang = lang
        self._leave_for = leave_for

    async def lead(self) -> bool:
        """Whether this is the practice session; returns once its lessons ended."""
        shell = self._shell
        if getattr(shell.engine, "keeps_running", False):
            return False
        lessons = run.Tutorial(LocalTerrariumService(shell.engine))
        if lessons.guide() is not shell.focused.creature:
            return False
        view = await lessons.view(self._lang)
        if view["demo_text"]:
            shell.app.notify(view["demo_text"]["text"], "info")
        if view["lesson"] and view["lesson"]["step"] == "session" and self._resumed():
            await asyncio.to_thread(run.finish, "session")
        while (view := await lessons.view(self._lang))["lesson"]:
            choice = await self._offer(lessons, view)
            if choice == ACT:
                if await self._act(lessons):
                    return True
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

    async def _offer(self, lessons: run.Tutorial, view: dict[str, Any]) -> str | None:
        """The chosen id; None once the lesson moved on by itself."""
        now = view["lesson"]
        ahead = view["texts"]["finish" if now["last"] else "next"]["text"]
        items = [{"id": NEXT, "label": ahead}, {"id": LEAVE, "label": _leave(view)}]
        if not now["done"]:
            items.insert(0, {"id": ACT, "label": now["action"]["text"]})
        elif now["last"]:
            items.pop()
        title = f"{now['number']}/{now['total']}  {now['title']['text']}"
        asking = asyncio.create_task(
            self._shell.interactions.ask(
                title,
                items,
                about=now["say"]["text"],
                question_id=f"ktui:{uuid4().hex[:8]}",
            )
        )
        try:
            while not asking.done() and _same(now, await lessons.view(self._lang)):
                await asyncio.wait({asking}, timeout=CHECK_SECONDS)
            return asking.result() if asking.done() else None
        finally:
            asking.cancel()
            await asyncio.gather(asking, return_exceptions=True)

    async def _act(self, lessons: run.Tutorial) -> bool:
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
            await shell.panel(self._card())
            await asyncio.to_thread(run.finish, now["id"])
        elif todo["send"]:
            shell.send(shell.focused, todo["send"])
            while shell.is_busy(shell.focused):
                await asyncio.sleep(CHECK_SECONDS)
        return False

    def _card(self) -> Card:
        """What the guide is made of."""
        creature = self._shell.focused.creature
        agent = creature.agent
        asks = "ask" if approvals.asks() else "free"
        lines = [
            self._text("lesson.card.model", model=model_id(agent)),
            self._text(
                "lesson.card.tools", tools=", ".join(agent.registry.list_tools())
            ),
            self._text(
                "default.folder.practice",
                path=practice_folder(),
            ),
            self._text(f"default.approvals.{asks}"),
        ]
        return Card(
            title=creature.name,
            body="\n\n".join(lines),
            actions=[{"id": "close", "label": self._text("ktui.back")}],
        )

    async def _after(self, view: dict[str, Any]) -> None:
        """Say where to go from here, and offer the first session of their own."""
        said = [
            f"**{part['title']['text']}**\n{part['detail']['text']}"
            for part in view["after"]
        ]
        creature = await self._flow.first_creature() if self._flow.answers() else ""
        name = creature.rstrip("/").rsplit("/", 1)[-1]
        actions = [{"id": "stay", "label": self._text("ktui.stay")}]
        if creature:
            label = self._text("ktui.start", creature=name)
            actions.insert(0, {"id": "start", "label": label})
        card = Card(
            title=view["texts"]["title"]["text"],
            body="\n\n".join(said),
            actions=actions,
        )
        if await self._shell.panel(card) == "start":
            self._leave_for(creature)

    def _text(self, key: str, **values: Any) -> str:
        return text(key, self._lang, **values)


def _same(now: dict[str, Any], view: dict[str, Any]) -> bool:
    later = view["lesson"]
    return bool(later) and all(now[k] == later[k] for k in ("id", "step", "done"))


def _leave(view: dict[str, Any]) -> str:
    return view["texts"]["leave"]["text"]


__all__ = ["Lessons"]
