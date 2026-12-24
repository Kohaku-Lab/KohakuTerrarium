"""What each provider does while its service does not answer."""

import asyncio
from typing import Any

from kohakuterrarium.errors import ConfigError, InvalidRequestError
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.outage import (
    outage_policy,
    save_outage,
    with_setting,
)
from kohakuterrarium.llm.recovery.outage import OutagePolicy
from kohakuterrarium.studio.identity.llm.backends import list_backends
from kohakuterrarium.studio.manage.know.settings.write.kinds import (
    DEFAULT,
    Changed,
    Writer,
    only,
    switch,
)

_TAKES = (
    "on, off, default, or any of enabled, tries (0 has no end) and first_wait "
    "(seconds; later waits grow with it)"
)


def usable() -> list[str]:
    """The providers a creature of KT can use now, and those with a setting."""
    chosen = set(with_setting())
    return [
        row["name"]
        for row in list_backends()
        if row["name"] in chosen or (row["available"] and not row["exclusive_to"])
    ]


def in_words(policy: OutagePolicy) -> str:
    if not policy.enabled:
        return "off"
    tries = f"up to {policy.tries} times" if policy.tries else "without end"
    return f"asks again {tries}, first after {policy.first_wait:g} s"


def _takes(here: Any) -> dict[str, str]:
    return {
        name: f"{_TAKES}. Now: {in_words(outage_policy(name))}" for name in usable()
    }


def _fields(name: str, given: Any) -> Any:
    """What :func:`save_outage` takes for a value; None is the default."""
    if given is None or given == DEFAULT:
        return None
    if isinstance(given, str):
        try:
            return switch(given)
        except (ValueError, TypeError) as exc:
            raise InvalidRequestError(f"{name} takes {_TAKES}, not {given!r}") from exc
    return given


async def _write(here: Any, given: dict[str, Any]) -> list[Changed]:
    only(given, await asyncio.to_thread(load_backends))
    return await asyncio.to_thread(_save, given)


def _save(given: dict[str, Any]) -> list[Changed]:
    changes = []
    for name, value in given.items():
        was, untouched = outage_policy(name), name not in with_setting()
        try:
            now = save_outage(name, _fields(name, value))
        except ConfigError as exc:
            raise InvalidRequestError(str(exc)) from exc
        if now != was:
            back = {name: DEFAULT if untouched else was.to_dict()}
            changes.append(Changed(name, in_words(was), in_words(now), back))
    return changes


OUTAGE = Writer(
    _takes,
    _write,
    "It holds from the next fault on, for running creatures too. A creature that has "
    "outage in its own config keeps what it says there.",
)

__all__ = ["OUTAGE", "in_words", "usable"]
