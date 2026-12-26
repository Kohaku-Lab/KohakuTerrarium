"""The key of a server that this computer meets for the first time.

The user sees its fingerprint and says once that it is the right server; from then on it
stands in their own ``known_hosts``, as after a yes to ``ssh``. A server that shows another
key than before is no case for this: the user has to remove the old entry by hand.
"""

import asyncio
import re
import subprocess

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.ssh import (
    command,
    environment,
    host_of,
    no_window,
)
from kohakuterrarium.hypha.place import Place

_LOOK_S = 25.0
_KEY = re.compile(r"Server host key: (\S+) (SHA256:\S+)")
_JUMPS = "implicit ProxyCommand"


async def host_key(place: Place, *, accept: bool = False) -> str:
    """The kind and fingerprint of the key a server shows; empty when it is not seen.

    With ``accept`` a server that is new is known from then on.
    """
    strict = "accept-new" if accept else "yes"
    options = {"StrictHostKeyChecking": strict, "LogLevel": "DEBUG1"}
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
    if key and await host_key(place) == key:
        if await host_key(place, accept=True) == key:
            return
    raise LineError(
        f"{host} shows another key now than the one you saw. Do not go on before you "
        "know why",
        "host_differs",
        host=host,
    )


__all__ = ["accept_host", "host_key"]
