"""A server that is a program on this computer: how it starts, and what it writes."""

import asyncio
import logging
import os
import re
import threading
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.mcp.entry.server import MCPServerConfig
from kohakuterrarium.utils.platform.long_path import program_folder
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.after_end import leaving_nothing

program_environment = deferred(
    "kohakuterrarium.launcher.outside.programs:program_environment"
)

logger = get_logger(__name__)

KEPT_LINES = 12
_KEPT_CHARS = 300
_READ_BYTES = 4096
# How long the last words of a program that ended are waited for.
_LAST_WORDS_S = 1.0

_CONTROLS = re.compile(
    r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|[\x00-\x08\x0b-\x1f]"
)
# Variables that hold a secret, and those that are about KT's own program.
_KEPT_BACK = re.compile(
    r"key|token|secret|passw|credential|cookie|(?<!SSH_)auth(?!ority)"
    r"|^(?:kt_|python|virtual_env|ld_library_path|dyld_)",
    re.IGNORECASE,
)
_NOISE = "Failed to parse JSONRPC message from server"


class _WithoutNoise(logging.Filter):
    """Leaves out the traceback for each line that is no message; KT says it once."""

    def filter(self, record: logging.LogRecord) -> bool:
        return record.msg != _NOISE


logging.getLogger("mcp.client.stdio").addFilter(_WithoutNoise())


class ProgramWords:
    """What a program writes on its error output; the last lines are kept.

    ``file`` is given to the program and closed here once it runs, so the reading ends
    with the program.
    """

    def __init__(self, server: str) -> None:
        reading, writing = os.pipe()
        self.file = os.fdopen(writing, "w")
        self._server = server
        self._lines: deque[str] = deque(maxlen=KEPT_LINES)
        self._reader = threading.Thread(
            target=self._read, args=(reading,), name=f"mcp_words_{server}", daemon=True
        )
        self._reader.start()

    def _read(self, reading: int) -> None:
        rest = b""
        with os.fdopen(reading, "rb", buffering=0) as source:
            while block := source.read(_READ_BYTES):
                *lines, rest = re.split(rb"[\r\n]+", rest + block)
                for line in lines:
                    self._keep(line)
                if len(rest) > _READ_BYTES:
                    self._keep(rest)
                    rest = b""
        self._keep(rest)

    def _keep(self, raw: bytes) -> None:
        line = _CONTROLS.sub("", raw.decode("utf-8", errors="replace")).rstrip()
        if line:
            self._lines.append(line[:_KEPT_CHARS])
            logger.debug("MCP server wrote", server=self._server, line=line)

    def last(self) -> str:
        """The last lines so far, one under another."""
        return "\n".join(list(self._lines))

    async def last_of_all(self) -> str:
        """The last lines of a program that has ended."""
        await asyncio.to_thread(self._reader.join, _LAST_WORDS_S)
        return self.last()

    def close(self) -> None:
        self.file.close()


def server_environment(own: dict[str, str]) -> dict[str, str]:
    """The variables a server gets: the ordinary ones of KT, then its ``own``.

    A proxy, certificates or the folder of a package manager work as in a terminal; a
    key reaches a server only when its entry names it.
    """
    env = program_environment()
    passed = {k: v for k, v in env.items() if not _KEPT_BACK.search(k)}
    return {**passed, **own}


def folder_of(config: MCPServerConfig, working: Path | None) -> Path | None:
    """The folder a server starts in; None is the one KT runs in."""
    if not config.cwd:
        return working if working is not None and working.is_dir() else None
    folder = Path(config.cwd).expanduser()
    folder = folder if working is None else working / folder
    if not folder.is_dir():
        raise MCPConfigError(
            f"MCP server {config.name}: its folder {folder} is not there"
        )
    return folder


def names_a_folder(config: MCPServerConfig) -> bool:
    """Whether the arguments of a server name a folder, or a place that is not there."""
    values = (part for arg in config.args for part in (arg, arg.partition("=")[2]))
    return any(
        (value[:1] in (".", "~") or os.path.isabs(value))
        and not os.path.isfile(os.path.expanduser(value))
        for value in values
        if value
    )


async def _started_in(folder: Path | None) -> str | None:
    return folder and await asyncio.to_thread(program_folder, folder)


@asynccontextmanager
async def program(
    config: MCPServerConfig, working: Path | None, words: ProgramWords
) -> AsyncIterator[Any]:
    """Run the server and give the streams to talk with it."""
    from mcp.client.stdio import StdioServerParameters, stdio_client

    if not config.command:
        raise MCPConfigError(
            f"MCP server {config.name}: stdio transport requires 'command'"
        )
    environment = await asyncio.to_thread(server_environment, config.env)
    folder = await _started_in(folder_of(config, working))
    with leaving_nothing(environment) as env:
        params = StdioServerParameters(
            command=config.command,
            args=config.args,
            env=env,
            cwd=folder,
            encoding_error_handler="replace",
        )
        async with stdio_client(params, errlog=words.file) as streams:
            words.close()
            yield streams


__all__ = [
    "ProgramWords",
    "folder_of",
    "names_a_folder",
    "program",
    "server_environment",
]
