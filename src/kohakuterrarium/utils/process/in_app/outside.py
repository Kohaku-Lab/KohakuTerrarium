"""Starts Python code in a process of its own from the app on a phone.

Android has no Python program to start. It starts a service of the app in another process
instead (``CodeHost.java``, ``CodeService.java``), where :mod:`.inside` waits for the
code. The app names a fixed number of such processes; a call beyond them waits for one.
After a call the next process is started already, and ended when no call comes for a while.
"""

import asyncio
import importlib
import json
import os
import signal
import socket
import struct
import threading
from collections.abc import Callable
from enum import IntEnum
from typing import Any, Protocol

from kohakuterrarium.errors import KTError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

START_SECONDS = 30
WARM_SECONDS = 300
_END_SECONDS = 5
_LOOK_SECONDS = 0.1


class _Reason(IntEnum):
    """Why a process ended, as ``android.app.ApplicationExitInfo`` counts it."""

    EXITED = 1
    SIGNALED = 2
    LOW_MEMORY = 3
    TOO_MUCH = 9


_NOTES = {
    _Reason.LOW_MEMORY: "Android ended it because the phone ran out of memory",
    _Reason.TOO_MUCH: "Android ended it because it used too much",
}


_NONE = (
    "The app could not start a process of its own for Python; the phone may be short of "
    "memory. The code was not run. Try it again later."
)


def _beside(work: Callable[[], None]) -> None:
    """Do ``work`` while nobody waits for it, also when the event loop ends."""
    threading.Thread(target=work, name="code-process", daemon=True).start()


class NoCodeProcess(KTError):
    """The app got no process of its own for Python code, which was not run."""


class Hold(Protocol):
    """What keeps a process that was started."""

    def end(self) -> None:
        """Let it go, once the system has seen that it was killed (blocking)."""


class _Android:
    """The processes that the app names, started by its Java part."""

    def __init__(self) -> None:
        java = importlib.import_module("java")
        self._host = java.jclass("org.kohaku.terrarium.CodeHost")
        self.count = self._host.count()

    def start(self, place: int, link: int) -> Hold | None:
        return self._host.start(place, link)

    def why_ended(self, pid: int) -> str:
        return str(self._host.whyEnded(pid))


class CodeProcess:
    """One process; from :meth:`run` on it is used like one of ``asyncio.subprocess``."""

    def __init__(self, pool: "Pool", place: int) -> None:
        self._pool = pool
        self.place = place
        self.pid = 0
        self.returncode: int | None = None
        # Why it ended, where Android says more than a number.
        self.note = ""
        self._ended: asyncio.Task[None] | None = None
        self._let_go = threading.Lock()
        self._link, other = socket.socketpair()
        self._link.setblocking(False)
        try:
            self._hold = pool.start(place, other.fileno())
        finally:
            other.close()

    @property
    def begun(self) -> bool:
        """Whether Android starts it."""
        return self._hold is not None

    async def ready(self) -> bool:
        """Whether it has come and waits for code."""
        if not self.begun:
            return False
        try:
            told = await asyncio.wait_for(self._told(), START_SECONDS)
        except asyncio.TimeoutError:
            return False
        self.pid = told.get("pid", 0)
        # Android may have ended it since.
        return bool(self.pid) and self._waiting_there() is None

    def _waiting_there(self) -> bytes | None:
        """What it has said and nobody read; None for nothing, empty when it is gone."""
        try:
            return self._link.recv(4096)
        except BlockingIOError:
            return None
        except OSError:
            return b""

    async def run(self, code: str, *, output: int, cwd: str, env: dict) -> None:
        """Give it the code, which writes to the file ``output``.

        Raises:
            NoCodeProcess: it went before it had all of the code.
        """
        order = json.dumps({"code": code, "cwd": cwd, "env": env}).encode()
        try:
            await asyncio.to_thread(self._send, order, output)
        except OSError as error:
            raise NoCodeProcess(_NONE) from error
        self._ended = asyncio.create_task(self._until_the_end())

    def _send(self, order: bytes, output: int) -> None:
        self._link.settimeout(START_SECONDS)
        try:
            socket.send_fds(self._link, [struct.pack("!I", len(order))], [output])
            self._link.sendall(order)
        finally:
            self._link.setblocking(False)

    async def _told(self) -> dict[str, int]:
        """The next line it says; empty when it is gone."""
        loop, line = asyncio.get_running_loop(), b""
        while not line.endswith(b"\n"):
            try:
                more = await loop.sock_recv(self._link, 4096)
            except OSError:
                more = b""
            if not more:
                return {}
            line += more
        return json.loads(line)

    async def _until_the_end(self) -> None:
        told = await self._told()
        self.kill()
        if "code" in told:
            self.returncode = told["code"]
        else:
            self.returncode, self.note = await asyncio.to_thread(self._why)
        _beside(self._make_room)

    def _make_room(self) -> None:
        self.end()
        self._pool.keep_warm()

    def _why(self) -> tuple[int, str]:
        reason, _, status = self._pool.why_ended(self.pid).partition(" ")
        match int(reason or 0):
            case _Reason.EXITED:
                return int(status), ""
            case _Reason.SIGNALED:
                return -int(status), ""
            case other:
                return -1, _NOTES.get(other, "its process ended before the code did")

    async def wait(self) -> int:
        """Its exit code, once it has ended."""
        await asyncio.shield(self._ended)
        return self.returncode

    def kill(self) -> None:
        """End it at once, with what it started."""
        if self.pid and self.returncode is None:
            try:
                os.killpg(self.pid, signal.SIGKILL)
            except OSError:
                logger.debug("a process for code was gone already", pid=self.pid)

    def end(self) -> None:
        """End it, and let its place be used again once it is gone (blocking)."""
        if not self._let_go.acquire(blocking=False):
            return
        if not self.pid and (said := self._waiting_there()):
            self.pid = json.loads(said).get("pid", 0)
        self.kill()
        if self._hold is not None:
            self._hold.end()
        self._link.close()
        self._pool.is_free(self.place)


