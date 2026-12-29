"""Changes to the keys of a provider: which there are, their names, order and switch.

The first key always lies under the name of the provider, where a KT that knows one key
finds it.
"""

import json
import os
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import uuid4

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.keys import states
from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.llm.profiles.secret_store import (
    ENVIRONMENT,
    FIRST,
    check_keys_readable,
    lists_path,
    place_of,
    store_places,
    stored_keys,
    unlisted_id,
)
from kohakuterrarium.utils.file.atomic import read_all, write_json
from kohakuterrarium.utils.file.computer import why_unreadable
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy

_PATIENCE_S = 10.0


@dataclass(frozen=True)
class _Row:
    """One key as it is stored; that of the environment has no ``secret`` here."""

    id: str
    name: str = ""
    secret: str = field(default="", repr=False)


@dataclass
class _Open:
    """The keys of one provider while they are changed."""

    provider: str
    rows: list[_Row]
    rotate: bool = True

    def at(self, key_id: str) -> int:
        """The place of a key. Raises ``LookupError`` for one that is not there."""
        for at, row in enumerate(self.rows):
            if row.id == key_id:
                return at
        raise LookupError(f"{self.provider} has no such key: {key_id}")

    def free_name(self, name: str, besides: str = "") -> str:
        """``name``, with a number behind it when another key is called so."""
        taken = {row.name for row in self.rows if row.id != besides}
        wanted, number = name, 2
        while name and wanted in taken:
            wanted, number = f"{name} ({number})", number + 1
        return wanted


def add(provider: str, secret: str, name: str = "", env_var: str = "") -> str:
    """Put a key behind the others; its id.

    One that is there already only takes the new name. ``env_var`` is the variable that
    may hold a key of this provider, which then stays the first.
    """
    with _changing(provider, env_var) as keys:
        for at, row in enumerate(keys.rows):
            if row.secret == secret:
                named = keys.free_name(name, row.id) or row.name
                keys.rows[at] = replace(row, name=named)
                return row.id
        key_id = uuid4().hex[:8] if keys.rows else FIRST
        keys.rows.append(_Row(key_id, keys.free_name(name), secret))
        return key_id


def replace_secret(provider: str, key_id: str, secret: str, env_var: str = "") -> None:
    """Give a key another text; its name and place stay."""
    with _changing(provider, env_var) as keys:
        at = keys.at(key_id)
        _refuse_environment(key_id)
        keys.rows[at] = replace(keys.rows[at], secret=secret)


def rename(provider: str, key_id: str, name: str, env_var: str = "") -> None:
    with _changing(provider, env_var) as keys:
        at = keys.at(key_id)
        _refuse_environment(key_id)
        keys.rows[at] = replace(keys.rows[at], name=keys.free_name(name, key_id))


def remove(provider: str, key_id: str, env_var: str = "") -> None:
    """Take a key out. The one of the environment is only not used any more."""
    with _changing(provider, env_var) as keys:
        del keys.rows[keys.at(key_id)]


def put_in_order(provider: str, ids: Sequence[str], env_var: str = "") -> None:
    """Use the keys in the order of ``ids``; those that it leaves out come behind."""
    with _changing(provider, env_var) as keys:
        rank = {key_id: at for at, key_id in reversed(list(enumerate(ids)))}
        for key_id in rank:
            keys.at(key_id)
        keys.rows.sort(key=lambda row: rank.get(row.id, len(rank)))


def set_rotate(provider: str, on: bool, env_var: str = "") -> None:
    """Whether KT goes on with the next key when one is refused."""
    with _changing(provider, env_var) as keys:
        keys.rotate = on


def put_first(provider: str, secret: str) -> None:
    """Give the first key another text, or put one before that of the environment."""
    with _changing(provider) as keys:
        if keys.rows and keys.rows[0].id != ENVIRONMENT:
            keys.rows[0] = replace(keys.rows[0], secret=secret)
            return
        key_id = unlisted_id([{"id": row.id} for row in keys.rows])
        keys.rows.insert(0, _Row(key_id, "", secret))


def drop_first(provider: str) -> None:
    """Remove the first stored key; the next one takes its place."""
    with _changing(provider) as keys:
        for at, row in enumerate(keys.rows):
            if row.id != ENVIRONMENT:
                del keys.rows[at]
                return


