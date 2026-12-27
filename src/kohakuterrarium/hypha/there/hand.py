"""Answers KT at the other place until the line closes."""

import asyncio
import getpass
import importlib
import inspect
import json
import os
import platform
import queue
import shutil
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path
from typing import Any

from kohakuterrarium.hypha.frames import frame, read_frame
from kohakuterrarium.hypha.there.state import CREATURES
from kohakuterrarium.hypha.there.streams import Port

# Without a sign of KT for so long, the hand ends itself and what it runs.
SILENCE_S = 60.0
LOOK_S = 5.0
END_S = 15.0
# So many bytes may wait for a slow line before a sender waits too.
BACKLOG = 4 * 1024 * 1024
CACHE = Path("~/.cache/kohakuterrarium")
# How long a file that KT wrote for itself stays.
OLD_S = 7 * 24 * 3600


class Out:
    """The way to KT: frames go out in their order, from a thread of their own."""

    def __init__(self, wire: Any) -> None:
        self._wire = wire
        self._waiting: queue.SimpleQueue[bytes | None] = queue.SimpleQueue()
        self._size = 0
        self._lock = threading.Lock()
        self.broken = threading.Event()
        self._thread = threading.Thread(target=self._write, daemon=True)
        self._thread.start()

    def put(self, head: dict[str, Any], body: bytes = b"") -> None:
        """Send a frame when the line has room for it."""
        data = frame(head, body)
        with self._lock:
            self._size += len(data)
        self._waiting.put(data)

    async def room(self) -> None:
        """Wait while much is on the way."""
        while self._size > BACKLOG and not self.broken.is_set():
            await asyncio.sleep(0.01)

    def end(self) -> None:
        """Send what waits, then stop."""
        self._waiting.put(None)
        self._thread.join(2.0)

    def _write(self) -> None:
        while (data := self._waiting.get()) is not None:
            try:
                if not self.broken.is_set():
                    self._wire.write(data)
            except OSError:
                self.broken.set()
            with self._lock:
                self._size -= len(data)


class Hand:
    """The calls and streams that run here."""

    def __init__(self, wire: Any, sent: Any) -> None:
        self._wire, self._sent = wire, sent
        self.out = Out(wire)
        self._running: dict[int, asyncio.Task] = {}
        self._ports: dict[int, Port] = {}
        self._heard = time.monotonic()
        self._over = asyncio.Event()
        self._loop = asyncio.get_running_loop()

    def _read(self) -> None:
        """Take in what KT sends; modules at once, as the loop may wait for one."""
        try:
            while (got := read_frame(self._wire.read)) is not None:
                self._heard = time.monotonic()
                head, body = got
                if "module" in head:
                    sources = json.loads(zlib.decompress(body)) if body else {}
                    self._sent.take(sources, head["module"])
                elif "ours" in head:
                    self._sent.ours.add(head["ours"])
                else:
                    self._loop.call_soon_threadsafe(self._take, head, body)
        except (OSError, ValueError, zlib.error):
            pass
        self._sent.give_up()
        self._loop.call_soon_threadsafe(self._over.set)

    def _take(self, head: dict[str, Any], body: bytes) -> None:
        if "stop" in head:
            if (task := self._running.get(head["stop"])) is not None:
                task.cancel()
        elif "to" in head:
            if (port := self._ports.get(head["to"])) is not None:
                port.take(head.get("frame") or {}, body)
        elif "do" in head:
            number = head["id"]
            task = asyncio.create_task(self._answer(number, head, body))
            self._running[number] = task
            task.add_done_callback(lambda _: self._running.pop(number, None))
        elif "end" in head:
            self._over.set()
        else:
            self.out.put({"pong": head.get("ping", 0)})

    async def _answer(self, number: int, head: dict[str, Any], body: bytes) -> None:
        """Run one request; whatever it raises becomes its answer."""
        try:
            work = _known(head["do"])
            if work is None:
                work = await asyncio.to_thread(self._named, head["do"])
            given = head.get("with") or {}
            if head.get("stream"):
                port = self._ports[number] = Port(number, self.out)
                try:
                    await work(port, **given)
                finally:
                    self._ports.pop(number, None)
                answer: dict[str, Any] = {}
            else:
                if head.get("bytes"):
                    given["data"] = body
                if head.get("events"):
                    given["tell"] = Port(number, self.out).tell
                answer = {"result": await _done(work, given)}
            result = answer.get("result")
            if isinstance(result, bytes):
                self.out.put({"id": number, "bytes": True}, result)
            elif isinstance(result, dict) and isinstance(result.get("data"), bytes):
                facts = {key: one for key, one in result.items() if key != "data"}
                self.out.put(
                    {"id": number, "result": facts, "data": True}, result["data"]
                )
            else:
                self.out.put({"id": number, **answer})
            await self.out.room()
        except asyncio.CancelledError:
            self.out.put({"id": number, "stopped": True})
        except BaseException as error:
            self.out.put({"id": number, "error": _told(error)})

    def _named(self, target: str) -> Any:
        module, _, name = target.partition(":")
        self._sent.fetch(module)
        return getattr(importlib.import_module(module), name)

    async def run(self) -> None:
        threading.Thread(target=self._read, daemon=True).start()
        self.out.put({"ready": about()})
        while not self._over.is_set() and not self.out.broken.is_set():
            if time.monotonic() - self._heard > SILENCE_S:
                break
            try:
                await asyncio.wait_for(self._over.wait(), LOOK_S)
            except asyncio.TimeoutError:
                continue
        tasks = list(self._running.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=END_S)
        if (files := sys.modules.get("kohakuterrarium.hypha.there.files")) is not None:
            files.drop_parts()
        self.out.end()


