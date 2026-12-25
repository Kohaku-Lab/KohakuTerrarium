"""Which parts of a config are secret: the one list of them.

- the value of a key whose name says so, such as ``api_key`` or ``bot_token``;
- every value of an ``env`` or ``headers`` mapping, except switches and numbers;
- the value of such an option in a list of arguments;
- the login in an address, and text that has the shape of a known kind of key;
- a text that is one of ``known``, wherever it stands.
"""

import re
from collections.abc import Callable, Collection
from functools import lru_cache
from typing import Any

from kohakuterrarium.utils.env_interp import ENV_VAR_PATTERN
from kohakuterrarium.utils.secrets import hide_logins, mask_keys

# Where a value lies: the keys on the way, and the ``name`` of a list entry or its number.
Place = tuple[str, ...]
# Gives what stands at a place instead of a text; the third is the text without its secret.
Change = Callable[[Place, str, str], str]

_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")
_ALONE = frozenset(
    "authorization cookie cookies credential credentials pass passphrase passwd password passwords"
    " secret secrets token".split()
)
_PAIRS = frozenset(
    f"{kind} {what}"
    for what, kinds in {
        "key": "access api auth encryption master private secret signing",
        "keys": "access api private secret",
        "tokens": "access api auth bot refresh",
    }.items()
    for kind in kinds.split()
)
_JOINED = frozenset(pair.replace(" ", "") for pair in _PAIRS)
_MAPPINGS = frozenset({"env", "environment", "headers", "extra_headers"})
_OPEN_HEADERS = frozenset({"accept", "content-type", "user-agent"})
# What the model is told or what a person reads; it is in the conversation anyway.
_TEXTS = frozenset(
    "description extra_prompt framework_hint_overrides notes prompt system_prompt".split()
)
_SHORTEST = 8
_SWITCH = re.compile(r"true|false|yes|no|on|off|none|null|[\d.,:]*", re.IGNORECASE)
_SCHEME = re.compile(r"\s*(?:basic|bearer|token)?\s*", re.IGNORECASE)
_OPTION = re.compile(r"(-{0,2}[A-Za-z][\w.-]*)=(.+)", re.DOTALL)


@lru_cache(maxsize=4096)
def names_secret(name: str) -> bool:
    """Whether the value under ``name`` is a secret: ``api_key``, not ``api_key_env``."""
    words = [word.lower() for word in _WORDS.findall(name)]
    if not words:
        return False
    last = words[-1]
    return last in _ALONE | _JOINED or " ".join(words[-2:]) in _PAIRS


def is_open(text: str) -> bool:
    """Whether ``text`` gives nothing away: a switch, a number, or only ``${VAR}``."""
    if _SWITCH.fullmatch(text.strip()):
        return True
    rest, found = ENV_VAR_PATTERN.subn("", text)
    return bool(found) and _SCHEME.fullmatch(rest) is not None


def change_secrets(data: Any, change: Change, known: Collection[str] = ()) -> Any:
    """``data`` with every secret text replaced by what ``change`` gives for it.

    Parts without a secret are the same objects as before.
    """
    return _walk(data, (), False, change, known)


def _walk(
    value: Any, place: Place, secret: bool, change: Change, known: Collection[str]
) -> Any:
    if isinstance(value, str):
        without = _without_secret(value, secret or value in known)
        return value if without is None else change(place, value, without)
    if isinstance(value, dict):
        new = {
            key: _walk(
                one, (*place, str(key)), secret or _is_secret(place, key), change, known
            )
            for key, one in value.items()
            if key not in _TEXTS
        }
        return {**value, **new} if _differs(new, value) else value
    if isinstance(value, (list, tuple)):
        found = [
            _item(value, i, (*place, name_in_list(one, i)), secret, change, known)
            for i, one in enumerate(value)
        ]
        return found if any(a is not b for a, b in zip(found, value)) else value
    return value


def _differs(new: dict[Any, Any], old: dict[Any, Any]) -> bool:
    return any(one is not old[key] for key, one in new.items())


def _is_secret(place: Place, key: Any) -> bool:
    if place and place[-1].lower() in _MAPPINGS:
        return str(key).lower() not in _OPEN_HEADERS
    return names_secret(str(key))


def _item(
    items: Any,
    i: int,
    place: Place,
    secret: bool,
    change: Change,
    known: Collection[str],
) -> Any:
    one = items[i]
    if isinstance(one, str) and not secret:
        before = items[i - 1] if i else None
        named = isinstance(before, str) and before.startswith("-") and "=" not in before
        if named and names_secret(before):
            secret = not one.startswith("-")
        elif (option := _OPTION.fullmatch(one)) and names_secret(option[1]):
            if is_open(option[2]):
                return one
            return change(place, one, f"{option[1]}=")
    return _walk(one, place, secret, change, known)


def name_in_list(entry: Any, number: int) -> str:
    """How a place names an entry of a list."""
    name = entry.get("name") if isinstance(entry, dict) else None
    return name if isinstance(name, str) and name else str(number)


def _without_secret(text: str, secret: bool) -> str | None:
    """``text`` as it may be shown, None when there is nothing secret in it."""
    if secret:
        return None if is_open(text) else ""
    # The shortest key of a known shape and the shortest login are longer.
    if len(text) < _SHORTEST:
        return None
    shown = mask_keys(hide_logins(text) if "://" in text or "=" in text else text)
    return None if shown == text else shown


__all__ = ["Place", "change_secrets", "is_open", "name_in_list", "names_secret"]
