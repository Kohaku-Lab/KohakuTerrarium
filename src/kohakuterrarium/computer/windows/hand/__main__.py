"""Answer requests from stdin until it closes: ``python -m …computer.windows.hand``."""

import asyncio
import base64
import json
import os
import sys
import threading
from typing import Any

from kohakuterrarium.computer.windows.hand.api import WindowsApi
from kohakuterrarium.computer.windows.hand.desk import FrontGuard, OwnDesk
from kohakuterrarium.computer.windows.hand.driver import Driver
from kohakuterrarium.computer.windows.hand.hand import Hand, HandError
from kohakuterrarium.computer.windows.hand.scripts import run_script


def _read(
    loop: asyncio.AbstractEventLoop, requests: asyncio.Queue, stop: threading.Event
) -> None:
    """Queue the requests; ``cancel`` and the end of the input stop the running one."""
    for line in sys.stdin:
        request = json.loads(line)
        if request["op"] == "cancel":
            stop.set()
        else:
            loop.call_soon_threadsafe(requests.put_nowait, request)
    stop.set()
    loop.call_soon_threadsafe(requests.put_nowait, None)


async def _answered(hand: Hand, request: dict[str, Any]) -> dict[str, Any]:
    try:
        said = await hand.answer(request)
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
    api = WindowsApi()
    api.bind_children()
    driver = await Driver.start()
    stop, requests = threading.Event(), asyncio.Queue()
    hand = Hand(OwnDesk(api), driver, run_script, stop)
    FrontGuard(api).start()
    reader = (asyncio.get_running_loop(), requests, stop)
    threading.Thread(target=_read, args=reader, daemon=True).start()
    while (request := await requests.get()) is not None:
        if request["op"] == "ready":
            stop.clear()
        answer = {"id": request["id"], **await _answered(hand, request)}
        answers.write(json.dumps(answer) + "\n")
        answers.flush()


if __name__ == "__main__":
    asyncio.run(main())
