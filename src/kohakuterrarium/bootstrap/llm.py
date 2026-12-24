"""
Resolve LLM profiles and legacy inline settings into provider instances.
"""

from dataclasses import MISSING, fields
from typing import Any

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.llm.base import LLMConfig, LLMProvider
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN
from kohakuterrarium.llm.demo.profile import demo_language
from kohakuterrarium.llm.profiles import api_keys as _api_keys, login_consent
from kohakuterrarium.llm.profiles.api_keys import (
    PROVIDER_KEY_MAP,
    backend_api_key,
    check_keys_readable,
    usable_key,
)
from kohakuterrarium.llm.profiles.backend_registry import (
    BUILTIN_BACKEND_TYPES,
    INTERNAL_BACKEND_TYPES,
    PackageBackendError,
    ensure_unbound,
    load_backend_class,
    package_backend,
)
from kohakuterrarium.llm.profiles.backends import check_profiles_readable
from kohakuterrarium.llm.profiles.resolve import (
    LLMProfile,
    get_default_model,
    profile_to_identifier,
    resolve_controller_llm,
    unresolved_model,
)
from kohakuterrarium.llm.profiles.stated import STATED_KEYS, body_with_tier
from kohakuterrarium.llm.profiles.types import ModelIdentity
from kohakuterrarium.llm.scripted_model import scripted_factory, scripted_models
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.env_interp import interpolate_env_vars
from kohakuterrarium.utils.logging import get_logger

DemoProvider = deferred("kohakuterrarium.llm.demo.provider:DemoProvider")

logger = get_logger(__name__)


def _resolved_base_url(profile: LLMProfile) -> str | None:
    """Resolve a profile URL against the current environment at provider creation."""
    raw = (getattr(profile, "base_url", "") or "").strip()
    if not raw:
        return None
    resolved = interpolate_env_vars(raw).strip()
    if "${" in raw and not resolved:
        logger.warning(
            "base_url env interpolation resolved to empty",
            profile=getattr(profile, "name", "?"),
            raw=raw,
        )
    return resolved or None


_AGENT_CONFIG_FIELDS = {field.name: field for field in fields(AgentConfig)}


def _agent_config_default(field_name: str) -> Any:
    field = _AGENT_CONFIG_FIELDS[field_name]
    if field.default is not MISSING:
        return field.default
    if field.default_factory is not MISSING:
        return field.default_factory()
    return MISSING


def _is_meaningful_config_value(field_name: str, value: Any) -> bool:
    """Return whether an inline value differs meaningfully from its default."""
    if value is None:
        return False

    default = _agent_config_default(field_name)
    if isinstance(value, str):
        return value != "" and value != default
    if isinstance(value, dict):
        return bool(value)
    return value != default


def create_llm_provider(
    config: AgentConfig,
    llm: str | None = None,
) -> LLMProvider:
    """Resolve profiles first, then fall back to legacy inline settings.

    Args:
        config: Agent configuration.
        llm: Optional profile, preset, or ``provider/model[@variations]`` selector.
    """
    login_consent.ensure_recorded()
    controller_data = _extract_controller_data(config)
    llm = llm or picked_model(config)
    profile = resolve_controller_llm(controller_data, llm)

    if profile:
        return _create_from_profile(profile)

    named = llm or controller_data.get("llm")
    if not named and "model" not in controller_data:
        named = get_default_model()
    provider = "" if llm else controller_data.get("provider", "")
    if named:
        raise unresolved_model(named, provider)

    # Inline controller fields remain a compatibility fallback.
    return _create_from_inline(config)


