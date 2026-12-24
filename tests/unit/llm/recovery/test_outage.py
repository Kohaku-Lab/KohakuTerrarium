"""Unit tests for :mod:`kohakuterrarium.llm.recovery.outage`: which faults pass, and when."""

import httpx
import pytest

from kohakuterrarium.errors import ConfigError, ResponseStreamError
from kohakuterrarium.llm.recovery.outage import OutagePolicy, Turns, passing_fault

NOW = 1_700_000_000.0


class _Refused(Exception):
    """An error as the SDKs raise it: a status, a body and headers."""

    def __init__(self, status=None, message="no", headers=None, **fields):
        super().__init__(message)
        if status is not None:
            self.status_code = status
        self.body = {"error": {"message": message, **fields}}
        self.response = httpx.Response(status or 200, headers=headers)


def _broken(code="response_unconfirmed", cause=None):
    error = ResponseStreamError(code)
    error.__cause__ = cause
    return error


# The fault, and the seconds until the time it tells; None: it does not say.
PASSES = {
    "no connection": (httpx.ConnectError("refused"), None),
    "time-out": (httpx.ReadTimeout("slow"), None),
    "asyncio time-out": (TimeoutError(), None),
    "overloaded": (_Refused(529, "Overloaded", type="overloaded_error"), None),
    "503": (_Refused(503), None),
    "429": (_Refused(429, "Slow down"), None),
    "Retry-After": (_Refused(429, headers={"retry-after": "7200"}), 7200),
    "quota, back at a time": (
        _Refused(429, "usage limit reached", resets_at=NOW + 600),
        600,
    ),
    "quota, back in words": (
        _Refused(429, "Quota exceeded. Please try again in 6m0s."),
        360,
    ),
    "broken stream": (_broken(), None),
    "failed response": (_broken("response_failed"), None),
}
STAYS = {
    "key": _Refused(401, "Incorrect API key"),
    "forbidden": _Refused(403),
    "model": _Refused(404, "The model does not exist"),
    "request": _Refused(400, "Invalid value for temperature"),
    "too long": _Refused(400, "maximum context length", code="context_length_exceeded"),
    "no credit": _Refused(402, "Payment required"),
    "quota without a time": _Refused(429, "No.", code="insufficient_quota"),
    "no credit, with a time": _Refused(
        429, "Your credit balance is too low", headers={"retry-after": "5"}
    ),
    "the answer was cut by its limit": _broken("response_incomplete"),
    "an error of KT": ValueError("unexpected keyword"),
}


@pytest.mark.parametrize("name", PASSES)
def test_a_fault_that_passes_is_waited_for_until_the_time_it_tells(name):
    error, seconds = PASSES[name]
    fault = passing_fault(error, NOW)
    assert fault is not None
    assert fault.until == (None if seconds is None else pytest.approx(NOW + seconds))


@pytest.mark.parametrize("name", STAYS)
def test_a_fault_that_waiting_does_not_cure_is_not_waited_for(name):
    assert passing_fault(STAYS[name], NOW) is None


def test_the_waits_grow_and_end():
    policy = OutagePolicy()
    assert [policy.wait_s(n) for n in range(1, 8)] == [30, 60, 120, 300, 600, 600, 600]
    assert policy.allows(20) and not policy.allows(21)
    assert OutagePolicy(tries=0).allows(10_000)
    assert not OutagePolicy(enabled=False, tries=0).allows(1)


@pytest.mark.parametrize(
    "value",
    [
        "on",
        {"tries": -1},
        {"tries": 1.5},
        {"tries": True},
        {"first_wait": "soon"},
        {"enabled": 1},
        {"wait": 3},
    ],
)
def test_a_setting_that_means_nothing_is_refused(value):
    with pytest.raises(ConfigError):
        OutagePolicy().changed(value)


def test_those_who_wait_for_one_service_ask_in_different_seconds():
    turns = Turns()
    at = [turns.take("relay", NOW + 30, NOW) for _ in range(5)]
    assert len({int(one) for one in at}) == 5 and max(at) < NOW + 36
    assert turns.take("another", NOW + 30, NOW) == NOW + 30
