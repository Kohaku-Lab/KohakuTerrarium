"""Talk to the program beside a screen over its stdin and stdout."""

import asyncio
import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.errors import ScreenError, ScreenLostError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# One answer is one line; a picture of a large screen stays below this.
LINE_BYTES = 64 * 1024 * 1024
CLOSE_S = 3.0
STDERR_CHARS = 600


class HandConnection:
    """Requests one at a time, each answered by one line.

    A cancelled request is stopped at the other end too, and its answer is taken
    off the line before the next request goes out. A request that ``gives_way`` is
    hurried when another one waits for its end. One that is asked ``aside`` waits for
    none and holds up none, where the program can answer it beside the others.
    """

    def __init__(self, process: asyncio.subprocess.Process) -> None:
        self._process = process
        self._lock = asyncio.Lock()
        self._number = 0
        self._in_line = 0
        self._gives_way = 0
        self._said = ""
        self._waiting: dict[int, asyncio.Future] = {}
        # why no answer comes any more
        self._over: ScreenLostError | None = None
        self._errors = asyncio.create_task(self._keep_errors())
        self._reading = asyncio.create_task(self._read())
        self._clearing: asyncio.Task | None = None

    @classmethod
    async def start(
        cls,
        command: Sequence[str],
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> "HandConnection":
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            limit=LINE_BYTES,
            cwd=cwd,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        connection = cls(process)
        try:
            await connection.ask("ready")
        except BaseException:
            await asyncio.shield(connection.close())
            raise
        return connection

    @property
    def alive(self) -> bool:
        return self._process.returncode is None and self._over is None

    async def ask(
        self, op: str, *, gives_way: bool = False, **values: Any
    ) -> dict[str, Any]:
        """Send one request and return its answer; an ``error`` in it raises."""
        self._in_line += 1
        try:
            if self._gives_way:
                await self._hurry()
            await self._lock.acquire()
        finally:
            self._in_line -= 1
        try:
            if self._clearing is not None:
                await asyncio.shield(self._clearing)
            self._number += 1
            number = self._number
            request = {"id": number, "op": op, **values}
            exchange = asyncio.create_task(self._exchange(request, gives_way))
            try:
                answer = await asyncio.shield(exchange)
            except asyncio.CancelledError:
                self._clearing = asyncio.create_task(self._clear(exchange))
                raise
        finally:
            self._lock.release()
        if "error" in answer:
            raise ScreenError(answer["error"])
        return answer

    async def aside(self, op: str, **values: Any) -> dict[str, Any]:
        """Send one request that is answered beside the others."""
        self._number += 1
        answer = await self._sent({"id": self._number, "op": op, **values})
        if "error" in answer:
            raise ScreenError(answer["error"])
        return answer

    async def close(self) -> None:
        """Let the program end by closing its input; end it when it does not."""
        if self._process.stdin is not None:
            self._process.stdin.close()
        try:
            await asyncio.wait_for(self._process.wait(), CLOSE_S)
        except asyncio.TimeoutError:
            self._process.kill()
            await self._process.wait()
        await asyncio.wait({self._errors, self._reading}, timeout=CLOSE_S)

    async def _exchange(
        self, request: dict[str, Any], gives_way: bool = False
    ) -> dict[str, Any]:
        try:
            return await self._sent(request, gives_way)
        finally:
            self._gives_way = 0

    async def _hurry(self) -> None:
        await self._send({"id": 0, "op": "hurry", "of": self._gives_way})

    async def _clear(self, exchange: asyncio.Task) -> None:
        """Stop the running request and take its answer; then allow new ones."""
        try:
            await self._send({"id": 0, "op": "cancel"})
            await exchange
            self._number += 1
            await self._exchange({"id": self._number, "op": "ready"})
        except ScreenLostError as exc:
            logger.debug("The screen was gone while a request was stopped", error=exc)
        finally:
            self._clearing = None

    async def _send(self, request: dict[str, Any]) -> None:
        writer = self._process.stdin
        try:
            writer.write(json.dumps(request).encode("utf-8") + b"\n")
            await writer.drain()
        except (ConnectionError, RuntimeError):
            raise self._lost() from None

    async def _sent(
        self, request: dict[str, Any], gives_way: bool = False
    ) -> dict[str, Any]:
        """Send a request and wait for the answer with its number."""
        if self._over is not None:
            raise self._over
        waiting = asyncio.get_running_loop().create_future()
        self._waiting[request["id"]] = waiting
        try:
            await self._send(request)
            if gives_way:
                self._gives_way = request["id"]
                if self._in_line:
                    await self._hurry()
            return await waiting
        finally:
            del self._waiting[request["id"]]

    async def _read(self) -> None:
        """Give each answer to who waits for it, until the program ends."""
        try:
            while line := await self._process.stdout.readline():
                answer = json.loads(line)
                waiting = self._waiting.get(answer.get("id"))
                if waiting is not None and not waiting.done():
                    # what it said before is not why it ends later
                    self._said = ""
                    waiting.set_result(answer)
            await asyncio.wait({self._errors}, timeout=CLOSE_S)
            self._over = self._lost()
        except (ValueError, ConnectionError) as exc:
            self._over = ScreenLostError(f"the screen's answer was cut: {exc}")
        for waiting in self._waiting.values():
            if not waiting.done():
                waiting.set_exception(self._over)

    async def _keep_errors(self) -> None:
        while chunk := await self._process.stderr.read(4096):
            self._said = (self._said + chunk.decode("utf-8", "replace"))[-STDERR_CHARS:]

    def _lost(self) -> ScreenLostError:
        said = self._said.strip().splitlines()
        reason = f": {said[-1]}" if said else ""
        return ScreenLostError(f"the connection to the screen ended{reason}")
