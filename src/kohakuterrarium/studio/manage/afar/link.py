"""What a manager asks of the host, which alone sees the sessions of all machines."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

LOOK_SECONDS = 30.0
# A change may stop creatures on another machine, or send a folder there.
CHANGE_SECONDS = 180.0
# A resume may send a whole session there and load a model.
RESUME_SECONDS = 600.0

_SILENT = (
    "The part of KT that reaches other machines does not answer now, so nothing is "
    "known of what runs there. Try it again."
)


def host_of(engine: Any) -> Any:
    """The way of ``engine`` to its host; None for one that runs without a host."""
    return getattr(engine, "_manage_link", None)


def reaches_others(engine: Any) -> bool:
    """Whether sessions of other machines may be there."""
    host = host_of(engine)
    return host is not None and host.has_peers


async def ask(
    engine: Any, what: str, seconds: float = CHANGE_SECONDS, /, **args: Any
) -> Any:
    """Have the host do ``what``; its errors arrive as their own class."""
    host = host_of(engine)
    if host is None:
        raise ConflictError(_SILENT)
    return await host.ask(what, args, seconds)


async def sessions(engine: Any, *, sure: bool, **asked: Any) -> list[Mapping[str, Any]]:
    """The sessions with a part on another machine; with ``sure`` a silence is an error."""
    if not reaches_others(engine):
        return []
    try:
        return await ask(engine, "sessions", LOOK_SECONDS, **asked)
    except Exception as exc:
        if sure:
            raise ConflictError(_SILENT) from exc
        logger.warning("sessions of other machines not read", error=str(exc))
        return []


__all__ = [
    "CHANGE_SECONDS",
    "RESUME_SECONDS",
    "ask",
    "host_of",
    "reaches_others",
    "sessions",
]
