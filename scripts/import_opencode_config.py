#!/usr/bin/env python3
"""Import OpenCode providers and models into KohakuTerrarium LLM profiles.

Usage:
    python scripts/import_opencode_config.py OPENCODE_JSON LLM_PROFILES_YAML
    python scripts/import_opencode_config.py OPENCODE_JSON LLM_PROFILES_YAML --dry-run
    python scripts/import_opencode_config.py OPENCODE_JSON LLM_PROFILES_YAML --update-existing

By default, skip model IDs already present on the target backend before import.
For new models, import all distinct aliases. With --update-existing, match presets
by backend and normalized name, add missing names, and reject model ID changes.
Literal API keys are not copied; use ``kt config key set <provider>`` for those.
"""

import argparse
import json
import os
import re
import sys
import tempfile
from collections.abc import Hashable
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from kohakuterrarium.llm.profiles.api_keys import list_api_keys
from kohakuterrarium.llm.profiles.backends import load_backends, profile_transaction

OPENAI_COMPATIBLE = "@ai-sdk/openai-compatible"
OPENAI = "@ai-sdk/openai"
ANTHROPIC = "@ai-sdk/anthropic"
GOOGLE = "@ai-sdk/google"

BACKEND_TYPES = {
    OPENAI_COMPATIBLE: "openai",
    OPENAI: "codex",
    ANTHROPIC: "anthropic",
    GOOGLE: "openai",
}

OPTION_PATHS = {
    OPENAI_COMPATIBLE: {
        "reasoningEffort": "extra_body.reasoning_effort",
        "reasoningSummary": "extra_body.reasoning_summary",
        "serviceTier": "extra_body.service_tier",
        "thinking": "extra_body.thinking",
    },
    OPENAI: {
        "include": "extra_body.include",
        "reasoningEffort": "reasoning_effort",
        "reasoningSummary": "extra_body.reasoning.summary",
        "serviceTier": "service_tier",
        "textVerbosity": "extra_body.text.verbosity",
    },
    ANTHROPIC: {
        "effort": "extra_body.output_config.effort",
        "serviceTier": "service_tier",
        "thinking": "extra_body.thinking",
    },
    GOOGLE: {
        "serviceTier": "extra_body.service_tier",
        "thinkingConfig": "extra_body.extra_body.google.thinking_config",
    },
}

REASONING_OPTIONS = {
    "effort",
    "reasoningEffort",
    "reasoningSummary",
    "thinking",
    "thinkingConfig",
}
STRING_OPTIONS = {
    "effort",
    "reasoningEffort",
    "reasoningSummary",
    "serviceTier",
    "textVerbosity",
}
MANAGED_VARIATION_GROUPS = {"reasoning", "variant"}
VARIATION_ROOTS = {
    "extra_body",
    "max_context",
    "max_output",
    "reasoning_effort",
    "retry_policy",
    "service_tier",
    "temperature",
}
REASONING_BODY_KEYS = {
    "output_config",
    "reasoning",
    "reasoning_effort",
    "reasoning_summary",
    "thinking",
}
SENSITIVE_KEYS = {
    "accesstoken",
    "cookie",
    "setcookie",
    "apikey",
    "authorization",
    "authtoken",
    "clientsecret",
    "password",
    "refreshtoken",
    "secret",
    "xapikey",
}

ENV_REFERENCE = re.compile(r"(?:\{env:\s*|\$\{)([A-Za-z_][A-Za-z0-9_]*)\s*\}")
CAMEL_BOUNDARY = re.compile(r"(?<!^)(?=[A-Z])")


class UniqueKeyLoader(yaml.SafeLoader):
    """Reject duplicate YAML mapping keys before an edit can discard data."""

    def compose_mapping_node(self, anchor):
        node = super().compose_mapping_node(anchor)
        seen = set()
        merge_key = object()
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode):
                continue
            if key.tag == "tag:yaml.org,2002:merge":
                name = merge_key
            elif key.tag == "tag:yaml.org,2002:value":
                name = key.value
            else:
                name = self.construct_object(key)
                if not isinstance(name, Hashable):
                    continue
            if name in seen:
                raise ValueError(
                    f"Duplicate YAML key on line {key.start_mark.line + 1}"
                )
            seen.add(name)
        return node


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}")
        result[key] = value
    return result


