"""API key CRUD — list/save/delete provider keys."""

import os
from collections.abc import Sequence
from typing import Any

from kohakuterrarium.core.config.secrets.home import KEPT
from kohakuterrarium.llm.discovery.cache import invalidate_discovery
from kohakuterrarium.llm.discovery.endpoints import SHARED_NAMES
from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.llm.profiles.api_keys import (
    ENVIRONMENT,
    NO_KEY,
    ApiKey,
    backend_api_key,
    key_list,
    list_api_keys,
    local_key_list,
)
from kohakuterrarium.llm.profiles.backend_registry import package_backend
from kohakuterrarium.llm.profiles.backends import (
    check_profiles_readable,
    is_builtin_backend,
)
from kohakuterrarium.llm.profiles.resolve import (
    PROVIDER_KEY_MAP,
    _is_available,
    default_stays,
    load_backends,
    save_api_key,
)
from kohakuterrarium.studio.identity.own_sign_in import NoKeyTakenError, own_sign_in
from kohakuterrarium.utils.deferred import deferred, deferred_module

_editing = deferred_module("kohakuterrarium.llm.keys.editing")
_state_of = deferred("kohakuterrarium.llm.keys.states:state_of")
_note_works = deferred("kohakuterrarium.llm.keys.states:note_works")
_first_usable = deferred("kohakuterrarium.llm.keys.choosing:first_usable")


def _manages_own_credentials(backend_type: str) -> bool:
    """True for a package backend that declares ``credentials: external|none``."""
    descriptor = package_backend(backend_type)
    return descriptor is not None and descriptor.manages_own_credentials


def _provider_credentials(
    backends: dict[str, Any] | None = None,
) -> dict[str, tuple[str, str]]:
    """Return provider -> (backend type, env var), including tool-only keys."""
    resolved_backends = load_backends() if backends is None else backends
    credentials = {
        name: (backend.backend_type, backend.api_key_env or "")
        for name, backend in resolved_backends.items()
        if not _manages_own_credentials(backend.backend_type)
    }
    for name, env_var in PROVIDER_KEY_MAP.items():
        credentials.setdefault(name, ("credential", env_var))
    return credentials


def key_provider_names() -> list[str]:
    """Return the providers that are used with an API key."""
    backends = load_backends()
    names = _provider_credentials(backends)
    return sorted(name for name in names if not own_sign_in(backends.get(name)))


def check_takes_key(provider: str) -> None:
    """Raise :class:`NoKeyTakenError`, which says how to sign in, for a provider that is
    used without an API key."""
    if way := own_sign_in(load_backends().get(provider)):
        raise NoKeyTakenError(way)


def keys_place() -> str:
    """The file the keys are saved in; empty when that is the keychain of the system."""
    return "" if secret_store.active() else str(secret_store.keys_path())


def masked_key(secret: str) -> str:
    """The ends of a key, as a page may show them."""
    return f"{secret[:4]}...{secret[-4:]}" if len(secret) > 8 else "****"


def _keys_rows(provider: str, env_var: str) -> dict[str, Any]:
    """The ``keys`` of a provider in their order, and whether KT may ``rotate`` them.

    Each has its ``id``, ``name``, ``masked`` text, ``source``, ``state`` and whether it
    is the one ``used`` now.
    """
    found = local_key_list(provider, env_var)
    keys = [key for key in found.keys if key.secret != NO_KEY]
    used = _first_usable(found) if keys else None
    rows = []
    for key in keys:
        state = _state_of(provider, key)
        rows.append(
            {
                "id": key.id,
                "name": key.name,
                "masked": masked_key(key.secret),
                "source": "env" if key.id == ENVIRONMENT else "stored",
                "used": key is used,
                "state": state.to_dict() if state is not None else None,
            }
        )
    return {"keys": rows, "rotate": found.rotate}


def list_keys_payload() -> list[dict[str, Any]]:
    """Return the HTTP-facing API-key status for each configured provider."""
    masked = list_api_keys()
    entries: list[dict[str, Any]] = []
    backends = load_backends()
    for name, (backend_type, env_var) in _provider_credentials(backends).items():
        has_key = backend_api_key(name, env_var) not in ("", NO_KEY)
        entries.append(
            {
                "provider": name,
                "backend_type": backend_type,
                "env_var": env_var,
                "has_key": has_key,
                "masked_key": masked.get(name, "") if has_key else "",
                **_keys_rows(name, env_var),
                "available": _is_available(name) if name in backends else has_key,
                "built_in": (
                    is_builtin_backend(backends[name])
                    if name in SHARED_NAMES and name in backends
                    else name in {"codex", *PROVIDER_KEY_MAP}
                ),
            }
        )
    return entries


