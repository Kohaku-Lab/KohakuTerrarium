"""Pre-flight validation — answer "is my setup correct?" loudly.

Each helper raises a typed error (:mod:`kohakuterrarium.errors`) on the
first failure, allowing scripts and CI to use validation as a gate::

    import kohakuterrarium as kt

    kt.validate.config("./scoring-agent")          # config parses + base resolves
    kt.validate.llm("openai/gpt-6.2-sol@high")  # profile + credentials resolve
    report = kt.validate.creature("./scoring-agent")  # full build dry-run
    kt.validate.package("./scoring-pack")       # a package and all it lists
    await kt.validate.ping("openai/gpt-6.2-sol")   # one real round-trip

``kt doctor`` and ``kt validate`` are the CLI wrappers over the same functions.
"""

import asyncio
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.bootstrap.llm import (
    _create_from_profile,
    coerce_llm_provider,
    create_llm_provider,
)
from kohakuterrarium.bootstrap.tools import removed_tools
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.errors import (
    ConfigError,
    ExternalBackendBindingError,
    KTError,
    NoModelYetError,
    PackageError,
    UnusableResponseError,
)
from kohakuterrarium.core.compact.config import compact_config
from kohakuterrarium.utils.wording.config_values import told_with
from kohakuterrarium.core.config.load import AgentConfig, load_agent_config
from kohakuterrarium.external.assembly import ExternalCreature
from kohakuterrarium.llm.base import BaseLLMProvider, ToolSchema
from kohakuterrarium.llm.endpoint import is_near
from kohakuterrarium.llm.profiles.backend_registry import (
    bound_backend,
    ensure_unbound,
    load_creature_class,
)
from kohakuterrarium.llm.profiles.backends import check_profiles_readable
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    profile_to_identifier,
    resolve_controller_llm,
    unresolved_model,
)
from kohakuterrarium.package_check import Checked, check as check_package
from kohakuterrarium.terrarium.config import TerrariumConfig, load_terrarium_config
from kohakuterrarium.terrarium.creature.config_notes import notes_of_team
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long a model on this network may take for its first words.
NEAR_SECONDS = 180.0

_TRIAL_TOOL = ToolSchema(
    "note",
    "Write a line into the notes. Use it when the user asks for a note.",
    {
        "type": "object",
        "properties": {"line": {"type": "string"}},
        "required": ["line"],
    },
)


@dataclass
class ValidationReport:
    """Result of a successful :func:`creature` dry-run build.

    ``plugins`` are those that are switched on. ``warnings`` names what the config
    says and KT does not use.
    """

    name: str
    config_path: str
    model_identifier: str
    tools: list[str] = field(default_factory=list)
    plugins: list[str] = field(default_factory=list)
    subagents: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class TeamReport:
    """Result of a successful :func:`terrarium` dry-run build.

    ``warnings`` names what the recipe and the configs of its members say and KT
    does not use.
    """

    name: str
    config_path: str
    creatures: list[ValidationReport] = field(default_factory=list)
    channels: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def config(path: "str | Path") -> AgentConfig:
    """Load an agent config and resolve its package and base-config references."""
    return load_agent_config(path)


def terrarium_config(path: "str | Path") -> TerrariumConfig:
    """Load and validate a terrarium recipe path or package reference."""
    return load_terrarium_config(path)


def llm(selector: str | None = None) -> str:
    """Resolve an LLM selector and construct its provider without a network call.

    Args:
        selector: Profile or preset name, or ``provider/model[@variations]``.
            ``None`` validates the configured default model.

    Returns:
        The canonical ``provider/name[@variations]`` identifier.

    A backend bound to an external creature class is checked by importing
    that class instead; no provider is built for it.

    Raises:
        NoModelYetError: No model is connected and none is named.
        LLMNotConfiguredError: No profile resolves for the selector, or nobody
            is signed in to its subscription.
        ValueError: The profile resolves but credentials are missing.
        ExternalBackendBindingError: The bound creature class is invalid.
    """
    profile = resolve_controller_llm({}, llm=selector)
    if profile is None:
        if named := selector or get_default_model():
            raise unresolved_model(named)
        check_profiles_readable()
        raise NoModelYetError(f"No model is connected yet — run: {to_run('kt setup')}")
    if bound_backend(profile.backend_type) is not None:
        cls = load_creature_class(profile.backend_type)
        if not (isinstance(cls, type) and issubclass(cls, ExternalCreature)):
            raise ExternalBackendBindingError(
                f"Backend {profile.backend_type!r} is bound to "
                f"{cls.__module__}.{cls.__qualname__}, which is not an "
                "ExternalCreature subclass"
            )
    else:
        _check_credentials(_create_from_profile(profile))
    return profile_to_identifier(profile)


