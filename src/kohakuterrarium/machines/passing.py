"""Tell failures that pass by themselves from those somebody has to do something about."""

import sqlite3

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.laboratory._internal.client import (
    RequestFailedError,
    RequestRefusedError,
)
from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.session.vault.lenient import is_busy

_PASSING = (ConnectionError, TimeoutError, SessionNotReadyError, ConflictError)
# They are timeouts by type, but the other machine did answer.
_LASTING = (RequestFailedError, RequestRefusedError)
# Windows: another program has the file, or a part of it, open.
_FILE_IS_OPEN = (32, 33)


class WorkerBusyError(ConflictError):
    """A worker could not do something now, and may a little later."""


def may_pass(error: BaseException) -> bool:
    """Whether the same step may work a little later without anybody's help.

    So it is with a lost or silent connection and with a file that is in use. What led
    to the error counts too.
    """
    seen: BaseException | None = error
    while seen is not None:
        if isinstance(seen, _LASTING):
            return False
        if isinstance(seen, _PASSING) or _is_in_use(seen):
            return True
        seen = seen.__cause__ or (
            None if seen.__suppress_context__ else seen.__context__
        )
    return False


def _is_in_use(error: BaseException) -> bool:
    """Whether a file could not be used because somebody else has it open."""
    if isinstance(error, sqlite3.OperationalError):
        return "locked" in str(error)
    return is_busy(error) or getattr(error, "winerror", None) in _FILE_IS_OPEN


__all__ = ["WorkerBusyError", "may_pass"]
