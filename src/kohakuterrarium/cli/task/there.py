"""A task, or the lines of standard input, for a session that runs in a KT server."""

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote

from kohakuterrarium.cli.task.answer import FAILED, give_account
from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.task.news import TaskNews
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.errors import KTError
from kohakuterrarium.terrarium.creature.naming import root_id
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.language import system_language
from kohakuterrarium.utils.stdin_line import piped_text

httpx = deferred_module("httpx")
_servers = deferred_module("kohakuterrarium.builtins.ktui.servers")

_EXIT = ("/exit", "/quit")


class _NotDone(KTError):
    """Why the server did not take the task or bring it to an end."""


def tasks_there(url: str, session_id: str, task: Task | None, file: Path | None) -> int:
    """Give the session its ``task``, or without one each line of standard input, as
    ``kt resume`` does here; the exit code. ``file`` is where the session is saved."""
    code = 0
    try:
        with _servers.ask(url, None) as http:
            place = _place(http, session_id)
            for one in [task] if task is not None else _lines():
                account, asked = _work(http, url, place, one)
                code = max(code, give_account(account, one, file, asked))
    except (_NotDone, httpx.HTTPError) as exc:
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
        return FAILED
    return code


def _lines() -> Iterator[Task]:
    """Each line of standard input as a task, up to ``/exit``."""
    for line in sys.stdin or ():
        text = piped_text(line).strip()
        if text.lower() in _EXIT:
            return
        if text:
            yield Task(text)


def _place(http: Any, session_id: str) -> str:
    """The address of tasks for the creature that a person would talk to."""
    session = quote(session_id, safe="")
    answer = http.get(f"/api/sessions/active/{session}")
    if not answer.is_success:
        raise _NotDone(_servers.refusal(answer))
    members = answer.json()["creatures"]
    lead = next((one["creature_id"] for one in members if one.get("is_root")), None)
    if lead is None:
        lead = root_id(
            (one["creature_id"], one["name"], bool(one.get("is_privileged")))
            for one in members
        )
    return f"/api/sessions/{session}/creatures/{quote(lead, safe='')}/task"


def _work(
    http: Any, url: str, place: str, task: Task
) -> tuple[dict[str, Any], list[str]]:
    """The account of ``task``, and the questions it was asked meanwhile."""
    news = TaskNews(task.background_wait, there=url)
    wait = task.background_wait
    body = {
        "text": task.text,
        "timeout": task.timeout,
        "background_wait": wait if wait is None else str(wait),
        "commands": task.commands,
        "language": system_language(),
    }
    # The pass of the app came with the first request; asking for it reads whole answers.
    passed = dict(http.auth.headers)
    with http.stream("POST", place, json=body, headers=passed, auth=None) as answer:
        if not answer.is_success:
            answer.read()
            raise _NotDone(_servers.refusal(answer))
        for line in answer.iter_lines():
            told = json.loads(line)
            if "done" in told:
                return told["done"], news.asked
            if "lost" in told:
                raise _NotDone(told["lost"])
            if "news" in told:
                news.tell(told)
    raise _NotDone(say("The KT server ended before the task was done."))


__all__ = ["tasks_there"]
