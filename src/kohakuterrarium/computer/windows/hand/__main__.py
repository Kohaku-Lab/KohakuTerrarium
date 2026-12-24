"""Answer requests from stdin until it closes: ``python -m …computer.windows.hand``."""

import asyncio
import base64
import json
import os
import sys
import threading
from collections.abc import Awaitable, Callable
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.windows.hand.api import WindowsApi
from kohakuterrarium.computer.windows.hand.arrivals import Arrivals
from kohakuterrarium.computer.windows.hand.desk import WindowsDesk
from kohakuterrarium.computer.windows.hand.documents import Documents
from kohakuterrarium.computer.windows.hand.driver import Driver
from kohakuterrarium.computer.windows.hand.entrance.entrances import Entrances
from kohakuterrarium.computer.windows.hand.hand import (
    Hand,
    HandError,
    UserWorksError,
)
from kohakuterrarium.computer.windows.hand.leaving import close_programs
from kohakuterrarium.computer.windows.hand.menus import Menus, WindowsMenus
from kohakuterrarium.computer.windows.hand.opening.opener import Opener
from kohakuterrarium.computer.windows.hand.own.keyboard import Keyboard
from kohakuterrarium.computer.windows.hand.own.mouse import Mouse
from kohakuterrarium.computer.windows.hand.own.pages import ScrolledPages
from kohakuterrarium.computer.windows.hand.own.popups import Popups
from kohakuterrarium.computer.windows.hand.prints import Print
from kohakuterrarium.computer.windows.hand.scripts import run_script
from kohakuterrarium.computer.windows.hand.scrolling import Scrolling
from kohakuterrarium.computer.windows.hand.tabs import WindowTabs
from kohakuterrarium.computer.windows.hand.user import (
    FrontGuard,
    UserWatch,
    keep_looking,
)
from kohakuterrarium.computer.windows.hand.view import DeskView
from kohakuterrarium.computer.windows.hand.words import WordReader

Answer = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


def _read(
    loop: asyncio.AbstractEventLoop,
    requests: asyncio.Queue,
    stop: threading.Event,
    look: Callable[[dict[str, Any]], None],
) -> None:
    """Queue the requests; ``cancel`` and the end of the input stop the running one.

    A ``view`` goes to ``look``, as the picture has to go on while a step runs.
    """
    for line in sys.stdin:
        request = json.loads(line)
        if request["op"] == "cancel":
            stop.set()
        elif request["op"] == "view":
            loop.call_soon_threadsafe(look, request)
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


async def main() -> None:
    answers = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
    # nothing else may write between the answers
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    networks = os.environ.get("KT_READER", "")
    # meant for this process alone, not for what a script starts
    for name in ("__PYVENV_LAUNCHER__", "PYTHONPATH", "KT_READER"):
        os.environ.pop(name, None)
    api = WindowsApi()
    api.bind_children()
    driver = await Driver.start()
    stop, requests = threading.Event(), asyncio.Queue()
    user = UserWatch(api)
    arrivals = Arrivals(api, untouched_s=user.untouched_s)
    desk = WindowsDesk(api, arrivals, Documents(WindowTabs()))
    read = WordReader(Path(networks)).lines
    script = partial(run_script, api)
    entrances = Entrances(api)
    quiet = {"menus": Menus(WindowsMenus()), "scrolling": Scrolling(api)}
    quiet |= {"keyboard": Keyboard(api), "mouse": Mouse(api)}
    quiet |= {"popups": Popups(api), "pages": ScrolledPages(api)}
    quiet |= {"entrances": entrances}
    quiet |= {"opener": Opener(desk, arrivals, entrances, stop)}
    hand = Hand(desk, user, driver, script, stop, arrivals, read, **quiet)
    keep_looking(
        user.look, arrivals.look, FrontGuard(api, desk).look, closely=desk.is_at_work
    )
    # apart from the others, as a program may be slow to answer
    keep_looking(desk.meet_new)
    view = DeskView(desk, driver, Print, api)
    looks: set[asyncio.Task] = set()

    def write(request: dict[str, Any], said: dict[str, Any]) -> None:
        answers.write(json.dumps({"id": request["id"], **said}) + "\n")
        answers.flush()

    async def show(request: dict[str, Any]) -> None:
        write(request, await _answered(view.answer, request))

    def look(request: dict[str, Any]) -> None:
        looks.add(task := asyncio.create_task(show(request)))
        task.add_done_callback(looks.discard)

    reader = (asyncio.get_running_loop(), requests, stop, look)
    threading.Thread(target=_read, args=reader, daemon=True).start()
    left = None
    while (request := await requests.get()) is not None:
        if request["op"] == "ready":
            stop.clear()
        if request["op"] == "finish":
            left = await asyncio.to_thread(close_programs, api, desk)
            said = {"left": left}
        else:
            with view.beside(request):
                said = await _answered(hand.answer, request)
        write(request, said)
    if left is None:
        close_programs(api, desk)


if __name__ == "__main__":
    asyncio.run(main())
