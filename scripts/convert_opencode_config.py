#!/usr/bin/env python3
"""Convert one OpenCode JSON provider map to KT v3 YAML on stdout (requires PyYAML).

Example: python scripts/convert_opencode_config.py opencode.json > converted.yaml
Use a NEW output file. Shell redirection truncates existing files before startup.
Review names, endpoints and credential bindings before applying the result.

Only explicit provider entries are converted. Activation and model filters are
ignored. No KT installation, credential store or existing profile is consulted.
Environment references are preserved only for URLs and API key bindings.
Unsupported model options are omitted; incomplete variants are skipped entirely.
"""

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

COMPAT = "@ai-sdk/openai-compatible"
RESPONSES = "@ai-sdk/openai"
ANTHROPIC = "@ai-sdk/anthropic"
GOOGLE = "@ai-sdk/google"
TRANSPORT = {
    COMPAT: "openai",
    RESPONSES: "codex",
    ANTHROPIC: "anthropic",
    GOOGLE: "openai",
}
EFFORT = {
    COMPAT: ("reasoningEffort", "extra_body.reasoning_effort"),
    RESPONSES: ("reasoningEffort", "reasoning_effort"),
    ANTHROPIC: ("effort", "extra_body.output_config.effort"),
}
GOOGLE_FIELDS = {
    "thinkingLevel": ("thinking_level", str),
    "thinkingBudget": ("thinking_budget", int),
    "includeThoughts": ("include_thoughts", bool),
}
ENV = re.compile(r"(?:\{env:\s*|\$\{)([A-Za-z_][A-Za-z0-9_]*)\s*\}")
DYNAMIC = re.compile(r"\{(?:env|file):|\$\{")