def _known(target: str) -> Any:
    module, _, name = target.partition(":")
    return getattr(sys.modules.get(module), name, None)


async def _done(work: Any, given: dict[str, Any]) -> Any:
    if inspect.iscoroutinefunction(work):
        return await work(**given)
    return await asyncio.to_thread(work, **given)


def _told(error: BaseException) -> dict[str, Any]:
    said = str(error) or type(error).__name__
    told = {"kind": type(error).__name__, "text": said}
    for name in ("code", "errno", "refused"):
        value = getattr(error, name, None)
        if isinstance(value, (str, int, bool)):
            told[name] = value
    return told


def about() -> dict[str, Any]:
    """What this computer is, for the prompt and for people."""
    home = Path.home()
    try:
        release = platform.freedesktop_os_release().get("PRETTY_NAME", "")
    except (AttributeError, OSError):
        release = ""
    if sys.platform == "darwin":
        release = f"macOS {platform.mac_ver()[0]}"
    return {
        "system": release or platform.system(),
        "platform": sys.platform,
        "machine": platform.machine(),
        "host": platform.node(),
        "home": str(home),
        "user": _user(),
        "is_root": hasattr(os, "geteuid") and os.geteuid() == 0,
        "shell": next((s for s in ("bash", "zsh", "sh") if shutil.which(s)), ""),
        "python": platform.python_version(),
        "brought": Path(sys.executable).is_relative_to(CACHE.expanduser()),
        "free_bytes": _free(home),
        "folder": os.getcwd(),
    }


def _user() -> str:
    try:
        return getpass.getuser()
    except (ImportError, KeyError, OSError):
        return ""


def _free(folder: Path) -> int:
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return 0


def _settle() -> None:
    """Keep what KT writes for itself in one folder."""
    place = CACHE.expanduser() / "tmp"
    try:
        place.mkdir(mode=0o700, parents=True, exist_ok=True)
        place.parent.chmod(0o700)
        tempfile.tempdir = str(place)
        _clear(place)
    except OSError:
        # A home that cannot be written: the system's folder for such files does.
        pass
    if not CACHE.expanduser().is_dir() or not Path(sys.executable).is_relative_to(
        CACHE.expanduser()
    ):
        return
    if own := shutil.which("python3"):
        os.environ.setdefault("KT_PYTHON", own)


def _clear(place: Path) -> None:
    """Remove what earlier lines wrote and nobody wrote to for ``OLD_S``."""
    oldest = time.time() - OLD_S
    for path in place.iterdir():
        try:
            if path.lstat().st_mtime > oldest:
                continue
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink()
        except OSError:
            continue


def run(wire: Any, sent: Any) -> None:
    """Answer until KT is gone; the end of this process ends nothing else."""

    async def main() -> None:
        CREATURES.clear()
        await Hand(wire, sent).run()

    _settle()
    asyncio.run(main())
    # Threads that still wait for a disk or a name must not keep this program.
    sys.stderr.flush()
    os._exit(0)


__all__ = ["Hand", "about", "run"]
