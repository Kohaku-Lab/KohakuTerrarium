"""What a task tells on standard error while it works: ``terrarium.task.news`` in words."""

import math
import sys
from typing import Any

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.deferred import deferred

said_prompt = deferred("kohakuterrarium.terminal.ktui.questions:said_prompt")
outage_line = deferred("kohakuterrarium.builtins.command_words.outage:outage_line")
said_error = deferred("kohakuterrarium.builtins.command_words.turn_error:said_error")
returns_line = deferred(
    "kohakuterrarium.builtins.command_words.turn_error:returns_line"
)

LEFT = (
    "Still running, but only waiting for requests: {jobs}. The run does not "
    "wait for it and ends it."
)
_LEFT_THERE = (
    "Still running, but only waiting for requests: {jobs}. The command does not wait "
    "for it; it goes on in KT."
)
_WAIT_BY_COMMAND = (
    "To have KT wait for the service instead, run {command} or write `outage: true` "
    "under `controller:` in the creature's config."
)
_WAIT_BY_CONFIG = (
    "To have KT wait for the service instead, write `outage: true` under `controller:` "
    "in the creature's config."
)
_AWAY = "There is no connection to {machine} at the moment. The answer comes once it is back."


class TaskNews:
    """Prints the news of a task that waits up to ``background_wait`` seconds.

    ``there`` is the address of the running KT that has the creature, where its questions
    are answered; without one nobody answers them. ``asked`` collects the questions.
    """

    def __init__(self, background_wait: float | None = None, there: str = "") -> None:
        self._wait, self._there = background_wait, there
        self.asked: list[str] = []

    def tell(self, news: dict[str, Any]) -> None:
        match news["news"]:
            case "waiting":
                _print(self._waiting(news["jobs"], news["seconds"]))
            case "left":
                jobs = ", ".join(news["jobs"])
                _print(say(_LEFT_THERE if self._there else LEFT, jobs=jobs))
                _print(say("To wait for it: --task-background-wait inf"))
            case "question":
                self._question(news)
            case "away":
                _print(say(_AWAY, machine=news["machine"]))
            case "back":
                _print(say("{machine} is back.", machine=news["machine"]))
            case _:
                tell_trouble(news)

    def _waiting(self, jobs: list[str], seconds: float) -> str:
        wait, hours = self._wait, int(seconds // 3600)
        if hours:
            text = "Still waiting after {hours} h for background work: {jobs}"
        elif wait is None or math.isinf(wait):
            text = "Waiting for background work: {jobs}"
        else:
            text = "Waiting up to {seconds} s for background work (--task-background-wait): {jobs}"
        values = {"hours": hours, "seconds": f"{wait or 0:g}"}
        return say(text, jobs=", ".join(jobs), **values)

    def _question(self, news: dict[str, Any]) -> None:
        question = news["question"]
        if self._there:
            self.asked.append(question)
            waits = "It asks: {question}\nThe answer is given in KT: {url}"
            _print(say(waits, question=_worded(news), url=self._there))
        elif not news["answered"]:
            self.asked.append(question)
            tell_unanswered(news)


def _worded(news: dict[str, Any]) -> str:
    """The question in the language of the terminal."""
    return said_prompt(news.get("payload") or {}) or news["question"]


def tell_unanswered(news: dict[str, Any]) -> None:
    _print(say("Nobody is here to answer: {question}", question=_worded(news)))


def tell_trouble(news: dict[str, Any]) -> None:
    """Say that a service is waited for, that a turn failed, or what the session says."""
    match news["news"]:
        case "outage":
            _print(outage_line(news["outage"]))
        case "returns":
            _print(returns_line(news["at"]))
        case "file":
            _print(news["text"])
        case "failed":
            kind, text = said_error(
                "", news["error"], refusal=news["refusal"], script=True
            )
            why = f"{kind}\n{text}" if kind else news["text"]
            why = with_way_to_wait(reason(why), news.get("waiting_off"))
            _print(say("Error: {error}", error=why))


def with_way_to_wait(error: str, waiting_off: str | None) -> str:
    """``error`` of a turn, with the setting that would have had it wait for the service.

    ``waiting_off`` is that of ``core.recovery.outage.Tries``.
    """
    if waiting_off is None:
        return error
    command = to_run(f"kt config provider outage {waiting_off} on")
    text = _WAIT_BY_COMMAND if waiting_off else _WAIT_BY_CONFIG
    return f"{error}\n{say(text, command=command)}"


def _print(text: str) -> None:
    print(text, file=sys.stderr)


__all__ = ["LEFT", "TaskNews", "tell_trouble", "tell_unanswered", "with_way_to_wait"]
