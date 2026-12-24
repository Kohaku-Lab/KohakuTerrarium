"""Runtime builder helpers for SubAgentManager."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.compact.config import CompactConfig, compact_config
from kohakuterrarium.core.compact.manager import CompactManager
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.llm.base import LLMProvider, fork_llm
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.modules.subagent.base import SubAgent
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.model_resolve import (  # noqa: F401
    resolve_subagent_llm as resolve_llm,
)
from kohakuterrarium.utils.file.guard import FileReadState
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def child_tool_context(builder, child, forked):
    """The parent's context for tools of ``child``, with a record of its own reads.

    A fork also goes by its own name.
    """
    read_state = FileReadState()

    def build():
        context = builder()
        return replace(
            context,
            agent_name=child.config.name if forked else context.agent_name,
            file_read_state=read_state,
            runtime_services=dict(context.runtime_services),
        )

    return build


def build_plugin_manager(
    config: SubAgentConfig,
    loader: ModuleLoader,
    default_plugin_specs: list[dict[str, Any]],
    *,
    strict: bool = False,
    init_plugins: Callable[..., Any] | None = None,
):
    """Build a per-run manager from inline, catalog, and inherited plugins.

    ``init_plugins`` is :func:`kohakuterrarium.bootstrap.plugins.init_plugins`,
    from whoever assembles the agent; without it there are no plugins to have.
    """
    inline = list(getattr(config, "plugins", []) or [])
    if init_plugins is None:
        if inline or config.default_plugins or default_plugin_specs:
            raise RuntimeError(
                f"Sub-agent {config.name!r} has plugins, and nothing here loads them"
            )
        return None
    return init_plugins(
        inline,
        loader,
        default_plugins=config.default_plugins,
        default_plugin_specs=default_plugin_specs,
        strict=strict,
    )


async def load_and_wrap_plugins(
    plugin_manager: Any,
    subagent: SubAgent,
    llm: LLMProvider,
    agent_path: Path | None,
    *,
    strict: bool = False,
) -> None:
    """Load plugins without rebinding tools shared with the parent registry."""
    if not plugin_manager:
        return
    ctx = PluginContext(
        agent_name=subagent.config.name,
        working_dir=agent_path or Path.cwd(),
        model=getattr(llm, "model", getattr(getattr(llm, "config", None), "model", "")),
        _host_agent=subagent,
    )
    await plugin_manager.load_all(ctx, strict=strict)


# A sub-agent has fewer and longer turns than a creature.
_COMPACT_DEFAULTS = {
    "threshold": 0.75,
    "keep_recent_turns": 4,
    "cooldown_seconds": 20.0,
}


def build_compact_manager(
    config: SubAgentConfig, llm: LLMProvider
) -> CompactManager | None:
    """Create a CompactManager for a sub-agent that opts in, or has little context."""
    room = room_of(llm)
    if not config.compact and not room.small:
        return None
    window = room.tokens or CompactConfig.max_tokens
    cm = CompactManager(compact_config(config.compact, window, **_COMPACT_DEFAULTS))
    # Beside the turns of the sub-agent, which reads the usage of its own provider.
    cm._llm = fork_llm(llm)
    cm._agent_name = config.name
    return cm
