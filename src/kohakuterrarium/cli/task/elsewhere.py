"""A task for a session that a running KT has open: that KT works on it."""

import asyncio
import json
from pathlib import Path
from typing import Any

from kohakuterrarium.cli.resume_there import use_model, where_it_runs
from kohakuterrarium.cli.stopped import StoppedRun
from kohakuterrarium.cli.task import told
from kohakuterrarium.cli.task.answer import answered
from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.utils.deferred import deferred, deferred_module

httpx = deferred_module("httpx")
_servers = deferred_module("kohakuterrarium.builtins.ktui.servers")
outage_line = deferred("kohakuterrarium.builtins.command_words.outage:outage_line")
returns_line = deferred(
    "kohakuterrarium.builtins.command_words.turn_error:returns_line"
)

# A KT that works on a task gives a sign more often than this.
_SILENT_SECONDS = 60.0


class _NotDone(Exception):
    """Why the KT did not work on the task."""


def give_to_running(
    path: Path, task: Task, *, llm: str | None = None, elsewhere: bool = False
) -> int | None:
    """Give ``task`` to the KT that runs the session at ``path``, print the answer; the
    exit code. None when nobody has it open, or no KT that can be asked.

    ``elsewhere`` is a session of another machine.
    """
    there = where_it_runs(path, elsewhere=elsewhere)
    if there is None:
        return None
    url, session_id = there
    gets = "KT at {url} runs this session already, so it gets the task."
    told.tell(say(gets, url=url))
    stopped = StoppedRun(by_script=True)
    questions: list[str] = []
    try:
        if llm:
            _set_model(url, session_id, llm)
        with stopped.watched():
            facts = asyncio.run(_worked_on(url, session_id, task, questions))
    except KeyboardInterrupt:
        return stopped.told()
    except _NotDone as exc:
        told.tell(say("Error: {error}", error=reason(str(exc))))
        return told.FAILED
    except httpx.HTTPError:
        gone = "KT at {url} does not answer any more."
        told.tell(say("Error: {error}", error=say(gone, url=url)))
        return told.FAILED
    return answered(task, facts, path, questions)


def _set_model(url: str, session_id: str, llm: str) -> None:
    with _servers.ask(url, None) as http:
        if refused := use_model(http, session_id, llm):
            raise _NotDone(refused)


async def _worked_on(
    url: str, session_id: str, task: Task, questions: list[str]
) -> dict[str, Any]:
    """The facts of the work of the KT at ``url``; what it asks goes into ``questions``."""
    wait = task.background_wait
    order = {
        "text": task.text,
        "timeout": task.timeout,
        "background_wait": None if wait is None else str(wait),
        "commands": task.commands,
    }
    clock = asyncio.get_running_loop()
    started = clock.time()
    async with (
        _servers.client_of(url) as http,
        http.stream(
            "POST",
            f"/api/sessions/{session_id}/task",
            json=order,
            timeout=_SILENT_SECONDS,
        ) as answer,
    ):
        if not answer.is_success:
            await answer.aread()
            raise _NotDone(_servers.refusal(answer))
        async for line in answer.aiter_lines():
            frame = json.loads(line)
            match frame["type"]:
                case "done":
                    return frame["facts"]
                case "failed":
                    raise _NotDone(frame["error"])
                case "question":
                    questions.append(frame["question"])
                    asks = "It waits for your answer in KT at {url}: {question}"
                    told.tell(say(asks, url=url, question=frame["question"]))
                case "waits":
                    told.waits(task, frame["jobs"], clock.time() - started)
                case "servers":
                    stays = "Still running in KT, but only waiting for requests: {jobs}. The command does not wait for it."
                    told.tell(say(stays, jobs=", ".join(frame["jobs"])))
                    told.wait_for_servers()
                case "outage":
                    told.tell(outage_line(frame["outage"]))
                case "returns":
                    told.tell(returns_line(frame["at"]))
                case "note":
                    told.tell(frame["text"])
    raise httpx.RemoteProtocolError("the answer broke off")


__all__ = ["give_to_running"]
