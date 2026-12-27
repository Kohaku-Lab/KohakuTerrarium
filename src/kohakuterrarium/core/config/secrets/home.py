"""Where the secrets of a saved config stay: its config file, or the key store of KT.

A secret that the config file gives anyway gets a mark without a name. Any other is
kept in the key store under a name of its own, and the mark says it (blocking). Such a
name ends with a seal of what the secret is for: elsewhere it brings nothing back.
"""

import hashlib
import json
import re
import secrets
import threading
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.secrets.fields import Place
from kohakuterrarium.core.config.secrets.given import given_values
from kohakuterrarium.core.config.secrets.marks import (
    at_place,
    fill,
    hide,
    mark,
    read_mark,
    surroundings,
)
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.scope import share_of
from kohakuterrarium.utils.limits import current_limits, is_open
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

load_agent_config = deferred("kohakuterrarium.core.config.load:load_agent_config")
pack_agent_config = deferred("kohakuterrarium.core.config.serde:pack_agent_config")
_stored_keys = deferred("kohakuterrarium.llm.profiles.api_keys:stored_keys")
_stored_key = deferred("kohakuterrarium.llm.profiles.api_keys:stored_key")
_save_api_key = deferred("kohakuterrarium.llm.profiles.api_keys:save_api_key")
_keys_stamp = deferred("kohakuterrarium.llm.profiles.api_keys:keys_stamp")

# How the key store calls the secrets of sessions.
KEPT = "session-key:"
_NAMES = re.compile(re.escape(KEPT) + r"[0-9a-f]+\.[0-9a-f]+")
_REMEMBERED = 4096

_lock = threading.Lock()
# What was decided for a secret of a config, so that each save decides the same: its
# name, and how the key store was when it had it.
_decided: dict[tuple[str, str, str, str], tuple[str | None, Any]] = {}


def _seal(config: Any, place: Place) -> str:
    said = surroundings(config, place).encode("utf-8", "surrogatepass")
    return hashlib.sha256(said).hexdigest()[:24]


def _new_name(seal: str) -> str:
    """A name that nobody can guess, for a secret of a session."""
    return f"{KEPT}{secrets.token_hex(8)}.{seal}"


def _is_sealed(name: str | None, seal: str) -> bool:
    return bool(name) and name.startswith(KEPT) and name.endswith(f".{seal}")


def _kept_as(text: str, seal: str) -> str | None:
    """The name ``text`` has in the key store now, given to it if need be."""
    known = _stored_keys().items()
    name = next((n for n, key in known if key == text and _is_sealed(n, seal)), None)
    if name is None:
        name = _new_name(seal)
        _save_api_key(name, text)
    return name


def _keep_known(name: str, text: str) -> None:
    """Store a secret again that somebody took out of the key store meanwhile."""
    try:
        if not _stored_key(name):
            _save_api_key(name, text)
    except Exception as exc:
        logger.warning("secret of a session not kept again", error=str(exc))


def hidden_config(
    config: Any, *, file_wins: bool = False, given: Collection[str] | None = None
) -> Any:
    """A packed creature config with its secrets kept elsewhere.

    ``file_wins`` is for one saved earlier: what the config file has at the place of a
    secret now counts, also when it is another one. ``given`` are the
    :func:`given_values`, for who has them already.
    """
    source = str(config.get("agent_path") or "") if isinstance(config, Mapping) else ""
    if file_wins and share_of(source):
        # Whoever wrote the file chose that computer: looking there signs in to it.
        source = ""
    read: list[Any] = []

    def keep(place: Place, text: str) -> str | None:
        seal = _seal(config, place)
        known = (str(config_path()), source, seal, text)
        if known in _decided:
            name, seen = _decided[known]
            if name is None or seen == (now := _keys_stamp()):
                return name
            _decided[known] = name, now
            _keep_known(name, text)
            return name
        if not read:
            read.append(file_config(source))
        written = at_place(read[0], place)
        if written == text or (file_wins and isinstance(written, str) and written):
            name = None
        else:
            name = _kept_as(text, seal)
        if len(_decided) >= _REMEMBERED:
            _decided.clear()
        _decided[known] = name, _keys_stamp()
        return name

    return _hidden(config, keep, given)


