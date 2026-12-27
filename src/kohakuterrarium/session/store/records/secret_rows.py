"""The rows of a session file that hold settings of creatures, saved without secrets.

Whoever writes such a row has marks written instead of its secrets, and whoever reads
one that an earlier KT wrote gets marks too. ``core/config/secrets`` says which parts
are secret and where they stay.
"""

import json
from collections.abc import Callable, Collection, Iterator
from typing import Any

from kohakuterrarium.core.config.judged import Judged
from kohakuterrarium.core.config.secrets.given import given_values
from kohakuterrarium.core.config.secrets.home import hidden_config, hidden_options
from kohakuterrarium.core.config.secrets.marks import hide
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.session.store.team.steps import BEFORE_KEY, CONFIG_PREFIX
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.session.vault.lenient import LenientTable
from kohakuterrarium.session.vault.watched import WatchedTable
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CONFIG_KEY = "config_snapshot"
EMBEDDING_KEY = "embedding_config"
OPTION_SUFFIXES = (":plugin_options", ":tool_options", ":native_tool_options")
# In the metadata of a file whose rows once had secrets: its free space may have them.
MOVED_KEY = "secrets_moved"

_Hide = Callable[[Any], Any]


def _has_none(config: Any, given: Collection[str]) -> bool:
    return hide(config, known=given) is config


# Whether a config has no secret, those that the user gave among them.
_is_clean = Judged(_has_none)


def _shown_config(config: Any) -> Any:
    return config if _is_clean(config, frozenset()) else hide(config)


def _of_manifest(manifest: Any, hidden: _Hide) -> Any:
    creatures = manifest.get("creatures") if isinstance(manifest, dict) else None
    if not isinstance(creatures, (list, tuple)):
        return manifest
    new = [_of_creature(one, hidden) for one in creatures]
    if all(a is b for a, b in zip(new, creatures)):
        return manifest
    return {**manifest, "creatures": new}


def _of_creature(record: Any, hidden: _Hide) -> Any:
    if not isinstance(record, dict):
        return record
    config = record.get(CONFIG_KEY)
    new = hidden(config)
    return record if new is config else {**record, CONFIG_KEY: new}


def _of_before(before: Any, hidden: _Hide) -> Any:
    graphs = before.get("graphs") if isinstance(before, dict) else None
    if not isinstance(graphs, (list, tuple)):
        return before
    new = [_of_manifest(one, hidden) for one in graphs]
    if all(a is b for a, b in zip(new, graphs)):
        return before
    return {**before, "graphs": new}


def _of_options(options: Any, hidden: _Hide) -> Any:
    if not isinstance(options, str):
        return hidden(options)
    try:
        read = json.loads(options)
    except ValueError:
        return options
    new = hidden(read)
    return options if new is read else json.dumps(new)


def is_secret_row(key: Any) -> bool:
    """Whether the row ``key`` of ``meta`` or ``state`` may hold a secret."""
    name = key_text(key) if isinstance(key, (bytes, str)) else ""
    return (
        name in (CONFIG_KEY, MANIFEST_KEY, EMBEDDING_KEY, BEFORE_KEY)
        or name.startswith(CONFIG_PREFIX)
        or name.endswith(OPTION_SUFFIXES)
    )


def _changed(key: Any, value: Any, configs: _Hide, options: _Hide) -> Any:
    if not is_secret_row(key):
        return value
    match key_text(key):
        case "config_snapshot":
            return configs(value)
        case "live_graph_manifest":
            return _of_manifest(value, configs)
        case "team_before":
            return _of_before(value, configs)
        case name if name.startswith(CONFIG_PREFIX):
            return _of_creature(value, configs)
        case _:
            return _of_options(value, options)


def shown_row(key: Any, value: Any) -> Any:
    """``value`` as it may be read, whoever wrote it."""
    return _changed(key, value, _shown_config, hide)


def saved_row(key: Any, value: Any) -> Any:
    """``value`` as it is written: its secrets go where they stay (blocking)."""
    if not is_secret_row(key):
        return value
    given = given_values()

    def config(one: Any) -> Any:
        return one if _is_clean(one, given) else hidden_config(one, given=given)

    return _changed(key, value, config, hidden_options)


def _moved_row(key: Any, value: Any) -> Any:
    def config(one: Any) -> Any:
        return hidden_config(one, file_wins=True)

    return _changed(key, value, config, hidden_options)


class _WithoutSecrets:
    """Puts marks in the place of secrets, on the way in and on the way out."""

    def _read(self, key: Any, default: Any) -> Any:
        value = super()._read(key, default)
        return value if value is default else shown_row(key, value)

    def get_many(self, keys: list | tuple, default: Any = None) -> list[Any]:
        values = super().get_many(keys, default)
        return [
            value if value is default else shown_row(key, value)
            for key, value in zip(keys, values)
        ]

    def __setitem__(self, key: Any, value: Any) -> None:
        super().__setitem__(key, saved_row(key, value))

    def put(self, key: Any, value: Any, *args: Any, **kwargs: Any) -> None:
        super().put(key, saved_row(key, value), *args, **kwargs)

    def put_many(self, items: list | tuple) -> None:
        super().put_many([(key, saved_row(key, value)) for key, value in items])

    def update(self, other: Any = (), **kwargs: Any) -> None:
        rows = dict(other, **kwargs)
        super().update({key: saved_row(key, value) for key, value in rows.items()})


class SettingsTable(_WithoutSecrets, LenientTable):
    """A :class:`LenientTable` whose settings of creatures hold no secret."""


class WatchedSettingsTable(_WithoutSecrets, WatchedTable):
    """A :class:`WatchedTable` whose settings of creatures hold no secret."""


def _changing(table: Any, change: Callable[[Any, Any], Any]) -> Iterator[tuple]:
    plain = LenientTable(table)
    for key in filter(is_secret_row, scan_keys(table)):
        value = plain.get(key)
        if (changed := change(key, value)) is not value:
            yield key, changed


def move_secrets(*tables: Any) -> bool:
    """Take the secrets that an earlier KT wrote out of ``tables`` (blocking).

    Returns whether there were any. They go where those of a new session stay.
    """
    found = False
    for table in tables:
        for key, moved in _changing(table, _moved_row):
            table[key] = moved
            found = True
    return found


def drop_secrets(table: Any) -> None:
    """Take them out of the ``table`` of a copy that others get; they go nowhere."""
    for key, shown in _changing(table, shown_row):
        table[key] = shown


def has_secrets(meta: Any, state: Any) -> bool:
    """Whether a file has secrets in its settings, or had them before it was cleaned."""
    if meta.get(MOVED_KEY):
        return True
    return any(True for table in (meta, state) for _ in _changing(table, shown_row))


__all__ = [
    "MOVED_KEY",
    "SettingsTable",
    "WatchedSettingsTable",
    "drop_secrets",
    "has_secrets",
    "is_secret_row",
    "move_secrets",
    "saved_row",
    "shown_row",
]
