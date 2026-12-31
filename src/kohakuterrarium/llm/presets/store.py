"""YAML I/O for user-defined presets + migration from the legacy layout.

Read and write provider-scoped presets while accepting legacy flat layouts.
"""

from dataclasses import fields
from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.dialect import validate_api_dialect
from kohakuterrarium.llm.discovery.endpoints import CATALOG_ENDPOINTS
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.presets.changes import REMOVED, is_changes, with_changes
from kohakuterrarium.llm.profiles.backends import (
    editing_profiles,
    load_backends,
    _SCHEMA_VERSION,
)
from kohakuterrarium.llm.profiles.backends import (
    legacy_provider_from_data as _legacy_provider_from_data,
)
from kohakuterrarium.llm.profiles.backends import load_yaml_store as _load_yaml
from kohakuterrarium.llm.profiles.backends import shipped_backends
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset


def preset_from_data(name: str, data: dict[str, Any], provider: str = "") -> LLMPreset:
    """Build a preset, preferring an explicit provider bucket over legacy fields."""
    preset = LLMPreset.from_dict(name, data)
    if provider:
        preset.provider = provider
    if not preset.provider:
        preset.provider = _legacy_provider_from_data(data)
    return preset


def shipped_preset(provider: str, name: str) -> LLMPreset | None:
    """The model ``name`` as KT or a package ships it, whatever the user changed."""
    data = get_all_presets().get((provider, name))
    return None if data is None else preset_from_data(name, data, provider)


# Workers cache host-published presets so synchronous provider construction needs no I/O.
_remote_presets: dict[tuple[str, str], LLMPreset] = {}


def set_remote_preset(provider: str, name: str, preset: LLMPreset) -> None:
    """Cache a host-resolved preset for synchronous worker lookup."""
    _remote_presets[(provider, name)] = preset


def forget_remote_preset(provider: str, name: str) -> None:
    """Drop the host's preset ``name``, of any provider when ``provider`` is empty."""
    for key in [k for k in _remote_presets if k[1] == name]:
        if provider in ("", key[0]):
            del _remote_presets[key]


def remote_presets() -> dict[tuple[str, str], LLMPreset]:
    """The presets that the host of this worker told."""
    return dict(_remote_presets)


def clear_remote_presets() -> None:
    """Invalidate all host-resolved preset entries."""
    _remote_presets.clear()


# On a worker: the default model of its host, empty while it has none.
_remote_default = ""


def set_remote_default(model: str) -> None:
    """Use ``model`` where this machine has chosen no default model itself."""
    global _remote_default
    _remote_default = model


def remote_default() -> str:
    """The default model of the host this machine works for, empty without one."""
    return _remote_default


def _unreadable_entry(location: str) -> None:
    # Read-only callers can still use the other presets. Editing a partial
    # inventory would permanently discard the entry on the next rewrite.
    if editing_profiles():
        raise ConfigError(
            f"Cannot read {location} in llm_profiles.yaml; settings were not saved."
        )


def _presets_from_section(
    stored: Any, section: str
) -> dict[tuple[str, str], LLMPreset]:
    """Read flat entries and nested provider buckets, including mixed layouts."""
    presets: dict[tuple[str, str], LLMPreset] = {}
    if not isinstance(stored, dict):
        _unreadable_entry(section)
        return presets
    for key, entry in stored.items():
        if not isinstance(key, str) or not key or not isinstance(entry, dict):
            _unreadable_entry(f"{section}.{key}")
            continue
        # A string model is a legacy preset. A mapping named "model" can
        # itself be a user preset inside a current-format provider bucket.
        if isinstance(entry.get("model"), str):
            # An inline transport may share a key with a provider bucket.
            # A sibling preset cannot be folded into the flat record.
            if editing_profiles():
                for name, value in entry.items():
                    if name in {
                        "extra_body",
                        "variation_groups",
                        "retry_policy",
                        "context_aliases",
                    }:
                        continue
                    if isinstance(value, dict) and isinstance(value.get("model"), str):
                        _unreadable_entry(f"{section}.{key}.{name}")
            inferred = _legacy_provider_from_data(entry)
            preset = preset_from_data(
                key, entry, inferred if inferred in CATALOG_ENDPOINTS else ""
            )
            if preset.provider:
                presets.setdefault((preset.provider, key), preset)
            else:
                _unreadable_entry(f"{section}.{key}")
            continue
        for name, body in entry.items():
            if isinstance(name, str) and isinstance(body, dict) and is_changes(body):
                # Differences to a model that is not shipped (now) stay in the file.
                shipped = shipped_preset(key, name)
                if shipped is not None:
                    presets[(key, name)] = with_changes(shipped, body)
                continue
            if (
                not isinstance(name, str)
                or not name
                or not isinstance(body, dict)
                or not isinstance(body.get("model"), str)
            ):
                _unreadable_entry(f"{section}.{key}.{name}")
                continue
            presets[(key, name)] = preset_from_data(name, body, key)
    return presets


