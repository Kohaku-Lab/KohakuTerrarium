"""Bridge a forked POSIX shell and websocket through a pseudo-terminal.

Client frames provide terminal input or dimensions; server frames carry decoded
terminal output or errors.
"""

import asyncio
import json
import os
import signal
import struct
from collections.abc import Sequence
from typing import TYPE_CHECKING

from kohakuterrarium.studio.node.attach.pty.router import _find_shell
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from starlette.websockets import WebSocket

logger = get_logger(__name__)

# How long a program that closed its terminal may take to end.
_LAST_STEPS_SECONDS = 2.0


async def _wait_ready(fd: int, *, writable: bool = False) -> None:
    """Wait for a nonblocking descriptor to become ready."""
    loop = asyncio.get_running_loop()
    ready = loop.create_future()

    def wake() -> None:
        if not ready.done():
            ready.set_result(None)

    add = loop.add_writer if writable else loop.add_reader
    remove = loop.remove_writer if writable else loop.remove_reader
    add(fd, wake)
    try:
        await ready
    finally:
        remove(fd)


async def _read_fd(fd: int) -> bytes:
    """Read available terminal output without occupying a worker thread."""
    while True:
        try:
            return os.read(fd, 4096)
        except BlockingIOError:
            await _wait_ready(fd)


async def _write_fd(fd: int, data: bytes) -> None:
    """Write all terminal input, awaiting capacity after partial writes."""
    remaining = memoryview(data)
    while remaining:
        try:
            written = os.write(fd, remaining)
        except BlockingIOError:
            await _wait_ready(fd, writable=True)
        else:
            if written == 0:
                raise OSError("Terminal write made no progress")
            remaining = remaining[written:]


def _open_terminal() -> tuple[int, int]:
    """The two ends of a new terminal: the one KT reads, and the one for the program."""
    import pty

    if hasattr(os, "openpty"):
        return pty.openpty()
    # Python on Android has only the steps of ``openpty``.
    master_fd = os.posix_openpt(os.O_RDWR | os.O_NOCTTY)
    try:
        os.grantpt(master_fd)
        os.unlockpt(master_fd)
        return master_fd, os.open(os.ptsname(master_fd), os.O_RDWR | os.O_NOCTTY)
    except BaseException:
        os.close(master_fd)
        raise


async def _reap_child(child_pid: int, patience: float = 0.0) -> int | None:
    """Reap the program without blocking the event loop, and return its exit code.

    One that has not ended after ``patience`` seconds is terminated.
    """
    loop = asyncio.get_running_loop()
    polite = loop.time() + patience
    deadline = polite + 1.0
    sent_term = sent_kill = False
    while True:
        try:
            ended, status = os.waitpid(child_pid, os.WNOHANG)
        except ChildProcessError:
            return None
        if ended:
            return os.waitstatus_to_exitcode(status)
        try:
            if not sent_term and loop.time() >= polite:
                os.kill(child_pid, signal.SIGTERM)
                sent_term = True
            elif sent_term and not sent_kill and loop.time() >= deadline:
                os.kill(child_pid, signal.SIGKILL)
                sent_kill = True
        except ProcessLookupError:
            pass
        await asyncio.sleep(0.02)


async def _cleanup(
    master_fd: int, child_pid: int, tasks: list[asyncio.Task], patience: float
) -> int | None:
    """Stop descriptor users, close the terminal, and reap its program."""
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    try:
        os.close(master_fd)
    finally:
        code = await _reap_child(child_pid, patience)
    return code


async def pty_session(
    websocket: "WebSocket", cwd: str, command: Sequence[str] = ()
) -> int | None:
    """Run a login shell, or ``command``, until the PTY or the websocket side closes.

    Returns the exit code of a program that ended by itself.
    """
    import fcntl
    import termios

    command = list(command) or [_find_shell(), "-l"]

    if not os.path.isdir(cwd):
        logger.warning("Terminal cwd does not exist, falling back to home", cwd=cwd)
        cwd = os.path.expanduser("~")

    logger.info("Starting Unix PTY terminal", program=command[0], cwd=cwd)

    master_fd, slave_fd = _open_terminal()

    env = {
        **os.environ,
        "TERM": "xterm-256color",
        "COLORTERM": "truecolor",
    }
    try:
        child_pid = os.fork()
    except BaseException:
        os.close(master_fd)
        os.close(slave_fd)
        raise
    if child_pid == 0:
        # A session-leading child must bind all standard streams to the slave PTY.
        try:
            os.setsid()
            os.close(master_fd)
            os.dup2(slave_fd, 0)
            os.dup2(slave_fd, 1)
            os.dup2(slave_fd, 2)
            if slave_fd > 2:
                os.close(slave_fd)
            os.chdir(cwd)
            os.execvpe(command[0], command, env)
        except Exception:
            os._exit(1)

    # The parent owns only the master endpoint used for asynchronous bridging.
    os.close(slave_fd)

    async def read_pty():
        while True:
            try:
                data = await _read_fd(master_fd)
            except OSError:
                return
            if not data:
                return
            await websocket.send_json(
                {"type": "output", "data": data.decode("utf-8", errors="replace")}
            )

    async def write_pty():
        try:
            while True:
                raw = await websocket.receive_text()
                msg = json.loads(raw)
                if msg.get("type") == "input" and msg.get("data"):
                    await _write_fd(master_fd, msg["data"].encode("utf-8"))
                elif msg.get("type") == "resize":
                    rows = msg.get("rows", 24)
                    cols = msg.get("cols", 80)
                    winsize = struct.pack("HHHH", rows, cols, 0, 0)
                    fcntl.ioctl(master_fd, termios.TIOCSWINSZ, winsize)
        except Exception as left:
            # Named by its class: at another place there is no library of web servers.
            if type(left).__name__ != "WebSocketDisconnect":
                raise

    tasks = []
    ended = False
    try:
        os.set_blocking(master_fd, False)
        await websocket.send_json({"type": "output", "data": ""})
        tasks = [asyncio.create_task(read_pty()), asyncio.create_task(write_pty())]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
        ended = tasks[0] in done
    finally:
        patience = _LAST_STEPS_SECONDS if ended else 0.0
        cleanup = asyncio.create_task(_cleanup(master_fd, child_pid, tasks, patience))
        cancelled = None
        while not cleanup.done():
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError as exc:
                cancelled = exc
        code = cleanup.result()
        if cancelled is not None:
            raise cancelled
    return code if ended else None
