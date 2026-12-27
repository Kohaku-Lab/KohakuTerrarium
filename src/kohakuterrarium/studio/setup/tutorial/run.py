"""The tutorial on a running engine: a practice session and the lesson the user is in."""

import asyncio
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.llm.demo.provider import DemoProvider
from kohakuterrarium.llm.demo.script import CHANNEL, script
from kohakuterrarium.studio._runtime import host_engine_or_none
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle, topology
from kohakuterrarium.studio.setup import approvals, readiness, state
from kohakuterrarium.studio.setup.texts import language, message, text
from kohakuterrarium.studio.setup.tutorial import practice
from kohakuterrarium.studio.setup.tutorial.lessons import (
    LESSONS,
    OPEN,
    RESUME,
    SEND,
    following,
    lesson,
    scene_of,
)
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.graph.identity import GraphNameConflictError

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.service import TerrariumService

_SHOWN_TOOLS = 5


def begin(lang: str, *, demo: bool = False) -> Path:
    """Prepare the practice folder and start with the first lesson.

    Without a model that answers it is the demo. Returns the guide's folder.
    """
    demo = demo or not readiness.usable_model()
    folder = practice.prepare(language(lang), demo=demo)
    state.update(
        begun=True,
        lesson=LESSONS[0].id,
        lessons_done=(),
        practice_dir=str(folder),
    )
    return practice.creature_folder(practice.GUIDE)


def outline(lang: str) -> list[tuple[str, str]]:
    """The lessons that are only a message: title, and what to say."""
    send = script(language(lang)).send
    return [
        (text(f"lesson.step.{step.name}", lang), send[step.name])
        for item in LESSONS
        if item.id != "channel"
        for step in item.steps
        if step.kind == SEND
    ]


def finish(name: str) -> None:
    """Remember that the lesson ``name`` is done."""
    if lesson(name) is None:
        raise InvalidRequestError(f"Unknown lesson: {name}")
    state.update(lambda old: replace(old, lessons_done=_with(old, name)))


def _with(old: state.SetupState, name: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys((*old.lessons_done, name)))


def go_on() -> str:
    """Go to the next lesson, done or not; returns it, empty after the last one."""

    def ahead(old: state.SetupState) -> state.SetupState:
        later = following(old.lesson)
        done = old.lessons_done if later or not old.lesson else _with(old, old.lesson)
        return replace(old, lesson=later, lessons_done=done)

    return state.update(ahead).lesson


def leave() -> None:
    """End the tutorial. Its session and its files stay."""
    state.update(lesson="")