def _string_mapping(stored: Any) -> dict[str, str]:
    """Keep non-empty string keys whose selector values are non-blank."""
    if not isinstance(stored, dict):
        return {}
    return {
        name: selector
        for name, selector in stored.items()
        if isinstance(name, str)
        and name
        and isinstance(selector, str)
        and selector.strip()
    }


def get_subagent_models() -> dict[str, str]:
    """Return exact sub-agent name to model-selector defaults."""
    return _string_mapping(_load_yaml().get("subagent_models", {}))


def get_child_models() -> dict[str, str]:
    """Return package-ref and global child model defaults."""
    return _string_mapping(_load_yaml().get("child_models", {}))


def get_compact_model() -> str:
    """The saved model for the compactions of every creature, ``""`` for its own."""
    saved = _load_yaml().get("compact_model", "")
    return saved.strip() if isinstance(saved, str) else ""


def get_compact_when_idle() -> int:
    """The tokens from which an idle conversation is compacted, 0 for never."""
    saved = _load_yaml().get("compact_when_idle", 0)
    return saved if type(saved) is int and saved > 0 else 0


def get_picture_settings() -> dict[str, Any]:
    """What is saved about pictures: ``picture_model`` (``""`` for the usual one),
    ``last_pictures`` (None when unset) and ``picture_models``, those a user added, as
    provider -> model id -> format."""
    data = _load_yaml()
    model, last = data.get("picture_model"), data.get("last_pictures")
    own = data.get("picture_models")
    return {
        "picture_model": model.strip() if isinstance(model, str) else "",
        "last_pictures": last if type(last) is int and last >= -1 else None,
        "picture_models": {
            str(provider): {
                str(name): form if isinstance(form, str) else ""
                for name, form in models.items()
            }
            for provider, models in (own if isinstance(own, dict) else {}).items()
            if isinstance(models, dict)
        },
    }


def get_voice_settings() -> dict[str, Any]:
    """What is saved about speech: ``voice_model`` (``""`` for the usual one) and
    ``voice_models``, those a user added, as provider -> model ids."""
    data = _load_yaml()
    model, own = data.get("voice_model"), data.get("voice_models")
    return {
        "voice_model": model.strip() if isinstance(model, str) else "",
        "voice_models": {
            str(provider): [name for name in models if isinstance(name, str)]
            for provider, models in (own if isinstance(own, dict) else {}).items()
            if isinstance(models, list)
        },
    }


def model_settings() -> dict[str, Any]:
    """Which model serves what, and when, as :func:`serialize_user_data` takes it."""
    return {
        "default_model": _load_yaml().get("default_model", ""),
        "subagent_models": get_subagent_models(),
        "child_models": get_child_models(),
        "compact_model": get_compact_model(),
        "compact_when_idle": get_compact_when_idle(),
        "pictures": get_picture_settings(),
        "voice": get_voice_settings(),
    }


def load_presets(*, include_remote: bool = True) -> dict[tuple[str, str], LLMPreset]:
    """Load nested or legacy presets, with worker-local entries overriding host fallbacks."""
    data = _load_yaml()
    presets = _presets_from_section(data.get("profiles", {}), "profiles")
    presets.update(_presets_from_section(data.get("presets", {}), "presets"))
    remote = dict(_remote_presets) if include_remote else {}
    if any(p.api_dialect is not None for p in presets.values()) or any(
        p.api_dialect is not None for p in remote.values()
    ):
        backends = load_backends(include_remote=False)
        _check_preset_dialects(presets, backends)
        remote = {
            key: preset
            for key, preset in remote.items()
            if preset.api_dialect is None
            or _dialect_backend_type(key[0], backends) == "openai"
        }
    return {**remote, **presets} if remote else presets


def _dialect_backend_type(provider: str, backends: dict[str, LLMBackend]) -> str:
    backend = backends.get(provider)
    return (backend.backend_type or "openai") if backend else "openai"