def coerce_llm_provider(
    llm: "LLMProvider | LLMProfile | str | None",
    config: AgentConfig,
) -> LLMProvider:
    """Normalize every supported ``llm=`` form to a provider instance.

    ``None`` resolves configuration, strings select a profile or model, profiles
    instantiate directly, and provider-like objects with ``chat`` pass through.

    Raises:
        TypeError: For any other type.
        LLMNotConfiguredError or ValueError: Resolution failed.
    """
    if llm is None:
        return create_llm_provider(config)
    if isinstance(llm, str):
        return create_llm_provider(config, llm)
    if isinstance(llm, LLMProfile):
        return _create_from_profile(llm)
    if callable(getattr(llm, "chat", None)):
        return llm
    raise TypeError(
        f"llm= accepts a provider instance, a selector string, an "
        f"LLMProfile, or None — got {type(llm).__name__}"
    )


def _extract_controller_data(config: AgentConfig) -> dict[str, Any]:
    """Extract only meaningful controller overrides for profile resolution."""
    data: dict[str, Any] = {}

    for field_name in (
        "model",
        "provider",
        "variation_selections",
        "variation",
        "auth_mode",
        "temperature",
        "max_tokens",
        "reasoning_effort",
        "service_tier",
        "extra_body",
        "retry_policy",
    ):
        value = getattr(config, field_name)
        if _is_meaningful_config_value(field_name, value):
            data[field_name] = dict(value) if isinstance(value, dict) else value

    llm_ref = getattr(config, "llm_profile", None)
    if llm_ref:
        data["llm"] = llm_ref
    return data


def picked_model(config: AgentConfig) -> str | None:
    """The selector the user picked for this creature, when the config keeps one."""
    return (config.llm_profile or None) if config.llm_is_picked else None


def stated_knobs(config: AgentConfig) -> dict[str, Any]:
    """The effort and temperature the config writes, which count for every model."""
    stated = {
        "temperature": config.temperature,
        "reasoning_effort": config.reasoning_effort,
    }
    return {key: value for key, value in stated.items() if value not in (None, "")}


def stated_of_own_model(config: AgentConfig) -> dict[str, Any]:
    """All that the config writes about the model it runs unless another is picked."""
    written = _extract_controller_data(config)
    return {k: v for k, v in written.items() if k in STATED_KEYS} | stated_knobs(config)


def config_names_llm(config: AgentConfig) -> bool:
    """Return whether the config selects its own model or profile."""
    data = _extract_controller_data(config)
    return "llm" in data or "model" in data


