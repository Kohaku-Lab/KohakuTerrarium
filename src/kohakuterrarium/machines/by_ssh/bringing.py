"""KT brought to a server that has none it can use, over the line that is open."""

import asyncio
import json
import subprocess
from collections.abc import Callable, Iterable
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from kohakuterrarium.launcher.interpreter_mode import own_code
from kohakuterrarium.hypha.lines.python import VERSION as PYTHON
from kohakuterrarium.hypha.lines.python import archive_for
from kohakuterrarium.hypha.link import Link, LinkStream
from kohakuterrarium.laboratory._internal.protocol import LAB_PROTOCOL_VERSION
from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.outside.chosen import CHINA
from kohakuterrarium.launcher.outside.ways import ways_to
from kohakuterrarium.machines.by_ssh.errors import ServerError
from kohakuterrarium.machines.by_ssh.flow import PIECE, WINDOW
from kohakuterrarium.machines.by_ssh.packed import NotPackedError, Packed, packed
from kohakuterrarium.utils.fetching.errors import FetchError
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.index import INDEX, run_installer
from kohakuterrarium.utils.process.interpreter import python_command

logger = get_logger(__name__)

_THERE = "kohakuterrarium.machines.by_ssh.there"
# KT, its libraries and its Python there, with what they need while they are unpacked.
NEEDED = 1_000 * 1024 * 1024
_MB = 1024 * 1024
# What people are told, in MB: KT there with its Python, and the Python beside it that KT
# brings to look around where there is none.
SIZE, BESIDE = 700, 100
# pip of this computer, which chooses the libraries for the other one.
_FOR_THERE = (
    "import json;import pip._vendor.packaging.markers as m;"
    "own,there=m.default_environment,json.loads(sys.argv.pop(1));"
    "m.default_environment=lambda:{**own(),**there};"
    "from pip._internal.cli.main import main;sys.exit(main(sys.argv[1:]))"
)

# Hears a step and its facts.
Tell = Callable[..., None]


async def this_kt() -> Packed:
    """This KT as it is sent; raises :class:`ServerError`."""
    try:
        return await asyncio.to_thread(packed)
    except (NotPackedError, OSError) as error:
        raise ServerError("not_packed", why=str(error)) from error


async def bring_kt(link: Link, folder: str, facts: dict[str, Any], tell: Tell) -> None:
    """Install this KT at the server of ``link``; raises :class:`ServerError`."""
    if facts["free"] < NEEDED:
        raise _full(facts)
    kt = await this_kt()
    brings = facts["brought"] != PYTHON
    size = {"needs": str(SIZE + (BESIDE if facts["brought"] else 0))}
    files = []
    tell("python", **size)
    if brings:
        python = await _python_for(facts)
        files.append(("python.tar.gz", await asyncio.to_thread(python.read_bytes)))
    files.append((kt.file, kt.data))
    about = {"version": kt.version, "laboratory": LAB_PROTOCOL_VERSION}
    stream = await link.stream(
        f"{_THERE}.install:install",
        folder=folder,
        name=kt.name,
        about=about,
        index=await asyncio.to_thread(_index),
        brings=brings,
    )
    try:
        await _follow(stream, "ready", tell)
        await _send(stream, files, partial(tell, **size))
        said = await _follow(stream, "ok", tell)
        if "wants" in said:
            logger.info("no Python index there, KT sends the libraries")
            why = said.get("text", "")
            await _send_libraries(stream, kt, facts, why, partial(tell, **size))
            await _follow(stream, "ok", tell)
    except _Failed as failed:
        raise _reason(failed, facts) from None
    finally:
        await stream.close()


class _Failed(Exception):
    def __init__(self, code: str, text: str) -> None:
        super().__init__(text)
        self.code = code


async def _follow(stream: LinkStream, until: str, tell: Tell) -> dict[str, Any]:
    """Tell the steps until the other side says ``until``, or wants something."""
    while True:
        head, _ = await stream.receive()
        if "failed" in head:
            raise _Failed(head["failed"], head.get("text", ""))
        if until in head or "wants" in head:
            return head
        if step := head.get("step"):
            tell(step, library=head.get("library", ""))


