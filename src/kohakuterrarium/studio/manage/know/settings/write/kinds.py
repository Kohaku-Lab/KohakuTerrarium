"""What a group of settings takes, and what a change of it was."""

import asyncio
import inspect
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.errors import InvalidRequestError

DEFAULT = "default"
YES = frozenset({"on", "true", "yes", "1"})
NO = frozenset({"off", "false", "no", "0"})
_LONGEST = 200
# "max_tokens" counts words; "bot_tokens" are keys.
_SECRET = re.compile(
    r"secret|passw|credential|api_?key|token(?!s)|(?:access|auth|bot|refresh)_?tokens",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Changed:
    """One value that is different now, in words for the user and the diary.

    ``back`` are the values that undo it; without them ``note`` says what does.
    """

    name: str
    was: str
    now: str
    back: dict[str, Any] | None = None
    note: str = ""

    @property
    def text(self) -> str:
        return f"{self.name}: {self.was} → {self.now}"


@dataclass(frozen=True)
class Writer:
    """``takes`` says for each name what it may be; blocks. ``write`` changes the values
    and gives what is different now; it may be a coroutine, and a plain one may block.
    ``holds`` tells from when the new values count, ``leaves`` what they do not reach now.
    """

    takes: Callable[[Any], dict[str, str]]
    write: Callable[[Any, dict[str, Any]], Any]
    holds: str
    leaves: Callable[[Any], Awaitable[list[str]]] | None = None


@dataclass(frozen=True)
class Value:
    """One value of a group: what it may be, how it is read, and ``parse`` for a new one.

    ``private`` marks one that is never told in full, so no call can bring it back.
    """

    name: str
    takes: str
    read: Callable[[Any], Any]
    parse: Callable[[Any], Any] = field(default=lambda given: given)
    private: Callable[[Any], bool] = field(default=lambda value: False)

    def told(self, value: Any) -> str:
        return (
            f"{address_of(value)} (more in it)" if self.private(value) else said(value)
        )


def group(
    values: Sequence[Value],
    save: Callable[[Any, dict[str, Any]], Any],
    holds: str,
    note: Callable[[], str] = str,
    leaves: Callable[[Any], Awaitable[list[str]]] | None = None,
) -> Writer:
    """The writer of values that are saved together by ``save(here, {name: value})``.

    None brings a default back. ``note`` adds what else decides about them.
    """
    known = {value.name: value for value in values}

    def takes(here: Any) -> dict[str, str]:
        return {
            value.name: f"{value.takes}. Now: {value.told(value.read(here))}"
            for value in values
        }

    async def write(here: Any, given: dict[str, Any]) -> list[Changed]:
        only(given, known)
        new = {name: _parsed(known[name], value) for name, value in given.items()}
        before = await asyncio.to_thread(_read, here, known, new)
        if inspect.iscoroutinefunction(save):
            await save(here, new)
        else:
            await asyncio.to_thread(save, here, new)
        after = await asyncio.to_thread(_read, here, known, new)
        more = note()
        return [
            _change(known[name], before[name], after[name], more)
            for name in new
            if before[name] != after[name]
        ]

    return Writer(takes, write, holds, leaves)


def _change(value: Value, was: Any, now: Any, note: str) -> Changed:
    back = None if value.private(was) else {value.name: was}
    return Changed(value.name, value.told(was), value.told(now), back, note)


def _read(here: Any, known: dict[str, Value], names: dict[str, Any]) -> dict[str, Any]:
    return {name: known[name].read(here) for name in names}


def _parsed(value: Value, given: Any) -> Any:
    if given is None or given == DEFAULT:
        return None
    try:
        return value.parse(given)
    except (ValueError, TypeError) as exc:
        raise InvalidRequestError(
            f"{value.name} takes {value.takes}, not {given!r}"
        ) from exc


def only(given: dict[str, Any], names: Any) -> None:
    """Refuse values that a group does not have."""
    strange = [name for name in given if name not in names]
    if strange:
        raise InvalidRequestError(
            f"It has no {', '.join(map(repr, strange))}; it takes: {', '.join(names)}"
        )


def said(value: Any) -> str:
    """A value in words."""
    if isinstance(value, bool):
        return "on" if value else "off"
    if value is None or value == "":
        return "none"
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, (list, tuple)) and all(isinstance(v, str) for v in value):
        value = ", ".join(value) or "none"
    text = " ".join(str(value).split())
    return text if len(text) <= _LONGEST else text[:_LONGEST] + "…"


def names_secret(name: str) -> bool:
    """Whether a value of this name holds a key, a token or a password."""
    return _SECRET.search(name) is not None


def address_of(url: str) -> str:
    """Where an address leads, without anything it may carry."""
    parts = urlsplit(url or "")
    host = parts.hostname or "its usual address"
    return f"{host}:{parts.port}" if parts.port else host


def carries_more(url: Any) -> bool:
    """Whether an address has a login or a query in it, which may be a key."""
    parts = urlsplit(str(url or ""))
    return bool(parts.username or parts.password or parts.query)


def switch(given: Any) -> bool:
    """On or off, however a caller writes it."""
    word = str(given).strip().lower()
    if word not in YES | NO:
        raise ValueError(given)
    return word in YES


def whole(given: Any) -> int:
    """A whole number, also as text."""
    if isinstance(given, bool) or (isinstance(given, float) and not given.is_integer()):
        raise ValueError(given)
    return int(given)


def one_of(*choices: str) -> Callable[[Any], str]:
    """One of ``choices``, in any spelling of upper and lower case."""
    known = {choice.lower(): choice for choice in choices}

    def parse(given: Any) -> str:
        word = str(given).strip().lower()
        if word not in known:
            raise ValueError(given)
        return known[word]

    return parse


__all__ = [
    "Changed",
    "Value",
    "Writer",
    "address_of",
    "carries_more",
    "group",
    "names_secret",
    "one_of",
    "only",
    "said",
    "switch",
    "whole",
]
