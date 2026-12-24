"""The plain state a :class:`CreatureView` keeps beside its document: token usage, running
jobs, and the messages the message actions (copy, edit, retry, versions) act on."""

import time
from dataclasses import dataclass, field
from typing import Any

from kohakutui.ui import Node

from kohakuterrarium.builtins.ktui.words import say

# keys on a message in full-screen navigation (ctrl+↑ or a click): copy, edit, retry, versions
USER_ACTIONS = [
    {"key": "c", "label": "copy", "value": "msg:copy"},
    {"key": "e", "label": "edit", "value": "msg:edit"},
    {"key": "r", "label": "retry", "value": "msg:retry"},
]
REPLY_ACTIONS = [
    {"key": "c", "label": "copy", "value": "msg:copy"},
    {"key": "r", "label": "retry", "value": "msg:retry"},
]
VERSION_ACTIONS = [
    {"key": "[", "label": "older version", "value": "msg:prev"},
    {"key": "]", "label": "newer version", "value": "msg:next"},
]


def named(actions: list[dict]) -> list[dict]:
    """``actions`` with their labels in the language of the user."""
    return [{**action, "label": say(action["label"])} for action in actions]


@dataclass
class Message:
    """A user message or reply in the transcript: what copy / edit / retry act on."""

    kind: str  # "user" | "assistant"
    text: str
    turn: int | None
    node: Node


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
    # since when it waits, for the user or another job, and how long it did before
    _waits_since: float = field(default_factory=time.monotonic)
    _waited: float = 0.0
    # the ``UserCommand`` it is, when the user runs it and not the creature
    by_user: Any = None

    @property
    def where(self) -> str:
        """Where it runs, or what it waits for."""
        if self.asks:
            return say("waiting for your answer")
        if self.waiting_for:
            return say("waiting for {name}", name=self.waiting_for)
        return say("background" if self.background else "foreground")

    @property
    def waits(self) -> bool:
        return self.asks or bool(self.waiting_for)

    def now(self, **waits: Any) -> None:
        """What it waits for from now on: ``asks``, ``waiting_for`` and ``holder``."""
        waited, at = self.waits, time.monotonic()
        for name, value in waits.items():
            setattr(self, name, value)
        if self.waits and not waited:
            self._waits_since = at
        elif waited and not self.waits:
            self._waited += at - self._waits_since

    def took(self) -> float:
        """How long it ran, without the time it waited."""
        end = self._waits_since if self.waits else self.ended or time.monotonic()
        return max(0.0, end - self.started - self._waited)

    def so_far(self) -> float:
        """How long it does what :attr:`where` says."""
        return time.monotonic() - self._waits_since if self.waits else self.took()
