#!/usr/bin/env python3
"""Add missing OpenCode backends and models to KT llm_profiles.yaml (v3).

Best-effort, one-way import of all explicit definitions. OpenCode activation
settings and model filters are ignored. Disabled entries can become selectable.
Unsupported or malformed definitions are skipped with warnings. Invalid files,
ambiguous names, unsafe URLs and credential conflicts stop the import.
Each provider ID maps to the same KT backend ID. Existing definitions are never
updated. Models already present on that backend before import are skipped,
including new aliases for those models. New models retain all distinct aliases.
Use --dry-run to preview additions. Literal API keys are not copied. Writing
additions may change YAML formatting and remove comments; a backup is saved.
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

from kohakuterrarium.llm.presets.catalog import get_all_presets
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
REASONING_BODY_KEYS = {
    "output_config",
    "reasoning",
    "reasoning_effort",
    "reasoning_summary",
    "thinking",
}
SENSITIVE_KEYS = {"cookie", "setcookie", "clientsecret", "password", "secret", "key"}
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


class UnsupportedDefinition(ValueError):
    """A source definition that cannot be represented in the target format."""


def _definition(value: Any, location: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise UnsupportedDefinition(f"{location} must be an object")
    return value


def _mapping(value: Any, location: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{location} must be an object")
    return value


def _read_source(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        return _mapping(json.load(stream, object_pairs_hook=_object), "OpenCode config")


def _read_destination(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as stream:
        return _mapping(yaml.load(stream, Loader=UniqueKeyLoader), str(path))


def _base_url(npm: str, value: Any, provider: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Provider {provider!r} needs a non-empty options.baseURL")
    text = ENV_REFERENCE.sub(r"${\1}", value.strip())
    if "?" in text or "#" in text:
        raise ValueError(
            f"Provider {provider!r} baseURL must not contain a query or fragment"
        )
    if not ENV_REFERENCE.fullmatch(text):
        try:
            parsed = urlsplit(text)
            hostname = parsed.hostname
            authority = parsed.netloc.rsplit("@", 1)[-1]
            port = authority.rpartition("]")[2].partition(":")[2]
            if not ENV_REFERENCE.fullmatch(port):
                _ = parsed.port
        except ValueError:
            raise ValueError(f"Provider {provider!r} has an invalid baseURL") from None
        if parsed.username is not None or parsed.password is not None:
            raise ValueError(
                f"Provider {provider!r} baseURL must not contain credentials"
            )
        if parsed.scheme not in {"http", "https"} or not hostname:
            raise ValueError(
                f"Provider {provider!r} baseURL must be an absolute HTTP URL"
            )
    url = text.rstrip("/")
    if npm == ANTHROPIC and url.endswith("/v1"):
        url = url[:-3]
    if npm == GOOGLE and not url.endswith("/openai"):
        url += "/openai"
    return url


def _connection(
    provider: str, source: dict[str, Any], warnings: list[str]
) -> dict[str, str]:
    npm = source["npm"]
    options = _definition(source.get("options", {}), f"provider {provider!r} options")
    url = options.get("baseURL")
    if not isinstance(url, str) or not url.strip():
        raise UnsupportedDefinition(
            f"provider {provider!r}: missing or invalid baseURL"
        )
    connection = {
        "backend_type": BACKEND_TYPES[npm],
        "base_url": _base_url(npm, url, provider),
    }
    api_key = options.get("apiKey", "")
    if not isinstance(api_key, str):
        raise UnsupportedDefinition(
            f"provider {provider!r} options.apiKey must be a string"
        )
    if match := ENV_REFERENCE.fullmatch(api_key):
        connection["api_key_env"] = match.group(1)
    elif api_key:
        warnings.append(
            f"{provider}: literal apiKey was not imported; run 'kt config key set {provider}' to configure it"
        )
    ignored = sorted(set(options) - {"apiKey", "baseURL"})
    if ignored:
        warnings.append(
            f"{provider}: unsupported provider options not imported: {', '.join(ignored)}"
        )
    return connection


def _check_connection(
    provider: str, source: dict[str, str], existing: dict[str, Any]
) -> None:
    transport = existing.get("backend_type") or existing.get("provider", "openai")
    if transport == "codex-oauth":
        transport = "codex"
    if source["backend_type"] != transport:
        raise ValueError(f"Provider {provider!r} transport mismatch")
    url = existing.get("base_url")
    if not isinstance(url, str) or url.rstrip("/") != source["base_url"].rstrip("/"):
        raise ValueError(f"Provider {provider!r} endpoint mismatch")
    if "api_key_env" in source and source["api_key_env"] != existing.get("api_key_env"):
        raise ValueError(f"Provider {provider!r} credential binding mismatch")


def _sensitive_key(key: str) -> bool:
    normalized = re.sub(r"[-_]", "", key).lower()
    return normalized in SENSITIVE_KEYS or normalized.endswith(
        ("apikey", "authorization", "token")
    )


def _reject_secret_keys(value: Any, location: str) -> None:
    if isinstance(value, list):
        for item in value:
            _reject_secret_keys(item, location)
    elif isinstance(value, dict):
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
            raise UnsupportedDefinition(
                f"Duplicate option key after conversion: {snake_key!r}"
            )
        converted[snake_key] = _snake_keys(item)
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
            raise UnsupportedDefinition(
                f"Cannot set {path!r}: {part!r} is not an object"
            )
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
    if "extra_body" in options and "extraBody" in options:
        raise UnsupportedDefinition(
            f"{location}: use only one of extra_body and extraBody"
        )
    fields: dict[str, Any] = {}
    raw_body = options.get("extra_body", options.get("extraBody", {}))
    fields["extra_body"] = deepcopy(_definition(raw_body, f"{location} extra_body"))
    paths = OPTION_PATHS[npm]
    unknown = sorted(
        set(options) - set(paths) - {"extra_body", "extraBody", "temperature"}
    )
    if unknown:
        raise UnsupportedDefinition(
            f"{location}: unsupported model options: {', '.join(unknown)}"
        )
    for key, path in paths.items():
        if key not in options:
            continue
        value = options[key]
        if key in STRING_OPTIONS and not isinstance(value, str):
            raise UnsupportedDefinition(f"{location}: {key} must be a string")
        if key == "include" and (
            not isinstance(value, list)
            or not all(isinstance(item, str) for item in value)
        ):
            raise UnsupportedDefinition(
                f"{location}: include must be a list of strings"
            )
        if key in {"thinking", "thinkingConfig"}:
            if not isinstance(value, dict):
                raise UnsupportedDefinition(f"{location}: {key} must be an object")
            value = _snake_keys(value)
            if key == "thinkingConfig" and isinstance(value.get("thinking_level"), str):
                value["thinking_level"] = value["thinking_level"].upper()
        _set_path(fields, path, value)
    if "temperature" in options:
        value = options["temperature"]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise UnsupportedDefinition(f"{location}: temperature must be a number")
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


def _declared_patch(base: Any, declared: Any, path: str) -> dict[str, Any]:
    """Express explicitly selected variant fields as KT dotted paths."""
    if not isinstance(declared, dict):
        return {path: declared}
    if isinstance(base, dict):
        if not declared:
            return {}
    elif base is not None or not declared:
        return {path: declared}
    else:
        base = {}
    if any(not key or "." in key for key in declared):
        return {path: _deep_merge(base, declared)}
    patch = {}
    for key, value in declared.items():
        patch.update(_declared_patch(base.get(key), value, f"{path}.{key}"))
    return patch


def _reasoning_option(key: str, value: Any) -> bool:
    return key in REASONING_OPTIONS or (
        key in {"extra_body", "extraBody"}
        and isinstance(value, dict)
        and bool(value)
        and set(value) <= REASONING_BODY_KEYS
    )


def _variations(
    npm: str,
    model: dict[str, Any],
    base_fields: dict[str, Any],
    location: str,
    warnings: list[str],
) -> dict[str, Any]:
    variants = model.get("variants", {})
    if not isinstance(variants, dict):
        warnings.append(f"Skipping {location} variants: expected an object")
        return {}
    patches = {}
    items = []
    for name, raw_variant in variants.items():
        label = f"{location} variant {name!r}"
        try:
            variant = _definition(raw_variant, label)
            options = {
                key: value
                for key, value in variant.items()
                if key not in {"enabled", "disabled"}
            }
            fields = _model_fields(npm, options, label)
            if not fields:
                continue
            if not name or name.strip() != name or any(char in name for char in ",="):
                raise UnsupportedDefinition(f"{label} is not selectable")
            patch = {}
            for key, value in fields.items():
                patch.update(_declared_patch(base_fields.get(key), value, key))
            reconstructed = deepcopy(base_fields)
            for path, value in patch.items():
                _set_path(reconstructed, path, value)
            if not _json_equal(reconstructed, _deep_merge(base_fields, fields)):
                raise UnsupportedDefinition(f"{label} cannot be represented safely")
        except UnsupportedDefinition as exc:
            warnings.append(f"Skipping {exc}")
            continue
        patches[name] = patch
        items.extend(options.items())
    if not patches:
        return {}
    group = (
        "reasoning"
        if items and all(_reasoning_option(k, v) for k, v in items)
        else "variant"
    )
    return {group: patches}


def _preset_name(name: str) -> str:
    cleaned = re.sub(r"[/@]", "-", name.strip())
    if not cleaned:
        raise UnsupportedDefinition("Preset names must not be empty")
    return cleaned


def _fallback_name(preferred: str, wire_id: str, reserved: set[str]) -> str:
    base = _preset_name(f"{preferred} ({wire_id})")
    name = base
    suffix = 2
    while name in reserved:
        name = f"{base} {suffix}"
        suffix += 1
    return name


def _presets(
    npm: str,
    provider: str,
    source: dict[str, Any],
    existing: dict[str, Any],
    preview: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    models = source.get("models", {})
    if not isinstance(models, dict):
        warnings.append(f"Skipping provider {provider!r} models: expected an object")
        return {}
    existing_ids = {
        body["model"]
        for body in existing.values()
        if isinstance(body, dict) and isinstance(body.get("model"), str)
    }
    pending = {}
    for alias, raw_model in models.items():
        location = f"model {provider}/{alias}"
        try:
            model = _definition(raw_model, location)
            _reject_secret_keys(model.get("options"), location)
            variants = model.get("variants")
            if isinstance(variants, dict):
                for variant in variants.values():
                    _reject_secret_keys(variant, location)
            wire_id = model.get("id", alias)
            if not alias or not isinstance(wire_id, str) or not wire_id.strip():
                raise UnsupportedDefinition(f"{location} id must be a non-empty string")
            if (
                ENV_REFERENCE.search(wire_id)
                or "{file:" in wire_id
                or "{env:" in wire_id
            ):
                raise UnsupportedDefinition(
                    f"{location}: dynamic model IDs are unsupported; use a literal ID"
                )
            if wire_id in existing_ids:
                preview.append(f"SKIP {location} (model ID already present)")
                continue
            display_name = model.get("name", "")
            if not isinstance(display_name, str) or (
                display_name and not display_name.strip()
            ):
                raise UnsupportedDefinition(
                    f"{location} name must be a non-empty string"
                )
            preferred = _preset_name(display_name or alias)
            if "provider" in model and model["provider"] != {"npm": npm}:
                raise UnsupportedDefinition(
                    f"{location}: unsupported provider override"
                )
            options = _definition(model.get("options", {}), f"{location} options")
            preset = {"model": wire_id, **_model_fields(npm, options, location)}
            limits = _definition(model.get("limit", {}), f"{location} limit")
            for key, default in (("context", 256000), ("output", 65536)):
                value = limits.get(key, default)
                if type(value) is not int or value <= 0:
                    raise UnsupportedDefinition(
                        f"{location} limit.{key} must be a positive whole number"
                    )
                preset[f"max_{key}"] = value
        except UnsupportedDefinition as exc:
            warnings.append(f"Skipping {exc}")
            continue
        if preferred in pending:
            raise ValueError(f"Multiple OpenCode models map to preset {preferred!r}")
        if npm == GOOGLE:
            preset["api_dialect"] = "gemini"
        groups = _variations(npm, model, preset, location, warnings)
        if groups:
            preset["variation_groups"] = groups
        pending[preferred] = preset

    reserved = set(existing) | set(pending)
    imported = {}
    for preferred, preset in sorted(pending.items()):
        name = preferred
        if preferred in existing:
            name = _fallback_name(preferred, preset["model"], reserved)
            reserved.add(name)
        imported[name] = preset
        preview.append(f"ADD preset {provider}/{name}")
    return imported


def import_config(
    source: dict[str, Any],
    destination: dict[str, Any],
    *,
    effective_backends: dict[str, dict[str, Any]] | None = None,
    stored_credentials: set[str] | None = None,
    preview: list[str] | None = None,
) -> tuple[dict[str, Any], int, int, list[str]]:
    """Return a new configuration, addition counts and warnings without changing the inputs."""
    version = destination.get("version", 3)
    if type(version) is not int or version != 3:
        raise ValueError("Unsupported llm_profiles.yaml version; expected version 3")
    if destination.get("profiles") or destination.get("providers"):
        raise ValueError("Migrate legacy profiles and providers in KT before importing")
    backends = dict(_mapping(destination.get("backends"), "destination backends"))
    presets = dict(_mapping(destination.get("presets"), "destination presets"))
    if any(
        isinstance(entry, dict) and isinstance(entry.get("model"), str)
        for entry in presets.values()
    ):
        raise ValueError("Destination contains legacy flat presets; migrate them first")
    providers = _mapping(source.get("provider"), "OpenCode provider config")
    if not providers:
        raise ValueError("No OpenCode provider definitions to import")
    catalog = get_all_presets()
    backend_count = preset_count = 0
    warnings = [
        "OpenCode activation settings and model filters are ignored; disabled entries may become selectable in KT."
    ]
    lines = []
    for provider, raw_provider in providers.items():
        try:
            definition = _definition(raw_provider, f"provider {provider!r}")
            if (
                not isinstance(provider, str)
                or not provider
                or re.search(r"[/@\s]", provider)
            ):
                raise UnsupportedDefinition(f"provider {provider!r}: invalid ID")
            npm = definition.get("npm")
            if not isinstance(npm, str) or npm not in BACKEND_TYPES:
                raise UnsupportedDefinition(
                    f"provider {provider!r}: unsupported or invalid npm"
                )
            backend = _connection(provider, definition, warnings)
            display_name = definition.get("name", provider)
            if not isinstance(display_name, str) or not display_name.strip():
                raise UnsupportedDefinition(
                    f"provider {provider!r}: invalid display name"
                )
        except UnsupportedDefinition as exc:
            warnings.append(f"Skipping {exc}")
            continue
        existing = _mapping(presets.get(provider), f"presets for {provider!r}")
        effective = (effective_backends or {}).get(provider, backends.get(provider))
        if provider in backends and not isinstance(backends[provider], dict):
            raise ValueError(f"Invalid backend {provider!r}")
        lines.append(f"{'ADD' if effective is None else 'SKIP'} backend {provider}")
        occupied = {
            name: body for (owner, name), body in catalog.items() if owner == provider
        }
        occupied.update(existing)
        additions = _presets(npm, provider, definition, occupied, lines, warnings)
        if effective is None:
            bindings = {provider}
            if "api_key_env" in backend:
                bindings.add(backend["api_key_env"])
            if bindings & (stored_credentials or set()):
                raise ValueError(
                    f"Provider {provider!r} has stored credentials but no effective backend; review the credential before importing a new endpoint"
                )
            backends[provider] = {**backend, "provider_name": display_name}
            backend_count += 1
        elif additions:
            _check_connection(provider, backend, effective)
        if additions:
            presets[provider] = {**existing, **additions}
            preset_count += len(additions)
    result = dict(destination)
    if backend_count or preset_count:
        result.setdefault("version", 3)
    if backend_count:
        result["backends"] = backends
    if preset_count:
        result["presets"] = presets
    if preview is not None:
        preview.extend(lines)
    return deepcopy(result), backend_count, preset_count, warnings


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
    return {
        name: {
            "backend_type": backend.backend_type or "openai",
            "base_url": backend.base_url,
            "api_key_env": backend.api_key_env,
        }
        for name, backend in load_backends().items()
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
    parser.add_argument("destination", type=Path, help="target llm_profiles.yaml")
    parser.add_argument(
        "--dry-run", action="store_true", help="validate and summarize without writing"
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
            preview = []
            merged, backends, presets, warnings = import_config(
                source,
                destination,
                effective_backends=_effective_backends(),
                stored_credentials=set(list_api_keys()),
                preview=preview,
            )
            for warning in warnings:
                print(f"warning: {warning}", file=sys.stderr)
            if args.dry_run:
                print(f"Would add {backends} backends and {presets} presets")
                for line in preview:
                    print(line)
            elif not backends and not presets:
                print("No changes; destination and backup are unchanged")
            else:
                backup = _write_yaml(destination_path, merged)
                print(f"Added {backends} backends and {presets} presets")
                print(f"Wrote {destination_path}")
                if backup is not None:
                    print(f"Backup: {backup}")
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.exit(1, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
