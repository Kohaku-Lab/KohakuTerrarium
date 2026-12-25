"""Bridge Windows shells through ConPTY with a subprocess-pipe fallback."""

import asyncio
import ctypes
import json
import os
import signal
import sys
from collections.abc import Awaitable, Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor

from starlette.websockets import WebSocket, WebSocketDisconnect

from kohakuterrarium.builtins.tools.subprocess.shell_utils import (
    start_process_tree,
    terminate_process_tree,
)
from kohakuterrarium.studio.node.attach.pty.console_host import console_host_of
from kohakuterrarium.studio.node.attach.pty.router import _find_shell
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.long_path import program_folder

logger = get_logger(__name__)

if sys.platform == "win32":
    try:
        from winpty import PTY as _WinPTY
    except ImportError:
        _WinPTY = None
else:
    _WinPTY = None


# How long the output of an ended shell may take to come to its end.
_DRAIN_SECONDS = 5.0
# How often the read of an ended shell is cancelled until it ends.
_CANCEL_SECONDS = 0.05
# How long programs that write on may keep their console after the shell.
_WRITERS_SECONDS = 1.0
# The threads of winpty use the handles of a console for a moment after its end;
# released earlier, Windows gives the handles to others and a thread can hang.
_RELEASE_SECONDS = 0.2
# How much of a paste goes to the console at a time.
_PASTE_CHARS = 4096
_endings: set[asyncio.Task] = set()


def _stop(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        logger.debug("Terminal process had already ended", pid=pid)


async def _until_one_ends(
    reading: Coroutine, writing: Coroutine, end: Callable[[], Awaitable[None]]
) -> None:
    """Run both directions until one ends or the session is cancelled, then ``end``.

    The end runs to its last step even when the session is cancelled again.
    """
    tasks = {asyncio.create_task(reading), asyncio.create_task(writing)}

    async def finish() -> None:
        for task in tasks:
            task.cancel()
        await asyncio.wait(tasks)
        await end()

    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        ending = asyncio.create_task(finish())
        _endings.add(ending)
        ending.add_done_callback(_endings.discard)
        await asyncio.shield(ending)


def _let_ctrl_c_through() -> None:
    """Have the shells started from here end a program at Ctrl+C.

    A KT that was started in a process group of its own ignores it, and hands that on.
    """
    ctypes.WinDLL("kernel32").SetConsoleCtrlHandler(None, False)


async def conpty_session(websocket: WebSocket, cwd: str) -> None:
    """Run a Windows shell through the low-level ``winpty.PTY`` interface.

    ConPTY owns terminal emulation, ANSI handling, and line-ending translation; this
    coroutine only forwards terminal data and resize requests.
    """
    shell = _find_shell()

    # ConPTY fails during spawn when the working directory does not exist.
    if not os.path.isdir(cwd):
        logger.warning("Terminal cwd does not exist, falling back to home", cwd=cwd)
        cwd = os.path.expanduser("~")
    cwd = await asyncio.to_thread(program_folder, cwd)

    logger.info("Starting ConPTY terminal", shell=shell, cwd=cwd)

    os.environ.setdefault("TERM", "xterm-256color")
    os.environ.setdefault("COLORTERM", "truecolor")

    try:
        _let_ctrl_c_through()
        pty = _WinPTY(80, 24)
        spawned = pty.spawn(shell, cwd=cwd)
        if not spawned:
            logger.error("ConPTY spawn returned False")
            await pipe_session(websocket, cwd)
            return
        # A successful spawn result is insufficient if the child exits immediately.
        if not pty.isalive():
            logger.error("ConPTY process died immediately after spawn")
            await pipe_session(websocket, cwd)
            return
    except Exception as e:
        logger.error("ConPTY spawn failed", error=str(e), exc_info=True)
        await pipe_session(websocket, cwd)
        return

    logger.info("ConPTY spawned", pid=pty.pid)

    loop = asyncio.get_running_loop()
    # A console takes about a second for a megabyte.
    typist = ThreadPoolExecutor(1, thread_name_prefix="conpty-write")

    def _blocking_read():
        """Read in the executor, returning ``None`` for EOF or terminal failure."""
        try:
            return pty.read(blocking=True)
        except Exception:
            return None

    def _drain():
        """Read until the output ends; winpty closes the console after that."""
        while (data := _blocking_read()) is not None:
            if not data and pty.iseof():
                return

    def _cancel_read():
        """End the read that waits for output; one that finds output goes on."""
        try:
            pty.cancel_io()
        except Exception as e:
            logger.debug("No ConPTY read to cancel", error=str(e))

    async def read_pty():
        try:
            await websocket.send_json({"type": "output", "data": ""})
            while pty.isalive() or not pty.iseof():
                data = await loop.run_in_executor(None, _blocking_read)
                if data is None:
                    break
                if data:
                    await websocket.send_json({"type": "output", "data": data})
        except Exception as e:
            logger.error("ConPTY read error", error=str(e), exc_info=True)

    async def write_pty():
        try:
            while True:
                raw = await websocket.receive_text()
                msg = json.loads(raw)
                if msg.get("type") == "input" and msg.get("data"):
                    text = msg["data"]
                    for start in range(0, len(text), _PASTE_CHARS):
                        part = text[start : start + _PASTE_CHARS]
                        await loop.run_in_executor(typist, pty.write, part)
                elif msg.get("type") == "resize":
                    cols = int(msg.get("cols", 80))
                    rows = int(msg.get("rows", 24))
                    pty.set_size(cols, rows)
        except WebSocketDisconnect:
            pass
        except Exception as e:
            logger.error("ConPTY write error", error=str(e), exc_info=True)

    async def end() -> None:
        # The programs the shell started end with the console, which closes after it.
        if pty.isalive():
            _stop(pty.pid)
        rest = loop.run_in_executor(None, _drain)
        started = loop.time()
        host_stopped = False
        while not (await asyncio.wait({rest}, timeout=_CANCEL_SECONDS))[0]:
            waited = loop.time() - started
            if waited >= _DRAIN_SECONDS:
                logger.warning("ConPTY output did not end", pid=pty.pid)
                break
            if waited >= _WRITERS_SECONDS and not host_stopped:
                host_stopped = True
                if (host := console_host_of(pty.pid)) is not None:
                    _stop(host)
            _cancel_read()
        typist.shutdown(wait=False, cancel_futures=True)
        await asyncio.sleep(_RELEASE_SECONDS)
        logger.info("ConPTY session ended")

    await _until_one_ends(read_pty(), write_pty(), end)


async def pipe_session(websocket: WebSocket, cwd: str) -> None:
    """Bridge a shell through plain subprocess pipes when ConPTY is unavailable."""
    shell = _find_shell()
    logger.warning("Using pipe session (no PTY)", shell=shell)
    proc = await start_process_tree(
        shell,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=cwd,
    )

    async def read_out():
        await websocket.send_json({"type": "output", "data": ""})
        while data := await proc.stdout.read(4096):
            await websocket.send_json(
                {"type": "output", "data": data.decode("utf-8", errors="replace")}
            )

    async def write_in():
        try:
            while True:
                raw = await websocket.receive_text()
                msg = json.loads(raw)
                if msg.get("type") == "input" and msg.get("data"):
                    proc.stdin.write(msg["data"].encode("utf-8"))
                    await proc.stdin.drain()
        except WebSocketDisconnect:
            pass

    async def end() -> None:
        await terminate_process_tree(proc)

    await _until_one_ends(read_out(), write_in(), end)


def has_conpty() -> bool:
    """Return whether the native ConPTY wrapper is available."""
    return _WinPTY is not None
