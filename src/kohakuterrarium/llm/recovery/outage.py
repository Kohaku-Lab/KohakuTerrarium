"""How long to wait for a model service that does not answer, and for which faults.

:func:`passing_fault` tells the faults that waiting cures; :class:`OutagePolicy`
says how long and how often; :class:`Turns` keeps the creatures of this process
that wait for one service from asking in the same second.
"""

import asyncio
import re
import sys
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from email.utils import mktime_tz, parsedate_tz
from typing import Any

from kohakuterrarium.errors import ConfigError, ResponseStreamError
from kohakuterrarium.launcher.outside.told import way_of
from kohakuterrarium.llm.recovery.errors import (
    NO_CREDIT,
    SPENT,
    ErrorClass,
    classify_openai_error,
    duration,
    error_payload,
    names_passing_fault,
    provider_error_text,
    retry_after,
)

# How many times the first wait each wait is; the last one repeats.
_GROWTH = (1, 2, 4, 10, 20)
# A time that a service tells and that is further away is not believed.
_LONGEST_TOLD_S = 31 * 24 * 3600.0
# A turn is not held open longer than this for a time that a service tells.
LONGEST_WAIT_S = 6 * 3600.0
LIMITS = {"tries": (0, 10_000), "first_wait": (0.0, 24 * 3600.0)}

# By module, so that nothing is imported that has not raised an error yet.
_TRANSPORT_ERRORS = {
    "httpx": "TransportError",
    "websockets.exceptions": "WebSocketException",
}
# A quota is used up; it comes back at the time the answer names, if it names one.
_QUOTA = ("quota", *SPENT)
# What a failed response calls a request that fails again however often it is sent.
_REFUSED = (
    "invalid",
    "not_found",
    "unsupported",
    "not_supported",
    "not_included",
    "authentication",
    "permission",
    "billing",
    "policy",
)
_TOLD = re.compile(
    r"(?:try|retry|reset)[a-z]*(?: again)?(?: after| in)\s+"
    r"((?:\d+(?:\.\d+)?\s*(?:ms|h|m|s)[a-z]*\s*)+)",
    re.IGNORECASE,
)
# The ``Date`` of an answer has whole seconds, and the answer was on its way.
_CLOCKS_AGREE_S = 60.0
_DATE = re.compile(
    r"(\d{4}-\d\d-\d\d)(?:T| at | )(\d\d:\d\d(?::\d\d)?)(?:\.\d+)?\s*(?:Z|UTC|\+00:00)"
)


@dataclass(frozen=True)
class OutagePolicy:
    """Whether a creature waits for a silent service, how often it asks, how soon.

    ``tries`` 0 has no end. ``first_wait`` is in seconds; later waits grow with it.
    """

    enabled: bool = True
    tries: int = 20
    first_wait: float = 30.0

    def wait_s(self, attempt: int) -> float:
        """The wait before the try with the number ``attempt``, which starts at 1."""
        return self.first_wait * _GROWTH[min(max(attempt, 1), len(_GROWTH)) - 1]

    def allows(self, attempt: int) -> bool:
        return self.enabled and (self.tries == 0 or attempt <= self.tries)

    def changed(self, value: Any) -> "OutagePolicy":
        """This policy with the fields that ``value`` names."""
        return replace(self, **outage_fields(value))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def outage_fields(value: Any) -> dict[str, Any]:
    """The fields of a policy in a setting: a mapping, or on or off alone.

    Raises:
        ConfigError: a field is unknown or has a value that means nothing.
    """
    if value is None:
        return {}
    if isinstance(value, bool):
        return {"enabled": value}
    if not isinstance(value, Mapping):
        raise ConfigError("outage: give true, false, or enabled, tries, first_wait")
    fields: dict[str, Any] = {}
    for key, given in value.items():
        if key == "enabled" and isinstance(given, bool):
            fields[key] = given
            continue
        if key not in LIMITS:
            raise ConfigError(f"outage.{key}: known are enabled, tries, first_wait")
        low, high = LIMITS[key]
        kinds = int if key == "tries" else (int, float)
        if isinstance(given, bool) or not isinstance(given, kinds):
            raise ConfigError(f"outage.{key}: {given!r} is not a number")
        if not low <= given <= high:
            raise ConfigError(f"outage.{key}: give {low:g} to {high:g}, not {given}")
        fields[key] = given if key == "tries" else float(given)
    return fields


@dataclass(frozen=True)
class PassingFault:
    """A fault that waiting cures; ``until`` is the time the service named, if any."""

    until: float | None = None


