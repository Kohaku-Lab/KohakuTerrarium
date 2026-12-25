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
# A start may send a folder there, load a model and start a whole team.
START_SECONDS = 600.0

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


async def machines(engine: Any) -> list[str]:
    """The other machines that can take a session now; none when nobody can tell."""
    if not reaches_others(engine):
        return []
    try:
        return await ask(engine, "machines", LOOK_SECONDS)
    except Exception as exc:  # noqa: BLE001 - what is known of them is told anyway
        logger.warning("machines not read", error=str(exc))
        return []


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


async def changed(
    engine: Any, folders: Mapping[str, list[str]], since: float
) -> dict[str, list[dict[str, Any]] | None]:
    """What changed in ``folders`` of other machines; None for one that cannot tell."""
    unknown = dict.fromkeys(folders)
    if not folders or not reaches_others(engine):
        return unknown
    try:
        told = await ask(engine, "changed", LOOK_SECONDS, folders=folders, since=since)
        return unknown | told
    except Exception as exc:  # noqa: BLE001 - what is known of the others is told
        logger.warning("folders of other machines not read", error=str(exc))
        return unknown


async def is_coming(engine: Any, path: str) -> bool:
    """Whether another machine brings a session back that does not run now."""
    try:
        return await ask(engine, "coming", LOOK_SECONDS, path=path)
    except Exception as exc:
        raise ConflictError(_SILENT) from exc


__all__ = [
    "CHANGE_SECONDS",
    "RESUME_SECONDS",
    "START_SECONDS",
    "ask",
    "changed",
    "host_of",
    "is_coming",
    "machines",
    "reaches_others",
    "sessions",
]
