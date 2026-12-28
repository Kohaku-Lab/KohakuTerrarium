"""
Resolve LLM profiles and legacy inline settings into provider instances.
"""

from dataclasses import MISSING, fields
from typing import Any

from kohakuterrarium.bootstrap.problems import config_note
from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.llm.base import LLMProvider
from kohakuterrarium.llm.create import _create_from_profile
from kohakuterrarium.llm.create import (
    create_llm_from_profile_name as create_llm_from_profile_name,
)
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.backends import check_profiles_readable
from kohakuterrarium.llm.profiles.resolve import (
    LLMProfile,
    get_default_model,
    resolve_controller_llm,
    unresolved_model,
)
from kohakuterrarium.llm.profiles.stated import STATED_KEYS, body_with_tier
from kohakuterrarium.llm.profiles.types import model_identity_for
from kohakuterrarium.llm.scripted_model import scripted_factory, scripted_models
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

DemoProvider = deferred("kohakuterrarium.llm.demo.provider:DemoProvider")

logger = get_logger(__name__)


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
        return _telling_unsent(_create_from_profile(profile), config)

    named = llm or controller_data.get("llm")
    if not named and "model" not in controller_data:
        named = get_default_model()
    provider = "" if llm else controller_data.get("provider", "")
    if named:
        raise unresolved_model(named, provider)

    # Inline controller fields remain a compatibility fallback.
    return _telling_unsent(_create_from_inline(config), config)


def _telling_unsent(provider: LLMProvider, config: AgentConfig) -> LLMProvider:
    """``provider``, with a note when it sends no output limit although one is set."""
    if (number := getattr(provider, "unsent_output_limit", None)) is not None:
        key = "max_tokens" if config.max_tokens else "max_output"
        config_note(
            f"`{key}: {number}` has no effect on {model_identity_for(provider).model}: "
            "the ChatGPT login takes no output limit"
        )
    return provider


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
    return data | _fallbacks(config)


def _fallbacks(config: AgentConfig) -> dict[str, Any]:
    """Which of the settings only the default of a variable speaks for."""
    named = list(config.fallback_settings)
    return {"fallbacks": named} if named else {}


def picked_model(config: AgentConfig) -> str | None:
    """The selector the user picked for this creature, when the config keeps one."""
    return (config.llm_profile or None) if config.llm_is_picked else None


def stated_knobs(config: AgentConfig) -> dict[str, Any]:
    """The effort and temperature the config writes, which count for every model."""
    stated = {
        "temperature": config.temperature,
        "reasoning_effort": config.reasoning_effort,
    }
    stated = {key: value for key, value in stated.items() if value not in (None, "")}
    return stated | _fallbacks(config) if stated else stated


def stated_of_own_model(config: AgentConfig) -> dict[str, Any]:
    """All that the config writes about the model it runs unless another is picked."""
    written = _extract_controller_data(config)
    return {k: v for k, v in written.items() if k in STATED_KEYS} | stated_knobs(config)


def config_names_llm(config: AgentConfig) -> bool:
    """Return whether the config selects its own model or profile."""
    data = _extract_controller_data(config)
    return "llm" in data or "model" in data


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
            output_limit=config.max_tokens,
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


# ``llm.create`` does the same for the factories that start from a profile.
if scripted_models():
    create_llm_provider = scripted_factory()