def _create_from_profile(profile: LLMProfile) -> LLMProvider:
    """Instantiate the provider described by a resolved profile.

    Raises:
        ExternalBackendBindingError: The profile's backend runs its own creature.
    """
    ensure_unbound(profile.backend_type)
    logger.info(
        "Using LLM profile",
        profile=profile.name,
        model=profile.model,
        provider=profile.provider,
        backend_type=profile.backend_type,
    )

    if package_backend(profile.backend_type) is not None:
        provider = load_backend_class(profile.backend_type).from_profile(profile)
        provider._profile_max_context = profile.max_context
        _apply_backend_native_identity(provider, profile)
        return provider
    if profile.backend_type and profile.backend_type not in (
        BUILTIN_BACKEND_TYPES | INTERNAL_BACKEND_TYPES
    ):
        raise PackageBackendError(
            f"Backend type {profile.backend_type!r} of profile {profile.name!r} "
            "is not built in and no installed package provides it"
        )

    key_env = profile.api_key_env or (
        PROVIDER_KEY_MAP.get(profile.provider, "") if not profile.base_url else ""
    )
    if profile.backend_type == "fake_test":
        # This backend validates the full credential path without network access.
        api_key = backend_api_key(profile.provider, key_env)
        if not api_key:
            raise ValueError(
                f"API key not found for fake_test profile '{profile.name}' "
                f"(provider={profile.provider!r}) — this is the credential "
                "resolution path under test; set the key on the host."
            )
        from kohakuterrarium.testing.fake_llm_provider import FakeLLMProvider

        script_path = (profile.extra_body or {}).get("script_path") or None
        provider = FakeLLMProvider(
            api_key=api_key,
            model=profile.model or "fake-echo",
            script_path=str(script_path) if script_path else None,
        )
        provider._profile_max_context = profile.max_context
        _apply_backend_native_identity(provider, profile)
        return provider

    if profile.backend_type == "demo":
        provider = DemoProvider(demo_language(profile.name))
        provider._profile_max_context = profile.max_context
        _apply_backend_native_identity(provider, profile)
        return provider

    if profile.backend_type == "codex":
        from kohakuterrarium.llm.codex.provider import CodexOAuthProvider

        # A custom base URL requires API-key auth; the default endpoint uses OAuth.
        codex_base_url = _resolved_base_url(profile)
        codex_key: str | None = None
        if codex_base_url:
            codex_key = usable_key(profile.provider, key_env, codex_base_url) or None
            if not codex_key:
                login = to_run(f"kt login {profile.provider or profile.name}", "'")
                raise LLMNotConfiguredError(
                    f"API key required for the custom OpenAI Responses "
                    f"endpoint '{profile.name}' ({codex_base_url}). Set it "
                    f"via {login} or "
                    f"the {profile.api_key_env or 'provider'} key."
                )
        provider = CodexOAuthProvider(
            model=profile.model,
            reasoning_effort=profile.reasoning_effort or "medium",
            service_tier=profile.service_tier or None,
            retry_policy=getattr(profile, "retry_policy", None),
            api_key=codex_key,
            base_url=codex_base_url,
            extra_body=getattr(profile, "extra_body", None) or None,
        )
        provider._profile_max_context = profile.max_context
        _apply_backend_native_identity(provider, profile)
        return provider

    if profile.backend_type == "grok-subscription":
        from kohakuterrarium.llm.grok.provider import GrokSubscriptionProvider

        provider = GrokSubscriptionProvider(
            model=profile.model,
            temperature=profile.temperature,
            max_tokens=profile.max_output or None,
            retry_policy=getattr(profile, "retry_policy", None),
            extra_body=getattr(profile, "extra_body", None) or None,
        )
        provider._profile_max_context = profile.max_context
        _apply_backend_native_identity(provider, profile)
        return provider

    api_key = usable_key(profile.provider, key_env, profile.base_url)
    if not api_key:
        # Workers use the controller's identity store as the canonical key source.
        if _api_keys._resolver is not None:
            raise ValueError(
                f"API key not found for profile '{profile.name}' (worker "
                f"mode).  The controller's identity store is the only "
                f"source — set the key on the host via "
                f"``POST /api/settings/keys`` or ``kt login "
                f"{profile.provider or 'openai'}`` (on the host).  The "
                f"worker's own env / file is intentionally NOT consulted."
            )
        check_keys_readable()
        login = to_run(f"kt login {profile.provider or 'openai'}", "'")
        raise ValueError(
            f"API key not found for profile '{profile.name}'. "
            f"Use {login} or set "
            f"{profile.api_key_env or 'OPENAI_API_KEY'} environment variable."
        )

    retry_policy = getattr(profile, "retry_policy", None)
    if profile.backend_type == "litellm":
        # Keep the optional LiteLLM dependency out of minimal installations.
        from kohakuterrarium.llm.litellm_provider import LiteLLMProvider

        provider = LiteLLMProvider(
            model=profile.model,
            api_key=api_key or None,
            config=LLMConfig(
                model=profile.model,
                temperature=profile.temperature,
                max_tokens=profile.max_output or None,
            ),
        )
        provider._profile_max_context = profile.max_context
        _apply_backend_native_identity(provider, profile)
        return provider

    base_url = _resolved_base_url(profile)
    if profile.backend_type == "anthropic":
        from kohakuterrarium.llm.anthropic.provider import AnthropicProvider

        provider = AnthropicProvider(
            api_key=api_key,
            base_url=base_url,
            model=profile.model,
            temperature=profile.temperature,
            max_tokens=profile.max_output or None,
            extra_body=profile.extra_body or None,
            service_tier=profile.service_tier or None,
            retry_policy=retry_policy,
        )
    else:
        from kohakuterrarium.llm.openai.provider import OpenAIProvider

        provider = OpenAIProvider(
            api_dialect=profile.selected_api_dialect,
            api_key=api_key,
            base_url=base_url,
            model=profile.model,
            temperature=profile.temperature,
            max_tokens=profile.max_output or None,
            extra_body=body_with_tier(profile.extra_body, profile.service_tier) or None,
            retry_policy=retry_policy,
        )
    provider._profile_max_context = profile.max_context
    # Retain the credential lookup key independently of native-tool identity.
    if profile.provider:
        provider._credential_provider = profile.provider
        provider._credential_env = key_env
    _apply_backend_native_identity(provider, profile)
    return provider


