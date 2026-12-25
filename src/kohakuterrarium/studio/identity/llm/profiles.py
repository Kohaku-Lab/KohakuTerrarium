"""LLM preset (profile) CRUD — list/save/delete user presets.

Wraps :mod:`kohakuterrarium.llm.profiles.resolve` with Studio-facing payloads and
identifier handling. The legacy bare-name delete remains a compatibility shim;
canonical profile identity is ``(provider, name)``.
"""

from typing import Any

from kohakuterrarium.llm.dialect import configured_api_dialect
from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
from kohakuterrarium.llm.profiles.backend_registry import exclusive_to
from kohakuterrarium.llm.profiles.backends import (
    check_profiles_readable,
    profile_snapshot,
)
from kohakuterrarium.llm.profiles.efforts import in_order
from kohakuterrarium.llm.profiles.resolve import (
    create_preset,
    LLMPreset,
    PresetAlreadyExists,
    _get_preset_definition,
    delete_profile,
    get_default_model,
    get_profile,
    list_all,
    load_backends,
    load_presets,
    load_profiles,
    save_profile,
    set_default_model,
)
from kohakuterrarium.studio.identity.llm import _Unset


@profile_snapshot()
def list_profiles_payload() -> list[dict[str, Any]]:
    """Return every user-defined LLM profile as a Studio payload."""
    profiles = load_profiles()
    presets = load_presets()
    return [
        {
            "name": p.name,
            "model": p.model,
            "provider": p.provider,
            "backend_type": p.backend_type,
            "exclusive_to": exclusive_to(p.backend_type),
            "base_url": p.base_url or "",
            "api_dialect": presets[key].api_dialect if key in presets else None,
            "effective_api_dialect": configured_api_dialect(
                p.backend_type, p.selected_api_dialect, p.base_url
            ),
            "api_key_env": p.api_key_env or "",
            "max_context": p.max_context,
            "context_window": p.context_window,
            "background": presets[key].background if key in presets else None,
            "takes": p.takes,
            "price": presets[key].price if key in presets else None,
            "max_output": p.max_output,
            "temperature": p.temperature,
            "reasoning_effort": p.reasoning_effort or "",
            "service_tier": p.service_tier or "",
            "extra_body": p.extra_body or {},
            "variation_groups": (
                in_order(presets[key].variation_groups) if key in presets else {}
            ),
            "selected_variations": p.selected_variations or {},
            **(
                {"provider_missing": True, "available": False}
                if not p.backend_type
                else {}
            ),
        }
        for key, p in profiles.items()
    ]


def list_user_profile_keys() -> list[tuple[str, str]]:
    """Return the ``(provider, name)`` keys of all user-defined profiles."""
    return list(load_profiles().keys())


def split_identifier(name: str) -> tuple[str, str]:
    """Split a qualified or bare profile identifier into provider and name."""
    if "/" in name:
        prov, bare = name.split("/", 1)
        return prov, bare
    return "", name


def get_profile_for_identifier(identifier: str) -> Any:
    """Resolve ``provider/name`` or bare ``name`` to a :class:`LLMProfile`.

    Raises ``ValueError`` when the bare-name lookup is ambiguous.
    """
    provider, bare = split_identifier(identifier)
    return get_profile(bare, provider)


def save_profile_record(
    name: str,
    model: str,
    provider: str,
    max_context: int = 128000,
    max_output: int = 16384,
    temperature: float | None = None,
    reasoning_effort: str = "",
    service_tier: str = "",
    extra_body: dict[str, Any] | None = None,
    variation_groups: dict[str, dict[str, dict[str, Any]]] | None = None,
    context_window: int | None = None,
    provider_native_tools: list[str] | None = None,
    context_aliases: dict[str, int] | None = None,
    *,
    create_only: bool = False,
    api_dialect: str | None | _Unset = _Unset.VALUE,
    catalog_model_id: str | None = None,
    background: bool | None = None,
    takes: list[str] | None | _Unset = _Unset.VALUE,
    price: dict[str, float] | None | _Unset = _Unset.VALUE,
) -> LLMPreset:
    """Validate and persist a preset, raising ``ValueError`` for bad input.

    An omitted ``context_window`` keeps the one the stored or built-in preset has;
    so do its context aliases and a legacy ``context`` group it was folded from.
    An omitted ``api_dialect`` preserves the override; ``None`` clears it. The same
    holds for ``takes``, what the model gets beside text, and ``price``, what the user
    pays for it.
    An omitted ``background`` or ``provider_native_tools`` keeps what is saved.
    A create-only catalog save conflicts if another client saved a matching alias.
    """
    if not name or not model or not provider:
        raise ValueError("Name, model, and provider are required")
    if catalog_model_id is not None and (
        not create_only or not catalog_model_id.strip() or catalog_model_id != model
    ):
        raise ValueError(
            "A catalog save requires create_only and its original model ID"
        )
    check_profiles_readable()
    if provider not in load_backends():
        raise ValueError(f"Provider not found: {provider}")
    stored = None if create_only else _get_preset_definition(name, provider)
    if context_window is None:
        context_window = stored.context_window if stored else None
    if provider_native_tools is None and stored is not None:
        provider_native_tools = stored.provider_native_tools
    if takes is _Unset.VALUE:
        takes = stored.takes if stored else None
    if price is _Unset.VALUE:
        price = stored.price if stored else None
    preset = LLMPreset(
        name=name,
        model=model,
        provider=provider,
        max_context=max_context,
        max_output=max_output,
        temperature=temperature,
        reasoning_effort=reasoning_effort or "",
        service_tier=service_tier or "",
        extra_body=extra_body or {},
        variation_groups=variation_groups or {},
        context_window=context_window,
        provider_native_tools=provider_native_tools,
        context_aliases=dict(context_aliases or {}),
        api_dialect=None if api_dialect is _Unset.VALUE else api_dialect,
        background=background,
        takes=takes,
        price=price,
    )
    preset.inherit_context_fold(stored)
    if stored is not None and preset.retry_policy is None:
        # The request has no retry_policy field; an edit must not drop it.
        preset.retry_policy = stored.retry_policy
    if create_only:
        result, created = create_preset(
            preset, reuse_model=catalog_model_id is not None
        )
        if not created:
            raise PresetAlreadyExists(
                "A matching preset now exists. Refresh and choose the saved preset."
            )
        return result
    save_profile(preset, preserve_api_dialect=api_dialect is _Unset.VALUE)
    return preset


def save_discovered_model(
    provider: str, model: DiscoveredModel
) -> tuple[LLMPreset, bool]:
    """Reuse a scoped preset, or create a new one with the discovered defaults."""
    return create_preset(model, provider=provider)


def remove_profile(name: str, provider: str = "") -> bool:
    """Delete a preset by canonical provider and name, reporting if it existed."""
    return delete_profile(name, provider)


def remove_profile_legacy(name: str) -> bool:
    """Delete by bare name only when it resolves unambiguously.

    This compatibility path serves older clients; new callers should use
    :func:`remove_profile` with the canonical provider-qualified identity.
    """
    return delete_profile(name)


def get_preset_definition(name: str, provider: str = "") -> Any:
    return _get_preset_definition(name, provider)


def get_default_model_identifier() -> str:
    return get_default_model()


def set_default_model_identifier(identifier: str) -> None:
    set_default_model(identifier)


def list_all_models() -> list[dict[str, Any]]:
    """Return user and built-in presets resolved against current providers."""
    return list_all()
