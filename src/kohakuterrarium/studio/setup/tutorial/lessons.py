"""The five lessons: what each one asks for, and how the session tells that it happened."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.llm.demo.script import CHECK_DONE, CHECK_TOOL
from kohakuterrarium.studio.setup.tutorial.practice import GUIDE

SEND, OPEN, RESUME = "send", "open", "resume"


@dataclass(frozen=True)
class Step:
    """One thing to do. ``name`` is the message of the script for ``send``."""

    kind: str
    name: str


@dataclass(frozen=True)
class Scene:
    """What a lesson looks at: the guide's messages and who spoke in the channel."""

    messages: tuple[Any, ...] = ()
    speakers: tuple[str, ...] = ()


@dataclass(frozen=True)
class Lesson:
    """``happened`` is None when only the screen can tell."""

    id: str
    steps: tuple[Step, ...]
    happened: Callable[[Scene], bool] | None = None
    second: Callable[[Scene], bool] | None = None

    def step(self, scene: Scene) -> Step:
        """What comes next in this lesson."""
        later = self.second is not None and self.second(scene)
        return self.steps[1 if later else 0]


def scene_of(agent: Any, speakers: Iterable[str] = ()) -> Scene:
    """The scene around the guide's ``agent``."""
    messages = agent.controller.conversation.get_messages()
    return Scene(tuple(messages), tuple(speakers))


def _answered(scene: Scene) -> bool:
    return any(m.role == "assistant" and _text(m).strip() for m in scene.messages)


def _write_settled(scene: Scene) -> bool:
    return any(m.role == "tool" and m.name == "write" for m in scene.messages)


def _other_spoke(scene: Scene) -> bool:
    return any(speaker != GUIDE for speaker in scene.speakers)


def _check_runs(scene: Scene) -> bool:
    """Whether the newest check has no result yet."""
    running = False
    for message in scene.messages:
        if _starts_check(message):
            running = True
        elif CHECK_DONE in _text(message):
            running = False
    return running


def _answered_meanwhile(scene: Scene) -> bool:
    """Whether the user got an answer between the start of a check and its result."""
    running = asked = False
    for message in scene.messages:
        if _starts_check(message):
            running, asked = True, False
        elif CHECK_DONE in _text(message):
            running = False
        elif message.role == "user":
            asked = running
        elif running and asked and message.role == "assistant":
            if _text(message).strip():
                return True
    return False


def _starts_check(message: Any) -> bool:
    return message.role == "tool" and message.name == CHECK_TOOL


def _text(message: Any) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return "\n".join(str(getattr(part, "text", "") or "") for part in content or ())


LESSONS = (
    Lesson("creature", (Step(SEND, "look"), Step(OPEN, "creature")), second=_answered),
    Lesson("approval", (Step(SEND, "list"),), _write_settled),
    Lesson("channel", (Step(SEND, "review"),), _other_spoke),
    Lesson(
        "background",
        (Step(SEND, "check"), Step(SEND, "meanwhile")),
        _answered_meanwhile,
        second=_check_runs,
    ),
    Lesson("session", (Step(RESUME, "session"),)),
)


def lesson(name: str) -> Lesson | None:
    """The lesson ``name``, or None."""
    return next((item for item in LESSONS if item.id == name), None)


def following(name: str) -> str:
    """The id of the lesson after ``name``; empty after the last one."""
    ids = [item.id for item in LESSONS]
    return next(iter(ids[ids.index(name) + 1 :]), "") if name in ids else ""


def all_taken(done: Iterable[str]) -> bool:
    """Whether somebody whose lessons ``done`` are has been through to the last one."""
    return LESSONS[-1].id in done


__all__ = [
    "LESSONS",
    "OPEN",
    "RESUME",
    "SEND",
    "Lesson",
    "Scene",
    "all_taken",
    "following",
    "lesson",
    "scene_of",
]