async def _send(
    stream: LinkStream, files: Iterable[tuple[str, bytes]], tell: Tell
) -> None:
    """Send files, never far ahead of what has arrived."""
    files = list(files)
    whole, sent, came = sum(len(data) for _, data in files), 0, 0

    async def arrived() -> None:
        nonlocal came
        head, _ = await stream.receive()
        if "failed" in head:
            raise _Failed(head["failed"], head.get("text", ""))
        came += head.get("took", 0)
        tell("send", done=came // _MB, whole=max(whole // _MB, 1))

    for name, data in files:
        await stream.send({"file": name})
        for at in range(0, len(data), PIECE):
            piece = data[at : at + PIECE]
            await stream.send({"data": True}, piece)
            sent += len(piece)
            while sent - came > WINDOW:
                await arrived()
    while came < sent:
        await arrived()
    await stream.send({"done": True})


async def _python_for(facts: dict[str, Any]) -> Path:
    system, machine = facts["system"], facts["machine"]
    try:
        found = await archive_for(system, machine, facts["libc"])
    except (FetchError, OSError) as error:
        raise ServerError("no_internet_here", str(error)) from error
    if found is None:
        raise ServerError("no_build", what="Python", machine=f"{system} {machine}")
    return found


def _index() -> str:
    """The Python index for the server, where it has none of its own: a mirror for who
    chose those (blocking)."""
    if settings.sources().kind != CHINA:
        return ""
    return next(iter(ways_to(INDEX, checked=True)), "")


async def _send_libraries(
    stream: LinkStream, kt: Packed, facts: dict[str, Any], why: str, tell: Tell
) -> None:
    """Get the libraries for the server here and send them."""
    tell("fetch")
    with TemporaryDirectory(prefix="kt-wheels-") as named:
        folder = Path(named)
        try:
            await asyncio.to_thread(_download, kt, facts, folder)
        except (subprocess.CalledProcessError, OSError) as error:
            said = (getattr(error, "stderr", None) or b"").decode("utf-8", "replace")
            logger.warning("the libraries for a server did not come", error=said[-800:])
            raise ServerError("no_internet", why) from error
        wheels = sorted(folder.glob("*.whl"))
        files = [
            (one.name, await asyncio.to_thread(one.read_bytes))
            for one in wheels
            if one.name != kt.file
        ]
        await _send(stream, files, tell)


def _download(kt: Packed, facts: dict[str, Any], folder: Path) -> None:
    wheel = folder / kt.file
    wheel.write_bytes(kt.data)
    linux, minor = facts["system"] == "Linux", PYTHON.rpartition(".")[0]
    there = {
        "implementation_name": "cpython",
        "implementation_version": PYTHON,
        "os_name": "posix",
        "platform_machine": facts["machine"],
        "platform_python_implementation": "CPython",
        "platform_system": facts["system"],
        "python_full_version": PYTHON,
        "python_version": minor,
        "sys_platform": "linux" if linux else "darwin",
    }
    kinds = [word for kind in platforms(facts) for word in ("--platform", kind)]
    command = [
        *(*python_command(), *own_code(_FOR_THERE, json.dumps(there), "download")),
        *("--only-binary", ":all:", "--python-version", minor, "--implementation"),
        *("cp", "--abi", f"cp{minor.replace('.', '')}", "--abi", "abi3"),
        *("--abi", "none", *kinds, "-d", str(folder), str(wheel)),
    ]
    run_installer(command)


def platforms(facts: dict[str, Any]) -> list[str]:
    """What pip calls the builds that run at a server, the newest first."""
    machine = facts["machine"]
    first, _, second = f"{facts['release']}.0".partition(".")
    second = second.partition(".")[0]
    if facts["system"] == "Darwin":
        return [f"macosx_{first}_{second}_{machine}"]
    if facts["libc"] == "musl":
        return [f"musllinux_1_{n}_{machine}" for n in (2, 1, 0)]
    newest = int(second) if second.isdigit() else 17
    tags = [f"manylinux_2_{n}_{machine}" for n in range(newest, 4, -1)]
    return [*tags, *(f"manylinux{old}_{machine}" for old in ("2014", "2010", "1"))]


def _full(facts: dict[str, Any]) -> ServerError:
    free, needed = facts["free"] // _MB, NEEDED // _MB
    return ServerError(
        "disk_full", folder=facts["base"], free=str(free), needed=str(needed)
    )


def _reason(failed: _Failed, facts: dict[str, Any]) -> ServerError:
    if failed.code == "disk_full":
        return _full(facts)
    libc = " musl" if facts["libc"] == "musl" else ""
    kind = f"{facts['system']} {facts['machine']}{libc}"
    if failed.code == "no_build":
        return ServerError("no_build", what=str(failed), machine=kind)
    return ServerError(failed.code, str(failed))


__all__ = ["BESIDE", "NEEDED", "SIZE", "Tell", "bring_kt", "platforms", "this_kt"]