class Pool:
    """The processes that the app names, of which one is kept ready after a call."""

    def __init__(self, starter: Any = None) -> None:
        self._starter = starter
        self._lock = threading.Lock()
        self._warming = threading.Lock()
        self._free: list[int] | None = None
        self._warm: CodeProcess | None = None
        self._cooling: threading.Timer | None = None

    def start(self, place: int, link: int) -> Hold | None:
        return self._starter.start(place, link)

    def why_ended(self, pid: int) -> str:
        return self._starter.why_ended(pid)

    async def take(self) -> CodeProcess:
        """A process that waits for code: the one that is ready, or a new one.

        Raises:
            NoCodeProcess: Android started none.
        """
        if (warm := self._take_warm()) and await self._comes(warm):
            return warm
        for _ in range(2):
            process = CodeProcess(self, await self._place())
            if await self._comes(process):
                return process
        raise NoCodeProcess(_NONE)

    @staticmethod
    async def _comes(process: CodeProcess) -> bool:
        comes = False
        try:
            comes = await process.ready()
        finally:
            if not comes:
                _beside(process.end)
        return comes

    def _take_warm(self) -> CodeProcess | None:
        with self._lock:
            warm, self._warm = self._warm, None
            if self._cooling is not None:
                self._cooling.cancel()
            return warm

    async def _place(self) -> int:
        while (place := self._next_place()) is None:
            await asyncio.sleep(_LOOK_SECONDS)
        return place

    def _next_place(self) -> int | None:
        with self._lock:
            if self._free is None:
                self._starter = self._starter or _Android()
                self._free = list(range(self._starter.count))
            return self._free.pop(0) if self._free else None

    def is_free(self, place: int) -> None:
        """A process has ended; its place is the last one to be used again."""
        with self._lock:
            if place not in self._free:
                self._free.append(place)

    def keep_warm(self) -> None:
        """Start the process of the next call already (blocking)."""
        with self._warming:
            if self._warm is not None or (place := self._next_place()) is None:
                return
            warm = CodeProcess(self, place)
            if not warm.begun:
                warm.end()
                return
            with self._lock:
                self._warm = warm
                self._cooling = threading.Timer(WARM_SECONDS, self.cool_down)
                self._cooling.daemon = True
                self._cooling.start()

    def cool_down(self) -> None:
        """End the process that waits for the next call (blocking)."""
        if warm := self._take_warm():
            warm.end()


pool = Pool()


async def start_code(
    code: str, *, stdout: Any, cwd: str, env: dict[str, str], **_: Any
) -> CodeProcess:
    """Run ``code`` in a process of its own that writes to ``stdout``.

    Raises:
        NoCodeProcess: the app got none.
    """
    process = await pool.take()
    try:
        await process.run(code, output=stdout.fileno(), cwd=cwd, env=env)
    except BaseException:
        _beside(process.end)
        raise
    return process


async def end_code(process: CodeProcess) -> None:
    """End a process of :func:`start_code`."""
    process.kill()
    try:
        await asyncio.wait_for(process.wait(), _END_SECONDS)
    except asyncio.TimeoutError:
        logger.warning("a process for code does not end", pid=process.pid)


__all__ = ["CodeProcess", "NoCodeProcess", "Pool", "end_code", "pool", "start_code"]