class Unsupported(ValueError):
    """A source item outside the supported static subset."""


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def _static(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and not DYNAMIC.search(value)


def _endpoint(npm: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise Unsupported("missing baseURL")
    url = ENV.sub(r"${\1}", value.strip()).rstrip("/")
    # Validate the URL shape using placeholders, never the environment values.
    probe = ENV.sub("1", url)
    if re.search(r"[{}?#\s\\]", probe):
        raise Unsupported("unsupported baseURL syntax")
    if not ENV.fullmatch(url.partition("/")[0]):
        try:
            parts = urlsplit(probe)
            _ = parts.port
        except ValueError:
            raise Unsupported("invalid baseURL") from None
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or "@" in parts.netloc
        ):
            raise Unsupported("expected an HTTP(S) baseURL without credentials")
    if npm == ANTHROPIC:
        return url.removesuffix("/v1")
    if npm == GOOGLE and not url.endswith("/openai"):
        return url + "/openai"
    return url


def _backend(provider: str, definition: dict, warnings: list[str]) -> dict:
    npm = definition.get("npm")
    if not isinstance(npm, str) or npm not in TRANSPORT:
        raise Unsupported("unsupported or missing npm")
    options = definition.get("options")
    if not isinstance(options, dict):
        raise Unsupported("missing connection options")
    result = {
        "backend_type": TRANSPORT[npm],
        "base_url": _endpoint(npm, options.get("baseURL")),
    }
    key = options.get("apiKey")
    if isinstance(key, str) and (match := ENV.fullmatch(key)):
        result["api_key_env"] = match.group(1)
    elif key:
        warnings.append(
            f"{provider}: apiKey not copied; configure credentials separately"
        )
    if options.keys() - {"baseURL", "apiKey"}:
        warnings.append(f"{provider}: ignored additional connection options")
    return result


def _option(npm: str, key: str, value: Any) -> dict[str, Any]:
    """Map one static option to the same leaf paths for presets and variants."""
    if key == "temperature":
        if type(value) is int or (type(value) is float and math.isfinite(value)):
            return {key: value}
    elif npm in EFFORT and key == EFFORT[npm][0] and _static(value):
        return {EFFORT[npm][1]: value}
    elif (
        npm == GOOGLE and key == "thinkingConfig" and isinstance(value, dict) and value
    ):
        patch = {}
        for field, item in value.items():
            spec = GOOGLE_FIELDS.get(field)
            if (
                not spec
                or type(item) is not spec[1]
                or (isinstance(item, str) and not _static(item))
            ):
                raise Unsupported("invalid or unsupported thinkingConfig")
            path = f"extra_body.extra_body.google.thinking_config.{spec[0]}"
            patch[path] = item.upper() if field == "thinkingLevel" else item
        return patch
    raise Unsupported(f"unsupported or non-static option {key!r}")


def _variations(npm: str, variants: Any, label: str, warnings: list[str]) -> dict:
    if not isinstance(variants, dict):
        warnings.append(f"{label}: ignored malformed variants")
        return {}
    patches = {}
    for name, variant in variants.items():
        try:
            if not isinstance(variant, dict):
                raise Unsupported("expected an object")
            patch = {}
            for key, value in variant.items():
                if key not in {"enabled", "disabled"}:
                    patch.update(_option(npm, key, value))
            if not patch:
                continue
            if not _static(name) or name != name.strip() or re.search("[,=]", name):
                raise Unsupported("invalid variant name")
        except Unsupported as exc:
            warnings.append(f"{label}: skipped variant {name!r}: {exc}")
            continue
        patches[name] = patch
    if not patches:
        return {}
    group = (
        "variant" if any("temperature" in p for p in patches.values()) else "reasoning"
    )
    return {group: patches}


def _preset(
    npm: str, alias: str, model: Any, label: str, warnings: list[str]
) -> tuple[str, dict]:
    if not isinstance(model, dict):
        raise Unsupported("expected a model object")
    wire_id = model.get("id", alias)
    if not _static(wire_id):
        raise Unsupported("missing or dynamic model ID")
    if "provider" in model and model["provider"] != {"npm": npm}:
        raise Unsupported("unsupported model provider override")
    name = model.get("name", alias)
    if not _static(name):
        warnings.append(f"{label}: ignored invalid or dynamic display name")
        name = alias if _static(alias) else wire_id
    name = re.sub(r"[/@]", "-", name.strip())
    preset = {"model": wire_id}
    if npm == GOOGLE:
        preset["api_dialect"] = "gemini"
    limits = model.get("limit", {})
    if not isinstance(limits, dict):
        warnings.append(f"{label}: ignored malformed limit")
        limits = {}
    for key in ("context", "output"):
        if key in limits:
            value = limits[key]
            if type(value) is int and value > 0:
                preset[f"max_{key}"] = value
            else:
                warnings.append(f"{label}: ignored invalid limit.{key}")
    options = model.get("options", {})
    if not isinstance(options, dict):
        warnings.append(f"{label}: ignored malformed options")
        options = {}
    for key, value in options.items():
        try:
            fields = _option(npm, key, value)
        except Unsupported as exc:
            warnings.append(f"{label}: {exc}")
            continue
        for path, item in fields.items():
            target = preset
            *parents, leaf = path.split(".")
            for parent in parents:
                target = target.setdefault(parent, {})
            target[leaf] = item
    groups = _variations(npm, model.get("variants", {}), label, warnings)
    if groups:
        preset["variation_groups"] = groups
    return name, preset


def convert_config(source: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Return a standalone KT v3 document and diagnostics without consulting KT."""
    if not isinstance(source, dict) or not isinstance(source.get("provider"), dict):
        raise ValueError("Expected a JSON object with a provider map")
    backends = {}
    presets = {}
    warnings = [
        "OpenCode activation settings and model filters are ignored; review disabled entries before use."
    ]
    for provider, definition in source["provider"].items():
        try:
            if not _static(provider) or re.search(r"[/@\s]", provider):
                raise Unsupported("invalid provider ID")
            if not isinstance(definition, dict):
                raise Unsupported("expected a provider object")
            backends[provider] = _backend(provider, definition, warnings)
        except Unsupported as exc:
            warnings.append(f"Skipped provider {provider!r}: {exc}")
            continue
        models = definition.get("models", {})
        if not isinstance(models, dict):
            warnings.append(f"{provider}: ignored malformed models")
            continue
        for alias, model in models.items():
            label = f"{provider}/{alias}"
            try:
                name, preset = _preset(definition["npm"], alias, model, label, warnings)
            except Unsupported as exc:
                warnings.append(f"Skipped {label}: {exc}")
                continue
            bucket = presets.setdefault(provider, {})
            if name in bucket:
                raise ValueError(
                    f"Multiple models map to {provider}/{name}; use distinct names"
                )
            bucket[name] = preset
    if not backends:
        raise ValueError("No convertible providers: " + "; ".join(warnings[1:]))
    return {"version": 3, "backends": backends, "presets": presets}, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("source", type=Path, help="OpenCode JSON file (not JSONC)")
    args = parser.parse_args(argv)
    try:
        with args.source.open(encoding="utf-8") as stream:
            source = json.load(stream, object_pairs_hook=_object)
        document, warnings = convert_config(source)
        output = yaml.safe_dump(
            document, sort_keys=False, allow_unicode=True, encoding="utf-8"
        )
        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)
        sys.stdout.buffer.write(output)
        sys.stdout.buffer.flush()
    except (OSError, ValueError, yaml.YAMLError) as exc:
        parser.exit(1, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
