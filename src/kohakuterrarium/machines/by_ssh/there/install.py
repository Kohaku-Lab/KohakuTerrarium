"""An install of KT for its own use at the server: one folder, with a Python of its own."""

import asyncio
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

from kohakuterrarium.hypha.there.streams import Port
from kohakuterrarium.machines.by_ssh.there.look import environment
from kohakuterrarium.machines.by_ssh.there.place import WHOLE, install_of, python_of

_FULL = (errno.ENOSPC, errno.EDQUOT)
# What pip says when it does not get to the index, and when that has no build for here.
_NOT_REACHED = re.compile(
    r"NewConnectionError|ConnectTimeoutError|NameResolutionError|ProxyError|SSLError"
    r"|ReadTimeoutError|Connection (?:broken|refused|reset)|Network is unreachable"
    r"|Temporary failure in name resolution|HTTP error [45]\d\d",
    re.I,
)
_NO_BUILD = re.compile(r"No matching distribution found for ([\w.\[\]-]+)", re.I)
_DISK = re.compile(r"No space left on device|Disk quota exceeded", re.I)
_LIBRARY = re.compile(
    r"^\s*(?:Downloading|Processing|Using cached) (?:\S*/)?([\w.]+)-\d"
)
_SAID = 40


class _Failed(Exception):
    """``code`` says why, ``text`` in the words of pip."""

    def __init__(self, code: str, text: str = "") -> None:
        super().__init__(text)
        self.code, self.text = code, text


async def install(
    port: Port,
    folder: str,
    name: str,
    about: dict[str, Any],
    index: str,
    brings: bool,
) -> None:
    """Take KT from the line and install it under ``name``, with the Python that comes
    first when KT ``brings`` one, else with a copy of the one this runs in.

    The files come as frames ``{"file": name}`` and pieces, ``{"done": True}`` after the
    last. pip gets the libraries; when it does not reach the index, KT is told and sends
    those too. The last frame says ``{"ok": True}`` or ``{"failed": code, "text": why}``.
    """
    target = install_of(folder, name)
    try:
        await asyncio.to_thread(_empty, target)
        await port.send({"ready": True})
        files = await _taken(port, target / "sent")
        await port.send({"step": "unpack"})
        await asyncio.to_thread(_put_python, files[0] if brings else None, target)
        wheel = next(one for one in files if one.suffix == ".whl")
        env = {**await _environment(index), "TMPDIR": str(target / "sent")}
        try:
            await _pip(port, target, env, [str(wheel)])
        except _Failed as why:
            if why.code != "no_internet":
                raise
            await port.send({"wants": "libraries", "text": why.text})
            await _taken(port, target / "sent")
            await port.send({"step": "libraries"})
            beside = ["--no-index", "--find-links", str(target / "sent"), str(wheel)]
            await _pip(port, target, env, beside)
        await asyncio.to_thread(_finish, target, about)
        await port.send({"ok": True})
    except _Failed as why:
        await asyncio.to_thread(shutil.rmtree, target, True)
        await port.send({"failed": why.code, "text": why.text})
    except OSError as error:
        await asyncio.to_thread(shutil.rmtree, target, True)
        code = "disk_full" if error.errno in _FULL else "not_written"
        await port.send({"failed": code, "text": str(error)})
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise


def _empty(target: Path) -> None:
    """A new folder in place of an install that did not get to its end."""
    shutil.rmtree(target, ignore_errors=True)
    for one in (target.parent.parent, target.parent, target, target / "sent"):
        one.mkdir(mode=0o700, parents=True, exist_ok=True)


async def _taken(port: Port, into: Path) -> list[Path]:
    """The files that come now."""
    files: list[Path] = []
    out = None
    try:
        while True:
            head, body = await port.receive_bytes()
            if head.get("done"):
                return files
            if named := head.get("file"):
                if out is not None:
                    out.close()
                files.append(into / Path(named).name)
                out = files[-1].open("wb")
            elif body and out is not None:
                await asyncio.to_thread(out.write, body)
                await port.send({"took": len(body)})
    finally:
        if out is not None:
            out.close()


def _put_python(archive: Path | None, target: Path) -> None:
    if archive is None:
        shutil.copytree(sys.base_prefix, target / "python", symlinks=True)
        return
    with tarfile.open(archive, "r:gz") as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(target, filter="data")
        else:
            tar.extractall(target)
    archive.unlink()


async def _environment(index: str) -> dict[str, str]:
    """That of the user, whose proxy and settings of pip count, with ``index`` only where
    they name none."""
    env = await environment()
    given = "PIP_INDEX_URL" in env or any(
        "index-url" in one.read_text(encoding="utf-8", errors="replace")
        for one in (
            Path(env.get("PIP_CONFIG_FILE") or "/etc/pip.conf"),
            Path.home() / ".config/pip/pip.conf",
            Path.home() / ".pip/pip.conf",
        )
        if one.is_file()
    )
    if index and not given:
        env["PIP_INDEX_URL"] = index
    # What would have pip install somewhere else.
    for name in ("PIP_TARGET", "PIP_PREFIX", "PIP_USER", "PIP_REQUIRE_VIRTUALENV"):
        env.pop(name, None)
    return env


async def _pip(port: Port, target: Path, env: dict[str, str], what: list[str]) -> None:
    command = [
        *(python_of(target), "-I", "-m", "pip", "install", "--no-input"),
        *("--disable-pip-version-check", "--no-cache-dir", "--progress-bar", "off"),
        # A home on a share is slow; nothing is built at the server.
        *("--only-binary", ":all:", "--no-warn-script-location", "--timeout", "15"),
        *("--retries", "2", "--no-user", *what),
    ]
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        cwd=target,
        start_new_session=True,
    )
    said: list[str] = []
    try:
        while line := await process.stdout.readline():
            text = line.decode("utf-8", "replace").rstrip()
            said = [*said[-_SAID:], text]
            if found := _LIBRARY.match(text):
                await port.send({"step": "libraries", "library": found[1]})
            elif text.startswith("Installing collected"):
                await port.send({"step": "put"})
        if await process.wait() == 0:
            return
    finally:
        if process.returncode is None:
            os.killpg(process.pid, 9)
    raise reason_of("\n".join(said))


def reason_of(said: str) -> _Failed:
    """Why pip failed, from what it printed last."""
    last = next(
        (one for one in reversed(said.splitlines()) if one.startswith("ERROR")), ""
    )
    if _DISK.search(said):
        return _Failed("disk_full", last)
    if _NOT_REACHED.search(said):
        return _Failed("no_internet", last)
    if found := _NO_BUILD.search(said):
        return _Failed("no_build", found[1])
    return _Failed("not_installed", last or said[-300:])


def _finish(target: Path, about: dict[str, Any]) -> None:
    shutil.rmtree(target / "sent", ignore_errors=True)
    found = (
        os.path.join(at, one)
        for at, folders, names in os.walk(target)
        for one in (*folders, *names)
    )
    # What it takes of a disk or a quota, in blocks of 512 bytes.
    size = sum(os.lstat(one).st_blocks for one in found) * 512
    whole = {**about, "megabytes": size // (1024 * 1024)}
    (target / WHOLE).write_text(json.dumps(whole), encoding="utf-8")


__all__ = ["install", "reason_of"]
