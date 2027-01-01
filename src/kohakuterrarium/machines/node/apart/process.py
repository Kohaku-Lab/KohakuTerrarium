"""One run of a node process, from its start to its end."""

import asyncio
import os
import subprocess
import sys
import threading
from dataclasses import dataclass, replace

from kohakuterrarium.hosting.desktop_launch import LAUNCH_ENV
from kohakuterrarium.machines.node.apart.order import END, NodeOrder
from kohakuterrarium.session.run_state import is_left_alone
from kohakuterrarium.studio.identity.node_settings import runs_separate
from kohakuterrarium.utils.logging import get_logger, log_dir, log_file_name
from kohakuterrarium.utils.process.interpreter import own_module, python_command
from kohakuterrarium.utils.process.name import process_name

logger = get_logger(__name__)

ENTRY = "kohakuterrarium.serving.node"
# Read by the interpreter of Windows when it starts.
VENV_LAUNCHER = "__PYVENV_LAUNCHER__"


def _environment() -> dict[str, str]:
    """Our environment, without the key to the window of the desktop app."""
    return {key: value for key, value in os.environ.items() if key != LAUNCH_ENV}


def _interpreter() -> tuple[list[str], dict[str, str]]:
    """The interpreter to start, and its environment.

    On Windows the ``python.exe`` of a virtual environment only starts the real one;
    that is started directly, and told which environment it belongs to.
    """
    command = python_command()
    base = getattr(sys, "_base_executable", sys.executable)
    if sys.platform != "win32" or command != [sys.executable] or base == command[0]:
        return command, _environment()
    return [base], {**_environment(), VENV_LAUNCHER: sys.executable}


def _start() -> subprocess.Popen:
    """Start a process that loads its modules and then waits for its order."""
    command, environment = _interpreter()
    return subprocess.Popen(
        [*command, *own_module(ENTRY)],
        stdin=subprocess.PIPE,
        env=environment,
        # A window of its own would take Ctrl+C, which is for the host alone.
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )


@dataclass(frozen=True)
class _Early:
    process: subprocess.Popen
    environment: dict[str, str]


_early: list[_Early] = []


def start_early() -> None:
    """Have the first node process load its modules while the server loads its own.

    It ends with this process when nobody needs it. Nothing happens where creatures
    run in the server.
    """
    if _early or not runs_separate():
        return
    try:
        _early.append(_Early(_start(), _environment()))
    except OSError as exc:
        logger.warning("the node process does not start early", error=str(exc))


def _take_or_start() -> subprocess.Popen:
    """The process that started early, if it runs in our present environment."""
    if not _early:
        return _start()
    early = _early.pop()
    if early.process.poll() is None and early.environment == _environment():
        return early.process
    early.process.stdin.close()
    return _start()


class NodeProcess:
    """A started process; :attr:`ended` gives its exit code.

    Its stdin stays open as long as this process lives: when that ends, the node
    process closes its sessions and ends too.
    """

    def __init__(self, order: NodeOrder) -> None:
        self._process = _take_or_start()
        self.pid = self._process.pid
        name = log_file_name(self.pid)
        self.log_path = log_dir() / name
        loop = asyncio.get_running_loop()
        self.ended: asyncio.Future[int] = loop.create_future()
        threading.Thread(
            target=self._wait, args=(loop,), name=f"node-{self.pid}", daemon=True
        ).start()
        told = replace(order, log_name=name, process_name=process_name())
        try:
            self._process.stdin.write(told.to_line())
            self._process.stdin.flush()
        except OSError as exc:
            logger.warning("the node process ended at once", error=str(exc))

    def _wait(self, loop: asyncio.AbstractEventLoop) -> None:
        code = self._process.wait()
        try:
            loop.call_soon_threadsafe(self._has_ended, code)
        except RuntimeError:
            # The loop closed first: nobody waits any more.
            pass

    def _has_ended(self, code: int) -> None:
        if not self.ended.done():
            self.ended.set_result(code)

    async def stop(self, patience: float) -> int:
        """Ask it to end, and end it after ``patience`` seconds.

        One whose host was left alone itself is left alone too.
        """
        try:
            if not is_left_alone():
                self._process.stdin.write(END)
            self._process.stdin.close()
        except OSError:
            pass
        done, _ = await asyncio.wait({self.ended}, timeout=patience)
        if not done:
            logger.warning("the node process does not end by itself", pid=self.pid)
            self._process.kill()
        return await asyncio.shield(self.ended)


__all__ = ["ENTRY", "VENV_LAUNCHER", "NodeProcess", "start_early"]
