"""Preset drafts for the models a provider's catalog reports.

A draft is the field set the Settings and CLI catalog pickers save as a new
preset. A matching user name takes precedence, then a unique model alias, else it
mirrors an existing built-in or inherits its nearest sibling, or turns the reported
reasoning levels into the backend's own reasoning group. A package backend's
suggested fields win over all of that.
"""

import re
from copy import deepcopy
from dataclasses import asdict
from typing import Any

from kohakuterrarium.llm.discovery.endpoints import catalog_kind
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.presets.groups import (
    CLAUDE_EFFORTS,
    CODEX_EFFORTS,
    GEMINI_LEVELS,
    GROK_EFFORTS,
    OPENAI_EFFORTS,
    PLAIN_EFFORTS,
    REASONING_GROUPS,
    ROUTER_EFFORTS,
)
from kohakuterrarium.llm.presets.store import load_presets
from kohakuterrarium.llm.profiles.backend_registry import exclusive_to
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.context import fold_preset_fields
from kohakuterrarium.llm.profiles.efforts import level_rank
from kohakuterrarium.llm.profiles.types import TAKES, LLMBackend, LLMPreset
from kohakuterrarium.llm.profiles.validation import check_preset
from kohakuterrarium.llm.profiles.variations import (
    CONTEXT_SELECTION_KEY,
    apply_patch_map,
)
from kohakuterrarium.utils.env_interp import interpolate_env_vars
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Preset fields a draft may carry besides provider, name and model.
DRAFT_FIELDS = (
    "max_context",
    "max_output",
    "context_window",
    "temperature",
    "reasoning_effort",
    "service_tier",
    "extra_body",
    "provider_native_tools",
    "variation_groups",
    "context_aliases",
)

# Fields copied from a same-family sibling preset.
_INHERITED = (
    "reasoning_effort",
    "service_tier",
    "extra_body",
    "provider_native_tools",
)

_REASONING_EXTRA = {"reasoning", "thinking"}
# The switch of a KT group and the reported level that both mean no thinking.
OFF = "off"
NO_THINKING = "none"
_EFFORT_PATHS = (
    "reasoning_effort",
    "extra_body.reasoning.effort",
    "extra_body.output_config.effort",
    "extra_body.extra_body.google.thinking_config.thinking_level",
)

_DATED = re.compile(r"(.+)-(?:[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{8})")
_VERSION = re.compile(r"\d+(?:[.-]\d+)*")
_VERSION_DOT = re.compile(r"(?<=\d)\.(?=\d)")
_SEPARATORS = "-_/:@"

_ENDPOINT_KINDS = {
    "https://api.openai.com/v1": "openai",
    "https://openrouter.ai/api/v1": "openrouter",
    "https://generativelanguage.googleapis.com/v1beta/openai": "gemini",
}
_ANTHROPIC_ENDPOINT = "https://api.anthropic.com"

# Per backend kind: the group name and the built-in group whose request field
# a reported level is written to.
_KIND_TEMPLATES: dict[str, tuple[str, dict[str, dict[str, Any]]]] = {
    "codex": ("reasoning", CODEX_EFFORTS),
    "openai": ("reasoning", OPENAI_EFFORTS),
    "openrouter": ("reasoning", ROUTER_EFFORTS),
    "gemini": ("thinking", GEMINI_LEVELS),
    "anthropic": ("reasoning", CLAUDE_EFFORTS),
    "grok": ("reasoning", GROK_EFFORTS),
    "deepseek": ("reasoning", PLAIN_EFFORTS),
    "opencode-go": ("reasoning", PLAIN_EFFORTS),
    "qwen": ("reasoning", PLAIN_EFFORTS),
    "minimax": ("reasoning", PLAIN_EFFORTS),
}


def draft_kind(backend: LLMBackend | None) -> str:
    """The request shape a backend's reasoning levels map onto, or ``""``."""
    if backend is None:
        return ""
    base_url = (interpolate_env_vars(backend.base_url) or "").rstrip("/")
    match backend.backend_type:
        case "codex":
            return "codex"
        case "grok-subscription":
            return "grok"
        case "anthropic":
            return "anthropic" if base_url in ("", _ANTHROPIC_ENDPOINT) else ""
        case "openai":
            return _ENDPOINT_KINDS.get(base_url) or catalog_kind(base_url)
    return ""