def list_keys_for_cli() -> list[dict[str, Any]]:
    """Return masked keys and environment resolution for the CLI listing."""
    masked = list_api_keys()
    rows: list[dict[str, Any]] = []
    for provider, (_, env_var) in sorted(_provider_credentials().items()):
        value = masked.get(provider, "")
        if value:
            source = "stored"
        elif env_var and os.environ.get(env_var):
            source = "env"
        else:
            source = "missing"
        shown = value or ("(from env)" if source == "env" else "")
        rows.append(
            {
                "provider": provider,
                "env_var": env_var,
                "source": source,
                "shown": shown,
                "keys": _keys_rows(provider, env_var),
            }
        )
    return rows


def _env_var_of(provider: str) -> str:
    """The variable that may hold a key of ``provider``. Raises ``LookupError``."""
    known = _provider_credentials()
    if provider not in known:
        raise LookupError(f"Provider not found: {provider}")
    return known[provider][1]


def add_key(provider: str, key: str, name: str) -> str:
    """Put a key behind those that a provider has; its id.

    Raises:
        ValueError: ``key`` is empty, or the provider takes none.
        LookupError: there is no such provider.
    """
    if not key:
        raise ValueError("Provider and key are required")
    check_profiles_readable()
    check_takes_key(provider)
    env_var = _env_var_of(provider)
    with default_stays():
        key_id = _editing.add(provider, key, name.strip(), env_var)
    invalidate_discovery(provider)
    return key_id


def change_keys(
    provider: str,
    *,
    key_id: str = "",
    key: str = "",
    name: str | None = None,
    order: Sequence[str] | None = None,
    rotate: bool | None = None,
) -> None:
    """Change what is given: the text or the name of the key ``key_id``, the order of all
    keys by their ids, and whether KT goes on with the next one.

    Raises:
        ValueError: the key is a variable of the environment, or the provider takes none.
        LookupError: there is no such provider or key.
    """
    check_profiles_readable()
    if key:
        check_takes_key(provider)
    env_var = _env_var_of(provider)
    if key:
        _editing.replace_secret(provider, key_id, key, env_var)
    if name is not None:
        _editing.rename(provider, key_id, name.strip(), env_var)
    if order is not None:
        _editing.put_in_order(provider, order, env_var)
    if rotate is not None:
        _editing.set_rotate(provider, rotate, env_var)
    invalidate_discovery(provider)


def key_of_id(provider: str, key_id: str) -> ApiKey:
    """One key of a provider on this computer. Raises ``LookupError`` without it."""
    for key in local_key_list(provider, _env_var_of(provider)).keys:
        if key.id == key_id:
            return key
    raise LookupError(f"{provider} has no such key: {key_id}")


def key_works(provider: str, key: ApiKey) -> None:
    """A try of ``key`` went well: nothing is held against it any more."""
    _note_works(provider, key)


def several_to_lend(provider: str) -> dict[str, Any]:
    """What a worker gets for a provider with several keys: the ``key`` to use now, all
    ``keys`` with what is known of them, and the switch. Empty for a single key."""
    backend = load_backends().get(provider)
    env_var = backend.api_key_env if backend else PROVIDER_KEY_MAP.get(provider, "")
    found = key_list(provider, env_var)
    if len(found.keys) < 2:
        return {}
    rows = []
    for key in found.keys:
        state = _state_of(provider, key)
        row = {"id": key.id, "name": key.name, "key": key.secret}
        rows.append(row | {"state": state.to_dict() if state else None})
    return {"key": _first_usable(found).secret, "keys": rows, "rotate": found.rotate}


def set_key(provider: str, key: str) -> None:
    """Persist an API key, rejecting missing values, unknown providers and those that are
    signed in to elsewhere.

    ``provider`` may also be the name that a saved session gives one of its secrets.
    """
    if not provider or not key:
        raise ValueError("Provider and key are required")
    if provider.startswith(KEPT):
        save_api_key(provider, key)
        return
    check_profiles_readable()
    check_takes_key(provider)
    if provider not in _provider_credentials():
        raise LookupError(f"Provider not found: {provider}")
    with default_stays():
        save_api_key(provider, key)
    invalidate_discovery(provider)


def remove_key(provider: str, key_id: str = "") -> None:
    """Delete one key of a provider: ``key_id``, else the first stored one.

    Raises ``LookupError`` for a provider or a key that is not there.
    """
    check_profiles_readable()
    env_var = _env_var_of(provider)
    if key_id:
        _editing.remove(provider, key_id, env_var)
    else:
        save_api_key(provider, "")
    invalidate_discovery(provider)


def get_existing_key(provider: str) -> str:
    """The first key of a provider, for who shows it before it is replaced."""
    backend = load_backends().get(provider)
    env_var = backend.api_key_env if backend else PROVIDER_KEY_MAP.get(provider, "")
    keys = key_list(provider, env_var).keys
    return keys[0].secret if keys else ""
