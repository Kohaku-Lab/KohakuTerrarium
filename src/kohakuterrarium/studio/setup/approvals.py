"""Whether creatures a person watches ask before they change something.

The user's answer applies to the whole KT. New sessions get it as the
``permgate`` entry of the new-session defaults, marked for watched sessions: a
script or a scheduled run has nobody who could answer. "Never" also silences
every gate that is already running.
"""

from typing import Any

import kohakuterrarium.builtins.plugins.permgate.asking as asking
from kohakuterrarium.studio.identity.module_defaults import (
    load_defaults,
    patch_defaults,
)
from kohakuterrarium.utils.saved_sessions import any_saved_session

GATE = "permgate"
_USUAL = {"gated_tools": [], "allowlist": [], "skip_unchanging": True}


def decide() -> bool:
    """Whether watched sessions ask; settled once, on the first call.

    A new install asks. One that has saved sessions or its own setting for the
    gate keeps what it has.
    """
    if not _choice():
        if _configured():
            asking.save(asking.host_file(), asking.OWN)
        else:
            _set_default(True)
            asking.save(asking.host_file(), asking.DEFAULT)
    return asks()


def asks() -> bool:
    """What :func:`decide` answers, without settling it."""
    if _choice() == asking.FREE:
        return False
    if _choice() or _configured():
        return bool(_entry().get("enabled"))
    return True


def for_one() -> dict[str, Any]:
    """What a single creature needs to know of Settings: whether they ask, and how."""
    return {"ask": asks(), "options": _entry().get("options") or dict(_USUAL)}


def answered() -> bool:
    """Whether the user's wish is known, so that setup need not ask for it."""
    known = _choice()
    return known != asking.DEFAULT if known else _configured()


def choose(ask: bool) -> None:
    """The user's answer: ask in the sessions from now on, or never ask again."""
    _set_default(ask)
    if ask:
        asking.save(asking.host_file(), asking.ASK)
    else:
        asking.turn_off(asking.host_file())


def default_changed(module_type: str, name: str, enabled: bool | None) -> None:
    """The gate's entry was edited in Settings, which is an answer as well."""
    if (module_type, name) == ("plugin", GATE) and enabled is not None:
        asking.save(asking.host_file(), asking.OWN)


def gate_defaults() -> dict[str, Any]:
    """The new-session defaults with nothing but the gate, for a watched session."""
    decide()
    entry = _entry()
    return {"plugin": {GATE: entry}} if entry else {}


def _set_default(ask: bool) -> None:
    options: dict[str, Any] = {}
    if ask and not _entry().get("options"):
        options = _USUAL
    patch_defaults("plugin", GATE, options, enabled=ask, watched_only=ask)


def _choice() -> str:
    return asking.load(asking.host_file())


def _configured() -> bool:
    return bool(_entry()) or any_saved_session()


def _entry() -> dict[str, Any]:
    return load_defaults(watched=True).get("plugin", {}).get(GATE, {})


__all__ = [
    "GATE",
    "answered",
    "asks",
    "choose",
    "decide",
    "default_changed",
    "for_one",
    "gate_defaults",
]