def model_family(model_id: str) -> tuple[str, tuple[int, ...]] | None:
    """Split a model id into its family (last version as ``*``) and that version."""
    for match in reversed(list(_VERSION.finditer(model_id))):
        start, end = match.span()
        if end < len(model_id) and model_id[end] not in _SEPARATORS:
            continue
        version = tuple(int(part) for part in re.split(r"[.-]", match[0]))
        return model_id[:start] + "*" + model_id[end:], version
    return None


def nearest_sibling(
    provider: str, model_id: str, catalog: dict[tuple[str, str], dict[str, Any]]
) -> dict[str, Any] | None:
    """The same-family preset with the highest version below ``model_id``, else above."""
    target = model_family(model_id)
    if target is None:
        return None
    below: list[tuple[tuple[int, ...], dict[str, Any]]] = []
    above: list[tuple[tuple[int, ...], dict[str, Any]]] = []
    for (owner, _), data in catalog.items():
        other = data.get("model", "")
        found = model_family(other) if owner == provider and other != model_id else None
        if found is None or found[0] != target[0]:
            continue
        (below if found[1] <= target[1] else above).append((found[1], data))
    if below:
        return max(below, key=lambda item: item[0])[1]
    if above:
        return min(above, key=lambda item: item[0])[1]
    return None


def _dotted(data: dict[str, Any], path: str) -> Any:
    for part in path.split("."):
        if not isinstance(data, dict) or part not in data:
            return None
        data = data[part]
    return data


def _default_option(base: dict[str, Any], options: dict[str, dict]) -> str:
    for name, patch in options.items():
        if patch and all(_dotted(base, p) == v for p, v in patch.items()):
            return name
    return ""


def usual_effort(preset: LLMPreset) -> str:
    """The thinking level that ``preset`` begins with, empty when it names none."""
    data = preset.to_dict()
    for group in REASONING_GROUPS:
        options = preset.variation_groups.get(group) or {}
        if level := _default_option(data, options):
            return level
    levels = (_dotted(data, path) for path in _EFFORT_PATHS)
    return next((one.lower() for one in levels if isinstance(one, str) and one), "")


def _trim_reasoning(fields: dict[str, Any], levels: tuple[str, ...]) -> dict[str, Any]:
    """Keep reported levels in each reasoning group and keep its default valid."""
    groups = fields.get("variation_groups", {})
    for group_name in REASONING_GROUPS:
        options = groups.get(group_name)
        if not options or not levels:
            continue
        kept = {name: patch for name, patch in options.items() if name in levels}
        if not kept:
            continue
        if OFF in options and NO_THINKING in levels:
            kept = {OFF: options[OFF], **kept}
        default = _default_option(fields, options)
        groups[group_name] = kept
        if not default or default in kept:
            continue
        order = list(options)
        thinking = [name for name in kept if name not in (OFF, NO_THINKING)]
        lower = [name for name in thinking if order.index(name) < order.index(default)]
        first = next((lvl for lvl in levels if lvl in thinking), next(iter(kept)))
        choice = lower[-1] if lower else first
        fields.update(apply_patch_map(fields, kept[choice]))
    return fields


def _inherit(
    sibling: dict[str, Any], levels: tuple[str, ...], default_level: str = ""
) -> dict[str, Any]:
    fields = {key: deepcopy(sibling[key]) for key in _INHERITED if key in sibling}
    groups = {
        name: deepcopy(options)
        for name, options in (sibling.get("variation_groups") or {}).items()
        if name != CONTEXT_SELECTION_KEY
    }
    if groups:
        fields["variation_groups"] = groups
    _append_reported_levels(fields, levels)
    fields = _trim_reasoning(fields, levels)
    return _apply_reported_default(fields, levels, default_level)


