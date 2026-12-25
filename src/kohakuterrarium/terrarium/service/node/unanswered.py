"""Requests that a machine did not answer, told to the user."""

import kohakuterrarium.terrarium.service.node.words as words
from kohakuterrarium.errors import UnansweredError, error_text
from kohakuterrarium.laboratory._internal.client import (
    NodeStartingError,
    RequestAbortedError,
    RequestEndedError,
    RequestTimeoutError,
)
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.utils.deferred import deferred_module

# The commands say it too, so it stands among their words.
away = deferred_module("kohakuterrarium.builtins.command_words.away")

AWAY = "machine_away"
LOST = "machine_lost"
SLOW = "machine_slow"
STARTING = "machine_starting"
START_CUT = "start_cut_off"
ADD_CUT = "add_cut_off"
START_SLOW = "start_slow"
ADD_SLOW = "add_slow"

# What is said of the node process of this computer, and of another machine.
_SAID = {
    LOST: (words.OWN_LOST, words.LOST),
    SLOW: (words.OWN_SLOW, words.SLOW),
    STARTING: (words.OWN_STARTING, words.SLOW),
    START_CUT: (words.OWN_START_CUT, words.START_CUT),
    ADD_CUT: (words.OWN_ADD_CUT, words.ADD_CUT),
    START_SLOW: (words.OWN_SLOW, words.START_SLOW),
    ADD_SLOW: (words.OWN_SLOW, words.ADD_SLOW),
}
# The codes of a start, and of a creature that joins a session.
OF_STARTS = {LOST: START_CUT, SLOW: START_SLOW}
OF_ADDS = {LOST: ADD_CUT, SLOW: ADD_SLOW}


def kind_of(exc: BaseException) -> str:
    """``LOST``, ``SLOW`` or ``STARTING``; empty for a request that has its answer."""
    match exc:
        case RequestAbortedError() | NodeLostError():
            return LOST
        case NodeStartingError():
            return STARTING
        case RequestTimeoutError() if not isinstance(exc, RequestEndedError):
            return SLOW
        case _:
            return ""


def not_answered(code: str, machine: str) -> UnansweredError:
    """The error that says so in the words for ``code``."""
    own, other = (away.HOST_AWAY, away.AWAY) if code == AWAY else _SAID[code]
    said = own if machine == HOST_NODE_ID else other.format(machine=machine)
    return UnansweredError(said, code=code, machine=machine)


def told(exc: BaseException) -> UnansweredError | None:
    """What a user is told of a failed request; None when it says enough by itself."""
    if isinstance(exc, UnansweredError):
        return exc
    kind, machine = kind_of(exc), getattr(exc, "node", "")
    return not_answered(kind, machine) if kind and machine else None


def text_of(exc: BaseException) -> str:
    """``exc`` as a text for a user, also of a request without an answer."""
    return error_text(told(exc) or exc)


__all__ = [
    "ADD_CUT",
    "ADD_SLOW",
    "AWAY",
    "LOST",
    "OF_ADDS",
    "OF_STARTS",
    "SLOW",
    "STARTING",
    "START_CUT",
    "START_SLOW",
    "kind_of",
    "not_answered",
    "text_of",
    "told",
]
