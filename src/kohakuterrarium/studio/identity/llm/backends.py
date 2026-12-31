"""LLM backend (provider) CRUD — list/save/delete provider definitions.

Wraps :mod:`kohakuterrarium.llm.profiles.resolve` with plain records consumed by CLI
and HTTP adapters. The lower-level ``llm`` package remains the persistence owner;
this module validates and orchestrates Studio operations.
"""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.dialect import configured_api_dialect
from kohakuterrarium.llm.discovery.cache import invalidate_discovery
from kohakuterrarium.llm.discovery.discovery import supports_discovery
from kohakuterrarium.llm.profiles.api_keys import (
    NO_KEY,
    PROVIDER_KEY_MAP,
    backend_api_key,
)
from kohakuterrarium.llm.profiles.backend_registry import (
    BUILTIN_BACKEND_TYPES,
    exclusive_to,
    model_fields,
    package_backend,
    package_backends,
    provider_title,
)
from kohakuterrarium.llm.profiles.backends import (
    effective_native_tools,
    is_builtin_backend,
    package_provider_records,
)
from kohakuterrarium.llm.profiles.companies import site_at, title_at
from kohakuterrarium.llm.profiles.outage import outage_policy
from kohakuterrarium.llm.profiles.removal import DeletedProvider, delete_backend
from kohakuterrarium.llm.profiles.resolve import (
    LLMBackend,
    _is_available,
    load_backends,
    save_backend,
)
from kohakuterrarium.packages.installed.newer import newer_packages
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.studio.identity.glm.subscription import is_coding_plan
from kohakuterrarium.studio.identity.llm import _Unset
from kohakuterrarium.studio.identity.llm.uses import uses_elsewhere
from kohakuterrarium.utils.config_dir import saved_sessions_dir


def list_backend_types() -> list[dict[str, Any]]:
    """Return every selectable backend type, built-in first, then package ones."""
    rows = [
        {
            "name": name,
            "display_name": name,
            "description": "",
            "source": "builtin",
            "package": "",
            "credentials": "api_key",
            "creature_class": "",
            "exclusive_models": False,
            "locked_creature": False,
            "exclusive_to": None,
        }
        for name in sorted(BUILTIN_BACKEND_TYPES)
    ]
    for name, descriptor in sorted(package_backends().items()):
        rows.append(
            {
                "name": name,
                "display_name": descriptor.display_name or name,
                "description": descriptor.description,
                "source": "package",
                "package": descriptor.package,
                "credentials": descriptor.credentials,
                "creature_class": descriptor.creature_class,
                "exclusive_models": descriptor.exclusive_models,
                "locked_creature": descriptor.locked_creature,
                "exclusive_to": descriptor.exclusive_to,
            }
        )
    return rows


def _behind(backend_types: set[str]) -> dict[str, dict[str, Any]]:
    """Of the packages that provide ``backend_types`` those that are behind: the version
    ``installed``, the newer ``version``, and whether it is ``linked``."""
    providing = {
        descriptor.package
        for descriptor in map(package_backend, backend_types)
        if descriptor is not None
    }
    packages = (
        [p for p in list_packages() if p["name"] in providing] if providing else []
    )
    newer = newer_packages(packages)
    return {
        package["name"]: {
            "installed": str(package["version"]),
            "version": newer[package["name"]].version,
            "linked": not newer[package["name"]].command,
        }
        for package in packages
        if package["name"] in newer
    }


def list_backends() -> list[dict[str, Any]]:
    """Return built-in and user-configured backends as Studio records.

    ``newer`` is what :func:`_behind` says of the package a backend comes from.
    """
    rows = []
    package_records = package_provider_records()
    backends = load_backends()
    behind = _behind({backend.backend_type for backend in backends.values()})
    for name, backend in backends.items():
        descriptor = package_backend(backend.backend_type)
        if backend == package_records.get(name):
            source = "package"
        elif is_builtin_backend(backend):
            source = "builtin"
        else:
            source = "user"
        rows.append(
            {
                "name": name,
                "title": provider_title(name) or title_at(name, backend.base_url),
                "site": site_at(name, backend.base_url),
                "backend_type": backend.backend_type,
                "base_url": backend.base_url or "",
                "api_dialect": backend.api_dialect,
                "effective_api_dialect": configured_api_dialect(
                    backend.backend_type, backend.api_dialect, backend.base_url
                ),
                "api_key_env": backend.api_key_env or "",
                "provider_name": backend.provider_name or "",
                "provider_native_tools": effective_native_tools(backend),
                "parallel": backend.parallel,
                "outage": outage_policy(name).to_dict(),
                "model_discovery": supports_discovery(backend),
                # Whether what is left of the subscription can be asked.
                "plan_windows": bool(
                    descriptor.plan_windows if descriptor else is_coding_plan(backend)
                ),
                "model_fields": list(model_fields(backend.backend_type)),
                "built_in": source == "builtin",
                "source": source,
                "package": descriptor.package if descriptor else "",
                "newer": behind.get(descriptor.package) if descriptor else None,
                "credentials": descriptor.credentials if descriptor else "api_key",
                "exclusive_to": exclusive_to(backend.backend_type),
                "has_token": backend_api_key(name, backend.api_key_env)
                not in ("", NO_KEY),
                "available": _is_available(name, backends),
            }
        )
    return rows


def get_backend(name: str) -> LLMBackend | None:
    return load_backends().get(name)


def save_backend_record(
    name: str,
    backend_type: str,
    base_url: str = "",
    api_key_env: str | None = None,
    provider_name: str = "",
    provider_native_tools: list[str] | None = None,
    *,
    api_dialect: str | None | _Unset = _Unset.VALUE,
    parallel: bool | None = None,
) -> LLMBackend:
    """Save a backend, retaining an omitted dialect only for OpenAI.

    An omitted ``parallel`` keeps what is saved, and so does an omitted
    ``api_key_env`` as long as the backend type stays.
    """
    if not name or not backend_type:
        raise ValueError("Name and backend type are required")
    if backend_type not in BUILTIN_BACKEND_TYPES and not package_backend(backend_type):
        raise ValueError(f"Unsupported backend type: {backend_type}")
    if api_key_env is None:
        saved = get_backend(name)
        same = saved is not None and saved.backend_type == backend_type
        api_key_env = saved.api_key_env if same else ""
    backend = LLMBackend(
        name=name,
        backend_type=backend_type,
        base_url=base_url or "",
        api_key_env=api_key_env,
        provider_name=provider_name or "",
        provider_native_tools=list(provider_native_tools or []),
        api_dialect=None if api_dialect is _Unset.VALUE else api_dialect,
        parallel=parallel,
    )
    save_backend(backend, preserve_api_dialect=api_dialect is _Unset.VALUE)
    invalidate_discovery(name)
    return backend


def remove_backend(
    name: str, presets: bool = False, *, session_dirs: Iterable[Path] | None = None
) -> DeletedProvider | None:
    """Delete a user's backend, with its presets when asked; ``None`` if unknown.

    ``session_dirs`` are the session folders of the accounts whose Gems are
    looked at; without them it is the one of this configuration.
    """
    uses = uses_elsewhere(session_dirs or [saved_sessions_dir()])
    deleted = delete_backend(name, presets=presets, uses=uses)
    invalidate_discovery(name)
    return deleted


def is_provider_known(name: str) -> bool:
    """Return whether a provider has a backend or known API-key mapping."""
    return name in load_backends() or name in PROVIDER_KEY_MAP
