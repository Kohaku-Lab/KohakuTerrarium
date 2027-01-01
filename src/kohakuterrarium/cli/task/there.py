"""A task, or the lines of standard input, for a session that runs in another KT."""

import asyncio
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.cli.task.answer import FAILED, answered
from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.task.news import TaskNews
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.network.address import named
from kohakuterrarium.utils.stdin_line import next_line, piped_text
from kohakuterrarium.utils.wording.language import system_language

httpx = deferred_module("httpx")
_servers = deferred_module("kohakuterrarium.terminal.ktui.remote.servers")

_EXIT = ("/exit", "/quit")
# A KT that works on a task gives a sign more often than this.
_SILENT_SECONDS = 60.0


class _NotDone(Exception):
    """Why the KT did not take the task or bring it to an end."""


def tasks_there(url: str, session_id: str, task: Task | None, file: Path | None) -> int:
    """Give the session at ``url`` its ``task``, or without one each line of standard
    input, and print the answers; the exit code. ``file`` is where the session is saved.
    """
    code = 0
    try:
        for one in [task] if task is not None else _lines():
            news = TaskNews(one.background_wait, there=url)
            facts = asyncio.run(_worked_on(url, session_id, one, news))
            code = max(code, answered(one, facts, file, news.asked))
    except _NotDone as exc:
        why = reason(str(exc))
    except httpx.HTTPError:
        why = say("KT at {url} does not answer any more.", url=url)
    else:
        return code
    print(say("Error: {error}", error=why), file=sys.stderr)
    return FAILED


def _lines() -> Iterator[Task]:
    """Each line of standard input as a task, up to one that ends the talk."""
    while line := _next_line():
        text = piped_text(line).strip()
        if text.lower() in _EXIT:
            return
        if text:
            yield Task(text)
        if text.lower() == "/stop":
            return


def _next_line() -> str:
    """The next line of standard input, "" at its end. Ctrl+C ends the wait for it."""
    if sys.stdin is None:
        return ""
    return asyncio.run(next_line(sys.stdin.readline, asyncio.Event())) or ""


async def _worked_on(
    url: str, session_id: str, task: Task, news: TaskNews
) -> dict[str, Any]:
    """What the work of the KT at ``url`` came to, the facts of an ``Account``."""
    wait = task.background_wait
    order = {
        "text": task.text,
        "timeout": task.timeout,
        "background_wait": None if wait is None else str(wait),
        "commands": task.commands,
        "language": system_language(),
    }
    async with (
        _servers.client_of(url) as http,
        http.stream(
            "POST",
            f"/api/sessions/{named(session_id)}/task",
            json=order,
            timeout=_SILENT_SECONDS,
        ) as answer,
    ):
        if not answer.is_success:
            await answer.aread()
            raise _NotDone(_servers.refusal(answer))
        async for line in answer.aiter_lines():
            match json.loads(line):
                case {"done": facts}:
                    return facts
                case {"lost": why}:
                    raise _NotDone(why)
                case {"news": _} as told:
                    news.tell(told)
    raise httpx.RemoteProtocolError("the answer broke off")


__all__ = ["tasks_there"]