def _append_reported_levels(fields: dict[str, Any], levels: tuple[str, ...]) -> None:
    """Extend sibling reasoning groups with reported levels the sibling lacks.

    Only when the sibling group already offers at least one of the reported
    levels: the group is then the same scale with holes to fill (for example
    ``persistent`` on a GPT-6.3 catalog row). Without an intersection the
    sibling group is a different scale — a toggle like MiMo's off/on or a
    naming mismatch — and stays exactly as the sibling defines it, so the
    trim below also keeps it intact.
    """
    groups = fields.get("variation_groups") or {}
    for group_name in REASONING_GROUPS:
        options = groups.get(group_name)
        scale = {k: v for k, v in (options or {}).items() if k != OFF}
        if not scale or not levels or not _level_shaped(scale):
            continue
        if not (set(scale) & set(levels)):
            continue  # different scale: keep the sibling group untouched
        additions = {
            level: _level_patch(scale, level)
            for level in levels
            if level not in options and not (level == NO_THINKING and OFF in options)
        }
        if additions:
            merged = {**options, **additions}
            fields["variation_groups"][group_name] = {
                name: merged[name] for name in sorted(merged, key=level_rank)
            }


def _level_shaped(options: dict[str, dict[str, Any]]) -> bool:
    """Whether a variation group's patches look like reasoning levels."""
    for patch in options.values():
        if len(patch) != 1:
            return False
        (sample,) = patch.values()
        if not isinstance(sample, str):
            return False
    return True


def _apply_reported_default(
    fields: dict[str, Any], levels: tuple[str, ...], default_level: str
) -> dict[str, Any]:
    """Use the endpoint's default level when the final group offers it."""
    if not default_level or default_level not in levels:
        return fields
    groups = fields.get("variation_groups") or {}
    for group_name in REASONING_GROUPS:
        options = groups.get(group_name)
        if not options or default_level not in options:
            continue
        fields.update(apply_patch_map(fields, options[default_level]))
    return fields


def _level_patch(template: dict[str, dict[str, Any]], level: str) -> dict[str, Any]:
    if level in template:
        return deepcopy(template[level])
    ((path, sample),) = template[next(reversed(template))].items()
    return {path: level.upper() if sample.isupper() else level}


def _wire_kind(kind: str, backend: LLMBackend | None) -> str:
    """The request shape reported levels map onto.

    Custom OpenAI-compatible relays have no catalog kind, but their chat
    endpoints accept the same ``extra_body.reasoning.effort`` path the
    builtin inference already emits for them, so reported levels use it.
    """
    if kind or backend is None or backend.backend_type != "openai":
        return kind
    return "openai"


def _kind_reasoning(kind: str, levels: tuple[str, ...]) -> dict[str, Any]:
    """A reasoning group in the backend's request shape, or nothing."""
    if kind not in _KIND_TEMPLATES or not levels:
        return {}
    group_name, template = _KIND_TEMPLATES[kind]
    fields: dict[str, Any] = {
        "variation_groups": {
            group_name: {level: _level_patch(template, level) for level in levels}
        }
    }
    if kind == "codex":
        # The Codex transport sends medium when a preset names no effort.
        fields["reasoning_effort"] = "medium" if "medium" in levels else levels[0]
    return fields


def _add_told_levels(
    fields: dict[str, Any], model: Any, kind: str, backend: LLMBackend | None
) -> None:
    """Offer the thinking levels that the provider itself tells where KT knows none."""
    told = tuple(model.reasoning_levels or ())
    groups = fields.get("variation_groups") or {}
    if "reasoning_levels" in getattr(model, "registry_fields", ()) or any(
        name in groups for name in REASONING_GROUPS
    ):
        return
    added = _kind_reasoning(_wire_kind(kind, backend), told)
    if added:
        fields["variation_groups"] = {**groups, **added["variation_groups"]}


def _tail(value: str) -> str:
    return _VERSION_DOT.sub("-", value.lower()).rsplit("/", 1)[-1]


def _names_of(model_id: str) -> set[str]:
    """The short names that a built-in model may have for ``model_id``."""
    dated = _DATED.fullmatch(model_id)
    exact = _tail(model_id)
    return {exact, _tail(dated[1]) if dated else exact}


