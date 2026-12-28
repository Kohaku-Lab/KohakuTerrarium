"""The machine of an agent outside KT."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from kohakuterrarium.link.client import __main__ as link_program
from kohakuterrarium.link.client.program import BESIDE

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


def stand_in_codex(folder: Path, log: Path) -> None:
    """A ``codex`` program in ``folder`` that writes its arguments to ``log``, a line each.

    It says ``CODEX_HELP`` and ``CODEX_WARNS`` as its help, and refuses once where a file
    ``busy`` lies beside it."""
    folder.mkdir()
    script = folder / "note.py"
    script.write_text(
        "import json, os, sys\n"
        "if '--help' in sys.argv:\n"
        "    print(os.environ.get('CODEX_HELP', 'Usage: codex queue --thread ID'))\n"
        "    print(os.environ.get('CODEX_WARNS', ''), file=sys.stderr)\n"
        f"else:\n    open({str(log)!r}, 'a').write("
        "json.dumps(sys.argv[1:]) + '\\n')\n"
        f"    busy = {str(folder / 'busy')!r}\n"
        "    if os.path.exists(busy):\n        os.remove(busy)\n        sys.exit(1)\n",
        encoding="utf-8",
    )
    if os.name == "nt":
        line = f'@"{sys.executable}" "{script}" %*\n'
        (folder / "codex.cmd").write_text(line, encoding="utf-8")
    else:
        program = folder / "codex"
        program.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        program.chmod(0o755)


class Machine:
    """A folder, an environment and the ``kt-link`` command in it."""

    def __init__(self, folder: Path, **extra: str) -> None:
        folder.mkdir()
        self.folder = folder
        # Where its commands run; its program was started in ``folder``.
        self.where = folder
        self.env = {
            name: value
            for name, value in os.environ.items()
            if not name.startswith(("CLAUDE", "CODEX", "KT_LINK"))
        } | {"KT_LINK_HOME": str(folder / "links"), **extra}

    async def start(self, *command: str) -> asyncio.subprocess.Process:
        return await asyncio.create_subprocess_exec(
            sys.executable,
            *command,
            cwd=self.where,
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
        kept = self.folder.parent / ".claude" / "sessions"
        kept.mkdir(parents=True, exist_ok=True)
        (kept / f"{os.getpid()}.json").write_text(
            json.dumps({"sessionId": session, "cwd": str(self.folder)})
        )
        self.env |= {
            "CLAUDE_CODE_SESSION_ID": session,
            "CLAUDE_CODE_EXECPATH": str(program),
            "CLAUDE_PID": str(os.getpid()),
            # Above the folder nothing is looked for.
            "HOME": str(self.folder.parent),
            "USERPROFILE": str(self.folder.parent),
        }
        return self.folder / ".claude" / "settings.local.json"

    def is_codex(self, thread: str) -> Path:
        """From now on the commands run inside Codex, in the conversation ``thread``; the
        file in which it writes down the prompts it is given."""
        folder, log = self.folder / "bin", self.folder / "codex.log"
        stand_in_codex(folder, log)
        self.env |= {
            "CODEX_THREAD_ID": thread,
            BESIDE: str(os.getpid()),
            "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}",
        }
        return log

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
