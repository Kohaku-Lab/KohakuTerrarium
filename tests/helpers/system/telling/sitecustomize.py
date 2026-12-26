"""Has a KT process of a test say which requests are open, and where each one waits.

Python loads it at its start when this folder is on ``PYTHONPATH``. Once the file
``KT_TEST_TELL`` is there, each process writes ``<that file>.<pid>``: the method, the route
and the age of each open request with the lines of KT it waits in, and where the main
thread is. It names no value: not a query, a body, a header or an id.
"""

import asyncio
import os
import sys
import threading
import time
from pathlib import Path

_LOOKS_EVERY = 0.2
_LINES = 5
_CYCLES = (
    "uvicorn.protocols.http.httptools_impl",
    "uvicorn.protocols.http.h11_impl",
)
# Since when each request is open, its scope and its task.
_open: dict[int, tuple[float, dict, asyncio.Task]] = {}


def _note_requests_of(cycle: type) -> None:
    run = cycle.run_asgi

    async def run_asgi(self, app):
        _open[id(self)] = time.monotonic(), self.scope, asyncio.current_task()
        try:
            await run(self, app)
        finally:
            _open.pop(id(self), None)

    cycle.run_asgi = run_asgi


def _route(scope: dict) -> str:
    found = getattr(scope.get("route"), "path", "")
    # What was not routed yet may have a code in its path.
    return found or "/".join(scope["path"].split("/")[:3]) + "/..."


def _line(frame, number: int) -> str:
    file = Path(frame.f_code.co_filename)
    return f"{'/'.join(file.parts[-3:])}:{number} {frame.f_code.co_name}"


def _waits_in(task: asyncio.Task) -> list[str]:
    lines, at = [], task.get_coro()
    while at is not None:
        kind = next((k for k in ("cr", "gi", "ag") if hasattr(at, f"{k}_frame")), "")
        frame = getattr(at, f"{kind}_frame", None) if kind else None
        if frame is not None and "kohakuterrarium" in frame.f_code.co_filename:
            lines.append(_line(frame, frame.f_lineno))
        at = getattr(at, "gi_yieldfrom" if kind == "gi" else f"{kind}_await", None)
    return lines[-_LINES:]


def _main_thread() -> list[str]:
    frame, lines = sys._current_frames().get(threading.main_thread().ident), []
    while frame is not None and len(lines) < 3:
        lines.append(_line(frame, frame.f_lineno))
        frame = frame.f_back
    return lines


def _told() -> str:
    now, said = time.monotonic(), []
    for since, scope, task in sorted(_open.copy().values(), key=lambda one: one[0]):
        said.append(f"{now - since:6.1f} s  {scope['method']} {_route(scope)}")
        said += [f"           in {line}" for line in _waits_in(task)]
    said = said or ["no request is open"]
    who = "the server" if "kohakuterrarium.api.app" in sys.modules else "beside it"
    place = " < ".join(_main_thread())
    return "\n".join([f"{who} ({os.getpid()}), now in {place}", *said])


def _watch(asked: Path) -> None:
    waiting = set(_CYCLES)
    while True:
        for name in [one for one in waiting if one in sys.modules]:
            cycle = getattr(sys.modules[name], "RequestResponseCycle", None)
            if cycle is not None:
                _note_requests_of(cycle)
                waiting.discard(name)
        if asked.exists():
            answer = asked.with_name(f"{asked.name}.{os.getpid()}")
            if not answer.exists():
                made = answer.with_name(f"{answer.name}.new")
                try:
                    text = _told()
                except Exception as exc:
                    text = f"it cannot say: {type(exc).__name__}"
                made.write_text(text, encoding="utf-8")
                made.replace(answer)
        time.sleep(_LOOKS_EVERY)


if _place := os.environ.get("KT_TEST_TELL"):
    threading.Thread(target=_watch, args=(Path(_place),), daemon=True).start()
