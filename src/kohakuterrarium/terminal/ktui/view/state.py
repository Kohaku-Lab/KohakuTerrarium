"""The plain state a :class:`CreatureView` keeps beside its document: token usage, running
jobs, and the messages the message actions (copy, edit, retry, versions) act on."""

import time
from dataclasses import dataclass, field
from typing import Any

from kohakutui.ui import Node

from kohakuterrarium.builtins.command_words.silence import silence_line
from kohakuterrarium.terminal.ktui.words import say

# keys on a message in full-screen navigation (ctrl+↑ or a click): copy, answer, edit, retry, versions
ANSWER = {"key": "a", "label": "answer", "value": "msg:answer"}
USER_ACTIONS = [
    {"key": "c", "label": "copy", "value": "msg:copy"},
    ANSWER,
    {"key": "e", "label": "edit", "value": "msg:edit"},
    {"key": "r", "label": "retry", "value": "msg:retry"},
]
REPLY_ACTIONS = [
    {"key": "c", "label": "copy", "value": "msg:copy"},
    ANSWER,
    {"key": "r", "label": "retry", "value": "msg:retry"},
]
VERSION_ACTIONS = [
    {"key": "[", "label": "older version", "value": "msg:prev"},
    {"key": "]", "label": "newer version", "value": "msg:next"},
]


def named(actions: list[dict]) -> list[dict]:
    """``actions`` with their labels in the language of the user."""
    return [{**action, "label": say(action["label"])} for action in actions]


class AtLimit:
    """What a conversation knows of the limit its creature stopped at, live and in a replay."""

    # a limit ended its last turn (True) or only the side conversation with this ID, and
    # the user can allow more
    more: bool | str = False

    def went_on(self) -> None:
        """The creature said or did something, so no limit holds its turns. A turn that a
        limit let do nothing does not come here."""
        if self.more is True:
            self.more = False


@dataclass
class Message:
    """A user message or reply in the transcript: what copy / edit / retry act on."""

    kind: str  # "user" | "assistant"
    text: str
    turn: int | None
    node: Node
    # Who was the user then, when that was somebody else.
    by: str | None = None
    # The earlier message that this one answers.
    quote: dict[str, Any] | None = None


@dataclass
class Job:
    """A tool call or sub-agent, foreground or background, running until ``ended``."""

    job_id: str
    name: str
    kind: str
    detail: str = ""
    background: bool = False
    started: float = field(default_factory=time.monotonic)
    # the call's arguments (file tools draw their diff from them)
    args: Any = None
    ended: float | None = None
    # ok | error | interrupted, and what the call returned, once it ended
    status: str = "running"
    output: str = ""
    # the job whose lock it waits for, as the user reads it
    waiting_for: str = ""
    # that job's id
    holder: str = ""
    # it runs once the user has allowed it
    asks: bool = False
    # its request that a service has not begun to answer
    silence: dict[str, Any] | None = None
    # the machine it runs on, while that is away
    away: str = ""
    _away_since: float = 0.0
    # since when it waits, for the user or another job, and how long it did before
    _waits_since: float = field(default_factory=time.monotonic)
    _waited: float = 0.0
    # the ``UserCommand`` it is, when the user runs it and not the creature
    by_user: Any = None

    @property
    def where(self) -> str:
        """Where it runs, or what it waits for."""
        if self.away:
            return say("waiting for {name}", name=self.away)
        if self.asks:
            return say("waiting for your answer")
        if self.waiting_for:
            return say("waiting for {name}", name=self.waiting_for)
        if self.silence:
            return silence_line(self.silence, say)
        return say("background" if self.background else "foreground")

    @property
    def told(self) -> str:
        """What its call says of it beside its name: empty while it simply runs."""
        return self.where if self.waits or self.silence else ""

    @property
    def waits(self) -> bool:
        return self._held or bool(self.away)

    @property
    def _held(self) -> bool:
        """Whether it does not run until something happens."""
        return self.asks or bool(self.waiting_for)

    def now(self, **waits: Any) -> None:
        """What it waits for from now on: ``asks``, ``waiting_for`` and ``holder``."""
        held, at = self._held, time.monotonic()
        for name, value in waits.items():
            setattr(self, name, value)
        if self._held and not held:
            self._waits_since = at
        elif held and not self._held:
            self._waited += at - self._waits_since

    def leaves(self, machine: str, since: float) -> None:
        """``machine``, which it runs on, is away ``since`` then, in seconds since the
        epoch; empty: it is back. The call itself may go on there."""
        self.away = machine
        gone = max(0.0, time.time() - since) if since else 0.0
        self._away_since = max(self.started, time.monotonic() - gone)

    def took(self) -> float:
        """How long it ran, without the time it waited."""
        end = self._waits_since if self._held else self.ended or time.monotonic()
        return max(0.0, end - self.started - self._waited)

    def so_far(self) -> float:
        """How long it does what :attr:`where` says."""
        if self.away:
            return time.monotonic() - self._away_since
        return time.monotonic() - self._waits_since if self._held else self.took()
