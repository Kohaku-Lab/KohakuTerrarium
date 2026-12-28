"""LLM preset/provider system — preset loading + runtime resolution.

Resolve, persist, and list LLM presets against configured provider backends.
"""

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from difflib import SequenceMatcher
from typing import Any

from kohakuterrarium.errors import LLMNotConfiguredError, ProviderMissingError
from kohakuterrarium.llm.dialect import configured_api_dialect, validate_api_dialect
from kohakuterrarium.llm.demo.profile import is_demo
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.api_keys import PROVIDER_KEY_MAP as PROVIDER_KEY_MAP
from kohakuterrarium.llm.profiles.api_keys import get_api_key, usable_key
from kohakuterrarium.llm.profiles.api_keys import list_api_keys as list_api_keys
from kohakuterrarium.llm.profiles.api_keys import save_api_key as save_api_key
from kohakuterrarium.llm.profiles.backend_registry import (
    exclusive_to,
    model_fields,
    package_backend,
    provider_title,
)
from kohakuterrarium.llm.profiles.backends import (
    effective_native_tools,
)
from kohakuterrarium.llm.profiles.backends import (
    _LEGACY_BACKEND_TYPE_VALUES as _LEGACY_BACKEND_TYPE_VALUES,
)
from kohakuterrarium.llm.profiles.backends import _SCHEMA_VERSION as _SCHEMA_VERSION
from kohakuterrarium.llm.profiles.backends import (
    _normalize_backend_type as _normalize_backend_type,
)
from kohakuterrarium.llm.profiles.backends import (
    legacy_provider_from_data as _legacy_provider_from_data,
)
from kohakuterrarium.llm.profiles.backends import (
    load_backends,
)
from kohakuterrarium.llm.profiles.backends import load_yaml_store as _load_yaml
from kohakuterrarium.llm.profiles.backends import (
    profile_snapshot,
    profile_trial,
    profile_update,
    write_yaml_locked as _save_yaml,
)
from kohakuterrarium.llm.profiles.backends import (
    validate_backend_type,
    validate_persistable_backend_dialect,
)
from kohakuterrarium.llm.profiles.companies import title_at
from kohakuterrarium.llm.profiles.efforts import in_order
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.grok.auth import GrokTokens
from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
from kohakuterrarium.llm.presets.drafts import (
    backfill_reasoning_groups,
    draft_kind,
    draft_with_matches,
    matching_presets,
    usual_effort,
)
from kohakuterrarium.llm.presets.changes import changes_of
from kohakuterrarium.llm.presets.store import (
    model_settings,
    load_presets,
    remote_default,
    shipped_preset,
)
from kohakuterrarium.llm.presets.store import preset_from_data as _preset_from_data
from kohakuterrarium.llm.presets.store import (
    serialize_user_data as _serialize_user_data,
)
from kohakuterrarium.llm.presets.catalog import ALIASES as ALIASES
from kohakuterrarium.llm.presets.catalog import PRESETS as PRESETS
from kohakuterrarium.llm.presets.catalog import (
    front_presets,
    get_all_presets,
    own_name,
    recommended,
    resolve_alias,
    resolve_retired,
    successor_of,
)
from kohakuterrarium.llm.presets.names import options_left, renewed
from kohakuterrarium.llm.presets.shipped.shelf import SHELVES
from kohakuterrarium.llm.profiles.stated import (
    lay_over,
    offered_effort,
    offered_selections,
    stated_fields,
    without_said,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset, LLMProfile
from kohakuterrarium.llm.profiles.validation import check_preset
from kohakuterrarium.llm.profiles.variations import (
    _SHORTHAND_SELECTION_KEY,
)
from kohakuterrarium.llm.profiles.variations import apply_patch_map as apply_patch_map
from kohakuterrarium.llm.profiles.variations import (
    apply_variation_groups,
    normalize_variation_selections,
    parse_variation_selector,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

demo_profile = deferred("kohakuterrarium.llm.demo.profile:demo_profile")

logger = get_logger(__name__)

# How alike two names of models are when one may be meant by the other.
_NEAR_NAME = 0.75

# The ``max_output`` that KT gives a model when nobody names one.
_FILLED_IN = frozenset({16384, LLMPreset.max_output})

# Stands for the user's default model, unless a preset has this name.
DEFAULT_SELECTOR = "default"


@profile_update()
def save_backend(backend: LLMBackend, *, preserve_api_dialect: bool = False) -> None:
    """Persist a provider, optionally retaining an omitted OpenAI dialect."""
    backend.backend_type = validate_backend_type(backend.backend_type)
    validate_persistable_backend_dialect(backend)
    backends = load_backends(include_remote=False)
    previous = backends.get(backend.name)
    if (
        preserve_api_dialect
        and backend.backend_type == "openai"
        and backend.api_dialect is None
        and previous
    ):
        backend = replace(backend, api_dialect=previous.api_dialect)
    if backend.parallel is None and previous:
        backend = replace(backend, parallel=previous.parallel)
    if backend.subscription is None and previous:
        backend = replace(backend, subscription=previous.subscription)
    presets = load_presets(include_remote=False)
    backends[backend.name] = backend
    _save_yaml(
        _serialize_user_data(
            presets,
            backends,
            **model_settings(),
        )
    )


def _with_builtin_reasoning(
    preset: LLMPreset,
    backend: LLMBackend | None,
    catalog: dict[tuple[str, str], dict[str, Any]] | None = None,
    *,
    is_user: bool | None = None,
) -> LLMPreset:
    """Backfill built-in reasoning groups onto a user preset that defines none."""
    if (
        backend is None
        or preset.changes is not None
        or any(g in preset.variation_groups for g in ("reasoning", "thinking"))
    ):
        return preset
    if is_user is False or (
        is_user is None and (preset.provider, preset.name) not in load_presets()
    ):
        return preset
    groups = backfill_reasoning_groups(
        preset.variation_groups,
        preset.model,
        preset.provider,
        draft_kind(backend),
        get_all_presets() if catalog is None else catalog,
        backend,
    )
    return (
        preset
        if groups is preset.variation_groups
        else replace(preset, variation_groups=groups)
    )


def _resolve_preset(
    preset: LLMPreset,
    backends: dict[str, LLMBackend],
    selections: dict[str, str] | None = None,
    *,
    catalog: dict[tuple[str, str], dict[str, Any]] | None = None,
    is_user: bool | None = None,
) -> LLMProfile | None:
    provider = backends.get(preset.provider) if preset.provider else None
    if preset.provider and provider is None:
        return None

    return _profile_with_backend(
        _with_builtin_reasoning(preset, provider, catalog, is_user=is_user),
        provider,
        selections,
    )


def _output_limit(
    preset: LLMPreset, resolved: LLMPreset, chosen: dict[str, str], backend: LLMBackend
) -> int | None:
    """The ``max_output`` that a person set, for a backend that sends no other.

    An option that was ``chosen`` sets one, and so does the preset, unless its number is
    one that KT fills in by itself.
    """
    if "max_output" in model_fields(backend.backend_type):
        return None
    number, groups = resolved.max_output, preset.variation_groups or {}
    if any("max_output" in (groups.get(g, {}).get(o) or {}) for g, o in chosen.items()):
        return number
    if number in _FILLED_IN or any(
        data.get("model") == preset.model and data.get("max_output") == number
        for data in get_all_presets().values()
    ):
        return None
    return number


def _profile_with_backend(
    preset: LLMPreset,
    provider: LLMBackend | None,
    selections: dict[str, str] | None = None,
) -> LLMProfile:
    """Build profile fields; inventory may show presets whose backend is missing."""
    normalized = normalize_variation_selections(selections or {}, preset)
    resolved_dict = apply_variation_groups(
        preset.to_dict(), preset.variation_groups, normalized
    )
    resolved_preset = LLMPreset.from_dict(preset.name, resolved_dict)
    resolved_preset.provider = preset.provider
    preset_native_tools = resolved_preset.provider_native_tools

    return LLMProfile(
        name=resolved_preset.name,
        model=resolved_preset.model,
        provider=resolved_preset.provider,
        backend_type=provider.backend_type if provider else "",
        api_dialect=resolved_preset.api_dialect,
        backend_api_dialect=provider.api_dialect if provider else None,
        max_context=resolved_preset.max_context,
        max_output=resolved_preset.max_output,
        base_url=provider.base_url if provider else "",
        api_key_env=provider.api_key_env if provider else "",
        temperature=resolved_preset.temperature,
        reasoning_effort=resolved_preset.reasoning_effort,
        service_tier=resolved_preset.service_tier,
        extra_body=deepcopy(resolved_preset.extra_body),
        retry_policy=deepcopy(resolved_preset.retry_policy),
        selected_variations=normalized,
        context_window=preset.context_window,
        takes=resolved_preset.takes,
        output_limit=(
            _output_limit(preset, resolved_preset, normalized, provider)
            if provider
            else None
        ),
        backend_provider_name=provider.provider_name if provider else "",
        backend_native_tools=(
            effective_native_tools(provider)
            if preset_native_tools is None and provider
            else list(preset_native_tools or [])
        ),
    )


def load_profiles() -> dict[tuple[str, str], LLMProfile]:
    """Return the user preset inventory including unavailable providers."""
    backends = load_backends()
    return {
        key: _profile_with_backend(preset, backends.get(preset.provider))
        for key, preset in load_presets().items()
    }


def get_default_model(with_provider: str = "") -> str:
    """Return an unambiguous default identifier, upgrading legacy bare names.

    Without a choice it is what the first available provider starts with.
    ``with_provider`` counts as available: what the default is once it has its key.
    """
    backends: dict[str, LLMBackend] = {}

    def available(provider: str) -> bool:
        if not backends:
            backends.update(load_backends())
        return provider == with_provider or _is_available(provider, backends)

    return _default_model(available)


def _default_model(available: Callable[[str], bool]) -> str:
    """Resolve the default against the caller's credential view."""
    data = _load_yaml()
    explicit = data.get("default_model", "")
    if explicit:
        if "/" in explicit:
            return renewed(explicit)
        return renewed(_upgrade_bare_default(explicit) or explicit)
    if lent := remote_default():
        return lent
    for provider in SHELVES:
        if available(provider):
            return f"{provider}/{provider_default(provider)}"
    return ""


def _upgrade_bare_default(bare: str) -> str:
    """Upgrade a bare default using aliases, provider preference, then stable order."""
    aliased = resolve_alias(bare)
    if aliased is not None:
        provider, canonical = aliased
        return f"{provider}/{canonical}"

    live = {prov for (prov, name) in get_all_presets() if name == bare}
    gone = {prov for prov, _ in resolve_retired(bare)}
    provider = _preferred_provider(live, gone)
    return f"{provider}/{bare}" if provider else ""


def _preferred_provider(live: set[str], gone: set[str]) -> str:
    """Who serves a model that is named without a provider, ``""`` for nobody.

    One that can be used comes first, then one of ``live`` before one that has only
    a successor (``gone``), then the order of the shelves.
    """
    order = list(SHELVES)

    def rank(provider: str) -> tuple:
        place = order.index(provider) if provider in SHELVES else len(order)
        return (not _is_available(provider), provider not in live, place, provider)

    return min(live | gone, key=rank, default="")


@contextmanager
def default_stays() -> Iterator[None]:
    """Let a key or a login come in without changing the default model.

    Until one is chosen, the first provider that can be used stands in for it, and that may
    be the new one: what stood in before the block is the chosen one after it.
    """
    before = "" if _load_yaml().get("default_model") else get_default_model()
    yield
    if not before or _load_yaml().get("default_model"):
        return
    if get_default_model() != before and _is_available(before.partition("/")[0]):
        set_default_model(before)


@profile_update()
def set_default_model(model_name: str) -> None:
    presets = load_presets(include_remote=False)
    if is_demo(model_name, presets):
        raise ValueError("The demo is no model and cannot be the default")
    login_consent.choose(model_name.partition("/")[0])
    _save_yaml(
        _serialize_user_data(
            presets,
            load_backends(include_remote=False),
            **{**model_settings(), "default_model": model_name},
        )
    )


@profile_update()
def save_profile(
    profile: LLMProfile | LLMPreset, *, preserve_api_dialect: bool = False
) -> None:
    """Persist a provider-scoped preset while preserving existing variations."""
    _write_profile(profile, preserve_api_dialect=preserve_api_dialect)


class PresetAlreadyExists(ValueError):
    """A create-only operation collided with a provider-scoped preset."""


def _draft_discovered(
    provider: str, model: DiscoveredModel, catalog: dict, saved: dict
) -> tuple[LLMPreset, list[str]]:
    kind = draft_kind(load_backends().get(provider))
    draft, matches = draft_with_matches(provider, model, kind, catalog, saved)
    preset = LLMPreset(**{"max_context": 128000, "max_output": 16384, **draft})
    return _without_listed_output(preset), matches


def _without_listed_output(preset: LLMPreset) -> LLMPreset:
    """``preset`` of a listed model; what the list says is no limit that a person set."""
    backend = load_backends().get(preset.provider)
    if backend is None or "max_output" in model_fields(backend.backend_type):
        return preset
    return replace(preset, max_output=LLMPreset.max_output)


def preset_for_model(provider: str, model: DiscoveredModel) -> tuple[LLMPreset, bool]:
    """The preset that runs ``model`` and whether it still has to be saved."""
    saved = load_presets()
    catalog = get_all_presets()
    preset, matches = _draft_discovered(provider, model, catalog, saved)
    if not matches:
        return preset, True
    key = (provider, matches[0])
    if key in saved:
        return saved[key], False
    return _preset_from_data(matches[0], catalog[key], provider), False


def find_preset(name: str, provider: str) -> LLMPreset | None:
    """The user's or built-in preset ``name`` of ``provider``."""
    return _all_preset_definitions().get((provider, name)) if name else None


def provider_default(provider: str) -> str:
    """The preset name ``provider`` starts with, or an empty string."""
    return next(iter(recommended(provider)), "")


def known_models(provider: str) -> list[str]:
    """The names of the presets of ``provider`` that one would choose today."""
    return [
        row["name"]
        for row in list_all()
        if row["provider"] == provider
        and not row["successor"]
        and not row["background"]
    ]


def first_model(provider: str, listed: Iterable[str]) -> str:
    """The best start among the models an account has at ``provider``.

    The name of a preset; what the provider starts with when none is among them.
    """
    there = set(listed)
    presets = _all_preset_definitions()
    for name in (*recommended(provider), *SHELVES.get(provider, {})):
        if presets[(provider, name)].model in there:
            return name
    return provider_default(provider)


def _store_with(
    identifier: str, backend: LLMBackend | None, preset: LLMPreset | None
) -> dict[str, Any]:
    backends = load_backends(include_remote=False)
    if backend is not None:
        backends[backend.name] = backend
    presets = load_presets(include_remote=False)
    if preset is not None:
        _put(presets, preset)
    settings = {**model_settings(), "default_model": identifier}
    return _serialize_user_data(presets, backends, **settings)


@contextmanager
def model_trial(
    identifier: str,
    backend: LLMBackend | None = None,
    preset: LLMPreset | None = None,
) -> Iterator[None]:
    """Resolve inside the block as if :func:`adopt_model` had run; writes nothing."""
    with profile_trial(_store_with(identifier, backend, preset)):
        yield


@profile_update()
def adopt_model(
    identifier: str,
    backend: LLMBackend | None = None,
    preset: LLMPreset | None = None,
) -> None:
    """Save the default model with the provider and preset it needs, in one write."""
    _save_yaml(_store_with(identifier, backend, preset))


@profile_update()
def create_preset(
    preset: LLMPreset | DiscoveredModel,
    *,
    provider: str = "",
    reuse_model: bool = False,
) -> tuple[LLMPreset, bool]:
    """Create a named preset, or reuse the configured match for a discovered model."""
    if isinstance(preset, DiscoveredModel) or reuse_model:
        saved = load_presets()
        catalog = get_all_presets()
        if isinstance(preset, DiscoveredModel):
            model_id = preset.id
            preset, matches = _draft_discovered(provider, preset, catalog, saved)
        else:
            provider, model_id = preset.provider, preset.model
            matches = matching_presets(provider, model_id, catalog, saved)
        if len(matches) > 1:
            choices = ", ".join(f"{provider}/{name}" for name in matches)
            raise PresetAlreadyExists(
                f"Choose a saved preset for {model_id}: {choices}"
            )
        if matches:
            key = (provider, matches[0])
            if key in saved:
                return saved[key], False
            return _preset_from_data(matches[0], catalog[key], provider), False
        preset = _without_listed_output(preset)
    if _get_preset_definition(preset.name, preset.provider):
        raise PresetAlreadyExists(
            "A preset with this name already exists. Choose another name or open the existing preset."
        )
    _write_profile(preset)
    return preset, True


def _put(presets: dict[tuple[str, str], LLMPreset], preset: LLMPreset) -> None:
    """Take ``preset`` into the user's own: a shipped model only by what differs."""
    key = (preset.provider, preset.name)
    shipped = shipped_preset(*key)
    changes = changes_of(shipped, preset) if shipped else None
    if shipped and changes is None:
        presets.pop(key, None)
        return
    presets[key] = replace(preset, changes=changes)


def _write_profile(
    profile: LLMProfile | LLMPreset, *, preserve_api_dialect: bool = False
) -> None:
    presets = load_presets(include_remote=False)
    key = (profile.provider, profile.name)
    existing_preset = presets.get(key) or shipped_preset(*key)
    previous_dialect = None
    if profile.api_dialect is None and (
        preserve_api_dialect or isinstance(profile, LLMProfile)
    ):
        if existing_preset is not None:
            previous_dialect = existing_preset.api_dialect
    if isinstance(profile, LLMPreset):
        preset = (
            replace(profile, api_dialect=previous_dialect)
            if previous_dialect is not None
            else profile
        )
    else:
        validate_api_dialect(
            profile.backend_api_dialect, profile.backend_type or "openai"
        )
        api_dialect = validate_api_dialect(
            profile.api_dialect, profile.backend_type or "openai"
        )
        if api_dialect is None:
            api_dialect = previous_dialect
        preset = LLMPreset(
            name=profile.name,
            api_dialect=api_dialect,
            model=profile.model,
            provider=profile.provider,
            max_context=profile.max_context,
            max_output=profile.max_output,
            temperature=profile.temperature,
            reasoning_effort=profile.reasoning_effort,
            service_tier=profile.service_tier,
            extra_body=profile.extra_body,
            retry_policy=profile.retry_policy,
            provider_native_tools=(
                deepcopy(existing_preset.provider_native_tools)
                if existing_preset
                else None
            ),
            variation_groups=(
                deepcopy(existing_preset.variation_groups) if existing_preset else {}
            ),
            context_window=(
                existing_preset.context_window
                if existing_preset
                else profile.context_window
            ),
            takes=profile.takes,
            price=existing_preset.price if existing_preset else None,
        )
        preset.inherit_context_fold(existing_preset)

    if preset.background is None and existing_preset is not None:
        preset = replace(preset, background=existing_preset.background)

    if not preset.provider:
        raise ValueError("Preset provider is required")
    check_preset(preset)

    backends = load_backends(include_remote=False)
    if preset.provider not in backends:
        raise ValueError(f"Provider not found: {preset.provider}")
    _put(presets, preset)
    _save_yaml(
        _serialize_user_data(
            presets,
            backends,
            **model_settings(),
        )
    )


@profile_update()
def delete_profile(name: str, provider: str = "") -> bool:
    """Delete one user preset, refusing ambiguous bare-name matches."""
    presets = load_presets(include_remote=False)
    if provider:
        key = (provider, name)
        if key not in presets:
            return False
        presets.pop(key)
    else:
        hits = [k for k in presets if k[1] == name]
        if len(hits) != 1:
            return False
        presets.pop(hits[0])
    _save_yaml(
        _serialize_user_data(
            presets,
            load_backends(include_remote=False),
            **model_settings(),
        )
    )
    return True


def _builtin_preset_definitions() -> dict[tuple[str, str], LLMPreset]:
    return {
        (provider, name): _preset_from_data(name, data, provider)
        for (provider, name), data in get_all_presets().items()
    }


def _all_preset_definitions() -> dict[tuple[str, str], LLMPreset]:
    """Merge user presets over built-ins only on exact provider/name matches."""
    return {**_builtin_preset_definitions(), **load_presets()}


def _split_provider_prefix(name: str) -> tuple[str, str]:
    """Split ``provider/name`` into its two parts.

    Returns ``("", name)`` when there is no ``/`` in the input. Empty
    provider or empty name raise ``ValueError`` — callers expect one
    or the other to be non-empty.
    """
    if "/" not in name:
        return "", name
    provider, bare = name.split("/", 1)
    if not provider or not bare:
        raise ValueError(
            f"Invalid provider/name identifier {name!r}: both halves must be non-empty"
        )
    return provider, bare


def _successor(
    definitions: dict[tuple[str, str], LLMPreset], name: str, provider: str = ""
) -> LLMPreset | None:
    """The preset that the name of a gone model means now, with a warning."""
    retired = resolve_retired(name, provider)
    if not retired:
        return None
    successors = _with_provider([definitions[key] for key in retired])
    if len(successors) > 1:
        providers = sorted(preset.provider for preset in successors)
        raise ValueError(
            f"Preset name {name!r} exists under multiple providers: "
            f"{', '.join(providers)}. Use 'provider/name'."
        )
    found = successors[0]
    logger.warning(
        "This model is gone, using its successor",
        preset=f"{found.provider}/{name}",
        successor=f"{found.provider}/{found.name}",
    )
    return found


def _get_preset_definition(
    name: str,
    provider: str = "",
    *,
    definitions: dict[tuple[str, str], LLMPreset] | None = None,
) -> LLMPreset | None:
    """Resolve qualified names, aliases, or uniquely matched bare preset names.

    A bare name may have a slash itself; what stands before it is a provider first.
    """
    base_name, _ = parse_variation_selector(name)
    if definitions is None:
        definitions = _all_preset_definitions()
    qualified_provider, bare_name = _split_provider_prefix(base_name)
    if provider:
        qualified_provider = provider
        if (provider, base_name) in definitions:
            bare_name = base_name
    elif _is_name_with_slash(definitions, base_name, qualified_provider, bare_name):
        qualified_provider, bare_name = "", base_name

    if not qualified_provider:
        aliased = resolve_alias(bare_name)
        if aliased is not None:
            qualified_provider, bare_name = aliased

    if qualified_provider:
        preset = definitions.get((qualified_provider, bare_name))
        if preset is not None:
            return preset
        bare_name = own_name(qualified_provider, bare_name)
        if (preset := definitions.get((qualified_provider, bare_name))) is not None:
            return preset
        return _successor(definitions, bare_name, qualified_provider)

    matches = _with_provider(
        [p for (prov, n), p in definitions.items() if n == bare_name]
    )
    if not matches:
        return _successor(definitions, bare_name)
    if len(matches) > 1:
        providers = sorted({p.provider or "(none)" for p in matches})
        raise ValueError(
            f"Preset name {bare_name!r} exists under multiple providers: "
            f"{', '.join(providers)}. Use 'provider/name' (e.g. "
            f"'{providers[0]}/{bare_name}') or set controller.provider."
        )
    return matches[0]


def _is_name_with_slash(
    definitions: dict[tuple[str, str], LLMPreset], name: str, before: str, after: str
) -> bool:
    """Whether ``name`` is a preset's own, and ``before`` its slash no provider."""
    return (
        bool(before)
        and (before, after) not in definitions
        and any(own == name for _, own in definitions)
        and before not in load_backends()
    )


def _with_provider(presets: list[LLMPreset]) -> list[LLMPreset]:
    """Those of ``presets`` whose provider is there, or all when none has one."""
    if len(presets) < 2:
        return presets
    backends = load_backends()
    return [p for p in presets if p.provider in backends] or presets


def preset_provider(selector: str, provider: str = "") -> str:
    """The provider of the preset that ``selector`` names, or an empty string."""
    try:
        preset = _get_preset_definition(selector, provider)
    except ValueError:
        return ""
    return preset.provider if preset else ""


def missing_provider(selector: str, provider: str = "") -> str:
    """The provider of the named preset if it is gone, else an empty string."""
    owner = preset_provider(selector, provider)
    return owner if owner and owner not in load_backends() else ""


def unresolved_model(selector: str, provider: str = "") -> LLMNotConfiguredError:
    """The error for a ``selector`` that gives no model, saying why."""
    gone = missing_provider(selector, provider)
    if gone:
        return ProviderMissingError(
            f"The provider {gone!r} of the model {selector!r} is gone. "
            f"Add a provider named {gone!r} again, or choose another model."
        )
    text = f"Model profile not found: {selector}"
    if near := near_models(selector):
        text += f". Did you mean {', '.join(near)}?"
    return LLMNotConfiguredError(text)


def near_models(selector: str, limit: int = 3) -> list[str]:
    """The models that ``selector`` was probably meant to name.

    Those of the provider it names come first, then the usable ones.
    """
    asked = selector.partition("@")[0].strip().lower()
    owner = asked.rpartition("/")[0]
    usable: dict[str, bool] = {}
    found = []
    for provider, name in _all_preset_definitions():
        full = f"{provider}/{name}" if provider else name
        if not (close := likeness(asked, provider, name)):
            continue
        if provider not in usable:
            usable[provider] = provider_available(provider)
        elsewhere = bool(owner) and provider.lower() != owner
        other = name.lower() != asked
        found.append((other, elsewhere, not usable[provider], -close, full))
    return [one[-1] for one in sorted(found)[:limit]]


def likeness(asked: str, provider: str, name: str) -> float:
    """How well ``asked`` fits a model; 0 when it was hardly meant."""
    asked, name = asked.lower(), name.lower()
    full = f"{provider.lower()}/{name}" if provider else name
    bare = asked.rpartition("/")[2]
    close = max(
        SequenceMatcher(None, asked, full).ratio(),
        SequenceMatcher(None, bare, name).ratio(),
    )
    if len(bare) > 2 and bare in name:
        close = max(close, _NEAR_NAME)
    return close if close >= _NEAR_NAME else 0.0


def check_picked_model(selector: str | None) -> None:
    """Raise when ``selector`` names no model there is."""
    if not selector:
        return
    try:
        known = resolve_controller_llm({}, llm=selector) is not None
    except ValueError:
        return  # The creature that gets it says what is wrong with it.
    if not known:
        raise unresolved_model(selector)


def _get_profile_from_selector(
    name: str,
    extra_selections: dict[str, str] | None = None,
    provider: str = "",
) -> LLMProfile | None:
    base_name, selector_selections = parse_variation_selector(name)
    preset = _get_preset_definition(base_name, provider)
    merged_selections = dict(selector_selections)
    merged_selections.update(extra_selections or {})
    if preset is None:
        if base_name == DEFAULT_SELECTOR and not provider:
            chosen = get_default_model()
            if chosen and parse_variation_selector(chosen)[0] != DEFAULT_SELECTOR:
                return _get_profile_from_selector(chosen, merged_selections)
        return demo_profile(name) if is_demo(name) else None
    if _takes_the_place(preset, base_name):
        merged_selections = options_left(merged_selections, preset)
    return _resolve_preset(preset, load_backends(), merged_selections)


def _takes_the_place(preset: LLMPreset, name: str) -> bool:
    """Whether ``preset`` was found by the name of a model that is gone."""
    old = own_name(preset.provider, name.rpartition("/")[2])
    return (preset.provider, preset.name) in resolve_retired(old, preset.provider)


def _find_profile_by_model(
    model: str,
    provider: str = "",
    selections: dict[str, str] | None = None,
) -> LLMProfile | None:
    definitions = _all_preset_definitions()
    matches = _with_provider(
        [
            preset
            for preset in definitions.values()
            if preset.model == model and (not provider or preset.provider == provider)
        ]
    )
    live = {preset.provider: preset for preset in reversed(matches)}
    gone = {prov for prov, _ in resolve_retired(model, provider)}
    if gone or (len(live) > 1 and live.keys() & SHELVES.keys()):
        chosen = _preferred_provider(set(live), gone)
        found = live.get(chosen)
        if found is None:
            found = _successor(definitions, model, chosen)
            selections = options_left(selections or {}, found)
        return _resolve_preset(found, load_backends(), selections)
    if not matches:
        return None
    if len(live) > 1:
        providers = sorted(prov or "(none)" for prov in live)
        raise ValueError(
            f"Model '{model}' is ambiguous across multiple providers: {', '.join(providers)}. "
            "Set controller.provider or use a preset name."
        )
    return _resolve_preset(matches[0], load_backends(), selections)


def get_profile(name: str, provider: str = "") -> LLMProfile | None:
    return _get_profile_from_selector(name, provider=provider)


def profile_to_identifier(profile: LLMProfile) -> str:
    """Render a profile as ``provider/name`` plus sorted variation selections."""
    if not profile:
        return ""
    base = f"{profile.provider}/{profile.name}" if profile.provider else profile.name
    selections = profile.selected_variations or {}
    if not selections:
        return base
    parts = [f"{g}={o}" for g, o in sorted(selections.items()) if o]
    if not parts:
        return base
    return f"{base}@" + ",".join(parts)


def get_preset(name: str, provider: str = "") -> LLMProfile | None:
    return _get_profile_from_selector(name, provider=provider)


def _legacy_model_provider_hint(controller_config: dict[str, Any]) -> str:
    """Infer a provider from legacy transport hints without weakening preset checks."""
    auth_mode = controller_config.get("auth_mode", "") or ""
    if auth_mode == "codex-oauth":
        return "codex"
    return ""


def resolve_controller_llm(
    controller_config: dict[str, Any],
    llm: str | None = None,
) -> LLMProfile | None:
    """The model of a creature, with everything that is set about it.

    ``llm`` is the user's own pick: its options win over what the config writes,
    and that wins over the options of a selector in the config or of the default
    model. What the config names in ``fallbacks`` comes after all of these.
    """
    name = llm or controller_config.get("llm")
    raw_model = controller_config.get("model", "")
    provider = controller_config.get("provider", "") or ""

    selection_overrides = dict(controller_config.get("variation_selections") or {})
    legacy_variation = controller_config.get("variation", "")
    if legacy_variation and _SHORTHAND_SELECTION_KEY not in selection_overrides:
        selection_overrides[_SHORTHAND_SELECTION_KEY] = legacy_variation

    picked: dict[str, str] = {}
    profile: LLMProfile | None = None
    if llm:
        profile, picked = _picked_profile(llm, selection_overrides, provider)
    elif name:
        profile = _get_profile_from_selector(
            name, selection_overrides, provider=provider
        )
    elif raw_model:
        model_name, model_selector_selections = parse_variation_selector(raw_model)
        if model_name:
            merged_selections = dict(model_selector_selections)
            merged_selections.update(selection_overrides)
            model_provider = provider or _legacy_model_provider_hint(controller_config)
            profile = _find_profile_by_model(
                model_name,
                model_provider,
                merged_selections,
            )

    if profile is None and not name and not raw_model:
        default_name = get_default_model()
        if default_name:
            profile = _get_profile_from_selector(default_name, selection_overrides)

    if not profile:
        if name or raw_model:
            logger.warning("LLM profile not found", profile_name=name or raw_model)
        return None

    return _with_stated(profile, controller_config, picked)


def _with_stated(
    profile: LLMProfile, config: dict[str, Any], picked: dict[str, str]
) -> LLMProfile:
    """``profile`` with the settings that the config writes, those that are only the
    default of a variable where the user chose nothing."""
    names = set(config.get("fallbacks") or ())
    own, fallbacks = (
        stated_fields(
            {key: value for key, value in config.items() if (key in names) is is_one},
            profile.backend_type,
        )
        for is_one in (False, True)
    )
    if not own and not fallbacks:
        return profile
    preset, chosen = _offering(profile), dict(profile.selected_variations)
    if fallbacks:
        fallbacks = without_said(
            fallbacks,
            preset,
            load_presets().get((profile.provider, profile.name)),
            shipped_preset(profile.provider, profile.name),
            usual_effort,
        )
    layers = [one for one in ((fallbacks, chosen), (own, picked)) if one[0]]
    for stated, options in layers:
        profile = _at_stated_effort(profile, preset, stated, options)
    for stated, options in layers:
        lay_over(profile, preset, stated, options)
    return profile


def _at_stated_effort(
    profile: LLMProfile,
    preset: LLMPreset | None,
    stated: dict[str, Any],
    picked: dict[str, str],
) -> LLMProfile:
    """``profile`` with the option that the config's effort stands for.

    What is said by the option, or never sent to the provider, leaves ``stated``.
    """
    effort = str(stated.get("reasoning_effort") or "")
    offered = offered_effort(effort, preset) if effort and preset else None
    if offered is None:
        if "reasoning_effort" not in model_fields(profile.backend_type):
            stated.pop("reasoning_effort", None)
        return profile
    del stated["reasoning_effort"]
    group, option = offered
    if group in normalize_variation_selections(picked, preset):
        return profile
    selections = {**profile.selected_variations, group: option}
    return _profile_with_backend(
        preset, load_backends().get(preset.provider), selections
    )


def _picked_profile(
    llm: str, stated: dict[str, str], provider: str
) -> tuple[LLMProfile | None, dict[str, str]]:
    """The model the user picked and the options picked with it.

    ``provider``, from the config, only tells models of the same bare name apart.
    """
    base, picked = parse_variation_selector(llm)
    if "/" in base and (provider, base) not in _all_preset_definitions():
        provider = ""
    elif provider and _get_preset_definition(base, provider) is None:
        provider = ""
    selections = picked
    preset = _get_preset_definition(base, provider) if stated else None
    if preset is not None:
        backend = load_backends().get(preset.provider)
        preset = _with_builtin_reasoning(preset, backend)
        selections = offered_selections(stated, picked, preset)
    return _get_profile_from_selector(base, selections, provider), picked


def _offering(profile: LLMProfile) -> LLMPreset | None:
    """The preset that ``profile`` came from, with every group it offers."""
    preset = _all_preset_definitions().get((profile.provider, profile.name))
    if preset is None:
        return None
    return _with_builtin_reasoning(preset, load_backends().get(preset.provider))


def _login_provider_for(profile_or_data: dict[str, Any] | LLMProfile) -> str:
    """Return the provider name a caller should authenticate against."""
    if isinstance(profile_or_data, LLMProfile):
        if profile_or_data.provider:
            return profile_or_data.provider
        return _legacy_provider_from_data(profile_or_data.to_dict())
    return profile_or_data.get("provider", "") or _legacy_provider_from_data(
        profile_or_data
    )


def choose_login_of(selector: str | None) -> None:
    """The user named this model, so a login that its provider needs may be read."""
    if not selector:
        return
    try:
        profile = get_profile(selector)
    except ValueError:
        return
    if profile is not None:
        login_consent.choose(profile.provider)


def provider_available(provider: str) -> bool:
    """Whether a login or key for ``provider`` is there and may be used."""
    return _is_available(provider)


def _is_available(
    provider_name: str, backends: dict[str, LLMBackend] | None = None
) -> bool:
    if not provider_name:
        return False
    if backends is None:
        backends = load_backends()
    backend = backends.get(provider_name)
    if backend and backend.backend_type == "codex":
        if backend.base_url:
            # A custom Responses endpoint uses API-key auth instead of OAuth.
            return bool(
                usable_key(provider_name, backend.api_key_env, backend.base_url)
            )
        # The built-in Codex endpoint requires a cached OAuth token.
        return CodexTokens.load() is not None
    if provider_name == "codex":
        return CodexTokens.load() is not None
    if backend and backend.backend_type == "grok-subscription":
        return GrokTokens.available()
    if provider_name == "grok-subscription":
        return GrokTokens.available()
    if backend:
        descriptor = package_backend(backend.backend_type)
        if descriptor is not None and descriptor.manages_own_credentials:
            return True
        # A package decides itself whether its server needs a key.
        address = backend.base_url if descriptor is None else ""
        return bool(usable_key(provider_name, backend.api_key_env, address))
    if provider_name in PROVIDER_KEY_MAP:
        return bool(get_api_key(provider_name))
    return False


@profile_snapshot()
def list_all() -> list[dict[str, Any]]:
    """List resolved presets, with user entries overriding exact built-in keys."""
    result: list[dict[str, Any]] = []
    saved = load_presets()
    backends = load_backends()
    availability: dict[str, bool] = {}
    owners: dict[str, str | None] = {}
    titles = {
        name: provider_title(name) or title_at(name, backend.base_url)
        for name, backend in backends.items()
    }

    def _exclusive_to(backend_type: str) -> str | None:
        if backend_type not in owners:
            owners[backend_type] = exclusive_to(backend_type)
        return owners[backend_type]

    def _available(provider: str) -> bool:
        if provider not in availability:
            availability[provider] = _is_available(provider, backends)
        return availability[provider]

    def _entry(
        profile: LLMProfile, preset: LLMPreset | None, source: str
    ) -> dict[str, Any]:
        return {
            "name": profile.name,
            "model": profile.model,
            "provider": profile.provider,
            "login_provider": profile.provider,
            "provider_title": titles.get(profile.provider, ""),
            "backend_type": profile.backend_type,
            "exclusive_to": _exclusive_to(profile.backend_type),
            # a login that waits is used once one of its models is chosen
            "available": _available(profile.provider)
            or login_consent.waiting(profile.provider),
            "source": source,
            "max_context": profile.max_context,
            "context_window": profile.context_window,
            "max_output": profile.max_output,
            "temperature": profile.temperature,
            "reasoning_effort": profile.reasoning_effort or "",
            "service_tier": profile.service_tier or "",
            "extra_body": profile.extra_body or {},
            "retry_policy": profile.retry_policy,
            "base_url": profile.base_url or "",
            "api_dialect": preset.api_dialect if preset else None,
            "effective_api_dialect": configured_api_dialect(
                profile.backend_type, profile.selected_api_dialect, profile.base_url
            ),
            "variation_groups": deepcopy(
                in_order(preset.variation_groups if preset else {})
            ),
            "selected_variations": dict(profile.selected_variations or {}),
            "background": bool(preset and preset.background),
            "takes": profile.takes,
            "price": preset.price if preset else None,
            # whether KT or a package ships a model of this name, also under a changed one
            "built_in": (profile.provider, profile.name) in catalog,
            # the model to take instead of one that is kept for old configs
            "successor": successor_of(profile.provider, profile.name),
        }

    catalog, front = get_all_presets(), front_presets()
    for (provider, _), preset in saved.items():
        backend = backends.get(provider)
        effective = _with_builtin_reasoning(preset, backend, catalog, is_user=True)
        profile = _profile_with_backend(effective, backend)
        entry = _entry(profile, effective, "user")
        if backend is None:
            entry.update(provider_missing=True, available=False)
        result.append(entry)

    for (provider, name), data in catalog.items():
        if (provider, name) in saved:
            continue
        preset = _preset_from_data(name, data, provider)
        profile = _resolve_preset(preset, backends, catalog=catalog, is_user=False)
        if profile is not None:
            result.append(_entry(profile, preset, "preset"))

    # The default may name variations; the model it means is the part before them.
    default = _default_model(_available).split("@", 1)[0]
    default_provider, default_bare = _split_provider_prefix(default)
    for entry in result:
        is_default = False
        if default:
            if default_provider:
                is_default = (
                    entry["provider"] == default_provider
                    and entry["name"] == default_bare
                )
            else:
                is_default = entry["name"] == default or entry["model"] == default
        entry["is_default"] = is_default
        # whether a list shows it at once, and not only behind "more" or a search
        entry["front"] = (
            is_default
            or entry["source"] == "user"
            or (entry["provider"], entry["name"]) in front
        )
    return result