def _on_a_socket(
    model_id: str,
    backend: LLMBackend | None,
    catalog: dict[tuple[str, str], dict[str, Any]],
) -> bool:
    """Whether the built-in Codex model of this name talks over a WebSocket, and
    ``backend`` speaks that API. A server without one is asked over HTTP."""
    if backend is None or backend.backend_type != "codex":
        return False
    names = _names_of(model_id)
    return any(
        names & {_tail(name), _tail(data.get("model", ""))}
        and (data.get("extra_body") or {}).get("websocket_mode")
        for (owner, name), data in catalog.items()
        if owner == "codex"
    )


def builtin_reasoning(
    model_id: str,
    provider: str,
    kind: str,
    catalog: dict[tuple[str, str], dict[str, Any]],
    backend: LLMBackend | None = None,
) -> dict[str, Any]:
    """Copy reasoning options and defaults from a matching built-in preset."""
    if kind not in {"", "openai", "openrouter", "codex", "anthropic"}:
        return {}
    backend = backend or (None if kind else load_backends().get(provider))
    btype = (
        backend.backend_type
        if backend
        else (
            "codex"
            if kind == "codex"
            else "anthropic" if kind == "anthropic" else "openai"
        )
    )
    target = (
        "reasoning_effort"
        if btype == "codex" or kind == "codex"
        else (
            "extra_body.output_config.effort"
            if btype == "anthropic" or kind == "anthropic"
            else "extra_body.reasoning.effort" if btype == "openai" else None
        )
    )
    dated = _DATED.fullmatch(model_id)
    exact = _VERSION_DOT.sub("-", model_id.lower())
    exact_t = exact.rsplit("/", 1)[-1]
    tails = {exact_t, _tail(dated[1]) if dated else exact_t}
    best = None
    for (owner, name), data in catalog.items():
        if target is None and owner != provider:
            continue
        m_norm = _VERSION_DOT.sub("-", data.get("model", "").lower())
        names = {m_norm.rsplit("/", 1)[-1], _tail(name)}
        if not (names & tails):
            continue
        vg = data.get("variation_groups") or {}
        groups = {g: vg[g] for g in REASONING_GROUPS if vg.get(g)}
        effort = next(
            (
                v.lower()
                for p in _EFFORT_PATHS
                if isinstance(v := _dotted(data, p), str) and v
            ),
            "",
        )
        eb = {
            k: v
            for k, v in (data.get("extra_body") or {}).items()
            if k in _REASONING_EXTRA
        }
        if not (groups or effort or eb):
            continue
        rank = (
            exact_t not in names,
            owner != (kind or provider),
            m_norm != exact,
            owner,
            name,
        )
        if best is None or rank < best[0]:
            best = (rank, groups, effort, eb)
    if best is None:
        return {}
    _, groups, effort, eb = best
    if target is None:
        return {
            k: deepcopy(v)
            for k, v in (
                ("reasoning_effort", effort),
                ("extra_body", eb),
                ("variation_groups", groups),
            )
            if v
        }
    rewritten: dict[str, dict[str, dict[str, Any]]] = {}
    for gname, opts in groups.items():
        mapped = {}
        for opt, patch in opts.items():
            new_patch = {}
            for p, val in patch.items():
                if p in _EFFORT_PATHS:
                    new_patch[target] = val.lower() if isinstance(val, str) else val
                elif target == "extra_body.reasoning.effort":
                    new_patch[p] = deepcopy(val)
            if new_patch or not patch:
                mapped[opt] = new_patch
        if mapped:
            rewritten[gname] = mapped
    out: dict[str, Any] = {}
    if effort:
        if target == "reasoning_effort":
            out["reasoning_effort"] = effort
        elif effort != "none":
            out["extra_body"] = apply_patch_map({}, {target: effort})["extra_body"]
    elif target == "extra_body.reasoning.effort" and eb:
        out["extra_body"] = deepcopy(eb)
    if rewritten:
        out["variation_groups"] = rewritten
    return out