def _apply_backend_native_identity(provider: LLMProvider, profile: LLMProfile) -> None:
    """Apply canonical selector, known window, backend identity, and tool capabilities."""
    if isinstance(profile, LLMProfile):
        provider._model_identity = ModelIdentity.from_profile(profile)
        provider._llm_identifier = profile_to_identifier(profile)
        provider._profile_context_window = profile.context_window
    backend_name = getattr(profile, "backend_provider_name", "")
    if backend_name:
        provider.provider_name = backend_name
    backend_tools = getattr(profile, "backend_native_tools", None)
    if backend_tools is not None:
        # An explicit empty list disables every provider-native tool.
        provider.provider_native_tools = frozenset(backend_tools)


def create_llm_from_profile_name(name: str, **stated: Any) -> LLMProvider:
    """Resolve and instantiate a profile for live model switching.

    ``stated`` is what the creature's config writes; see :func:`stated_knobs`.

    Raises:
        ValueError: If profile not found or API key missing.
    """
    profile = resolve_controller_llm(stated, llm=name)
    if not profile:
        raise unresolved_model(name)
    return _create_from_profile(profile)


def _create_from_inline(config: AgentConfig) -> LLMProvider:
    """Create a provider from legacy inline controller fields."""
    if not config.model:
        check_profiles_readable()
        setup = to_run("kt setup", "'")
        raise LLMNotConfiguredError(
            f"{NO_MODEL_CHOSEN}. "
            f"Run {setup} in a terminal to connect one and make it the default, "
            "or add 'llm: <profile>' to your creature config."
        )

    if config.auth_mode == "codex-oauth":
        from kohakuterrarium.llm.codex.provider import CodexOAuthProvider

        provider = CodexOAuthProvider(
            model=config.model,
            reasoning_effort=config.reasoning_effort or "medium",
            service_tier=config.service_tier,
            retry_policy=config.retry_policy,
            extra_body=config.extra_body or None,
        )
        logger.info(
            "Using Codex OAuth provider (ChatGPT subscription)",
            model=config.model,
        )
        return provider

    # Only explicit Anthropic auth selects its native transport for legacy configs.
    api_key = config.get_api_key()
    if not api_key:
        env_hint = (
            f"Set the {config.api_key_env} environment variable."
            if config.api_key_env
            else "Configure an api_key_env in the agent config or use "
            + to_run("kt login <provider>", "'")
            + "."
        )
        raise LLMNotConfiguredError(
            f"API key not found for inline model {config.model!r}. {env_hint}"
        )

    if config.auth_mode == "anthropic":
        from kohakuterrarium.llm.anthropic.provider import AnthropicProvider

        return AnthropicProvider(
            api_key=api_key,
            base_url=config.base_url or None,
            model=config.model,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            extra_body=config.extra_body or None,
            service_tier=config.service_tier,
            retry_policy=config.retry_policy,
        )

    from kohakuterrarium.llm.openai.provider import OpenAIProvider

    return OpenAIProvider(
        api_key=api_key,
        base_url=config.base_url,
        model=config.model,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        extra_body=body_with_tier(config.extra_body, config.service_tier) or None,
        retry_policy=config.retry_policy,
    )


# Every other module imports the factories from here, so this covers all of them.
if scripted_models():
    create_llm_provider = create_llm_from_profile_name = _create_from_profile = (
        scripted_factory()
    )
