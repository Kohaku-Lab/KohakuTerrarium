"""Runtime builder helpers for SubAgentManager."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.compact.config import CompactConfig, compact_config
from kohakuterrarium.core.compact.manager import CompactManager
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.llm.base import LLMProvider, fork_llm
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.modules.subagent.config import SubAgentConfig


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
        for_subagent=True,
    )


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