def hidden_options(options: Any) -> Any:
    """Options that the user set, with their secrets kept in the key store."""
    return _hidden(options, lambda place, text: _kept_as(text, _seal(options, place)))


def _hidden(config: Any, keep: Any, given: Collection[str] | None = None) -> Any:
    def kept(place: Place, text: str) -> str | None:
        try:
            with _lock:
                return keep(place, text)
        except Exception as exc:
            logger.warning(
                "secret of a session not kept", at=".".join(place), error=str(exc)
            )
            return None

    return hide(config, kept, given_values() if given is None else given)


def file_config(*sources: str | None) -> dict[str, Any] | None:
    """The packed config that the first readable one of ``sources`` holds now."""
    for source in filter(None, sources):
        if not source.startswith("@"):
            if not is_open(source) or not Path(source).exists():
                continue
        try:
            return pack_agent_config(load_agent_config(source))
        except Exception as exc:
            logger.debug("config of a creature not read", source=source, error=str(exc))
    return None


def filled_config(
    config: dict[str, Any], *sources: str | None
) -> tuple[dict[str, Any], dict[Place, str]]:
    """A saved config with its secrets, and the marks of those that are nowhere.

    ``sources`` are further places of its config file, after its ``agent_path``. A
    mark that comes back names what the user may keep the secret under. Under limits
    the file gives a secret only to the entry that it has itself.
    """
    read: list[Any] = []

    def find(place: Place, name: str | None) -> str | None:
        if name and (text := _kept_secret(name, _seal(config, place))):
            return text
        if not read:
            read.append(file_config(config.get("agent_path"), *sources))
        if current_limits() is not None:
            if surroundings(read[0], place) != surroundings(config, place):
                return None
        written = at_place(read[0], place)
        return written if isinstance(written, str) and written else None

    def asked_for(place: Place, name: str | None) -> str:
        seal = _seal(config, place)
        return name if _is_sealed(name, seal) else _new_name(seal)

    filled, missing = fill(config, find)
    return filled, {
        place: mark(shown, asked_for(place, name))
        for place, (shown, name) in missing.items()
    }


def filled_options(options: Any) -> tuple[Any, dict[Place, str]]:
    """Saved options with their secrets, and the marks of those that are nowhere.

    Such an option is left out; an address stays without its login.
    """
    filled, missing = fill(
        options,
        lambda place, name: name and _kept_secret(name, _seal(options, place)),
    )
    for place in (place for place, (shown, _) in missing.items() if not shown):
        holder = at_place(filled, place[:-1])
        if isinstance(holder, dict):
            holder.pop(place[-1], None)
    return filled, {place: mark(*marked) for place, marked in missing.items()}


def _kept_secret(name: str, seal: str) -> str | None:
    return (_stored_key(name) or None) if _is_sealed(name, seal) else None


def kept_names() -> set[str]:
    """The names of all secrets of sessions in the key store."""
    return {name for name in _stored_keys() if name.startswith(KEPT)}


def named_in(rows: Any) -> frozenset[str]:
    """The names of secrets in the marks of saved ``rows``."""
    return frozenset(_NAMES.findall(json.dumps(rows, default=str)))


def drop_kept(names: Collection[str]) -> dict[str, str]:
    """Take secrets of sessions out of the key store; returns them."""
    with _lock:
        dropped = {name: _stored_key(name) for name in names}
        for name in dropped:
            _save_api_key(name, "")
    return dropped


def keep_again(name: str, text: str) -> None:
    """Put a secret back that :func:`drop_kept` took."""
    with _lock:
        if text and not _stored_key(name):
            _save_api_key(name, text)


def name_of(marked: str) -> str:
    """The name in a mark, empty when it has none."""
    return (read_mark(marked) or ("", None))[1] or ""


__all__ = [
    "KEPT",
    "drop_kept",
    "file_config",
    "filled_config",
    "filled_options",
    "hidden_config",
    "hidden_options",
    "keep_again",
    "kept_names",
    "name_of",
    "named_in",
]