class Tutorial:
    """The lessons for the screens of one engine.

    A screen draws ``view()``. For the button of a lesson it calls ``act()``,
    then sends the returned message or opens what is named there.
    """

    def __init__(self, service: "TerrariumService") -> None:
        self._service = service

    def available(self) -> bool:
        """Whether creatures run here; a host that only coordinates has none."""
        return host_engine_or_none(self._service) is not None

    async def start(self, lang: str, *, demo: bool = False) -> dict[str, Any]:
        """Open a new practice session at the first lesson."""
        if not self.available():
            raise InvalidRequestError(
                "The tutorial needs a KT that runs creatures itself"
            )
        if (guide := self.guide()) is not None:
            await lifecycle.stop_session(self._service, guide.graph_id)
        creature = await asyncio.to_thread(begin, lang, demo=demo)
        await lifecycle.start_creature(
            self._service,
            config_path=str(creature),
            pwd=str(practice.practice_folder()),
            watched=True,
        )
        await self._note_session()
        return await self.view(lang)

    async def _note_session(self) -> None:
        """The session of the lessons is no conversation of the user's own."""
        guide = self.guide()
        if guide is None or guide.agent.session_store is None:
            return
        name = Path(guide.agent.session_store.path).name
        await asyncio.to_thread(
            state.update,
            lambda old: replace(old, practice_sessions=(*old.practice_sessions, name)),
        )

    async def view(self, lang: str) -> dict[str, Any]:
        """Where the user is, as plain data in ``lang``."""
        known = await asyncio.to_thread(state.load)
        guide = self.guide()
        demo = guide is not None and isinstance(guide.agent.llm, DemoProvider)
        current = lesson(known.lesson)
        return {
            "available": self.available(),
            "session_id": guide.graph_id if guide else "",
            "creature_id": guide.creature_id if guide else "",
            "demo": demo,
            "demo_text": message("tutorial.demo", lang) if demo else None,
            "lesson": self._lesson(current, known, guide, lang) if current else None,
            "texts": {
                "title": message("tutorial.title", lang),
                "next": message("tutorial.next", lang),
                "finish": message("tutorial.finish", lang),
                "leave": message("tutorial.leave", lang),
                "remove": message("tutorial.remove", lang),
            },
        }

    def _lesson(self, current: Any, known: Any, guide: Any, lang: str) -> dict:
        done = current.id in known.lessons_done
        step = current.steps[0]
        if guide is not None:
            scene = scene_of(guide.agent, self._speakers(guide))
            step = current.step(scene)
            done = done or bool(current.happened and current.happened(scene))
        number = [item.id for item in LESSONS].index(current.id) + 1
        return {
            "id": current.id,
            "number": number,
            "total": len(LESSONS),
            "last": not following(current.id),
            "done": done,
            "title": message(f"lesson.{current.id}.title", lang),
            "say": message(f"lesson.{current.id}.say", lang),
            "step": step.name,
            "action": message(f"lesson.step.{step.name}", lang),
        }

    async def act(self, lang: str) -> dict[str, Any]:
        """Carry out the step of the lesson.

        ``send`` is the message the screen sends to ``creature``, ``open`` what it
        shows, with the ``card`` of the guide; a session that was resumed is in
        ``session_id``.
        """
        current = lesson((await asyncio.to_thread(state.load)).lesson)
        guide = self.guide()
        if current is None or guide is None:
            raise NotFoundError("The practice session is not running")
        step = current.step(scene_of(guide.agent, self._speakers(guide)))
        done = {
            "session_id": guide.graph_id,
            "creature": guide.name,
            "send": "",
            "open": "",
            "card": None,
        }
        match step.kind:
            case "send":
                if current.id == "channel":
                    await self.add_reviewer(guide)
                done["send"] = script(_script_language(guide, lang)).send[step.name]
            case "open":
                done["open"] = step.name
                done["card"] = card(guide, lang)
            case "resume":
                done["session_id"] = await self._come_back(guide)
        return done

    async def put_away(self) -> str:
        """End the practice session once its lessons are over; its id.

        Called when the user has begun something of their own. It stays in History; one
        that is at work or has got other creatures goes on.
        """
        known, guide = await asyncio.to_thread(state.load), self.guide()
        if known.lesson or guide is None:
            return ""
        homes = [
            practice.creature_folder(n) for n in (practice.GUIDE, practice.REVIEWER)
        ]
        engine = host_engine_or_none(self._service)
        there = [c for c in engine.list_creatures() if c.graph_id == guide.graph_id]
        if any(
            c.agent.is_processing or not any(is_at(c, home) for home in homes)
            for c in there
        ):
            return ""
        await lifecycle.end_session(self._service, guide.graph_id)
        return guide.graph_id

    async def remove(self) -> None:
        """Delete the practice folder, once its session is closed; the user asked for it."""
        if (guide := self.guide()) is not None:
            await lifecycle.stop_session(self._service, guide.graph_id)
        await asyncio.to_thread(state.update, lesson="", practice_dir="")
        await asyncio.to_thread(practice.remove)

    def guide(self) -> Any:
        """The guide of the newest practice session here, or None."""
        engine = host_engine_or_none(self._service)
        home = practice.creature_folder(practice.GUIDE)
        found = [c for c in engine.list_creatures() if is_at(c, home)] if engine else []
        return found[-1] if found else None

    async def add_reviewer(self, guide: Any) -> None:
        """Put the second creature and the channel into the practice session."""
        engine = host_engine_or_none(self._service)
        graph = engine.get_graph(guide.graph_id)
        if CHANNEL not in graph.channels:
            await topology.add_channel(self._service, guide.graph_id, CHANNEL)
        home = practice.creature_folder(practice.REVIEWER)
        present = [c for c in engine.list_creatures() if is_at(c, home)]
        if not any(c.graph_id == guide.graph_id for c in present):
            reviewer = CreatureConfig(
                name=practice.REVIEWER,
                config_data={"base_config": str(home)},
                base_dir=practice.practice_folder(),
                listen_channels=[CHANNEL],
                send_channels=[CHANNEL],
            )
            # A second press of the same button may have added it meanwhile.
            with suppress(GraphNameConflictError):
                await lifecycle.add_creature(
                    self._service, guide.graph_id, reviewer, watched=True
                )
        for direction in ("listen", "send"):
            await topology.wire_creature(
                self._service, guide.graph_id, guide.creature_id, CHANNEL, direction
            )

    async def _come_back(self, guide: Any) -> str:
        store = guide.agent.session_store
        if store is None:
            raise InvalidRequestError("The practice session is not saved")
        path = store.path
        await lifecycle.stop_session(self._service, guide.graph_id)
        session = await resume_session(self._service, path)
        await asyncio.to_thread(finish, "session")
        return session.session_id

    def _speakers(self, guide: Any) -> list[str]:
        engine = host_engine_or_none(self._service)
        if CHANNEL not in engine.get_graph(guide.graph_id).channels:
            return []
        return [said.sender for said in engine.channel(guide.graph_id, CHANNEL).history]


def card(guide: Any, lang: str) -> dict[str, Any]:
    """What the guide is made of: its name, and one line for each part."""
    agent = guide.agent
    lang = language(lang)
    selector = getattr(agent, "llm_identifier", None)
    model = selector() if callable(selector) else ""
    asks = "ask" if approvals.asks() else "free"
    names = agent.registry.list_tools()
    tools = ", ".join(names[:_SHOWN_TOOLS])
    if more := len(names) - _SHOWN_TOOLS:
        tools = text("lesson.card.more", lang, tools=tools, count=more)
    return {
        "title": guide.name,
        "lines": [
            text("lesson.card.model", lang, model=model),
            text("lesson.card.tools", lang, tools=tools),
            text("default.folder.practice", lang, path=practice.practice_folder()),
            text(f"default.approvals.{asks}", lang),
        ],
    }


def is_at(creature: Any, home: Path) -> bool:
    """Whether ``creature`` was built from the folder ``home``."""
    path = getattr(creature.agent.config, "agent_path", None)
    return path is not None and Path(path).resolve() == home.resolve()


def _script_language(guide: Any, lang: str) -> str:
    """The demo answers only in the language it was started in."""
    selector = str(getattr(guide.agent.llm, "script_language", "") or "")
    return selector or language(lang)


__all__ = [
    "OPEN",
    "RESUME",
    "SEND",
    "Tutorial",
    "begin",
    "card",
    "finish",
    "go_on",
    "is_at",
    "leave",
    "outline",
]