def _read_source(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        data = json.load(stream, object_pairs_hook=_object)
    return _mapping(data, "OpenCode config")


def _read_destination(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as stream:
        data = yaml.load(stream, Loader=UniqueKeyLoader)
    return _mapping(data, str(path))


def _mapping(value: Any, location: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{location} must be an object")
    return value


def _environment_name(value: str) -> str:
    match = ENV_REFERENCE.fullmatch(value)
    return match.group(1) if match else ""


def _environment_references(value: str) -> str:
    return ENV_REFERENCE.sub(lambda match: "${" + match.group(1) + "}", value)


def _base_url(npm: str, value: Any, provider: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Provider {provider!r} needs a non-empty options.baseURL")
    text = value.strip()
    if "?" in text or "#" in text:
        raise ValueError(
            f"Provider {provider!r} baseURL must not contain a query or fragment"
        )
    try:
        parsed = urlsplit(text)
        hostname = parsed.hostname
        try:
            parsed.port
        except ValueError:
            authority = parsed.netloc.rsplit("@", 1)[-1]
            templated_port = any(
                match.end() == len(authority)
                and authority[: match.start()].endswith(":")
                for match in ENV_REFERENCE.finditer(authority)
            )
            if not templated_port:
                raise
    except ValueError:
        raise ValueError(f"Provider {provider!r} has an invalid baseURL") from None
    if parsed.username is not None or parsed.password is not None:
        raise ValueError(f"Provider {provider!r} baseURL must not contain credentials")
    if not ENV_REFERENCE.fullmatch(text) and (
        parsed.scheme not in {"http", "https"} or not hostname
    ):
        raise ValueError(f"Provider {provider!r} baseURL must be an absolute HTTP URL")
    url = _environment_references(text).rstrip("/")
    if npm == ANTHROPIC and url.endswith("/v1"):
        url = url[:-3]
    if npm == GOOGLE and not url.endswith("/openai"):
        url += "/openai"
    return url


def _backend(
    provider: str,
    source: dict[str, Any],
    existing: dict[str, Any],
    warnings: list[str],
    effective: dict[str, Any] | None = None,
) -> dict[str, Any]:
    npm = source.get("npm")
    if npm not in BACKEND_TYPES:
        supported = ", ".join(sorted(BACKEND_TYPES))
        raise ValueError(
            f"Provider {provider!r} uses unsupported npm {npm!r}; expected {supported}"
        )
    options = _mapping(source.get("options"), f"provider {provider!r} options")
    base_url = _base_url(npm, options.get("baseURL"), provider)
    backend_type = BACKEND_TYPES[npm]
    if effective is None and existing:
        effective = existing
    if effective is not None:
        effective_url = effective.get("base_url", "")
        effective_type = effective.get("backend_type") or effective.get(
            "provider", "openai"
        )
        if effective_url.rstrip("/") != base_url.rstrip("/"):
            raise ValueError(
                f"Provider {provider!r} endpoint change refused; "
                "remove or rename the existing backend before importing it"
            )
        if effective_type == "codex-oauth":
            effective_type = "codex"
        if effective_type != backend_type:
            raise ValueError(
                f"Provider {provider!r} transport change refused; "
                "remove or rename the existing backend before importing it"
            )
    provider_name = (
        source.get("name")
        or existing.get("provider_name")
        or (effective or {}).get("provider_name")
        or provider
    )
    if not isinstance(provider_name, str) or not provider_name.strip():
        raise ValueError(f"Provider {provider!r} name must be a non-empty string")
    backend = deepcopy(existing)
    backend.update(
        {
            "backend_type": backend_type,
            "base_url": base_url,
            "provider_name": provider_name,
        }
    )
    dialect = existing.get("api_dialect") or (effective or {}).get("api_dialect")
    if dialect is not None:
        if backend_type != "openai":
            raise ValueError(
                f"Backend {provider!r} api_dialect requires the openai transport"
            )
        if dialect not in {"generic", "gemini", "anthropic", "opencode-go"}:
            raise ValueError(f"Backend {provider!r} has an invalid api_dialect")
        backend["api_dialect"] = dialect
    else:
        backend.pop("api_dialect", None)

    api_key = options.get("apiKey", "")
    if not isinstance(api_key, str):
        raise ValueError(f"Provider {provider!r} options.apiKey must be a string")
    key_env = _environment_name(api_key)
    existing_key_env = existing.get("api_key_env") or (effective or {}).get(
        "api_key_env", ""
    )
    if not isinstance(existing_key_env, str):
        raise ValueError(f"Backend {provider!r} api_key_env must be a string")
    if key_env:
        backend["api_key_env"] = key_env
    elif existing_key_env:
        backend["api_key_env"] = existing_key_env
    if api_key and not key_env:
        warnings.append(
            f"{provider}: literal apiKey was not imported; "
            f"run 'kt config key set {provider}' to configure it"
        )
    tools = existing.get("provider_native_tools")
    if tools is None:
        tools = (effective or {}).get("provider_native_tools")
    if tools is not None:
        if not isinstance(tools, list) or not all(
            isinstance(tool, str) for tool in tools
        ):
            raise ValueError(
                f"Backend {provider!r} provider_native_tools must be strings"
            )
        if (
            tools
            or "provider_native_tools" in existing
            or (backend_type == "codex" and backend["provider_name"] == "codex")
        ):
            backend["provider_native_tools"] = deepcopy(tools)

    ignored = sorted(set(options) - {"apiKey", "baseURL"})
    if ignored:
        warnings.append(
            f"{provider}: unsupported provider options not imported: {', '.join(ignored)}"
        )
    return backend


def _sensitive_key(key: str) -> bool:
    normalized = re.sub(r"[-_]", "", key).lower()
    return (
        normalized in SENSITIVE_KEYS
        or normalized == "key"
        or normalized.endswith(("apikey", "authorization", "token"))
    )


def _reject_secret_keys(value: Any, location: str) -> None:
    if isinstance(value, list):
        for item in value:
            _reject_secret_keys(item, location)
        return
    if not isinstance(value, dict):
        return
    for key, item in value.items():
        if _sensitive_key(key):
            raise ValueError(f"{location} contains credential field {key!r}")
        _reject_secret_keys(item, location)


def _snake_keys(value: Any) -> Any:
    if isinstance(value, list):
        return [_snake_keys(item) for item in value]
    if not isinstance(value, dict):
        return deepcopy(value)
    converted = {}
    for key, item in value.items():
        snake_key = CAMEL_BOUNDARY.sub("_", key).lower()
        if snake_key in converted:
            raise ValueError(f"Duplicate option key after conversion: {snake_key!r}")
        converted[snake_key] = _snake_keys(item)
    return converted


def _google_thinking(value: Any) -> Any:
    converted = _snake_keys(value)
    if isinstance(converted, dict) and isinstance(converted.get("thinking_level"), str):
        converted["thinking_level"] = converted["thinking_level"].upper()
    return converted


def _set_path(target: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    current = target
    for part in parts[:-1]:
        child = current.get(part)
        if child is None:
            child = {}
            current[part] = child
        if not isinstance(child, dict):
            raise ValueError(f"Cannot set {path!r}: {part!r} is not an object")
        current = child
    current[parts[-1]] = deepcopy(value)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def _model_fields(npm: str, options: dict[str, Any], location: str) -> dict[str, Any]:
    _reject_secret_keys(options, location)
    if "extra_body" in options and "extraBody" in options:
        raise ValueError(f"{location}: use only one of extra_body and extraBody")
    fields: dict[str, Any] = {}
    raw_body = options.get("extra_body", options.get("extraBody", {}))
    raw_body = _mapping(raw_body, f"{location} extra_body")
    fields["extra_body"] = deepcopy(raw_body)
    paths = OPTION_PATHS[npm]
    unknown = sorted(
        set(options) - set(paths) - {"extra_body", "extraBody", "temperature"}
    )
    if unknown:
        raise ValueError(f"{location}: unsupported model options: {', '.join(unknown)}")

    for key, path in paths.items():
        if key not in options:
            continue
        value = options[key]
        if key in STRING_OPTIONS and not isinstance(value, str):
            raise ValueError(f"{location}: {key} must be a string")
        if key in {"thinking", "thinkingConfig"} and not isinstance(value, dict):
            raise ValueError(f"{location}: {key} must be an object")
        if key == "include" and (
            not isinstance(value, list)
            or not all(isinstance(item, str) for item in value)
        ):
            raise ValueError(f"{location}: include must be a list of strings")
        if key == "thinking":
            value = _snake_keys(value)
        elif key == "thinkingConfig":
            value = _google_thinking(value)
        _set_path(fields, path, value)
    if "temperature" in options:
        value = options["temperature"]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{location}: temperature must be a number")
        fields["temperature"] = value
    if not fields["extra_body"]:
        del fields["extra_body"]
    return fields


def _json_equal(left: Any, right: Any) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            _json_equal(left[key], right[key]) for key in left
        )
    if isinstance(left, list):
        return len(left) == len(right) and all(
            _json_equal(a, b) for a, b in zip(left, right)
        )
    return left == right


def _added_value_patch(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict) or not value:
        return {path: deepcopy(value)}
    if any(not isinstance(key, str) or not key or "." in key for key in value):
        return {path: deepcopy(value)}
    patch = {}
    for key in sorted(value):
        patch.update(_added_value_patch(value[key], f"{path}.{key}"))
    return patch


def _diff_value(base: Any, variant: Any, path: str) -> dict[str, Any]:
    if _json_equal(base, variant):
        return {}
    if isinstance(base, dict) and isinstance(variant, dict):
        keys = set(base) | set(variant)
        if any(
            not isinstance(key, str) or not key or "." in key for key in keys
        ) or any(key not in variant for key in base):
            return {path: deepcopy(variant)}
        patch = {}
        for key in sorted(keys):
            child = f"{path}.{key}"
            if key not in base:
                patch.update(_added_value_patch(variant[key], child))
            else:
                patch.update(_diff_value(base[key], variant[key], child))
        return patch
    return {path: deepcopy(variant)}


def _variation_patch(
    base: dict[str, Any], variant: dict[str, Any], location: str
) -> dict[str, Any]:
    patch = {}
    for key in sorted(set(base) | set(variant)):
        if key not in variant:
            raise ValueError(f"{location}: variants cannot remove {key!r}")
        if key not in base:
            patch.update(_added_value_patch(variant[key], key))
        else:
            patch.update(_diff_value(base[key], variant[key], key))
    for path in patch:
        if path.split(".", 1)[0] not in VARIATION_ROOTS:
            raise ValueError(f"{location}: unsupported variation path {path!r}")
    return patch


def _reasoning_option(key: str, value: Any) -> bool:
    if key in REASONING_OPTIONS:
        return True
    return (
        key in {"extra_body", "extraBody"}
        and isinstance(value, dict)
        and bool(value)
        and set(value) <= REASONING_BODY_KEYS
    )


def _variation_group(
    base_options: dict[str, Any], variant_options: list[dict[str, Any]]
) -> str:
    options = variant_options or [base_options]
    items = [(key, value) for option in options for key, value in option.items()]
    return (
        "reasoning"
        if items and all(_reasoning_option(key, value) for key, value in items)
        else "variant"
    )


def _converted_option_value(fields: dict[str, Any], path: str) -> Any:
    value: Any = fields
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            raise ValueError(f"Missing converted reasoning option {path!r}")
        value = value[part]
    return value


def _declared_leaves(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {path: deepcopy(value)}
    leaves = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key or "." in key:
            continue
        leaves.update(_declared_leaves(item, f"{path}.{key}"))
    return leaves


def _reasoning_body_path(path: str) -> bool:
    if path in {
        "extra_body.reasoning",
        "extra_body.reasoning_effort",
        "extra_body.reasoning_summary",
        "extra_body.thinking",
        "extra_body.output_config.effort",
    }:
        return True
    return path.startswith(
        (
            "extra_body.reasoning.",
            "extra_body.thinking.",
            "extra_body.extra_body.google.thinking_config.",
        )
    )


def _include_reasoning_options(
    npm: str,
    options: dict[str, Any],
    declared: dict[str, Any],
    patch: dict[str, Any],
) -> None:
    leaves = {}
    for key in options:
        if key in REASONING_OPTIONS:
            path = OPTION_PATHS[npm][key]
            value = _converted_option_value(declared, path)
            leaves.update(_declared_leaves(value, path))
        elif key in {"extra_body", "extraBody"}:
            body = declared.get("extra_body", {})
            for path, value in _declared_leaves(body, "extra_body").items():
                if _reasoning_body_path(path):
                    leaves[path] = value
    for path, value in leaves.items():
        if not any(_paths_overlap(path, existing) for existing in patch):
            patch[path] = value


def _variations(
    npm: str,
    model: dict[str, Any],
    base_options: dict[str, Any],
    base_fields: dict[str, Any],
    location: str,
) -> dict[str, Any]:
    variants = _mapping(model.get("variants"), f"{location} variants")
    patches = {}
    variant_options = []
    for name, raw_variant in variants.items():
        if not name:
            raise ValueError(f"{location} has an empty variant name")
        if name.strip() != name or any(char in name for char in ",="):
            raise ValueError(f"{location} variant name {name!r} is not selectable")
        variant = _mapping(raw_variant, f"{location} variant {name!r}")
        if variant.get("disabled") is True:
            continue
        options = {key: value for key, value in variant.items() if key != "disabled"}
        variant_fields = _model_fields(npm, options, f"{location} variant {name!r}")
        converted = _deep_merge(base_fields, variant_fields)
        patch = _variation_patch(base_fields, converted, f"{location} variant {name!r}")
        _include_reasoning_options(npm, options, variant_fields, patch)
        reconstructed = deepcopy(base_fields)
        for path, value in patch.items():
            _set_path(reconstructed, path, value)
        if not _json_equal(reconstructed, converted):
            raise ValueError(
                f"{location} variant {name!r} cannot be represented safely"
            )
        patches[name] = patch
        variant_options.append(options)
    if not patches:
        return {}
    return {_variation_group(base_options, variant_options): patches}


def _preset_name(name: str) -> str:
    cleaned = re.sub(r"[/@]", "-", name.strip())
    if not cleaned:
        raise ValueError("Preset names must not be empty")
    return cleaned


def _positive_limit(
    model: dict[str, Any], key: str, default: int, location: str
) -> int:
    limits = _mapping(model.get("limit"), f"{location} limit")
    value = limits.get(key, default)
    if type(value) is not int or value <= 0:
        raise ValueError(f"{location} limit.{key} must be a positive whole number")
    return value


def _choose_name(
    preferred: str,
    wire_id: str,
    existing: dict[str, Any],
    reserved: set[str],
    update_existing: bool,
) -> str:
    name = preferred
    if preferred in existing and not update_existing:
        base = _preset_name(f"{preferred} ({wire_id})")
        name = base
        suffix = 2
        while name in existing or name in reserved:
            name = f"{base} {suffix}"
            suffix += 1
    elif preferred in existing:
        body = _mapping(existing[preferred], f"existing preset {preferred!r}")
        if body.get("model") != wire_id:
            raise ValueError(
                f"Preset {preferred!r} already refers to model {body.get('model')!r}, "
                f"not {wire_id!r}"
            )
    if name in reserved:
        raise ValueError(f"Multiple OpenCode models map to preset {name!r}")
    return name


def _paths_overlap(left: str, right: str) -> bool:
    return left == right or left.startswith(right + ".") or right.startswith(left + ".")


def _check_patch_shape(
    base: dict[str, Any], path: Any, group: str, option: str
) -> None:
    if (
        not isinstance(path, str)
        or not path
        or not all(path.split("."))
        or path.split(".", 1)[0] not in VARIATION_ROOTS
    ):
        raise ValueError(f"Existing variation {group}={option} is no longer valid")
    current = base
    for part in path.split(".")[:-1]:
        child = current.get(part)
        if child is None:
            return
        if not isinstance(child, dict):
            raise ValueError(
                f"Existing variation {group}={option} is no longer valid at {path!r}"
            )
        current = child


def _merge_variation_groups(
    existing: dict[str, Any],
    imported: dict[str, Any],
    replace_managed: bool,
    base_fields: dict[str, Any],
) -> dict[str, Any]:
    kept = (
        {
            name: deepcopy(group)
            for name, group in existing.items()
            if name not in MANAGED_VARIATION_GROUPS
        }
        if replace_managed
        else deepcopy(existing)
    )
    for group_name, options in kept.items():
        for option_name, patch in _mapping(
            options, f"variation group {group_name}"
        ).items():
            for existing_path in _mapping(
                patch, f"variation {group_name}={option_name}"
            ):
                _check_patch_shape(base_fields, existing_path, group_name, option_name)
                for imported_options in imported.values():
                    for imported_patch in imported_options.values():
                        for imported_path in imported_patch:
                            if _paths_overlap(existing_path, imported_path):
                                raise ValueError(
                                    f"Imported variation conflicts with existing variation "
                                    f"{group_name}={option_name} at {existing_path!r}"
                                )
    return {**kept, **imported}


def _presets(
    npm: str,
    provider: str,
    source: dict[str, Any],
    existing: dict[str, Any],
    original: dict[str, Any],
    update_existing: bool,
    target_backend: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[str]]:
    models = _mapping(source.get("models"), f"provider {provider!r} models")
    imported = {}
    considered = []
    reserved: set[str] = set()
    by_model: dict[str, list[str]] = {}
    if not update_existing:
        for name, body in original.items():
            if isinstance(body, dict) and isinstance(body.get("model"), str):
                by_model.setdefault(body["model"], []).append(name)
    for model_id, raw_model in models.items():
        model = _mapping(raw_model, f"model {provider}/{model_id}")
        if model.get("disabled") is True:
            continue
        if not model_id:
            raise ValueError(f"Provider {provider!r} contains an empty model ID")
        location = f"model {provider}/{model_id}"
        wire_id = model.get("id", model_id)
        if not isinstance(wire_id, str) or not wire_id:
            raise ValueError(f"{location} id must be a non-empty string")
        if wire_id in by_model:
            considered.extend(by_model[wire_id])
            continue
        display_name = model.get("name", "")
        if not isinstance(display_name, str):
            raise ValueError(f"{location} name must be a string")
        preferred = _preset_name(display_name or model_id)
        if preferred in existing and preferred not in original:
            if existing[preferred].get("model") == wire_id:
                continue
            raise ValueError(f"Multiple OpenCode models map to preset {preferred!r}")
        name = _choose_name(preferred, wire_id, existing, reserved, update_existing)
        reserved.add(name)
        existing_preset = _mapping(existing.get(name), f"existing preset {name!r}")
        if (
            not update_existing
            and target_backend is not None
            and _backend_type(target_backend) != BACKEND_TYPES[npm]
        ):
            raise ValueError(
                f"{location} transport {BACKEND_TYPES[npm]!r} does not match "
                f"backend {provider!r} transport {_backend_type(target_backend)!r}"
            )
        if "provider" in model:
            override = _mapping(model["provider"], f"{location} provider")
            if override != {"npm": npm}:
                raise ValueError(
                    f"{location} provider.npm override cannot be represented "
                    "within the provider backend"
                )
        options = _mapping(model.get("options"), f"{location} options")
        fields = _model_fields(npm, options, location)
        limits = _mapping(model.get("limit"), f"{location} limit")
        generated = {"model": wire_id}
        if "context" in limits or "max_context" not in existing_preset:
            generated["max_context"] = _positive_limit(
                model, "context", 256000, location
            )
        if "output" in limits or "max_output" not in existing_preset:
            generated["max_output"] = _positive_limit(model, "output", 65536, location)
        generated.update(fields)
        if npm == GOOGLE:
            generated["api_dialect"] = "gemini"
        preset = _deep_merge(existing_preset, generated)
        base_fields = {
            key: value for key, value in preset.items() if key != "variation_groups"
        }
        groups = _variations(npm, model, options, base_fields, location)
        existing_groups = _mapping(
            existing_preset.get("variation_groups"),
            f"existing preset {name!r} variation_groups",
        )
        merged_groups = _merge_variation_groups(
            existing_groups, groups, "variants" in model, base_fields
        )
        if merged_groups:
            preset["variation_groups"] = merged_groups
        else:
            preset.pop("variation_groups", None)
        imported[name] = preset
        considered.append(name)
    return imported, considered


def _provider_names(config: dict[str, Any], providers: dict[str, Any]) -> list[str]:
    enabled = config.get("enabled_providers")
    if enabled is not None and (
        not isinstance(enabled, list)
        or not all(isinstance(name, str) for name in enabled)
    ):
        raise ValueError("enabled_providers must be a list of provider names")
    disabled = config.get("disabled_providers", [])
    if not isinstance(disabled, list) or not all(
        isinstance(name, str) for name in disabled
    ):
        raise ValueError("disabled_providers must be a list of provider names")
    allowed = set(enabled) if enabled is not None else set(providers)
    return [
        name
        for name, source in providers.items()
        if name in allowed
        and name not in disabled
        and not (isinstance(source, dict) and source.get("disabled") is True)
    ]


def _backend_type(backend: dict[str, Any]) -> str:
    backend_type = backend.get("backend_type") or backend.get("provider", "openai")
    return "codex" if backend_type == "codex-oauth" else backend_type


def _matching_backend(
    provider: str, source: dict[str, Any], available: dict[str, dict[str, Any]]
) -> str:
    npm = source["npm"]
    options = _mapping(source.get("options"), f"provider {provider!r} options")
    base_url = _base_url(npm, options.get("baseURL"), provider).rstrip("/")
    backend_type = BACKEND_TYPES[npm]
    api_key = options.get("apiKey", "")
    if not isinstance(api_key, str):
        return provider
    key_env = _environment_name(api_key)
    if api_key and not key_env:
        return provider
    candidates = []
    for name, backend in available.items():
        if _backend_type(backend) != backend_type:
            continue
        if backend.get("base_url", "").rstrip("/") != base_url:
            continue
        if key_env and backend.get("api_key_env") != key_env:
            continue
        candidates.append(name)
    return candidates[0] if len(candidates) == 1 else provider


def _check_new_backend_credentials(
    provider: str,
    source_backend: dict[str, Any],
    effective: dict[str, Any] | None,
    existing_backend: dict[str, Any],
    stored_credentials: set[str] | None,
) -> None:
    options = _mapping(source_backend.get("options"), f"provider {provider!r} options")
    api_key = options.get("apiKey", "")
    key_env = _environment_name(api_key) if isinstance(api_key, str) else ""
    credential_names = {provider}
    if key_env:
        credential_names.add(key_env)
    if (
        effective is None
        and not existing_backend
        and credential_names & (stored_credentials or set())
    ):
        raise ValueError(
            f"Provider {provider!r} has stored credentials but no effective backend; "
            "review the credential before importing a new endpoint"
        )


def import_config(
    source: dict[str, Any],
    destination: dict[str, Any],
    *,
    update_existing: bool = False,
    effective_backends: dict[str, dict[str, Any]] | None = None,
    stored_credentials: set[str] | None = None,
    selected_presets: dict[str, list[str]] | None = None,
) -> tuple[dict[str, Any], int, int, list[str]]:
    """Return merged profiles, processed backend and preset counts, and warnings."""
    providers = _mapping(source.get("provider"), "OpenCode provider config")
    names = _provider_names(source, providers)
    if not names:
        raise ValueError("No enabled OpenCode providers to import")

    result = deepcopy(destination)
    if _mapping(result.get("profiles"), "destination profiles"):
        raise ValueError("Destination contains legacy profiles; migrate them first")
    if not update_existing and not result.get("backends") and result.get("providers"):
        raise ValueError(
            "Destination uses legacy providers; run --update-existing once to migrate"
        )
    if result.get("backends"):
        backends = _mapping(result["backends"], "destination backends")
    else:
        backends = _mapping(result.get("providers"), "destination backends")
        if update_existing:
            result.pop("providers", None)
    presets = _mapping(result.get("presets"), "destination presets")
    if any(
        isinstance(entry, dict) and isinstance(entry.get("model"), str)
        for entry in presets.values()
    ):
        raise ValueError("Destination contains legacy flat presets; migrate them first")
    backend_count = 0
    preset_count = 0
    warnings: list[str] = []
    available_backends = deepcopy(effective_backends or {})
    for name, backend in backends.items():
        available_backends.setdefault(name, deepcopy(backend))

    original_presets = presets.copy()
    for provider in names:
        if (
            not isinstance(provider, str)
            or not provider
            or re.search(r"[/ @]", provider)
        ):
            raise ValueError(f"Invalid OpenCode provider name {provider!r}")
        source_backend = _mapping(providers[provider], f"provider {provider!r}")
        npm = source_backend.get("npm")
        if npm not in BACKEND_TYPES:
            supported = ", ".join(sorted(BACKEND_TYPES))
            raise ValueError(
                f"Provider {provider!r} uses unsupported npm {npm!r}; expected {supported}"
            )
        target_provider = provider
        existing_backend = _mapping(backends.get(provider), f"backend {provider!r}")
        effective = available_backends.get(provider)

        if update_existing:
            _check_new_backend_credentials(
                provider,
                source_backend,
                effective,
                existing_backend,
                stored_credentials,
            )
            backends[provider] = _backend(
                provider, source_backend, existing_backend, warnings, effective
            )
            backend_count += 1
        elif effective is None and not existing_backend:
            target_provider = _matching_backend(
                provider, source_backend, available_backends
            )
            if target_provider == provider:
                _check_new_backend_credentials(
                    provider,
                    source_backend,
                    effective,
                    existing_backend,
                    stored_credentials,
                )
                backend = _backend(provider, source_backend, {}, warnings)
                backends[provider] = backend
                backend_count += 1

        existing_presets = _mapping(
            presets.get(target_provider), f"presets for {target_provider!r}"
        )
        imported, considered = _presets(
            npm,
            target_provider,
            source_backend,
            existing_presets,
            original_presets.get(target_provider) or {},
            update_existing,
            available_backends.get(target_provider),
        )
        if selected_presets is not None:
            selected = selected_presets.setdefault(target_provider, [])
            selected.extend(name for name in considered if name not in selected)
        presets[target_provider] = {**existing_presets, **imported}
        preset_count += len(imported)

    if update_existing:
        result["version"] = 3
    else:
        result.setdefault("version", 3)
    result["backends"] = backends
    result["presets"] = presets
    return result, backend_count, preset_count, warnings


_MISSING = object()


def _sensitive_string(value: str) -> bool:
    if value.lower().startswith(("bearer ", "basic ")) or "?" in value or "#" in value:
        return True
    try:
        parsed = urlsplit(value)
        return parsed.username is not None or parsed.password is not None
    except ValueError:
        return False


def _contains_sensitive(value: Any) -> bool:
    if isinstance(value, str):
        return _sensitive_string(value)
    if isinstance(value, dict):
        return any(
            _sensitive_key(str(key)) or _contains_sensitive(item)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(_contains_sensitive(item) for item in value)
    return False


def _display_value(value: Any, path: str) -> str:
    if _contains_sensitive(value) or any(
        _sensitive_key(part) for part in path.split(".")
    ):
        return "<redacted>"
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= 160 else text[:157] + "..."


def _field_changes(
    before: dict[str, Any], after: dict[str, Any], path: str = ""
) -> list[tuple[str, Any, Any]]:
    changes = []
    for key in sorted(set(before) | set(after), key=str):
        if not path and key == "variation_groups":
            continue
        child = f"{path}.{key}" if path else str(key)
        old = before.get(key, _MISSING)
        new = after.get(key, _MISSING)
        if old is _MISSING or new is _MISSING:
            changes.append((child, old, new))
        elif not _json_equal(old, new):
            if isinstance(old, dict) and isinstance(new, dict):
                changes.extend(_field_changes(old, new, child))
            else:
                changes.append((child, old, new))
    return changes


def _format_change(path: str, before: Any, after: Any) -> str:
    if before is _MISSING:
        return f"{path}: {_display_value(after, path)}"
    if after is _MISSING:
        return f"{path}: removed (was {_display_value(before, path)})"
    return (
        f"{path}: {_display_value(before, path)} -> " f"{_display_value(after, path)}"
    )


def _variation_changes(before: Any, after: Any) -> list[str]:
    before = before if isinstance(before, dict) else {}
    after = after if isinstance(after, dict) else {}
    lines = []
    for group in sorted(set(before) | set(after)):
        old_options = before.get(group, _MISSING)
        new_options = after.get(group, _MISSING)
        if old_options is _MISSING:
            options = ", ".join(new_options)
            lines.append(f"variation_groups.{group}: added ({options})")
            continue
        if new_options is _MISSING:
            options = ", ".join(sorted(old_options))
            lines.append(f"variation_groups.{group}: removed ({options})")
            continue
        for option in sorted(set(old_options) | set(new_options)):
            old = old_options.get(option, _MISSING)
            new = new_options.get(option, _MISSING)
            path = f"variation_groups.{group}.{option}"
            if old is _MISSING:
                lines.append(f"{path}: added")
            elif new is _MISSING:
                lines.append(f"{path}: removed")
            elif not _json_equal(old, new):
                lines.append(_format_change(path, old, new))
    return lines


def _entry_lines(label: str, before: Any, after: dict[str, Any]) -> list[str]:
    added = before is _MISSING
    before = {} if added else before
    changed = added or not _json_equal(before, after)
    action = "ADD" if added else "UPDATE" if changed else "UNCHANGED"
    lines = [f"{action} {label}"]
    if not changed:
        return lines
    for path, old, new in _field_changes(before, after):
        lines.append("  " + _format_change(path, old, new))
    groups_before = before.get("variation_groups", {})
    groups_after = after.get("variation_groups", {})
    lines.extend(
        "  " + line for line in _variation_changes(groups_before, groups_after)
    )
    return lines


def _dry_run_lines(
    destination: dict[str, Any],
    merged: dict[str, Any],
    selected_presets: dict[str, list[str]],
) -> list[str]:
    old_backends = destination.get("backends") or destination.get("providers") or {}
    old_presets = destination.get("presets") or {}
    new_backends = merged["backends"]
    new_presets = merged["presets"]
    lines = []
    for provider, preset_names in selected_presets.items():
        if provider in new_backends:
            lines.extend(
                _entry_lines(
                    f"backend {provider}",
                    old_backends.get(provider, _MISSING),
                    new_backends[provider],
                )
            )
        else:
            lines.append(f"UNCHANGED backend {provider} (existing effective backend)")
        old_bucket = old_presets.get(provider, {})
        for name in preset_names:
            lines.extend(
                _entry_lines(
                    f"preset {provider}/{name}",
                    old_bucket.get(name, _MISSING),
                    new_presets[provider][name],
                )
            )
    lines.append("Other existing backends, presets, and settings are preserved.")
    return lines


def _atomic_write(path: Path, content: bytes, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, staging = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
        if mode is not None:
            os.chmod(staging, mode)
        os.replace(staging, path)
    finally:
        Path(staging).unlink(missing_ok=True)


def _write_yaml(path: Path, data: dict[str, Any]) -> Path | None:
    content = yaml.safe_dump(
        data, default_flow_style=False, sort_keys=False, allow_unicode=True
    ).encode("utf-8")
    exists = path.exists()
    mode = path.stat().st_mode if exists else None
    backup = None
    if exists:
        original = path.read_bytes()
        backup = path.with_name(path.name + ".bak")
        _atomic_write(backup, original, mode)
    _atomic_write(path, content, mode)
    return backup


def _same_file(left: Path, right: Path) -> bool:
    try:
        return left.samefile(right)
    except FileNotFoundError:
        return left.resolve() == right.resolve()


def _effective_backends() -> dict[str, dict[str, Any]]:
    resolved = load_backends()
    return {
        name: {
            "backend_type": backend.backend_type or "openai",
            "base_url": backend.base_url,
            "api_key_env": backend.api_key_env,
            "provider_name": backend.provider_name,
            "provider_native_tools": backend.provider_native_tools,
            "api_dialect": backend.api_dialect,
        }
        for name, backend in resolved.items()
    }


@contextmanager
def _profile_environment(destination: Path, locked: bool):
    previous = os.environ.get("KT_CONFIG_DIR")
    os.environ["KT_CONFIG_DIR"] = str(destination.parent.resolve())
    try:
        if locked:
            with profile_transaction():
                yield
        else:
            yield
    finally:
        if previous is None:
            os.environ.pop("KT_CONFIG_DIR", None)
        else:
            os.environ["KT_CONFIG_DIR"] = previous


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="OpenCode JSON config")
    parser.add_argument("destination", type=Path, help="llm_profiles.yaml to update")
    parser.add_argument(
        "--dry-run", action="store_true", help="validate and summarize without writing"
    )
    parser.add_argument(
        "--update-existing",
        action="store_true",
        help="merge backends and match presets by normalized name, not model ID alone",
    )
    args = parser.parse_args(argv)
    source_path = args.source.expanduser()
    destination_path = args.destination.expanduser()

    try:
        if destination_path.name != "llm_profiles.yaml":
            raise ValueError("Destination must be named llm_profiles.yaml")
        backup_path = destination_path.with_name(destination_path.name + ".bak")
        if _same_file(source_path, destination_path) or _same_file(
            source_path, backup_path
        ):
            raise ValueError("Source must differ from the destination and backup files")
        source = _read_source(source_path)
        with _profile_environment(destination_path, locked=not args.dry_run):
            destination = _read_destination(destination_path)
            effective = _effective_backends()
            credentials = set(list_api_keys())
            selected_presets: dict[str, list[str]] = {}
            merged, backends, presets, warnings = import_config(
                source,
                destination,
                effective_backends=effective,
                stored_credentials=credentials,
                selected_presets=selected_presets,
                update_existing=args.update_existing,
            )
            for warning in warnings:
                print(f"warning: {warning}", file=sys.stderr)
            if args.dry_run:
                action = "import" if args.update_existing else "add"
                print(f"Would {action} {backends} backends and {presets} presets\n")
                for line in _dry_run_lines(destination, merged, selected_presets):
                    print(line)
                if not args.update_existing:
                    print(
                        "Add-only mode skips model IDs already present on the target backend."
                    )
            elif _json_equal(merged, destination):
                print("No changes; destination and backup are unchanged")
            else:
                backup = _write_yaml(destination_path, merged)
                action = "Imported" if args.update_existing else "Added"
                print(f"{action} {backends} backends and {presets} presets")
                print(f"Wrote {destination_path}")
                if backup is not None:
                    print(f"Backup: {backup}")
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.exit(1, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
