"""Answer the requests of KohakuTerrarium from stdin until it closes."""

import asyncio
import base64
import json
import os
import sys
import threading
from collections.abc import Awaitable, Callable
from contextlib import AbstractContextManager
from functools import partial
from typing import Any, Protocol, TextIO

from kohakuterrarium.computer.sound.live import Listeners

Answer = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class HandError(Exception):
    """Something the desk cannot do; the text says what."""


class UserWorksError(HandError):
    """The user is busy in the window; ``title`` names it, and nothing was done."""

    def __init__(self, title: str) -> None:
        super().__init__(f"the user works in {title!r}")
        self.title = title


class View(Protocol):
    """The live picture; ``beside`` is entered while another request is done."""

    async def answer(self, request: dict[str, Any]) -> dict[str, Any]: ...

    def beside(self, request: dict[str, Any]) -> AbstractContextManager[None]: ...


def open_answers() -> TextIO:
    """Where the answers go; what else is printed goes to stderr from now on."""
    answers = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    return answers


def _read(
    loop: asyncio.AbstractEventLoop,
    requests: asyncio.Queue,
    stop: threading.Event,
    look: Callable[[dict[str, Any]], None],
    hear: Callable[[dict[str, Any]], None],
) -> None:
    """Queue the requests; ``cancel`` and the end of the input stop the running one.

    A ``view`` goes to ``look`` and a ``hear`` to ``hear``, as picture and sound have to
    go on while a step runs.
    """
    for line in sys.stdin:
        request = json.loads(line)
        if request["op"] == "cancel":
            stop.set()
        elif request["op"] == "view":
            loop.call_soon_threadsafe(look, request)
        elif request["op"] == "hear":
            hear(request)
        else:
            loop.call_soon_threadsafe(requests.put_nowait, request)
    stop.set()
    loop.call_soon_threadsafe(requests.put_nowait, None)


async def _answered(answer: Answer, request: dict[str, Any]) -> dict[str, Any]:
    try:
        said = await answer(request)
    except UserWorksError as exc:
        return {"busy": exc.title}
    except HandError as exc:
        return {"error": str(exc)}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    if isinstance(said.get("data"), bytes):
        said["data"] = base64.b64encode(said["data"]).decode("ascii")
    return said


async def serve(
    answers: TextIO,
    answer: Answer,
    view: View,
    end: Callable[[], list[str]],
    stop: threading.Event,
    listeners: Listeners,
) -> None:
    """Do one request after the other; ``end`` closes the programs (blocking) and says
    which windows stay. ``stop`` is set while the running request is to give up."""
    requests: asyncio.Queue = asyncio.Queue()
    looks: set[asyncio.Task] = set()

    writing = threading.Lock()

    def tell(answer: dict[str, Any]) -> None:
        with writing:
            answers.write(json.dumps(answer) + "\n")
            answers.flush()

    def write(request: dict[str, Any], said: dict[str, Any]) -> None:
        tell({"id": request["id"], **said})

    async def show(request: dict[str, Any]) -> None:
        write(request, await _answered(view.answer, request))

    def look(request: dict[str, Any]) -> None:
        looks.add(task := asyncio.create_task(show(request)))
        task.add_done_callback(looks.discard)

    hear = partial(listeners.serve, write=tell)
    reader = (asyncio.get_running_loop(), requests, stop, look, hear)
    threading.Thread(target=_read, args=reader, daemon=True).start()
    left = None
    while (request := await requests.get()) is not None:
        if request["op"] == "ready":
            stop.clear()
        if request["op"] == "finish":
            left = await asyncio.to_thread(end)
            said = {"left": left}
        else:
            with view.beside(request):
                said = await _answered(answer, request)
        write(request, said)
    listeners.close()
    if left is None:
        end()
