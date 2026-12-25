"""What the user chose for the guards of a creature whose records get another key."""

import json
from collections.abc import Iterable, Mapping
from typing import Any

from kohakuterrarium.core.agent.history.selection import PLUGINS_KNOWN_STATE_KEY
from kohakuterrarium.core.config.foreign.held_guards import ROW
from kohakuterrarium.core.config.foreign.parts import Part, off_part, wider_part
from kohakuterrarium.session.vault.io import key_text, scan_keys


def renamed_guards(
    source: Any, stores: Iterable[Any], renames: Mapping[str, str]
) -> dict[str, str]:
    """By the fingerprint of each choice that one of ``stores`` can have for the creatures
    of ``renames``: the one it has under the new key.

    A choice in ``source`` that an earlier KT sealed for any creature becomes one for the
    creature that has it.
    """
    of_any = {}
    for key in map(key_text, scan_keys(source.state)):
        name, _, row = key.rpartition(":")
        for plugin, values in _options(source, name) if row == ROW else ():
            now = wider_part(plugin, renames.get(name, name), values)
            of_any[wider_part(plugin, "", values).fingerprint] = now.fingerprint
    return of_any | {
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
    yield from (wider_part(plugin, agent, one) for plugin, one in _options(store, name))


def _options(store: Any, name: str) -> list[tuple[str, Any]]:
    """The options that ``store`` keeps for the plugins of ``name``."""
    said = _read(store, f"{name}:{ROW}")
    found = said.items() if isinstance(said, Mapping) else ()
    return [(str(plugin), values) for plugin, values in found]


def _read(store: Any, key: str) -> Any:
    value = store.state.get(key)
    try:
        return json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return None


__all__ = ["renamed_guards"]
