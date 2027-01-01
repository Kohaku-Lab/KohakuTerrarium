"""Agent constructor classmethods (``Agent.build`` / ``Agent.from_path``).

Public construction and asynchronous context-management helpers for agents.

The constructors return ``cls(...)`` so subclasses retain their concrete type.
"""

import asyncio
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.core.config.load import AgentConfig, load_agent_config
from kohakuterrarium.core.session import Session
from kohakuterrarium.modules.input.base import InputModule
from kohakuterrarium.modules.output.base import OutputModule
from kohakuterrarium.packages.libraries.state import is_wanting
from kohakuterrarium.packages.walk import package_snapshot
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.core.environment import Environment


looked_ahead = deferred("kohakuterrarium.bootstrap.ahead:looked_ahead")
bring_back = deferred("kohakuterrarium.packages.libraries.restore:bring_back")


def _config_ahead(config: AgentConfig | str | Path) -> AgentConfig:
    if isinstance(config, AgentConfig):
        return config
    return load_agent_config.ahead(config)


class AgentConstructMixin:
    """Mixin providing the public construction entry points."""

    async def __aenter__(self) -> "Agent":
        """Start the agent if needed and enter its asynchronous context."""
        if not getattr(self, "is_running", False):
            await self.start()
        return self  # type: ignore[return-value]

    async def __aexit__(self, *exc: Any) -> None:
        await self.stop()

    @classmethod
    async def build(
        cls: "type[Agent]",
        config: "AgentConfig | str | Path",
        *,
        llm: Any = None,
        pwd: str | None = None,
        io: str = "config",
        strict: bool = True,
        tools: list[Any] | None = None,
        plugins: list[Any] | None = None,
        subagents: list[Any] | None = None,
        outputs: "dict[str, OutputModule] | None" = None,
        user_commands: dict[str, Any] | None = None,
        input_module: InputModule | None = None,
        output_module: OutputModule | None = None,
        session: Session | None = None,
        environment: "Environment | None" = None,
        works_at: str | None = None,
        package_tools_here: bool | None = None,
    ) -> "Agent":
        """Build an agent — the canonical programmatic constructor.

        Args:
            config: Agent config folder path, a ``@pkg/...`` package
                reference, or an already-loaded :class:`AgentConfig`.
            llm: LLM binding — a provider instance (e.g. ``ScriptedLLM``),
                a selector string (profile / preset name or
                ``provider/model[@variations]``), an ``LLMProfile``, or
                ``None`` to resolve from the config.
            pwd: Explicit working directory (overrides process cwd).
            io: How much of the config's I/O boots — ``"config"``
                (as declared), ``"none"`` (input suppressed), or
                ``"headless"`` (input suppressed AND default output
                silenced; the batch/programmatic default choice).
                Explicit ``input_module`` / ``output_module`` win over
                ``io``.
            strict: Raise on construction problems (unresolvable LLM,
                unknown tool, broken plugin) instead of degrading
                silently.  Programmatic default; interactive frontends
                pass ``strict=False``.
            tools: Tool INSTANCES (e.g. ``kt.tool(fn)`` adapters) —
                registered before the prompt aggregates.
            plugins: Plugin INSTANCES to register (enabled).
            subagents: ``SubAgentConfig`` instances to register.
            outputs: Extra named outputs ``{name: OutputModule}``.
            user_commands: Extra slash commands ``{name: UserCommand}``.
            input_module: Custom input module (overrides config).
            output_module: Custom output module (overrides config).
            session: Explicit session (creature-private state).
            environment: Shared environment (inter-creature state).
            works_at: Another place its tools work at, such as
                ``user@host:/folder``; empty for this computer whatever
                the config says.
            package_tools_here: With ``works_at``, whether tools of packages that do
                not say where they work go on, on this computer.

        Returns:
            Configured Agent instance (not started — use
            ``async with agent`` or ``await agent.start()``).
        """
        if io not in ("config", "none", "headless"):
            raise ValueError(
                f"io= must be 'config', 'none', or 'headless' — got {io!r}"
            )
        if input_module is None and io in ("none", "headless"):
            input_module = NoneInput()
        if output_module is None and io == "headless":
            output_module = NoneOutput()
        if await asyncio.to_thread(is_wanting):
            await asyncio.to_thread(bring_back)
        config_of = partial(_config_ahead, config)
        async with looked_ahead(config_of, model=llm, pwd=pwd):
            with package_snapshot():
                if not isinstance(config, AgentConfig):
                    config = load_agent_config(config)
                if works_at is not None:
                    config = replace(config, works_at=works_at)
                if package_tools_here is not None:
                    config = replace(config, package_tools_here=package_tools_here)
                return cls(
                    config,
                    llm=llm,
                    pwd=pwd,
                    strict=strict,
                    tools=tools,
                    plugins=plugins,
                    subagents=subagents,
                    outputs=outputs,
                    user_commands=user_commands,
                    input_module=input_module,
                    output_module=output_module,
                    session=session,
                    environment=environment,
                )

    @classmethod
    def from_path(
        cls: "type[Agent]",
        config_path: str,
        *,
        input_module: InputModule | None = None,
        output_module: OutputModule | None = None,
        session: Session | None = None,
        environment: "Environment | None" = None,
        llm: Any = None,
        pwd: str | None = None,
        strict: bool = True,
        tools: list[Any] | None = None,
        plugins: list[Any] | None = None,
    ) -> "Agent":
        """
        Create agent from config directory path (sync low-level
        constructor — prefer :meth:`build` in new code).

        Args:
            config_path: Path to agent config folder or ``@pkg/...`` ref
            input_module: Custom input module (overrides config)
            output_module: Custom output module (overrides config)
            session: Explicit session (creature-private state)
            environment: Shared environment (inter-creature state)
            llm: LLM binding — provider instance, selector string,
                ``LLMProfile``, or None (resolve from config)
            pwd: Explicit working directory (overrides process cwd)
            tools: Tool INSTANCES to register (e.g. ``kt.tool`` adapters)
            plugins: Plugin INSTANCES to register (enabled)

        Returns:
            Configured Agent instance
        """
        with package_snapshot():
            config = load_agent_config(config_path)
            return cls(
                config,
                input_module=input_module,
                output_module=output_module,
                session=session,
                environment=environment,
                llm=llm,
                pwd=pwd,
                strict=strict,
                tools=tools,
                plugins=plugins,
            )
