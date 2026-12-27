"""A line of bytes to another place, and how a Python is found there."""

import re
from collections.abc import Awaitable, Callable
from typing import Protocol

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.received import word

MARK = b"kt-hypha "
# What a login may print before the mark, such as a greeting.
MOST_BEFORE = 256 * 1024
# The oldest Python that KT runs on, and what a small one may lack.
READY = (
    "import sys;sys.version_info>=(3,10) or sys.exit(97);"
    "import importlib.util as u;"
    '[u.find_spec(m) or sys.exit(97) for m in ("asyncio","json","zlib")];'
    'import os,struct;os.write(1,b"kt-hypha python"+bytes([10]));'
    "f=lambda n:(lambda d:d+f(n-len(d)) if d and len(d)<n else d)(os.read(0,n));"
    'exec(f(struct.unpack(">I",f(4))[0]))'
)
KEPT_PYTHON = "$HOME/.cache/kohakuterrarium/python/bin/python3"
PYTHONS = "python3 python3.14 python3.13 python3.12 python3.11 python3.10"
_IN_SHELL = READY.replace('"', '\\"')
# One line without a single quote, so that any login shell can hand it to ``sh``.
START = (
    f'for p in {PYTHONS} "{KEPT_PYTHON}"; do '
    'command -v "$p" >/dev/null 2>&1 || continue; '
    f'"$p" -I -B -c "{_IN_SHELL}"; r=$?; [ $r = 97 ] || exit $r; done; '
    "l=gnu; ls /lib/ld-musl-* >/dev/null 2>&1 && l=musl; "
    'echo "kt-hypha none $(uname -s) $(uname -m) $l"'
)


class Line(Protocol):
    """Bytes both ways. Reading past the end raises ``EOFError``."""

    async def read(self, size: int) -> bytes: ...

    def write(self, data: bytes) -> None: ...

    async def drain(self) -> None: ...

    async def close(self) -> None: ...

    async def why(self) -> LineError:
        """Why the line ended, as far as its program told."""
        ...


Opens = Callable[[], Awaitable[Line]]


class NoPythonError(LineError):
    """There is no Python that KT can use; ``system`` and ``machine`` say for what."""

    def __init__(self, system: str, machine: str, libc: str) -> None:
        super().__init__(
            f"There is no Python 3.10 or newer there ({system} {machine})",
            "no_python",
        )
        self.system, self.machine, self.libc = system, machine, libc


async def until_ready(line: Line) -> None:
    """Read past greetings until a Python there takes over; raises when none does."""
    seen = b""
    while True:
        at = seen.find(MARK)
        if at >= 0 and (end := seen.find(b"\n", at)) >= 0:
            break
        if len(seen) > MOST_BEFORE:
            raise LineError("The login there prints without end", "failed")
        try:
            seen += await line.read(1)
        except EOFError:
            raise await line.why() from None
    words = seen[at + len(MARK) : end].decode("utf-8", "replace").split()
    if words[:1] == ["python"]:
        return
    system, machine, libc = (*words[1:4], "", "", "")[:3]
    await line.close()
    if system not in ("Linux", "Darwin"):
        raise LineError(
            f"The other computer runs {system or 'an unknown system'}; a creature can "
            "work on Linux and macOS",
            "not_linux",
        )
    raise NoPythonError(system, machine, libc)


def last_words(text: str) -> str:
    """The last line of what a program wrote, for people."""
    lines = [one.strip() for one in re.split(r"[\r\n]+", text) if one.strip()]
    return lines[-1] if lines else ""


def broke_off(host: str, said: str) -> LineError:
    """The reason of a line that ended without words KT knows: ``detail`` has those of
    the program."""
    detail = word(last_words(said))
    message = f"{host} does not answer" + (f": {detail}" if detail else "")
    return LineError(message, "closed", host=host, detail=detail)


__all__ = [
    "KEPT_PYTHON",
    "START",
    "Line",
    "NoPythonError",
    "PYTHONS",
    "READY",
    "Opens",
    "broke_off",
    "last_words",
    "until_ready",
]