def _check_credentials(provider: Any) -> None:
    """Raise when ``provider`` would find no credentials at its first request."""
    check = getattr(provider, "check_credentials", None)
    if check is not None:
        check()


def creature(path: "str | Path", *, llm_binding: Any = None) -> ValidationReport:
    """Build but do not start a creature, validating all configured components.

    The strict headless build resolves config inheritance, the LLM, tools,
    plugins, and sub-agent configs.

    Args:
        path: Creature config folder or package reference.
        llm_binding: Optional provider, selector, or profile that overrides the
            config's LLM binding.

    Returns:
        A :class:`ValidationReport` describing what was built.
    """
    cfg = load_agent_config(path)
    _check_native_tool_support(cfg, llm_binding)
    agent = Agent(
        cfg,
        llm=llm_binding,
        input_module=NoneInput(),
        output_module=NoneOutput(),
        strict=True,
    )
    return _report_of(agent)


async def terrarium(path: "str | Path", *, llm_binding: Any = None) -> TeamReport:
    """Build but do not start the team of a recipe, wired as it would run.

    Args:
        path: Recipe file, its folder, or a package reference.
        llm_binding: Optional provider, selector, or profile for every member.

    Returns:
        A :class:`TeamReport` with one :class:`ValidationReport` for each member.
    """
    recipe = load_terrarium_config(path)
    async with Terrarium() as engine:
        await engine.apply_recipe(
            recipe, llm=llm_binding, start=False, session=False, io="headless"
        )
        members = engine.list_creatures()
        for member in members:
            _check_native_tool_support(member.agent.config, llm_binding)
        return TeamReport(
            name=recipe.name,
            config_path=recipe.place,
            creatures=[_report_of(member.agent) for member in members],
            channels=[channel.name for channel in recipe.channels],
            warnings=notes_of_team(members),
        )


def package(path: "str | Path" = ".") -> Checked:
    """Check a package folder, all it lists, and its creatures and recipes; blocking.

    It need not be installed, and no model is asked. Its code is imported. See
    :func:`kohakuterrarium.package_check.check` for a check that does not raise.

    Raises:
        PackageError: names every fault with its file and line.
    """
    checked = check_package(path)
    if checked.faults:
        told = (f"{one.file}:{one.line}: {one.text}" for one in checked.faults)
        raise PackageError("\n".join(told))
    return checked


def _report_of(agent: Agent) -> ValidationReport:
    """What was built for ``agent``; raises for what would fail at its first turn."""
    cfg = agent.config
    _check_credentials(agent.llm)
    if not isinstance(agent, ExternalCreature):
        with told_with(cfg.config_place):
            compact_config(cfg.compact)
    plugin_names: list[str] = []
    if agent.plugins is not None:
        plugin_names = sorted(
            one["name"] for one in agent.plugins.list_plugins() if one["enabled"]
        )
    return ValidationReport(
        name=cfg.name,
        config_path=str(cfg.agent_path),
        model_identifier=agent.llm_identifier(),
        tools=sorted(agent.registry.list_tools()),
        plugins=plugin_names,
        subagents=sorted(agent.subagent_manager.list_subagents() or []),
        warnings=[*agent.config_notes, *removed_tools(cfg, agent.registry)],
    )


