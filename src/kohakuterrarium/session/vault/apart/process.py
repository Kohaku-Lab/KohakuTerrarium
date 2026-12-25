"""Give work on a session file to a process of its own (blocking).

Python's SQLite and that of KohakuVault do not see each other's locks inside one
process on Linux and macOS. There one of them cuts or overwrites what the other is
using. Between processes the locks hold, also beside a session that is running.
"""

import os
import pickle
import sqlite3
import subprocess
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager, suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.session.vault.apart import program
from kohakuterrarium.session.vault.apart.branched import Branched, branch
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile
from kohakuterrarium.utils.process.interpreter import python_command

logger = get_logger(__name__)

# On Windows a lock belongs to its handle, and both see it.
_LOCKS_OF_THE_PROCESS = os.name != "nt"
Give = Callable[..., Any]
# How many seconds a file that somebody else has locked is waited for.
BUSY_SECONDS = 5.0


@contextmanager
def _work(busy: float | None = None) -> Iterator[Give]:
    """Who takes the orders of ``program.Work``: ``give(order, *values)``."""
    busy = BUSY_SECONDS if busy is None else busy
    child = _start(busy) if _LOCKS_OF_THE_PROCESS else None
    if child is None:
        with closing(program.Work(busy)) as work:
            yield lambda order, *values: getattr(work, order)(*values)
        return
    with child:
        try:
            yield lambda order, *values: _ask(child, order, values)
        except BaseException:
            child.kill()
            with suppress(OSError):
                child.stdin.close()
            raise


def _start(busy: float) -> subprocess.Popen | Branched | None:
    """The process; None where a program cannot start another one."""
    if is_mobile_profile():
        try:
            return branch(busy)
        except OSError as exc:
            logger.warning("Session file read in this process", error=str(exc))
            return None
    command = [*python_command(), "-I", "-S", program.__file__]
    command.append(str(busy))
    pipe = subprocess.PIPE
    try:
        return subprocess.Popen(command, stdin=pipe, stdout=pipe)
    except (OSError, TypeError, ValueError) as exc:
        logger.warning("Session file read in this process", error=str(exc))
        return None


def _ask(child: subprocess.Popen | Branched, order: str, values: tuple) -> Any:
    try:
        pickle.dump((order, values), child.stdin)
        child.stdin.flush()
        good, answer = pickle.load(child.stdout)
    except (EOFError, OSError, pickle.UnpicklingError) as exc:
        raise sqlite3.OperationalError(
            f"the process that reads the file ended (exit code {child.poll()})"
        ) from exc
    if good:
        return answer
    raise answer


def run_apart(order: str, *values: Any, busy: float | None = None) -> Any:
    """Have one order of ``program.Work`` done; its error is raised here.

    A file that somebody else has locked is waited for ``busy`` seconds, or
    ``BUSY_SECONDS``.
    """
    with _work(busy) as give:
        return give(order, *(_plain(value) for value in values))


def _plain(value: Any) -> Any:
    return os.fspath(value) if isinstance(value, Path) else value


def database_copy(source: Path, target: Path, immutable: bool = False) -> None:
    """Copy a database as it is at one moment, write-ahead data included.

    ``immutable`` makes no files beside ``source``; it is for one nobody writes to.
    """
    run_apart("copy", source, target, immutable)


@contextmanager
def watched(path: Path) -> Iterator[Callable[[], bool]]:
    """Tell whether anyone wrote to the database ``path`` since the block began."""
    with _work() as give:
        before = give("data_version", str(path))
        yield lambda: give("data_version", str(path)) != before


def connect_private(path: Path, **options: Any) -> sqlite3.Connection:
    """Open a file here that nothing else opens, such as a copy still being made."""
    return sqlite3.connect(path, **options)