def drop_all(provider: str) -> None:
    """Remove every key of a provider, its names, its order and its switch."""
    with _alone():
        lists = _lists_to_change()
        own = place_of(provider, "")
        places = [name for name in _stored(provider) if name.startswith(own)]
        store_places(dict.fromkeys((provider, *places), ""))
        if lists.pop(provider, None) is not None:
            write_json(lists_path(), lists)
    states.forget(provider)


@contextmanager
def _changing(provider: str, env_var: str = "") -> Iterator[_Open]:
    """The keys of ``provider``, which are written when the block ends well."""
    with _alone():
        lists = _lists_to_change()
        stored = _stored(provider)
        keys = _opened(provider, env_var, stored, lists.get(provider) or {})
        yield keys
        own = place_of(provider, "")
        places = dict.fromkeys(
            (name for name in stored if name == provider or name.startswith(own)), ""
        )
        for at, row in enumerate(keys.rows):
            if row.id != ENVIRONMENT:
                places[place_of(provider, row.id) if at else provider] = row.secret
        changed = {n: key for n, key in places.items() if key != stored.get(n, "")}
        if changed:
            store_places(changed)
        entry = _entry(keys)
        if entry != lists.pop(provider, None):
            write_json(lists_path(), {**lists, provider: entry} if entry else lists)


def _stored(provider: str) -> dict[str, str]:
    """Every stored key. Raises ``ConfigError`` when one of ``provider`` is unreadable,
    since it would be lost with the change."""
    check_keys_readable()
    stored = stored_keys()
    if secret_store.active():
        own = place_of(provider, "")
        for name in secret_store.stored_providers():
            if (name == provider or name.startswith(own)) and name not in stored:
                raise ConfigError(f"The keychain does not give the key of {provider}.")
    return stored


def _opened(
    provider: str, env_var: str, stored: dict[str, str], written: dict[str, Any]
) -> _Open:
    listed = [one for one in written.get("keys") or () if isinstance(one, dict)]
    main = str(stored.get(provider) or "")
    rows = []
    for at, one in enumerate(listed):
        key_id, name = str(one.get("id") or ""), str(one.get("name") or "")
        secret = main if at == 0 else stored.get(place_of(provider, key_id))
        if key_id == ENVIRONMENT:
            rows.append(_Row(key_id))
        elif key_id and secret:
            rows.append(_Row(key_id, name, str(secret)))
    begins = listed[0].get("id") if listed else ENVIRONMENT
    if main and begins == ENVIRONMENT:
        rows.insert(0, _Row(unlisted_id(listed), "", main))
    if not rows and env_var and (stored.get(env_var) or os.environ.get(env_var)):
        rows.append(_Row(ENVIRONMENT))
    return _Open(provider, rows, written.get("rotate") is not False)


def _entry(keys: _Open) -> dict[str, Any] | None:
    """What is written of the keys; None when one key alone says it all."""
    if keys.rotate and len(keys.rows) < 2:
        if not keys.rows or keys.rows[0].id == ENVIRONMENT or not keys.rows[0].name:
            return None
    rows = [
        {"id": row.id, **({"name": row.name} if row.name else {})} for row in keys.rows
    ]
    return {"keys": rows, **({} if keys.rotate else {"rotate": False})}


def _refuse_environment(key_id: str) -> None:
    if key_id == ENVIRONMENT:
        raise ValueError("This key is a variable of the environment; change it there.")


def _lists_to_change() -> dict[str, Any]:
    """The lists for who writes them back.

    Raises ``ConfigError`` when they cannot be read, so that they are not written over.
    """
    path = lists_path()
    try:
        found = json.loads(read_all(path, encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ConfigError(why_unreadable(path, exc)) from exc
    if not isinstance(found, dict):
        raise ConfigError(f"Cannot read {path.name}: it holds no lists of keys.")
    return found


@contextmanager
def _alone() -> Iterator[None]:
    """Change the keys while no other process does."""
    lock = FileLock(lists_path().with_suffix(".json.lock"))
    until = time.monotonic() + _PATIENCE_S
    while True:
        try:
            lock.acquire()
            break
        except FileLockBusy:
            if time.monotonic() >= until:
                raise ValueError("The keys are being changed. Try again.") from None
            time.sleep(0.02)
    try:
        yield
    finally:
        lock.release()


__all__ = [
    "add",
    "drop_all",
    "drop_first",
    "put_first",
    "put_in_order",
    "remove",
    "rename",
    "replace_secret",
    "set_rotate",
]
