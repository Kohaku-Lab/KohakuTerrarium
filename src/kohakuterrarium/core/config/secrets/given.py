"""Values the user gave KT for the ``${VAR}`` of a config: an account, a password, a key.

They lie in the key store of this computer, and come before the environment.
"""

import os
from typing import Any

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.deferred import deferred

_stored_key = deferred("kohakuterrarium.llm.profiles.api_keys:stored_key")
_stored_keys = deferred("kohakuterrarium.llm.profiles.api_keys:stored_keys")
_keys_stamp = deferred("kohakuterrarium.llm.profiles.api_keys:keys_stamp")
_save_api_key = deferred("kohakuterrarium.llm.profiles.api_keys:save_api_key")

# How the key store calls them.
GIVEN = "variable:"
# All values, and how the key store was when they were read.
_read: tuple[Any, frozenset[str]] = (None, frozenset())


def value_of(name: str) -> str | None:
    """What ``${name}`` stands for, None when nobody said it (requires blocking)."""
    return _stored_key(GIVEN + name) or os.environ.get(name)


def is_given(name: str) -> bool:
    """Whether the user gave KT the value (requires blocking)."""
    return bool(_stored_key(GIVEN + name))


def given_values() -> frozenset[str]:
    """Every value the user gave (requires blocking)."""
    global _read
    stamp = config_path(), _keys_stamp()
    if _read[0] != stamp:
        known = _stored_keys().items()
        found = frozenset(str(one) for name, one in known if name.startswith(GIVEN))
        _read = stamp, found
    return _read[1]


def give(name: str, value: str) -> None:
    """Keep ``value`` for ``${name}``; an empty one is forgotten (requires blocking)."""
    _save_api_key(GIVEN + name, value)


__all__ = ["GIVEN", "give", "given_values", "is_given", "value_of"]
