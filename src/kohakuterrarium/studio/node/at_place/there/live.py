"""What goes on for the user at this place: a terminal, a watch on a folder, ``!`` lines."""

import asyncio
import json
import os
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.subprocess.user_line import UserLine
from kohakuterrarium.hypha.there.calls import folder_here
from kohakuterrarium.hypha.there.streams import Port
from kohakuterrarium.studio.node.attach.pty.router import pty_session

# Generated folders; hidden ones are left out as well.
GENERATED = frozenset({"node_modules", "__pycache__", "venv"})
LOOK_S = 2.0
# A look may use so small a part of the time.
SHARE = 20
MOST_FILES = 20_000
KEPT_LINES = 40

_lines: dict[str, UserLine] = {}
_known = asyncio.Condition()


class _Socket:
    """A port as the part of a websocket that a terminal uses."""

    def __init__(self, port: Port) -> None:
        self._port = port

    async def send_json(self, frame: dict[str, Any]) -> None:
        await self._port.send(frame)

    async def receive_text(self) -> str:
        return json.dumps(await self._port.receive())

    async def close(self) -> None:
        return None


async def terminal(port: Port, folder: str) -> None:
    """A shell in ``folder`` for the user."""
    await pty_session(_Socket(port), str(folder_here(folder)))


def _seen(root: str) -> dict[str, tuple[int, int]]:
    """Time and size of each file that a view of ``root`` shows (blocking)."""
    found: dict[str, tuple[int, int]] = {}
    waiting = [root]
    while waiting and len(found) < MOST_FILES:
        try:
            entries = list(os.scandir(waiting.pop()))
        except OSError:
            continue
        for one in entries:
            if one.name.startswith(".") or one.name in GENERATED:
                continue
            try:
                if one.is_dir(follow_symlinks=False):
                    waiting.append(one.path)
                stat = one.stat(follow_symlinks=False)
                found[one.path] = (
                    0 if one.is_dir() else stat.st_mtime_ns,
                    stat.st_size,
                )
            except OSError:
                continue
    return found


async def watch(port: Port, folder: str) -> None:
    """Send the changes in ``folder`` until KT stops it."""
    root = str(folder_here(folder))
    if not os.path.isdir(root):
        await port.send({"type": "error", "text": f"Not a directory: {root}"})
        return
    clock = asyncio.get_running_loop().time
    began = clock()
    before = await asyncio.to_thread(_seen, root)
    await port.send({"type": "ready", "root": root})
    while True:
        await asyncio.sleep(max(LOOK_S, (clock() - began) * SHARE))
        began = clock()
        now = await asyncio.to_thread(_seen, root)
        batch = [
            {"path": str(Path(path).relative_to(root)), "abs_path": path, "action": how}
            for path in sorted(before.keys() | now.keys())
            if (how := _change(before.get(path), now.get(path)))
        ]
        before = now
        if batch:
            await port.send({"type": "change", "changes": batch})


def _change(before: tuple | None, now: tuple | None) -> str:
    if before == now:
        return ""
    return "added" if before is None else "deleted" if now is None else "modified"


async def run_line(number: str, line: str, folder: str) -> None:
    """Run a ``!`` line of the user to its end; cancelled, it is ended."""
    while len(_lines) >= KEPT_LINES:
        _lines.pop(next(iter(_lines)))
    running = _lines[number] = UserLine(line, str(folder_here(folder)), apart=True)
    async with _known:
        _known.notify_all()
    await running.run()


async def line_news(number: str, after: int, seconds: float) -> dict[str, Any]:
    """What a line wrote from ``after`` on and how it stands, as ``UserLine.news``."""
    async with _known:
        await asyncio.wait_for(_known.wait_for(lambda: number in _lines), 10.0)
    return await _lines[number].news(after, seconds)


async def stop_line(number: str) -> None:
    """End a line and what it started."""
    if number in _lines:
        _lines[number].stop()


__all__ = ["line_news", "run_line", "stop_line", "terminal", "watch"]
