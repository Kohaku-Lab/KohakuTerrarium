"""A window of ``kt app`` finds, leaves and ends the servers that go on without one."""

import os
import signal
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Protocol

from kohakuterrarium.hosting.ending import END_SECONDS
from kohakuterrarium.llm.scripted_model import scripted_models
from kohakuterrarium.serving.desktop.stay.record import (
    CLOSED,
    JOINED,
    READY,
    SHUTDOWN,
    WAITING,
    find_server,
    read_record,
    records_folder,
    running_code,
    server_records,
    write_record,
)
from kohakuterrarium.utils.file.atomic import remove_file
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.identity import Match, identity

logger = get_logger(__name__)

ANSWER_SECONDS = 10.0
_POLL_SECONDS = 0.05


class ServerProcess(Protocol):
    """What a window does with the process of its server."""

    def poll(self) -> int | None: ...

    def wait(self, timeout: float | None = None) -> Any: ...

    def terminate(self) -> None: ...

    def kill(self) -> None: ...


class FoundServer:
    """The process of a server that another window started."""

    def __init__(self, record: dict[str, Any]) -> None:
        self._record = record
        self.pid = int(record["pid"])

    def poll(self) -> int | None:
        return 0 if find_server(self._record).ended else None

    def wait(self, timeout: float | None = None) -> int:
        if not _wait_until(lambda: self.poll() is not None, timeout):
            raise TimeoutError(f"server {self.pid} did not end")
        return 0

    def terminate(self) -> None:
        self._signal(signal.SIGTERM)

    def kill(self) -> None:
        self._signal(getattr(signal, "SIGKILL", signal.SIGTERM))

    def _signal(self, number: int) -> None:
        # The id may belong to another program by now.
        if find_server(self._record) is not Match.SAME:
            return
        try:
            os.kill(self.pid, number)
        except OSError as exc:
            logger.warning("The server cannot be ended", pid=self.pid, error=str(exc))


def join_server() -> tuple[FoundServer, Path, dict[str, Any]] | None:
    """The server that waits for a window, now the server of this one.

    Its record holds the token that lets this window in. A server that runs other code
    is ended first, so that the new code starts.
    """
    with _one_window_at_a_time() as mine:
        if not mine:
            return None
        for path, record in _waiting():
            if record.get("code") != running_code():
                logger.info("The waiting server runs another KT; it ends")
                end_server(path, record)
                continue
            pid = os.getpid()
            window = {"window": pid, "window_process": identity(pid)}
            write_record(path, {**record, "status": JOINED, **window})
            server = FoundServer(record)
            answer = _answer(path, server)
            if answer is not None:
                # The token is for this window only.
                write_record(path, {k: v for k, v in answer.items() if k != "token"})
                return server, path, answer
            logger.warning("The waiting server did not answer", pid=server.pid)
    return None


def leave_server(server: ServerProcess, path: Path, timeout: float) -> bool:
    """Tell the server that its window has closed; whether it goes on without one."""
    record = read_record(path)
    if record.get("status") != READY:
        return False
    write_record(path, {**record, "status": CLOSED})

    def answered() -> bool:
        return read_record(path).get("status") == WAITING or server.poll() is not None

    return _wait_until(answered, timeout) and server.poll() is None


def end_server(path: Path, record: dict[str, Any]) -> bool:
    """End a server that waits; whether it has ended."""
    server = FoundServer(record)
    write_record(path, {**record, "status": SHUTDOWN})
    for end in (lambda: None, server.terminate, server.kill):
        end()
        if _wait_until(lambda: server.poll() is not None, END_SECONDS):
            remove_file(path)
            return True
    return False


def quit_waiting() -> tuple[int, int]:
    """End every server without a window: how many ended, and how many have a window."""
    with _one_window_at_a_time() as mine:
        waiting = _waiting() if mine else []
        ended = sum(end_server(path, record) for path, record in waiting)
    return ended, len(server_records())


def _waiting() -> list[tuple[Path, dict[str, Any]]]:
    """The servers without a window; real and scripted models never meet."""
    return [
        (path, record)
        for path, record in server_records()
        if record.get("status") == WAITING
        and bool(record.get("scripted")) == scripted_models()
    ]


def _answer(path: Path, server: FoundServer) -> dict[str, Any] | None:
    found: dict[str, Any] = {}

    def answered() -> bool:
        found.clear()
        found.update(read_record(path))
        return found.get("status") == READY or server.poll() is not None

    in_time = _wait_until(answered, ANSWER_SECONDS)
    return found if in_time and found.get("status") == READY else None


@contextmanager
def _one_window_at_a_time() -> Iterator[bool]:
    """Whether this process may deal with the waiting servers now."""
    lock = FileLock(records_folder() / "join.lock")

    def taken() -> bool:
        try:
            lock.acquire()
        except FileLockBusy:
            return False
        return True

    try:
        yield _wait_until(taken, ANSWER_SECONDS)
    finally:
        lock.release()


def _wait_until(reached: Callable[[], bool], timeout: float | None) -> bool:
    deadline = None if timeout is None else time.monotonic() + timeout
    while not reached():
        if deadline is not None and time.monotonic() >= deadline:
            return False
        time.sleep(_POLL_SECONDS)
    return True


__all__ = [
    "FoundServer",
    "ServerProcess",
    "end_server",
    "join_server",
    "leave_server",
    "quit_waiting",
]
