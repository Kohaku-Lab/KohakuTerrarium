"""What the user chose for the guards of a creature whose records get another key."""

import json
from collections.abc import Iterable, Mapping
from typing import Any

from kohakuterrarium.core.agent.held_guards import ROW
from kohakuterrarium.core.agent.history.selection import PLUGINS_KNOWN_STATE_KEY
from kohakuterrarium.core.config.foreign.parts import Part, off_part, wider_part


def renamed_guards(stores: Iterable[Any], renames: Mapping[str, str]) -> dict[str, str]:
    """By the fingerprint of each choice that one of ``stores`` can have for the creatures
    of ``renames``: the one it has under the new key."""
    return {
        before.fingerprint: after.fingerprint
        for store in stores
        for name, target in renames.items()
        for before, after in zip(
            _choices(store, name, name), _choices(store, name, target)
        )
    }


def _choices(store: Any, name: str, agent: str) -> Iterable[Part]:
    """The choices for ``name`` in ``store``, as those of ``agent``."""
    known = _read(store, f"{name}:{PLUGINS_KNOWN_STATE_KEY}") or ()
    yield from (off_part(str(plugin), agent) for plugin in known)
    yield from (wider_part(str(plugin), agent, {}) for plugin in known)
    options = _read(store, f"{name}:{ROW}")
    if isinstance(options, Mapping):
        for plugin, values in options.items():
            yield wider_part(str(plugin), agent, values)


def _read(store: Any, key: str) -> Any:
    value = store.state.get(key)
    try:
        return json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return None


__all__ = ["renamed_guards"]
