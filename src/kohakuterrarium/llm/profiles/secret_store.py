"""Where provider API keys are kept: the config folder, or the operating system's keychain.

The keychain is optional. It needs the ``keyring`` package and a working system
store (Windows Credential Manager, macOS Keychain, a Secret Service on Linux).

Each key is stored by a name: the first one of a provider by the name of the provider,
each other one by :func:`place_of`. Their names and order lie in ``key-lists.json``.
"""

import importlib
import itertools
import json
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

import yaml

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import read_all, write_json
from kohakuterrarium.utils.file.computer import why_unreadable
from kohakuterrarium.utils.file.parsed import ParsedFile
from kohakuterrarium.utils.file.private import restrict_to_owner, write_private_text
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.switches import SECRET_STORE

logger = get_logger(__name__)

MODES = (MODE_FILE, MODE_KEYCHAIN) = SECRET_STORE.choices
MODE_ENV = SECRET_STORE.name
SERVICE = "KohakuTerrarium"
# The module of a store in ``keyring``, and what its system calls it.
KEYCHAINS = {
    "keyring.backends.Windows": "Windows Credential Manager",
    "keyring.backends.macOS": "macOS Keychain",
    "keyring.backends.SecretService": "Secret Service",
    "keyring.backends.libsecret": "Secret Service",
    "keyring.backends.kwallet": "KWallet",
}


# The ids of a key that was there before its provider had a list, of the one in the
# environment, and of one that an older KT stored while that came first.
FIRST, ENVIRONMENT, _OLDER = "first", "env", "older"

_keys_file = ParsedFile(yaml.safe_load)
_lists_file = ParsedFile(json.loads)


class SecretStoreError(RuntimeError):
    """The keychain cannot be used or a key could not be moved safely."""


def _settings_path() -> Path:
    return config_path() / "secret-store.json"


def _index_path() -> Path:
    return config_path() / "keychain-index.json"


def record_paths() -> tuple[Path, ...]:
    """The files that change when a key goes into the keychain or leaves it."""
    return _settings_path(), _index_path()


def _keyring() -> ModuleType | None:
    try:
        return importlib.import_module("keyring")
    except ImportError:
        return None


def keychain_available() -> bool:
    """Whether a real system keychain can be reached."""
    keyring = _keyring()
    if keyring is None:
        return False
    try:
        backend = keyring.get_keyring()
        fail = importlib.import_module("keyring.backends.fail")
    except Exception:
        return False
    return not isinstance(backend, fail.Keyring) and getattr(backend, "priority", 0) > 0


def backend_name() -> str:
    """Human-readable name of the keychain in use, or an empty string."""
    if not keychain_available():
        return ""
    backend = type(_keyring().get_keyring())
    return KEYCHAINS.get(backend.__module__, backend.__name__)


_settings_file = ParsedFile(json.loads)


def _mode_of_environment() -> str:
    return SECRET_STORE.read("")


def locked_by() -> str:
    """The environment variable that decides the store; empty when the user chooses."""
    return MODE_ENV if _mode_of_environment() else ""


def configured_mode() -> str:
    """The chosen store: the environment override, else the saved choice, else the file."""
    chosen = _mode_of_environment()
    if not chosen:
        try:
            chosen = _settings_file.read(_settings_path()).get("mode", "")
        except (OSError, ValueError, AttributeError):
            chosen = ""
    return chosen if chosen in MODES else MODE_FILE


def set_configured_mode(mode: str) -> None:
    if mode not in MODES:
        raise SecretStoreError(f"unknown secret store {mode!r}")
    path = _settings_path()
    write_json(path, {"mode": mode})


def active() -> bool:
    """Whether keys are read from and written to the keychain right now."""
    if configured_mode() != MODE_KEYCHAIN:
        return False
    if keychain_available():
        return True
    logger.warning("the keychain is selected but unavailable; using the key file")
    return False


