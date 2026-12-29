"""
Store provider API keys and resolve them from worker or standalone sources.

A provider has one key, or several in the order they are used; ``secret_store`` keeps them.
"""

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.endpoint import is_near
from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.llm.profiles.secret_store import (
    ENVIRONMENT,
    FIRST,
    ApiKey,
    KeyList,
    file_keys_to_change,
    keys_path,
    lists_path,
    place_of,
    store_places,
    stored_keys,
    unlisted_id,
    write_file_keys,
    written_lists,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.env_interp import interpolate_env_vars
from kohakuterrarium.utils.file.look import state_of
from kohakuterrarium.utils.logging import get_logger

_first_usable = deferred("kohakuterrarium.llm.keys.choosing:first_usable")
_put_first = deferred("kohakuterrarium.llm.keys.editing:put_first")
_drop_first = deferred("kohakuterrarium.llm.keys.editing:drop_first")
_drop_all = deferred("kohakuterrarium.llm.keys.editing:drop_all")

logger = get_logger(__name__)


def keys_stamp() -> tuple:
    """A value that differs after a key stored on this computer was changed."""
    paths = (keys_path(), lists_path(), *secret_store.record_paths())
    return tuple(_file_stamp(p) for p in paths)


def _file_stamp(path: Path) -> tuple[int, int, int] | None:
    try:
        found = path.stat()
    except OSError:
        return None
    return state_of(found)


# Sent and stored for a server that asks for no key, because every client sends one.
NO_KEY = "not-needed"

# Standalone fallback environment variables for built-in providers.
PROVIDER_KEY_MAP: dict[str, str] = {
    "openrouter": "OPENROUTER_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "mimo": "MIMO_API_KEY",
    "kimi-code": "KIMI_CODE_API_KEY",
    "glm-coding": "GLM_CODING_API_KEY",
}

# Workers install one synchronous resolver for local and host identity caches.
_resolver: Callable[[str], str] | None = None
_list_resolver: Callable[[str], KeyList | None] | None = None

_trial: ContextVar[tuple[str, str]] = ContextVar("api_key_trial", default=("", ""))


@contextmanager
def trial_key(provider: str, key: str) -> Iterator[None]:
    """Use ``key`` for ``provider`` inside the block without storing it."""
    token = _trial.set((provider, key))
    try:
        yield
    finally:
        _trial.reset(token)


def _tried(provider: str) -> str:
    name, key = _trial.get()
    return key if name and name == provider else ""


def register_api_key_resolver(
    resolver: Callable[[str], str],
    lists: Callable[[str], KeyList | None] | None = None,
) -> None:
    """Install the authoritative synchronous credential resolver used by workers.

    ``lists`` gives all keys of a provider that has several.
    """
    global _resolver, _list_resolver
    _resolver, _list_resolver = resolver, lists


def clear_api_key_resolver() -> None:
    """Remove the installed credential resolver if present."""
    global _resolver, _list_resolver
    _resolver = _list_resolver = None


def save_api_key(provider: str, key: str) -> None:
    """Save the first API key of a provider; an empty key removes that one.

    With the keychain active the key goes there and never into the key file.
    """
    if provider in written_lists():
        _put_first(provider, key) if key else _drop_first(provider)
        logger.info("API key saved", provider=provider)
        return
    store_places({provider: key})
    logger.info("API key saved", provider=provider)


def drop_api_keys(provider: str) -> None:
    """Remove every key of a provider, and what is known of them."""
    _drop_all(provider)


def switch_secret_store(mode: str) -> int:
    """Move every stored key to ``mode`` (``file`` or ``keychain``); returns how many moved.

    Keys are written and read back at the destination before the source is
    emptied, so a failure part-way leaves every key where it was readable.
    """
    if mode == secret_store.MODE_KEYCHAIN:
        if not secret_store.keychain_available():
            raise secret_store.SecretStoreError("no system keychain is available")
        file_keys = file_keys_to_change()
        moving = {name: key for name, key in file_keys.items() if key}
        for name, key in moving.items():
            secret_store.put(name, key)
            if secret_store.get(name) != key:
                raise secret_store.SecretStoreError(
                    f"the {name} key did not store correctly"
                )
        secret_store.set_configured_mode(mode)
        write_file_keys({name: key for name, key in file_keys.items() if not key})
        return len(moving)
    if mode != secret_store.MODE_FILE:
        raise secret_store.SecretStoreError(f"unknown secret store {mode!r}")
    stored = secret_store.all_keys() if secret_store.keychain_available() else {}
    write_file_keys({**file_keys_to_change(), **stored})
    secret_store.set_configured_mode(mode)
    for name in stored:
        secret_store.drop(name)
    return len(stored)


def get_api_key(provider_or_env: str) -> str:
    """Resolve a provider key from the worker resolver or standalone file and env."""

    provider = provider_or_env
    for prov, env in PROVIDER_KEY_MAP.items():
        if provider_or_env == env:
            provider = prov
            break

    if tried := _tried(provider):
        return tried

    # Worker mode delegates the complete local/host resolution policy to the resolver.
    if _resolver is not None:
        try:
            key = _resolver(provider)
        except Exception:  # pragma: no cover - resolver failures are external
            logger.exception("api-key resolver raised; treating as miss")
            key = ""
        if key:
            return key
        # Resolver misses are terminal so credentials never leak from another source.
        logger.debug("no key on this worker, none lent by the host", provider=provider)
        return ""

    if provider in written_lists():
        return pick_key(provider, PROVIDER_KEY_MAP.get(provider, "")).secret

    # Standalone resolution prefers the persisted key over environment fallbacks.
    keys = stored_keys()
    if provider in keys and keys[provider]:
        return keys[provider]
    env_var = PROVIDER_KEY_MAP.get(provider, provider_or_env)
    key = os.environ.get(env_var, "")
    if key:
        return key
    if provider_or_env != env_var:
        key = os.environ.get(provider_or_env, "")
    return key


def has_api_key(provider_or_env: str) -> bool:
    """Check credential availability without logging resolver misses."""
    provider = provider_or_env
    for prov, env in PROVIDER_KEY_MAP.items():
        if provider_or_env == env:
            provider = prov
            break
    if _resolver is not None:
        try:
            return bool(_resolver(provider))
        except Exception:  # pragma: no cover - resolver failures are external
            return False
    if provider in written_lists():
        return bool(local_key_list(provider, PROVIDER_KEY_MAP.get(provider, "")).keys)
    keys = stored_keys()
    if keys.get(provider):
        return True
    env_var = PROVIDER_KEY_MAP.get(provider, provider_or_env)
    return bool(os.environ.get(env_var, ""))


def local_backend_key(name: str, env_var: str) -> str:
    """Resolve a key stored under the provider or its env-var name, then that setting."""
    keys = stored_keys()
    stored = keys.get(name) or (keys.get(env_var) if env_var else "")
    return interpolate_env_vars(stored or os.environ.get(env_var, ""))


def local_key_list(provider: str, env_var: str = "") -> KeyList:
    """Every key that this computer has for ``provider`` (requires blocking).

    The one of the environment counts while no other is stored, or where the user has
    put it among the others.
    """
    stored = stored_keys()
    written = written_lists().get(provider) or {}
    keys: list[ApiKey] = []
    for entry, secret in entries_of(provider, env_var, stored, written):
        secret = interpolate_env_vars(secret)
        # One text is one key, also when the environment holds a stored one.
        if secret and all(secret != key.secret for key in keys):
            keys.append(ApiKey(secret, entry["id"], entry.get("name") or ""))
    return KeyList(provider, tuple(keys), written.get("rotate") is not False)


def entries_of(
    provider: str, env_var: str, stored: dict[str, str], written: dict[str, Any]
) -> list[tuple[dict[str, str], str]]:
    """Each key of a provider as its list has it, with the secret as it is stored."""
    listed = [
        one
        for one in written.get("keys") or ()
        if isinstance(one, dict) and isinstance(one.get("id"), str)
    ] or [{"id": FIRST}]
    main = str(stored.get(provider) or "")
    if main and listed[0]["id"] == ENVIRONMENT:
        listed.insert(0, {"id": unlisted_id(listed)})
    given = env_var and str(stored.get(env_var) or os.environ.get(env_var, ""))
    found = []
    for at, one in enumerate(listed):
        if one["id"] == ENVIRONMENT:
            one, secret = {"id": ENVIRONMENT, "name": env_var}, given
        else:
            secret = str(stored.get(place_of(provider, one["id"])) or "")
            secret = main if at == 0 else secret
        if secret:
            found.append((one, secret))
    if not found and given:
        found = [({"id": ENVIRONMENT, "name": env_var}, given)]
    return found


def key_list(provider: str, env_var: str = "") -> KeyList:
    """The keys of ``provider`` as creatures here use them (requires blocking)."""
    if tried := _tried(provider):
        return KeyList(provider, (ApiKey(tried),))
    if _resolver is None:
        return local_key_list(provider, env_var)
    lent = _list_resolver(provider) if _list_resolver is not None else None
    if lent is not None:
        return lent
    key = get_api_key(provider) or (get_api_key(env_var) if env_var else "")
    return KeyList(provider, (ApiKey(key, FIRST),) if key else ())


def has_several(provider: str) -> bool:
    """Whether ``provider`` has more than one key, without reading them."""
    if _tried(provider):
        return False
    if _resolver is not None:
        lent = _list_resolver(provider) if _list_resolver is not None else None
        return lent is not None and len(lent.keys) > 1
    return len((written_lists().get(provider) or {}).get("keys") or ()) > 1


def pick_key(provider: str, env_var: str = "", wanted: str = "") -> ApiKey:
    """The key to use now; its ``secret`` is empty when there is none.

    ``wanted`` is the id or the name of one that comes before the others.
    """
    found = key_list(provider, env_var)
    if len(found.keys) > 1:
        return _first_usable(found, wanted)
    return found.keys[0] if found.keys else ApiKey("")


def stored_key(name: str) -> str:
    """The key saved under ``name``, not one from the environment."""
    return str(stored_keys().get(name) or "")


def backend_api_key(name: str, env_var: str) -> str:
    """Use the same scoped credential for discovery, chat and credential rotation."""
    if has_several(name):
        return pick_key(name, env_var).secret
    if tried := _tried(name):
        return tried
    if _resolver is not None:
        return get_api_key(name) or (get_api_key(env_var) if env_var else "")
    return local_backend_key(name, env_var)


def usable_key(name: str, env_var: str, base_url: str) -> str:
    """The key to use a provider with, empty when it needs one that is not there.

    A server on this computer or in its network needs none, unless the provider
    names the variable that holds it.
    """
    key = backend_api_key(name, env_var)
    if key or env_var or not is_near(interpolate_env_vars(base_url or "")):
        return key
    return NO_KEY


def list_api_keys() -> dict[str, str]:
    """List stored API keys (masked)."""
    keys = stored_keys()
    masked = {}
    for provider, key in keys.items():
        if key and len(key) > 8:
            masked[provider] = f"{key[:4]}...{key[-4:]}"
        elif key:
            masked[provider] = "****"
    return masked
