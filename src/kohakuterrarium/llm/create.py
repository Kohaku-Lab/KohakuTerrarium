"""Make the provider that a resolved profile describes."""

from typing import Any

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.base import LLMConfig, LLMProvider
from kohakuterrarium.llm.demo.profile import demo_language
from kohakuterrarium.llm.profiles import api_keys as _api_keys
from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.llm.profiles.api_keys import (
    PROVIDER_KEY_MAP,
    backend_api_key,
    usable_key,
)
from kohakuterrarium.llm.profiles.backend_registry import (
    BUILTIN_BACKEND_TYPES,
    INTERNAL_BACKEND_TYPES,
    ensure_unbound,
    load_backend_class,
    missing_backend,
    package_backend,
)
from kohakuterrarium.llm.profiles.resolve import (
    LLMProfile,
    profile_to_identifier,
    resolve_controller_llm,
    unresolved_model,
)
from kohakuterrarium.llm.profiles.stated import body_with_tier
from kohakuterrarium.llm.profiles.types import ModelIdentity
from kohakuterrarium.llm.scripted_model import scripted_factory, scripted_models
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.deferred import deferred, load
from kohakuterrarium.utils.env_interp import interpolate_env_vars
from kohakuterrarium.utils.logging import get_logger

DemoProvider = deferred("kohakuterrarium.llm.demo.provider:DemoProvider")
_ProviderKeys = deferred("kohakuterrarium.llm.keys.using:ProviderKeys")

logger = get_logger(__name__)

# The provider class of each backend type; a profile without a type has that of openai.
_CLASSES = {
    "codex": "kohakuterrarium.llm.codex.provider:CodexOAuthProvider",
    "grok-subscription": "kohakuterrarium.llm.grok.provider:GrokSubscriptionProvider",
    "litellm": "kohakuterrarium.llm.litellm_provider:LiteLLMProvider",
    "anthropic": "kohakuterrarium.llm.anthropic.provider:AnthropicProvider",
    "openai": "kohakuterrarium.llm.openai.provider:OpenAIProvider",
}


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


def import_provider(profile: LLMProfile) -> type | None:
    """The provider class for ``profile``, imported; None for a backend without one.

    Raises what importing it raises.
    """
    kind = profile.backend_type
    if (package := package_backend(kind)) is not None:
        return None if package.is_bound else load_backend_class(kind)
    target = _CLASSES.get(kind or "openai")
    return load(target) if target else None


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
        raise missing_backend(profile.backend_type, profile.name)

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
        provider = load(_CLASSES["codex"])(
            model=profile.model,
            reasoning_effort=profile.reasoning_effort or "medium",
            service_tier=profile.service_tier or None,
            retry_policy=getattr(profile, "retry_policy", None),
            api_key=codex_key,
            base_url=codex_base_url,
            extra_body=getattr(profile, "extra_body", None) or None,
            output_limit=profile.output_limit,
        )
        provider._profile_max_context = profile.max_context
        if codex_key:
            _take_from_list(provider, profile, key_env)
        _apply_backend_native_identity(provider, profile)
        return provider

    if profile.backend_type == "grok-subscription":
        provider = load(_CLASSES["grok-subscription"])(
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
        secret_store.check_keys_readable()
        login = to_run(f"kt login {profile.provider or 'openai'}", "'")
        raise ValueError(
            f"API key not found for profile '{profile.name}'. "
            f"Use {login} or set "
            f"{profile.api_key_env or 'OPENAI_API_KEY'} environment variable."
        )

    retry_policy = getattr(profile, "retry_policy", None)
    base_url = _resolved_base_url(profile)
    if profile.backend_type == "litellm":
        provider = load(_CLASSES["litellm"])(
            model=profile.model,
            api_key=api_key or None,
            base_url=base_url,
            config=LLMConfig(
                model=profile.model,
                temperature=profile.temperature,
                max_tokens=profile.max_output or None,
            ),
        )
        provider._profile_max_context = profile.max_context
        _take_from_list(provider, profile, key_env)
        _apply_backend_native_identity(provider, profile)
        return provider

    if profile.backend_type == "anthropic":
        provider = load(_CLASSES["anthropic"])(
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
        provider = load(_CLASSES["openai"])(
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
        _take_from_list(provider, profile, key_env)
    _apply_backend_native_identity(provider, profile)
    return provider


def _take_from_list(provider: LLMProvider, profile: LLMProfile, env_var: str) -> None:
    """Have ``provider`` take its key from the list of the profile's provider."""
    if profile.provider:
        provider.keys = _ProviderKeys(profile.provider, env_var)


def _apply_backend_native_identity(provider: LLMProvider, profile: LLMProfile) -> None:
    """Apply canonical selector, known window, backend identity, and tool capabilities."""
    if isinstance(profile, LLMProfile):
        provider._model_identity = ModelIdentity.from_profile(profile)
        provider._llm_identifier = profile_to_identifier(profile)
        provider._profile_context_window = profile.context_window
        if profile.takes is not None:
            provider.takes = tuple(profile.takes)
    backend_name = getattr(profile, "backend_provider_name", "")
    if backend_name:
        provider.provider_name = backend_name
    backend_tools = getattr(profile, "backend_native_tools", None)
    if backend_tools is not None:
        # An explicit empty list disables every provider-native tool.
        provider.provider_native_tools = frozenset(backend_tools)


def create_llm_from_profile_name(name: str, **stated: Any) -> LLMProvider:
    """Resolve and instantiate a profile for live model switching.

    ``stated`` is what the creature's config writes; see ``bootstrap.llm.stated_knobs``.

    Raises:
        ValueError: If profile not found or API key missing.
    """
    profile = resolve_controller_llm(stated, llm=name)
    if not profile:
        raise unresolved_model(name)
    return _create_from_profile(profile)


# Every other module imports the factories from here or from ``bootstrap.llm``.
if scripted_models():
    create_llm_from_profile_name = _create_from_profile = scripted_factory()
