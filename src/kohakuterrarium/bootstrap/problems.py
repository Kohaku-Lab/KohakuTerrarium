"""What becomes of a config entry that cannot be used."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from kohakuterrarium.core.loader import OtherVersionError
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


_notes: ContextVar[list[str] | None] = ContextVar("config_notes", default=None)
_faults: ContextVar[list[str] | None] = ContextVar("config_faults", default=None)


@contextmanager
def noting(notes: list[str]) -> Iterator[None]:
    """Collect in ``notes`` the problems that are let pass within the block."""
    before = _notes.set(notes)
    try:
        yield
    finally:
        _notes.reset(before)


@contextmanager
def finding(faults: list[str]) -> Iterator[None]:
    """Collect in ``faults`` what strict mode would raise within the block.

    :func:`noting` collects these too, beside notes that are no faults.
    """
    before = _faults.set(faults)
    try:
        yield
    finally:
        _faults.reset(before)


def config_problem(
    strict: bool,
    message: str,
    *,
    cause: BaseException | None = None,
    **log_fields: Any,
) -> None:
    """Raise :class:`ConfigError` in strict mode; otherwise log and note it.

    Code that is written for another KohakuTerrarium is left out in strict mode too.
    """
    if strict and not isinstance(cause, OtherVersionError):
        raise ConfigError(message) from cause
    if (faults := _faults.get()) is not None:
        faults.append(message)
    config_note(message, **log_fields)


def config_note(message: str, *, first: bool = False, **log_fields: Any) -> None:
    """Log and note a part of a config that is missing or has no effect.

    A page shows the ``first`` note without being asked for the others.
    """
    logger.warning(message, **log_fields)
    if (notes := _notes.get()) is not None:
        notes.insert(0 if first else len(notes), message)