def backfill_reasoning_groups(
    groups: dict[str, Any],
    model_id: str,
    provider: str,
    kind: str,
    catalog: dict[tuple[str, str], dict[str, Any]],
    backend: LLMBackend | None = None,
) -> dict[str, Any]:
    """Add inferred reasoning groups when ``groups`` defines none."""
    if any(g in groups for g in REASONING_GROUPS):
        return groups
    inferred = builtin_reasoning(model_id, provider, kind, catalog, backend)
    if "variation_groups" not in inferred:
        return groups
    return {**groups, **inferred["variation_groups"]}


def _package_fields(provider: str, model: Any, base: dict[str, Any]) -> dict[str, Any]:
    """Validated package-suggested fields, or none when the suggestion is unusable."""
    suggested = model.preset
    if suggested is None:
        return {}
    try:
        if not isinstance(suggested, dict):
            raise ValueError("the suggested preset must be an object")
        fields = {key: suggested[key] for key in DRAFT_FIELDS if key in suggested}
        merged = {key: base[key] for key in DRAFT_FIELDS if key in base} | fields
        check_preset(
            LLMPreset(name=base["name"], model=model.id, provider=provider, **merged)
        )
    except (TypeError, ValueError) as exc:
        logger.warning(
            "Package preset suggestion dropped",
            provider=provider,
            model_id=model.id,
            error=str(exc),
        )
        return {}
    return deepcopy(fields)


def _mirror(provider: str, name: str, data: dict[str, Any]) -> dict[str, Any]:
    preset = LLMPreset.from_dict(name, data).to_dict()
    fields = {key: preset[key] for key in DRAFT_FIELDS if key in preset}
    return {"provider": provider, "name": name, "model": data.get("model", "")} | fields


def _draft_name(model_id: str) -> str:
    return re.sub(r"[/@]", "-", model_id)


def matching_presets(
    provider: str, model_id: str, catalog: dict, saved: dict
) -> list[str]:
    """Find saved names for one provider row, preserving user alias ambiguity."""
    name = _draft_name(model_id)
    if (provider, name) in saved:
        return [name]
    aliases = sorted(
        name
        for (owner, name), p in saved.items()
        if owner == provider and p.model == model_id
    )
    if aliases:
        return aliases
    for key, data in catalog.items():
        if key[0] == provider and key not in saved and data.get("model") == model_id:
            return [key[1]]
    return []


