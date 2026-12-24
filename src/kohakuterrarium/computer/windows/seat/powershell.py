"""Run the scripts of the seat with the PowerShell that every Windows has."""

import base64
import json
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.commands import run_command

POWERSHELL = ("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass")
START = Path(__file__).with_name("start.ps1")
START_S = 60.0


async def start_in(session: int, command: list[str], folder: Path) -> None:
    """Let the Explorer of a session start a program without a window.

    ``command`` is the program and its arguments, already quoted for Windows.
    """
    file, arguments = command
    asked = {"session": session, "file": file, "arguments": arguments}
    packed = packed_text(json.dumps({**asked, "folder": str(folder)}))
    argv = [*POWERSHELL, "-File", str(START), "-Request", packed]
    await run_command(argv, name="starting in the second seat", timeout=START_S)


def packed_text(text: Any, encoding: str = "utf-8") -> str:
    return base64.b64encode(text.encode(encoding)).decode("ascii")
