"""What becomes of a config entry that cannot be used."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


_notes: ContextVar[list[str] | None] = ContextVar("config_notes", default=None)


@contextmanager
def noting(notes: list[str]) -> Iterator[None]:
    """Collect in ``notes`` the problems that are let pass within the block."""
    before = _notes.set(notes)
    try:
        yield
    finally:
        _notes.reset(before)


def config_problem(
    strict: bool,
    message: str,
    *,
    cause: BaseException | None = None,
    **log_fields: Any,
) -> None:
    """Raise :class:`ConfigError` in strict mode; otherwise log and note it."""
    if strict:
        raise ConfigError(message) from cause
    config_note(message, **log_fields)


def config_note(message: str, **log_fields: Any) -> None:
    """Log and note a part of a config that is missing or has no effect."""
    logger.warning(message, **log_fields)
    if (notes := _notes.get()) is not None:
        notes.append(message)
