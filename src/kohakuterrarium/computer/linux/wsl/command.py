"""Run the ``wsl.exe`` command, and commands inside one distribution."""

import os
import shutil
from collections.abc import Mapping
from pathlib import Path

from kohakuterrarium.computer.commands import run_command
from kohakuterrarium.computer.errors import PlaceUnavailableError

ASK_S = 30.0
PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


class WslError(PlaceUnavailableError):
    """A wsl command failed; the text is what it said last."""


def wsl_program() -> str | None:
    return shutil.which("wsl.exe")


def wsl_environment(temp: Path | None = None) -> dict[str, str]:
    """The environment that makes ``wsl.exe`` itself write UTF-8; ``temp`` is where it
    keeps what it downloads."""
    given = {**os.environ, "WSL_UTF8": "1"}
    return given if temp is None else {**given, "TMP": str(temp), "TEMP": str(temp)}


def wsl_text(raw: bytes) -> str:
    """What came out of ``wsl.exe``: UTF-8, or UTF-16 where it ignores ``WSL_UTF8``.

    The one that Windows brings does so while WSL is not installed. Lines that a program
    inside wrote before such a message are UTF-8 all the same.
    """
    first = raw.find(b"\0")
    if first < 0:
        return raw.decode("utf-8", "replace")
    # Latin letters, spaces and line ends have their zero in the second byte.
    odd = raw[0::2].count(0) > raw[1::2].count(0)
    lines = [i + 1 for i in range(first) if raw[i] == 0x0A and (i + 1) % 2 == odd]
    start = lines[-1] if lines else int(odd)
    return raw[:start].decode("utf-8", "replace") + raw[start:].decode(
        "utf-16-le", "replace"
    )


def inside(distribution: str, *command: str, **variables: str) -> list[str]:
    """The arguments that run ``command`` as root in ``distribution``.

    It sees ``variables`` and nothing of the environment WSL prepares: with that a
    program could open its window on the user's own desktop.
    """
    given = {"PATH": PATH, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", **variables}
    program = wsl_program() or "wsl.exe"
    return [
        *(program, "--distribution", distribution, "--user", "root", "--cd", "/"),
        *("--exec", "env", "-i"),
        *(f"{name}={value}" for name, value in given.items()),
        *command,
    ]


async def wsl(
    *arguments: str,
    timeout: float | None = ASK_S,
    temp: Path | None = None,
) -> str:
    """Run ``wsl.exe`` with ``arguments`` and return its output."""
    program = wsl_program()
    if program is None:
        raise WslError("this Windows has no wsl command")
    return await run_command(
        [program, *arguments],
        name=f"wsl {arguments[0]}",
        failure=WslError,
        timeout=timeout,
        env=wsl_environment(temp),
        decode=wsl_text,
    )


async def run_inside(
    distribution: str,
    *command: str,
    variables: Mapping[str, str] | None = None,
    input: bytes | None = None,
    timeout: float | None = ASK_S,
) -> str:
    """Run ``command`` as root in ``distribution`` and return its output."""
    return await run_command(
        inside(distribution, *command, **(variables or {})),
        name=f"{command[0]} in {distribution}",
        failure=WslError,
        input=input,
        timeout=timeout,
        env=wsl_environment(),
        decode=wsl_text,
    )