def stored_providers() -> list[str]:
    """Providers whose keys live in the keychain, as recorded by this app."""
    try:
        data = json.loads(read_all(_index_path(), encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return (
        [name for name in data if isinstance(name, str)]
        if isinstance(data, list)
        else []
    )


def _write_index(providers: list[str]) -> None:
    path = _index_path()
    write_json(path, sorted(set(providers)))


def get(provider: str) -> str:
    """The key stored for ``provider``; empty when none or unreadable."""
    try:
        return _keyring().get_password(SERVICE, provider) or ""
    except Exception as exc:
        logger.warning("keychain read failed", provider=provider, error=str(exc))
        return ""


def put(provider: str, key: str) -> None:
    """Store ``key`` and record the provider; raises :class:`SecretStoreError` on failure."""
    try:
        _keyring().set_password(SERVICE, provider, key)
    except Exception as exc:
        raise SecretStoreError(f"could not store the {provider} key: {exc}") from exc
    _write_index([*stored_providers(), provider])


def drop(provider: str) -> None:
    """Remove ``provider``'s key; a missing key is not an error."""
    keyring = _keyring()
    try:
        keyring.delete_password(SERVICE, provider)
    except Exception as exc:
        if type(exc).__name__ != "PasswordDeleteError":
            logger.warning("keychain delete failed", provider=provider, error=str(exc))
    _write_index([name for name in stored_providers() if name != provider])


def all_keys() -> dict[str, str]:
    """Every key this app stored in the keychain."""
    keys = {name: get(name) for name in stored_providers()}
    return {name: key for name, key in keys.items() if key}


@dataclass(frozen=True)
class ApiKey:
    """One key of a provider. ``id`` is empty for one that stands in no list.

    ``known`` is what the host of this worker knows of it, a ``KeyState``.
    """

    secret: str = field(repr=False)
    id: str = ""
    name: str = ""
    known: Any = None


@dataclass(frozen=True)
class KeyList:
    """The keys of ``provider`` in the order they are used.

    ``rotate``: KT goes on with the next one when one is refused.
    """

    provider: str
    keys: tuple[ApiKey, ...] = ()
    rotate: bool = True


def keys_path() -> Path:
    """Resolve the API key store against the current configuration root."""
    return config_path() / "api_keys.yaml"


def lists_path() -> Path:
    """The file with the names and the order of the keys of each provider."""
    return config_path() / "key-lists.json"


def place_of(provider: str, key_id: str) -> str:
    """The name under which a key is stored that is not the first of its provider."""
    return f"{provider}/keys/{key_id}"


def unlisted_id(listed: list[dict[str, Any]]) -> str:
    """The id of a stored first key that a list with the ids of ``listed`` lacks."""
    taken = {one.get("id") for one in listed}
    names = itertools.chain((FIRST,), (f"{_OLDER}{n}" for n in itertools.count(1)))
    return next(name for name in names if name not in taken)


def written_lists() -> dict[str, dict[str, Any]]:
    """What is written of the providers that have a list; none when it is unreadable."""
    try:
        found = _lists_file.read(lists_path())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        logger.warning("The lists of keys cannot be read", error=str(exc))
        return {}
    if not isinstance(found, dict):
        return {}
    return {name: one for name, one in found.items() if isinstance(one, dict)}


def stored_keys() -> dict[str, str]:
    """Every key saved on this computer by its name: the key file's, plus the keychain's
    when it is active. Those of the environment are not among them."""
    keys = _load_file_keys()
    if active():
        keys.update(all_keys())
    return keys


def store_places(changes: dict[str, str]) -> None:
    """Write keys under the names they are stored by; an empty one is removed.

    In the key file all change at once, in the keychain the new ones go before.
    """
    kept = {name: key for name, key in changes.items() if key}
    file_keys = file_keys_to_change()
    others = {name: key for name, key in file_keys.items() if name not in changes}
    if active():
        for name, key in kept.items():
            put(name, key)
        for name in changes.keys() - kept.keys():
            drop(name)
        if len(others) < len(file_keys):
            write_file_keys(others)
        return
    write_file_keys({**others, **kept})


def write_file_keys(keys: dict[str, str]) -> None:
    path = keys_path()
    write_private_text(path, yaml.dump(keys, default_flow_style=False))


def check_keys_readable() -> None:
    """Raise ``ConfigError`` when there is a key file that cannot be read."""
    file_keys_to_change()


def _load_file_keys() -> dict[str, str]:
    """Load API keys from file; none when it cannot be read."""
    try:
        return file_keys_to_change()
    except ConfigError as e:
        logger.warning("Failed to load API keys file", error=str(e), exc_info=True)
        return {}


def file_keys_to_change() -> dict[str, str]:
    """The keys in the file, for who writes them back.

    Raises ``ConfigError`` when it cannot be read, so that it is not written over.
    """
    path = keys_path()
    try:
        restrict_to_owner(path)
        data = _keys_file.read(path)
    except FileNotFoundError:
        return {}
    except (OSError, yaml.YAMLError, ValueError) as exc:
        raise ConfigError(why_unreadable(path, exc)) from exc
    if data is not None and not isinstance(data, dict):
        raise ConfigError(f"Cannot read {path.name}: it is not a list of keys by name.")
    return data or {}