def _check_preset_dialects(
    presets: dict[tuple[str, str], LLMPreset], backends: dict[str, LLMBackend]
) -> None:
    for (provider, _), preset in presets.items():
        validate_api_dialect(
            preset.api_dialect, _dialect_backend_type(provider, backends)
        )


def serialize_user_data(
    presets: dict[tuple[str, str], LLMPreset],
    backends: dict[str, LLMBackend],
    default_model: str = "",
    subagent_models: dict[str, str] | None = None,
    child_models: dict[str, str] | None = None,
    compact_model: str = "",
    compact_when_idle: int = 0,
    pictures: dict[str, Any] | None = None,
    voice: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Serialize user providers and presets in the current nested schema."""
    _check_preset_dialects(presets, backends)
    data: dict[str, Any] = {"version": _SCHEMA_VERSION}
    if default_model:
        data["default_model"] = default_model
    if subagent_models:
        data["subagent_models"] = _string_mapping(subagent_models)
    if child_models:
        data["child_models"] = _string_mapping(child_models)
    if compact_model:
        data["compact_model"] = compact_model
    if compact_when_idle:
        data["compact_when_idle"] = compact_when_idle
    for name, value in (pictures or {}).items():
        if value or value == 0:
            data[name] = value
    data.update({name: value for name, value in (voice or {}).items() if value})
    shipped = shipped_backends()
    user_backends = {
        name: backend.to_dict()
        for name, backend in backends.items()
        if backend != shipped.get(name)
    }
    if user_backends:
        data["backends"] = user_backends
    if presets:
        nested: dict[str, dict[str, Any]] = {}
        for (provider, name), preset in presets.items():
            body = preset.to_stored_dict()
            body.pop("provider", None)
            nested.setdefault(provider, {})[name] = body
        data["presets"] = nested
    _keep_unknown(data, _load_yaml())
    return data


_SECTIONS = {
    "version",
    "default_model",
    "subagent_models",
    "child_models",
    "compact_model",
    "compact_when_idle",
    "picture_model",
    "last_pictures",
    "picture_models",
    "voice_model",
    "voice_models",
    "backends",
    "providers",
    "presets",
    "profiles",
}
_BACKEND_KEYS = {field.name for field in fields(LLMBackend)} - {"name"} | {"provider"}
_PRESET_KEYS = {field.name for field in fields(LLMPreset)} - {"name", "folded_from"}
_PRESET_KEYS |= {"backend", REMOVED}
_PRESET_DEFAULTS = {
    field.name: field.default
    for field in fields(LLMPreset)
    if field.name in ("max_context", "max_output")
}


def _keep_unknown(data: dict[str, Any], written: dict[str, Any]) -> None:
    """Take over what ``written`` holds beside the settings KT knows.

    A default that KT filled in for an entry of ``written`` is not added to it.
    Differences to a model that is not shipped now stay as well.
    """
    _keep_waiting_changes(data, written.get("presets"))
    data.update({k: v for k, v in written.items() if k not in _SECTIONS})
    backends = written.get("backends") or written.get("providers")
    _keep_fields(data.get("backends"), backends, _BACKEND_KEYS)
    nested = data.get("presets", {})
    for section in ("profiles", "presets"):
        buckets = written.get(section)
        for key, bucket in (buckets if isinstance(buckets, dict) else {}).items():
            if not isinstance(bucket, dict):
                continue
            if not isinstance(bucket.get("model"), str):
                _keep_fields(nested.get(key), bucket, _PRESET_KEYS)
                continue
            for mine in nested.values():
                if mine.get(key, {}).get("model") == bucket["model"]:
                    _keep_fields(mine, {key: bucket}, _PRESET_KEYS | _BACKEND_KEYS)


def _keep_waiting_changes(data: dict[str, Any], written: Any) -> None:
    for provider, bucket in (written if isinstance(written, dict) else {}).items():
        for name, body in (bucket if isinstance(bucket, dict) else {}).items():
            if not isinstance(body, dict) or not is_changes(body):
                continue
            if (provider, name) not in get_all_presets():
                kept = data.setdefault("presets", {}).setdefault(provider, {})
                kept.setdefault(name, body)


def _keep_fields(entries: Any, written: Any, known: set[str]) -> None:
    if not isinstance(entries, dict) or not isinstance(written, dict):
        return
    for name, entry in entries.items():
        old = written.get(name)
        if not isinstance(old, dict):
            continue
        entry.update({k: v for k, v in old.items() if k not in known})
        for key, default in {"provider_name": name, **_PRESET_DEFAULTS}.items():
            if key not in old and entry.get(key) == default:
                del entry[key]
