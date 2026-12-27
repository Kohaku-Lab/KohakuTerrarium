"""API key CRUD — list/save/delete provider keys."""

import os
from typing import Any

from kohakuterrarium.core.config.secrets.home import KEPT
from kohakuterrarium.llm.discovery.cache import invalidate_discovery
from kohakuterrarium.llm.discovery.endpoints import SHARED_NAMES
from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.llm.profiles.api_keys import (
    _keys_path,
    NO_KEY,
    backend_api_key,
    list_api_keys,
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
    get_api_key,
    load_backends,
    save_api_key,
)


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
    by_login = {
        name
        for name, backend in backends.items()
        if backend.backend_type == "grok-subscription"
        or (backend.backend_type == "codex" and not backend.base_url)
    }
    return sorted(set(_provider_credentials(backends)) - by_login)


def keys_place() -> str:
    """The file the keys are saved in; empty when that is the keychain of the system."""
    return "" if secret_store.active() else str(_keys_path())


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
            }
        )
    return rows


def set_key(provider: str, key: str) -> None:
    """Persist an API key, rejecting missing values or unknown providers.

    ``provider`` may also be the name that a saved session gives one of its secrets.
    """
    if not provider or not key:
        raise ValueError("Provider and key are required")
    if provider.startswith(KEPT):
        save_api_key(provider, key)
        return
    check_profiles_readable()
    if provider not in _provider_credentials():
        raise LookupError(f"Provider not found: {provider}")
    with default_stays():
        save_api_key(provider, key)
    invalidate_discovery(provider)


def remove_key(provider: str) -> None:
    """Delete a provider's stored key, rejecting unknown providers."""
    check_profiles_readable()
    if provider not in _provider_credentials():
        raise LookupError(f"Provider not found: {provider}")
    save_api_key(provider, "")
    invalidate_discovery(provider)


def get_existing_key(provider: str) -> str:
    """Return the resolved provider key for masked display workflows."""
    backend = load_backends().get(provider)
    if backend:
        return backend_api_key(provider, backend.api_key_env)
    return get_api_key(provider)
