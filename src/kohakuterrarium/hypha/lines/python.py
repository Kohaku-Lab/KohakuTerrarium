"""A Python brought to a computer that has none KT can use."""

import asyncio
import hashlib
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.line import Line, NoPythonError
from kohakuterrarium.utils.config_dir import config_subdir
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.outside.clients import async_client

RELEASE, VERSION = "20261215", "3.13.18"
_FROM = "https://github.com/astral-sh/python-build-standalone/releases/download"
# By system, machine and C library: the build and its SHA-256.
BUILDS = {
    ("Linux", "x86_64", "gnu"): (
        "x86_64-unknown-linux-gnu",
        "ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7",
    ),
    ("Linux", "x86_64", "musl"): (
        "x86_64-unknown-linux-musl",
        "f093e613b828749f8c2bfc7eee4196a0bb1f45604f505d98a48ebe1d4d536f1d",
    ),
    ("Linux", "aarch64", "gnu"): (
        "aarch64-unknown-linux-gnu",
        "6ba18019c976442543df14609e3c8d32943a85dff417900cea3fc9290a61748d",
    ),
    ("Linux", "aarch64", "musl"): (
        "aarch64-unknown-linux-musl",
        "4e693dc43ad086c61369faea8cb04d71fd146bf0b1b886a65f74ad26910046a8",
    ),
    ("Linux", "armv7l", "gnu"): (
        "armv7-unknown-linux-gnueabihf",
        "09432f6361955c30a31d7c2b0444f5c521f521721f1d4b78aa7de35729a6c392",
    ),
    ("Linux", "riscv64", "gnu"): (
        "riscv64-unknown-linux-gnu",
        "c46df85943728043eeac886e7fbc2e12e7a613e4a73bd363853f935c7c172759",
    ),
    ("Darwin", "arm64", "gnu"): (
        "aarch64-apple-darwin",
        "d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8",
    ),
    ("Darwin", "x86_64", "gnu"): (
        "x86_64-apple-darwin",
        "f42a1c210e73a27dcbecb5bafc0ef6733b5d9f2606c73fc714ecef3e3428cfc0",
    ),
}
_PIECE = 256 * 1024
_SEND_S = 900.0
_TAKEN = b"kt-hypha taken"
# Takes the archive from its input until the end and unpacks it beside the old one.
TAKE = (
    "set -e; d=$HOME/.cache/kohakuterrarium; mkdir -p $d; chmod 700 $d; cd $d; "
    'echo "kt-hypha python"; cat > python.tgz; rm -rf new; mkdir new; '
    "tar -xzf python.tgz -C new; rm -rf python; mv new/python python; "
    'rm -rf new python.tgz; echo "kt-hypha taken"'
)
_fetching: dict[str, asyncio.Lock] = {}


async def archive(missing: NoPythonError) -> Path:
    """The build for a computer, fetched once and checked."""
    machine = {"amd64": "x86_64", "armv8l": "armv7l"}.get(
        missing.machine, missing.machine
    )
    found = BUILDS.get((missing.system, machine, missing.libc))
    if found is None:
        raise LineError(
            f"{missing}, and KT has none to bring for it. Install Python 3.10 or newer "
            "there",
            "no_python",
        )
    build, digest = found
    folder = config_subdir("hypha", "python")
    target = folder / f"{VERSION}-{build}.tar.gz"
    async with _fetching.setdefault(build, asyncio.Lock()):
        if not await asyncio.to_thread(target.is_file):
            await _fetch(build, digest, target)
    return target


async def _fetch(build: str, digest: str, target: Path) -> None:
    name = f"cpython-{VERSION}%2B{RELEASE}-{build}-install_only_stripped.tar.gz"
    part, seen = target.with_suffix(".part"), hashlib.sha256()
    try:
        async with (
            async_client(follow_redirects=True, timeout=60.0) as client,
            client.stream("GET", f"{_FROM}/{RELEASE}/{name}") as answer,
        ):
            answer.raise_for_status()
            with part.open("wb") as file:
                async for data in answer.aiter_bytes(_PIECE):
                    seen.update(data)
                    await asyncio.to_thread(file.write, data)
        if seen.hexdigest() != digest:
            raise OSError("it is not the file that KT expects")
        await asyncio.to_thread(replace_file, part, target)
    except Exception as error:
        part.unlink(missing_ok=True)
        raise LineError(
            f"There is no Python 3.10 or newer there, and KT could not fetch one: {error}",
            "no_python",
        ) from error


async def bring(
    open_line: Callable[[str], Awaitable[Line]], missing: NoPythonError
) -> None:
    """Unpack a Python into KT's folder at a place; ``open_line`` runs a script there."""
    data = await asyncio.to_thread((await archive(missing)).read_bytes)
    line = await open_line(TAKE)
    try:
        await asyncio.wait_for(_send(line, data), _SEND_S)
    except asyncio.TimeoutError:
        raise LineError("Python did not arrive there in time", "no_python") from None
    finally:
        await line.close()


async def _send(line: Any, data: bytes) -> None:
    seen = b""
    try:
        while b"kt-hypha python\n" not in seen:
            seen += await line.read(1)
        for at in range(0, len(data), _PIECE):
            line.write(data[at : at + _PIECE])
            await line.drain()
        await line.end_input()
        while _TAKEN not in seen:
            seen += await line.read(1)
    except EOFError:
        reason = await line.why()
        raise LineError(
            f"Python could not be unpacked there: {reason}", "no_python"
        ) from None


__all__ = ["BUILDS", "archive", "bring"]