def draft_with_matches(
    provider: str,
    model: Any,
    kind: str,
    catalog: dict,
    saved: dict,
    backend: LLMBackend | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Build a draft together with the existing names the picker can offer."""
    matches = matching_presets(provider, model.id, catalog, saved)
    if len(matches) == 1:
        key = (provider, matches[0])
        data = saved[key].to_dict() if key in saved else catalog[key]
        existing = _mirror(provider, matches[0], data)
        if key in saved:
            groups = backfill_reasoning_groups(
                existing.get("variation_groups") or {},
                existing["model"],
                provider,
                kind,
                catalog,
                backend,
            )
            if groups:
                existing["variation_groups"] = groups
        if data.get("model") == model.id:
            # A registry-sourced context is not a better fact than this
            # very preset: the family window covers it.
            window = (
                max(
                    model.max_context or 0,
                    data.get("context_window") or 0,
                    data.get("max_context") or 0,
                )
                if "max_context" in getattr(model, "registry_fields", ())
                else model.max_context
            )
            existing.setdefault("context_window", window)
            _add_told_levels(existing, model, kind, backend)
        return {k: v for k, v in existing.items() if v is not None}, matches
    fields: dict[str, Any] = {
        "provider": provider,
        "name": _draft_name(model.id),
        "model": model.id,
    }
    levels = tuple(model.reasoning_levels or ())
    # Registry-sourced fields lose to shipped presets: a builtin group (with
    # its default level and group name, e.g. gemini "thinking") and the
    # family limits beat what models.dev happens to carry.
    registry_fields = frozenset(getattr(model, "registry_fields", ()))
    registry_levels = "reasoning_levels" in registry_fields
    effective_levels = () if registry_levels else levels
    # The endpoint's own default level, kept only when it names a level
    # the final levels list still offers (a registry replacement may drop
    # the level the endpoint defaulted to).
    default_level = getattr(model, "default_reasoning_level", "") or ""
    if default_level and default_level not in levels:
        default_level = ""
    dated = _DATED.fullmatch(model.id)
    if dated:
        sibling = next(
            (
                data
                for (owner, _), data in catalog.items()
                if owner == provider and data.get("model") == dated[1]
            ),
            None,
        )
    else:
        sibling = nearest_sibling(provider, model.id, catalog)
    if sibling is not None:
        # A dated snapshot is the same model, so its reported context wins.
        # Limits from the registry also lose to the sibling, exactly like
        # registry reasoning levels: the shipped family values are better
        # facts than a models.dev row behind the relay.
        if "max_context" in registry_fields:
            context = sibling.get("max_context")
        elif dated:
            context = model.max_context or sibling.get("max_context")
        else:
            context = sibling.get("max_context") or model.max_context
        if "max_output" in registry_fields:
            output = sibling.get("max_output")
        else:
            output = model.max_output or sibling.get("max_output")
        limits = {"max_context": context, "max_output": output}
        # Registry levels must not trim a user's saved sibling group either.
        fields |= _inherit(sibling, effective_levels, default_level)
        _add_told_levels(fields, model, kind, backend)
    else:
        limits = {key: getattr(model, key) for key in ("max_context", "max_output")}
        if not levels:
            fields |= builtin_reasoning(model.id, provider, kind, catalog, backend)
        elif registry_levels:
            fields |= _apply_reported_default(
                builtin_reasoning(model.id, provider, kind, catalog, backend)
                or _kind_reasoning(_wire_kind(kind, backend), levels),
                levels,
                default_level,
            )
        else:
            fields |= _apply_reported_default(
                _kind_reasoning(_wire_kind(kind, backend), levels),
                levels,
                default_level,
            )
    # The window never sits below the operating budget the draft ends up
    # using: when a sibling's larger context (or a registry ceiling) wins,
    # the recorded window covers it.
    if limits["max_context"]:
        limits["context_window"] = max(
            limits["max_context"], model.max_context or limits["max_context"]
        )
    else:
        limits["context_window"] = model.max_context
    fields |= {key: value for key, value in limits.items() if value}
    if _on_a_socket(model.id, backend or load_backends().get(provider), catalog):
        fields["extra_body"] = {"websocket_mode": True} | fields.get("extra_body", {})
    _add_speed_group(fields, model, backend, kind)
    told = [kind for kind in TAKES if kind in getattr(model, "input_modalities", ())]
    # Of pictures alone KT learns by itself; the rest is worth writing down.
    if set(told) - {"image"} and "input_modalities" not in registry_fields:
        fields["takes"] = told
    return (
        fold_preset_fields(fields | _package_fields(provider, model, fields)),
        matches,
    )


def _add_speed_group(
    fields: dict[str, Any], model: Any, backend: LLMBackend | None, kind: str = ""
) -> None:
    """Offer the reported speed modes when the draft lacks them.

    A draft with no ``speed`` group gains one from the model's tiers
    (registry modes) with plain normal as the default. On the Codex request
    shape a group a sibling or builtin already defined keeps its options
    but gains any reported tier it lacks (ultrafast on a row whose family
    preset only knew fast); when models.dev reports tiers for the model
    itself, modes it does not list are dropped so an inherited ultrafast
    does not leak onto a family member that lacks it (gpt-6.3-astra).
    Normal stays the default; on the Codex shape, options models.dev does
    not list for the model are dropped. Relay drafts keep the rule that an
    existing speed group stays untouched.
    """
    tiers = getattr(model, "speed_tiers", ()) or ()
    if not tiers or backend is None or backend.backend_type not in ("openai", "codex"):
        return
    options = fields.setdefault("variation_groups", {}).get("speed")
    if options is None:
        fields["variation_groups"]["speed"] = {
            "normal": {},
            **{mode: {"service_tier": tier} for mode, tier in tiers},
        }
        return
    if not isinstance(options, dict):
        return
    if kind != "codex":
        # Relay drafts: a sibling's speed group owns the options; registry
        # tiers may create a group but never edit an existing one.
        return
    supported = {"normal"} | {mode for mode, _ in tiers}
    merged = {k: v for k, v in options.items() if k in supported}
    merged.update(
        {mode: {"service_tier": tier} for mode, tier in tiers if mode not in merged}
    )
    if merged != options:
        fields["variation_groups"]["speed"] = merged


def draft_preset(
    provider: str,
    model: Any,
    kind: str,
    catalog: dict,
    saved: dict | None = None,
    backend: LLMBackend | None = None,
) -> dict[str, Any]:
    """The draft for one model in the provider catalog."""
    return draft_with_matches(provider, model, kind, catalog, saved or {}, backend)[0]


def suggest_drafts(provider: str, models: list[Any]) -> list[dict[str, Any]]:
    """Drafts in catalog order for ``provider`` (a configured backend name)."""
    backend = load_backends().get(provider)
    kind = draft_kind(backend)
    catalog = get_all_presets()
    saved = load_presets()
    return [
        draft_preset(provider, model, kind, catalog, saved, backend) for model in models
    ]


# Preset fields that describe the provider's model rather than a user choice.
_PROVIDER_FACTS = (
    "max_context",
    "max_output",
    "context_window",
    "reasoning_effort",
    "service_tier",
    "variation_groups",
)


def _latest_preset(saved: dict[str, Any], fresh: dict[str, Any]) -> dict | None:
    """``saved`` refreshed with the provider's current facts, or None if current.

    Only facts the fresh draft knows replace saved values; the name and user
    choices such as temperature stay. ``extra_body`` keys and variation groups
    merge, so a group the user added survives while provider groups update.
    """
    facts = {key: fresh[key] for key in _PROVIDER_FACTS if fresh.get(key)}
    for key in ("extra_body", "variation_groups"):
        if fresh.get(key):
            facts[key] = {**(saved.get(key) or {}), **fresh[key]}
    if all(saved.get(key) == value for key, value in facts.items()):
        return None
    return {**saved, **facts}


def catalog_rows(provider: str, models: list[Any]) -> list[dict[str, Any]]:
    """Discovery rows for the Settings picker: model metadata plus its draft.

    The listed facts always describe the provider's current model. When the
    row maps to one saved preset whose settings are older than that,
    ``latest_preset`` carries the saved preset refreshed with current facts.
    """
    backend = load_backends().get(provider)
    kind = draft_kind(backend)
    owner = exclusive_to(backend.backend_type if backend else provider)
    catalog = get_all_presets()
    saved = load_presets()
    rows = []
    for model in models:
        draft, matches = draft_with_matches(
            provider, model, kind, catalog, saved, backend
        )
        # The listed facts describe the provider's current model, not a preset
        # the user saved earlier; ``preset`` still carries the saved identity.
        saved_names = [name for name in matches if (provider, name) in saved]
        latest = (
            draft_with_matches(provider, model, kind, catalog, {}, backend)[0]
            if saved_names
            else draft
        )
        registry_fields = getattr(model, "registry_fields", frozenset())
        # Registry levels lose to a builtin group, so show what the draft uses.
        reported = (
            () if "reasoning_levels" in registry_fields else model.reasoning_levels
        )
        # A reasoning group may be named after the backend shape (gemini
        # uses "thinking"); show whichever one the draft actually uses.
        groups = latest.get("variation_groups") or {}
        drafted_levels: list[str] = []
        for group_name in REASONING_GROUPS:
            options = groups.get(group_name)
            if options:
                drafted_levels = list(options)
                break
        row = {
            **asdict(model),
            "registry_fields": sorted(registry_fields),
            "reasoning_levels": list(reported or ())
            or drafted_levels
            or list(model.reasoning_levels or ()),
            "context_window": model.max_context,
            "has_preset": bool(matches),
            "preset": draft,
            "exclusive_to": owner,
        }
        if len(matches) > 1:
            row["preset_choices"] = matches
        elif saved_names and saved[(provider, saved_names[0])].changes is None:
            refreshed = _latest_preset(draft, latest)
            if refreshed is not None:
                row["latest_preset"] = refreshed
        rows.append(row)
    return rows
