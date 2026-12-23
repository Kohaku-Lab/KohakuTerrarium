"""Google's programs as processes of their own, which outlive KohakuTerrarium."""

import asyncio
import os
import signal
import subprocess
from collections.abc import Mapping, Sequence
from contextlib import suppress
from pathlib import Path

ASK_EVERY_S = 0.1
# Kept from the environment of KohakuTerrarium; the rest may hold keys.
KEPT = (
    *("PATH", "HOME", "USER", "LANG", "TZ", "TMP", "TEMP", "TMPDIR"),
    *("DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR", "LD_LIBRARY_PATH"),
    *("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT"),
    *("USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA"),
    *("PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "NUMBER_OF_PROCESSORS"),
    *("PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER"),
)


def kept_environment() -> dict[str, str]:
    return {name: os.environ[name] for name in KEPT if name in os.environ}


class Program:
    """One started program; its words go to ``log`` or nowhere."""

    def __init__(self, process: subprocess.Popen) -> None:
        self._process = process

    @classmethod
    async def start(
        cls, argv: Sequence[str], env: Mapping[str, str], log: Path | None = None
    ) -> "Program":
        return cls(await asyncio.to_thread(_started, argv, env, log))

    @property
    def alive(self) -> bool:
        return self._process.poll() is None

    async def ended(self, seconds: float) -> bool:
        """Wait for its end; ``False`` when it still runs after ``seconds``."""
        until = asyncio.get_running_loop().time() + seconds
        while self.alive:
            if asyncio.get_running_loop().time() > until:
                return False
            await asyncio.sleep(ASK_EVERY_S)
        return True

    async def kill(self) -> None:
        """End it and all that it started."""
        if self.alive:
            await asyncio.to_thread(_kill_tree, self._process.pid)
            await self.ended(10)


def _started(
    argv: Sequence[str], env: Mapping[str, str], log: Path | None
) -> subprocess.Popen:
    out = log.open("wb") if log is not None else subprocess.DEVNULL
    try:
        return subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            env=dict(env),
            start_new_session=os.name != "nt",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    finally:
        if log is not None:
            out.close()


def _kill_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return
    with suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGKILL)
