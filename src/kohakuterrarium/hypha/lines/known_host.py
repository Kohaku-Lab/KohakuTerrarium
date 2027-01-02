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
# What ``ssh -v`` says when it meets a server, and of the key that this one shows. On the
# way through others each ``ssh`` says it of its own server.
_MEETS = re.compile(r"Authenticating to (\S+) as '|Server host key: (\S+ SHA256:\S+)")


async def host_key(place: Place, *, into: Path | None = None) -> str:
    """The kind and fingerprint of the key a server shows; empty when it is not seen.

    ``into`` is a file that takes the key of a server that is new.
    """
    options = {"StrictHostKeyChecking": "yes"}
    if into is not None:
        options["StrictHostKeyChecking"] = "accept-new"
        name = into.as_posix()
        options["UserKnownHostsFile"] = f'"{name}"' if " " in name else name
    known = await asyncio.to_thread(settings, *place.ssh_target())
    ssh, *rest = command(place, extra=options)
    process = await asyncio.create_subprocess_exec(
        *(ssh, "-v", *rest, "true"),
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
    return _key_in(told.decode("utf-8", "replace"), known)


def _key_in(said: str, known: dict[str, str]) -> str:
    """The key of the server with the settings ``known``, not of one on the way to it."""
    server, meets = f"{known.get('hostname')}:{known.get('port')}".lower(), ""
    for found in _MEETS.finditer(said):
        if found[1]:
            meets = found[1].lower()
        elif meets == server:
            return found[2]
    return ""


async def accept_host(place: Place, key: str) -> None:
    """Know the server at ``place`` by the ``key`` that the user saw.

    Raises :class:`LineError` when it shows another one by now, when it does not answer,
    and when the user's ``ssh`` keeps no list of servers.
    """
    host = host_of(place)
    known = await asyncio.to_thread(settings, *place.ssh_target())
    if not known:
        raise LineError(
            f"ssh did not tell its settings for {host} in time. Try again", "no_answer"
        )
    file = await asyncio.to_thread(known_hosts_of, known)
    if file is None:
        raise LineError(
            f"Your SSH settings name no file in which {host} could be kept as known. "
            "Set UserKnownHostsFile for it to one file",
            "no_list",
            host=host,
        )
    with TemporaryDirectory(prefix="kt-known-") as folder:
        into = Path(folder) / "known_hosts"
        shown = await host_key(place, into=into)
        if not shown:
            raise LineError(
                f"{host} did not answer, so it is not known yet. Try again", "no_answer"
            )
        if shown == key and await asyncio.to_thread(_keep, file, into, key):
            return
    raise LineError(
        f"{host} shows another key now than the one you saw. Do not go on before you "
        "know why",
        "host_differs",
        host=host,
    )


def _keep(file: Path, new: Path, key: str) -> bool:
    """Add the line of ``key`` to ``file``, the user's own ``known_hosts`` (blocking)."""
    rows = new.read_text(encoding="utf-8").splitlines() if new.is_file() else []
    mine = [row for row in rows if _print_of(row) == key.split(" ")[-1]]
    if not mine:
        return False
    is_new = not file.exists()
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    before = file.read_bytes() if file.is_file() else b""
    lead = "\n" if before and not before.endswith(b"\n") else ""
    with file.open("a", encoding="utf-8", newline="\n") as known:
        known.write(lead + "\n".join(mine) + "\n")
    if is_new:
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
