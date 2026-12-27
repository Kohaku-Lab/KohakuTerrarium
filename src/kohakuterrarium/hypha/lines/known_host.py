"""The key of a server that this computer meets for the first time.

The user sees its fingerprint and says once that it is the right server; from then on it
stands in their own ``known_hosts``, as after a yes to ``ssh``. A server that shows another
key than before is no case for this: the user has to remove the old entry by hand.
"""

import asyncio
import base64
import hashlib
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.ssh import (
    command,
    environment,
    host_of,
    known_hosts_of,
    no_window,
    settings,
)
from kohakuterrarium.hypha.place import Place

_LOOK_S = 25.0
_KEY = re.compile(r"Server host key: (\S+) (SHA256:\S+)")
_JUMPS = "implicit ProxyCommand"


async def host_key(place: Place, *, into: Path | None = None) -> str:
    """The kind and fingerprint of the key a server shows; empty when it is not seen.

    ``into`` is a file that takes the key of a server that is new.
    """
    options = {"StrictHostKeyChecking": "yes", "LogLevel": "DEBUG1"}
    if into is not None:
        options["StrictHostKeyChecking"] = "accept-new"
        name = into.as_posix()
        options["UserKnownHostsFile"] = f'"{name}"' if " " in name else name
    process = await asyncio.create_subprocess_exec(
        *command(place, extra=options),
        "true",
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        env=environment(),
        creationflags=no_window(),
    )
    try:
        _, told = await asyncio.wait_for(process.communicate(), _LOOK_S)
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        return ""
    said = told.decode("utf-8", "replace")
    seen = _KEY.findall(said)
    # The first key on the way through another server is that server's.
    if not seen or (_JUMPS in said and len(seen) < 2):
        return ""
    return " ".join(seen[-1])


async def accept_host(place: Place, key: str) -> None:
    """Know the server at ``place`` by the ``key`` that the user saw.

    Raises :class:`LineError` when it shows another one by now.
    """
    host = host_of(place)
    with TemporaryDirectory(prefix="kt-known-") as folder:
        into = Path(folder) / "known_hosts"
        if key and await host_key(place, into=into) == key:
            if await asyncio.to_thread(_keep, place, into, key):
                return
    raise LineError(
        f"{host} shows another key now than the one you saw. Do not go on before you "
        "know why",
        "host_differs",
        host=host,
    )


def _keep(place: Place, new: Path, key: str) -> bool:
    """Add the line of ``key`` to the user's own ``known_hosts`` (blocking)."""
    rows = new.read_text(encoding="utf-8").splitlines() if new.is_file() else []
    mine = [row for row in rows if _print_of(row) == key.split(" ")[-1]]
    if not mine:
        return False
    file = known_hosts_of(settings(*place.ssh_target()))
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    before = file.read_bytes() if file.is_file() else b""
    lead = "\n" if before and not before.endswith(b"\n") else ""
    with file.open("a", encoding="utf-8", newline="\n") as known:
        known.write(lead + "\n".join(mine) + "\n")
    if not before:
        file.chmod(0o600)
    return True


def _print_of(row: str) -> str:
    """The fingerprint of a line of ``known_hosts`` as ``ssh`` writes it."""
    parts = row.split(" ")
    try:
        blob = base64.b64decode(parts[2], validate=True)
    except (IndexError, ValueError):
        return ""
    digest = hashlib.sha256(blob).digest()
    return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")


__all__ = ["accept_host", "host_key"]
