"""The machine of an agent outside KT."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

from kohakuterrarium.link import client as link_client

CLIENT = str(Path(link_client.__file__))


def kt_link(machine: "Machine", *words: str) -> str:
    """What ``kt-link`` says there; it has to do what it is asked."""
    done = subprocess.run(
        [sys.executable, CLIENT, *words],
        cwd=machine.folder,
        env=machine.env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        timeout=300,
    )
    assert done.returncode == 0, done.stdout
    return done.stdout


class Machine:
    """A folder, an environment and the ``kt-link`` command in it."""

    def __init__(self, folder: Path, **extra: str) -> None:
        folder.mkdir()
        self.folder = folder
        self.env = {
            name: value
            for name, value in os.environ.items()
            if name not in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "KT_LINK")
        } | {"KT_LINK_HOME": str(folder / "links"), **extra}

    async def start(self, *command: str) -> asyncio.subprocess.Process:
        return await asyncio.create_subprocess_exec(
            sys.executable,
            *command,
            cwd=self.folder,
            env=self.env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )

    async def run(self, *words: str) -> tuple[int, str]:
        process = await self.start(CLIENT, *words)
        out, _ = await asyncio.wait_for(process.communicate(), 60)
        return process.returncode, out.decode("utf-8").replace("\r\n", "\n")