def _check_native_tool_support(cfg: AgentConfig, llm_binding: Any) -> None:
    """Fail a native-format creature bound to a model without tool calling.

    ``tool_format`` defaults to ``native``, so a config that never mentions it
    can still land on a provider that cannot honour it.
    """
    if cfg.tool_format != "native":
        return
    provider = llm_binding if not isinstance(llm_binding, str) else None
    if provider is None:
        return
    supports = getattr(provider, "supports_native_tools", None)
    if supports is None or supports:
        return
    raise ConfigError(
        f"{cfg.name!r} uses tool_format 'native' but its bound model does not "
        "support native tool calling. Set 'tool_format: bracket' on the "
        "controller, or bind a model that does."
    )


async def answers(selector: str, *, timeout: float = 20.0, tool: bool = False) -> str:
    """Send one short request to ``selector`` and return the first text it says.

    The request is not repeated on failure, and the rest of the reply is not awaited.
    With ``tool`` it brings one, and a call of it counts as an answer without text.
    """
    provider = create_llm_provider(AgentConfig(name="_kt_answers"), selector)
    if isinstance(provider, BaseLLMProvider):
        provider.stop_retrying()
    replies = provider.chat(
        [{"role": "user", "content": "Reply with exactly: ok"}],
        **({"tools": [_TRIAL_TOOL]} if tool else {}),
    )

    async def first() -> str:
        async for piece in replies:
            if isinstance(piece, str) and piece.strip():
                return piece
        if tool and provider.last_tool_calls:
            return ""
        raise UnusableResponseError("The model returned no text.", reason="empty")

    try:
        return await asyncio.wait_for(first(), timeout)
    finally:
        await replies.aclose()
        await provider.close()


class CreatureSilentError(KTError, RuntimeError):
    """A creature whose program did not answer: ``said`` is what it told instead."""

    def __init__(self, said: str, refusal: dict[str, str] | None = None) -> None:
        super().__init__(said)
        self.said = said
        self.refusal = refusal


async def creature_answers(creature: str, *, timeout: float = 180.0) -> str:
    """Ask a creature that a program runs one short question; its answer.

    It works in an empty folder and leaves no session behind.

    Raises:
        CreatureSilentError: The turn failed, or nothing was said.
        TimeoutError: Nothing came within ``timeout`` seconds.
    """
    with tempfile.TemporaryDirectory(
        prefix="kt-answers-", ignore_cleanup_errors=True
    ) as folder:
        agent = await Agent.build(creature, pwd=folder, io="headless")
        async with agent:
            result = await agent.run(
                "Reply with exactly: ok", timeout=timeout, raise_on_error=False
            )
    if result.status == "timeout":
        raise TimeoutError(f"No answer within {timeout:.0f} seconds")
    if not result.ok or not result.text.strip():
        told = result.error_details
        said = told.get("error") or result.error or "The program returned no text."
        raise CreatureSilentError(said, told.get("refusal"))
    return result.text


async def ping(selector_or_provider: Any = None, *, timeout: float = 30.0) -> str:
    """Make one real LLM round trip and return its text response.

    This is the only validator that accesses the network; provider, transport,
    and credential failures propagate. A backend bound to an external creature
    has no model round trip and raises ``ExternalBackendBindingError``.
    """
    cfg = AgentConfig(name="_kt_ping")
    if selector_or_provider is None or isinstance(selector_or_provider, str):
        profile = resolve_controller_llm({}, llm=selector_or_provider)
        if profile is not None:
            ensure_unbound(profile.backend_type, "a ping target")
    provider = coerce_llm_provider(selector_or_provider, cfg)
    if is_near(getattr(provider, "base_url", "") or ""):
        # Its server may have to load the model first.
        timeout = max(timeout, NEAR_SECONDS)
    reply = await asyncio.wait_for(
        provider.chat_complete(
            [{"role": "user", "content": "Reply with exactly: pong"}]
        ),
        timeout=timeout,
    )
    text = getattr(reply, "content", None) or str(reply)
    logger.info("LLM ping ok", model=getattr(provider, "model", ""), reply=text[:80])
    return text