def passing_fault(exc: BaseException, now: float | None = None) -> PassingFault | None:
    """What waiting for the service promises after ``exc``; None when it does not help.

    Only faults that are recognised count, so an error of KT itself never waits.
    """
    now = time.time() if now is None else now
    if isinstance(exc, ResponseStreamError):
        if exc.context_overflow or exc.code == "response_incomplete":
            return None
        if exc.code != "response_failed" or exc.__cause__ is None:
            return PassingFault()
        exc = exc.__cause__
    if (way := way_of(exc)) and way.stays:
        return None
    said = _said(exc)
    if any(word in said for word in NO_CREDIT):
        return None
    kind = classify_openai_error(exc)
    until = told_time(exc, now)
    if any(word in said for word in _QUOTA) and kind is not ErrorClass.SERVER:
        return PassingFault(until) if until is not None else None
    if kind in (ErrorClass.RATE_LIMIT, ErrorClass.SERVER):
        return PassingFault(until)
    if kind is not ErrorClass.TRANSIENT:
        return None
    if getattr(exc, "reported", False) is True:
        # The service called a response failed; its code may name the reason.
        code = str(error_payload(exc).get("code") or "").lower()
        return None if any(w in code for w in _REFUSED) else PassingFault(until)
    if (
        isinstance(getattr(exc, "status_code", None), int)
        or getattr(exc, "transport", False) is True
        or _failed_on_the_way(exc)
        or names_passing_fault(exc)
    ):
        return PassingFault(until)
    return None


def _failed_on_the_way(exc: BaseException) -> bool:
    """Whether the connection failed, whatever library held it."""
    kinds = [ConnectionError, TimeoutError, asyncio.TimeoutError]
    for module, name in _TRANSPORT_ERRORS.items():
        if module in sys.modules:
            kinds.append(getattr(sys.modules[module], name))
    return isinstance(exc, tuple(kinds))


def _said(exc: BaseException) -> str:
    payload = error_payload(exc)
    words = (provider_error_text(exc), payload.get("code"), payload.get("type"))
    return " ".join(str(word) for word in words if word).lower()


def told_time(exc: BaseException, now: float) -> float | None:
    """When the service said that it answers again: from headers, fields or words.

    By the clock that says ``now``, also where that of the service says otherwise.
    """
    there = _its_clock(exc, now)
    waits = [retry_after(exc, there)]
    raw = getattr(exc, "raw_event", None)
    for payload in (error_payload(exc), raw, _get(raw, "error")):
        waits.append(_seconds(_get(payload, "resets_at"), there))
        waits.append(_seconds(_get(payload, "resets_in_seconds")))
        headers = _get(_get(payload, "metadata"), "headers")
        # OpenRouter tells the reset of its free models in milliseconds.
        reset = _seconds(_get(headers, "X-RateLimit-Reset"))
        waits.append(reset / 1000 - there if reset else None)
        waits.append(_date(_get(payload, "resets_at"), there))
        waits.append(_date(_get(_get(payload, "metadata"), "resets_at"), there))
        details = _get(payload, "details")
        for detail in details if isinstance(details, list) else ():
            waits.append(duration(str(_get(detail, "retryDelay") or "")))
    said = provider_error_text(exc)
    if told := _TOLD.search(said):
        waits.append(duration(told[1]))
    if any(word in said.lower() for word in _QUOTA):
        waits.append(_date(said, there))
    for wait in waits:
        if wait is not None and 0 < wait <= _LONGEST_TOLD_S:
            return now + wait
    return None


def _its_clock(exc: BaseException, now: float) -> float:
    """What the clock of the service said with ``exc``; ``now`` when it is close to that
    or not known."""
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    try:
        date = parsedate_tz(headers.get("date") or "")
        said = mktime_tz(date) if date is not None else now
    except (TypeError, ValueError, OverflowError):
        return now
    return said if abs(said - now) > _CLOCKS_AGREE_S else now


def _get(value: Any, name: str) -> Any:
    return value.get(name) if isinstance(value, dict) else getattr(value, name, None)


def _seconds(value: Any, since: float = 0.0) -> float | None:
    try:
        return float(value) - since
    except (TypeError, ValueError):
        return None


def _date(text: Any, now: float) -> float | None:
    """Seconds until the first date with a time in ``text``, which is in UTC."""
    found = _DATE.search(text) if isinstance(text, str) else None
    try:
        at = datetime.fromisoformat(f"{found[1]}T{found[2]}") if found else None
    except ValueError:
        return None
    return at.replace(tzinfo=timezone.utc).timestamp() - now if at else None


class Turns:
    """Gives everybody who waits for the same service a second of their own."""

    def __init__(self) -> None:
        self._taken: dict[str, set[int]] = {}

    def take(self, service: str, at: float, now: float) -> float:
        """The first free time at ``at`` or later, which is then taken."""
        taken = {second for second in self._taken.get(service, ()) if second >= now}
        while int(at) in taken:
            at = int(at) + 1.0
        taken.add(int(at))
        self._taken[service] = taken
        return at


__all__ = [
    "LIMITS",
    "LONGEST_WAIT_S",
    "OutagePolicy",
    "PassingFault",
    "Turns",
    "outage_fields",
    "passing_fault",
    "told_time",
]
