"""One running tunnel program: what it prints, that it ended, and ending it."""

import asyncio
import json
import os
import signal
import subprocess
import threading
from collections.abc import Callable
from contextlib import suppress

from kohakuterrarium.hosting.tunnel.owner import ALONE, GIVEN, OWNER
from kohakuterrarium.utils.process.interpreter import own_module, python_command

_STOP_SECONDS = 10
_MAX_LINE = 4000
_LAST_LINES_SECONDS = 2


class TunnelProcess:
    """A tunnel program that ends with KT; ``on_line`` gets each line it prints.

    ``given`` are variables for it alone; of KT's own it gets the harmless ones.
    With ``opens_browser`` only the program itself is ended, never what it started.
    """

    def __init__(
        self,
        command: list[str],
        on_line: Callable[[str], None],
        *,
        opens_browser: bool = False,
        given: dict[str, str] | None = None,
    ) -> None:
        self._on_line = on_line
        self._loop = asyncio.get_running_loop()
        self._ended = asyncio.Event()
        self._end_group = os.name == "posix" and not opens_browser
        options = [ALONE] if opens_browser else []
        self._process = subprocess.Popen(
            [*python_command(), *own_module(OWNER, *options, *command)],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            close_fds=True,
            env={**os.environ, GIVEN: json.dumps(given or {})},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            start_new_session=os.name == "posix",
        )
        self._reader = threading.Thread(
            target=self._read, name="kt-tunnel-lines", daemon=True
        )
        self._reader.start()
        threading.Thread(target=self._wait, name="kt-tunnel", daemon=True).start()

    @property
    def running(self) -> bool:
        return not self._ended.is_set()

    async def wait_ended(self) -> None:
        """Return once the program is gone."""
        await self._ended.wait()

    async def stop(self) -> None:
        """End the program; returns when it is gone."""
        with suppress(OSError):
            self._process.stdin.close()
        try:
            await asyncio.wait_for(self._ended.wait(), _STOP_SECONDS)
        except asyncio.TimeoutError:
            self._process.kill()
            await self._ended.wait()

    def _read(self) -> None:
        while raw := self._process.stderr.readline(_MAX_LINE):
            line = raw.decode("utf-8", "replace").rstrip()
            self._tell(self._on_line, line)

    def _wait(self) -> None:
        self._process.wait()
        if self._end_group:
            # The owner was the group's first; what it left behind goes too.
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(self._process.pid, signal.SIGKILL)
        self._reader.join(_LAST_LINES_SECONDS)
        self._tell(self._ended.set)

    def _tell(self, call: Callable[..., None], *args: str) -> None:
        with suppress(RuntimeError):  # The loop is closed: nobody listens any more.
            self._loop.call_soon_threadsafe(call, *args)


__all__ = ["TunnelProcess"]
