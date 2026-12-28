"""What the user chose for one creature: that it asks, or that it goes ahead.

It stands beside the choice for the whole KT and keeps which one that was. "Asks" holds
against "never ask" only until somebody says "never ask" anew.
"""

from typing import Any

from kohakuterrarium.session.store.records.allowed import FREE, OWN_WORD
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import limits_of

_vouch_free = deferred("kohakuterrarium.session.own.allowed:vouch_free")

_KEY = OWN_WORD


def keep(source: Any, word: str, decision: str) -> None:
    """Remember ``word`` for the creature behind ``source``, said while ``decision`` held."""
    _write(source, [word, decision])
    if word == FREE and source.session_store is not None:
        limited = limits_of(source.host_agent) is not None
        _vouch_free(source.session_store, source.record_name, limited=limited)


def forget(source: Any) -> None:
    """The creature has no word of its own any more."""
    if read(source)[0]:
        _write(source, [])


def read(source: Any) -> tuple[str, str]:
    """The word and the decision it was said under; two empty strings without one."""
    found = source.get_state(_KEY)
    if found is None:
        found = source.get_session_state(_shared(source))
    word, decision = found or ("", "")
    return word, decision


def _write(source: Any, value: list[str]) -> None:
    source.set_state(_KEY, value)
    if source.get_state(_KEY) is None:
        # without a saved session the environment holds it
        source.set_session_state(_shared(source), value)


def _shared(source: Any) -> str:
    return f"{_KEY}:{source.record_name}"


__all__ = ["forget", "keep", "read"]
