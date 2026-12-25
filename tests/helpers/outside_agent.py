"""The machine of an agent outside KT."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from kohakuterrarium.link.client import __main__ as link_program

CLIENT = str(Path(link_program.__file__))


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
            if not name.startswith(("CLAUDE", "CODEX", "KT_LINK"))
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

    def is_claude(self, session: str) -> Path:
        """From now on the commands run inside Claude Code, in the conversation
        ``session``; the settings of its folder, where hooks stand."""
        program = self.folder.parent / "claude"
        program.write_bytes(b"... asyncRewake ...")
        self.env |= {
            "CLAUDE_CODE_SESSION_ID": session,
            "CLAUDE_CODE_EXECPATH": str(program),
            "CLAUDE_PID": str(os.getpid()),
            # Above the folder nothing is looked for.
            "HOME": str(self.folder.parent),
            "USERPROFILE": str(self.folder.parent),
        }
        return self.folder / ".claude" / "settings.local.json"

    async def hook(self, event: str, session: str) -> asyncio.subprocess.Process:
        """What Claude Code runs at ``event`` of the conversation ``session``."""
        file = self.folder / ".claude" / "settings.local.json"
        group, *_ = json.loads(file.read_text(encoding="utf-8"))["hooks"][event]
        [hook] = group["hooks"]
        process = await asyncio.create_subprocess_exec(
            hook["command"],
            *hook["args"],
            cwd=self.folder,
            env=self.env | {"CLAUDE_PROJECT_DIR": str(self.folder)},
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        process.stdin.write(
            json.dumps({"session_id": session, "hook_event_name": event}).encode()
        )
        process.stdin.close()
        return process

    async def run(self, *words: str) -> tuple[int, str]:
        process = await self.start(CLIENT, *words)
        out, _ = await asyncio.wait_for(process.communicate(), 60)
        return process.returncode, out.decode("utf-8").replace("\r\n", "\n")
