"""Runtime extension injection — ``add_tool`` / ``add_plugin`` /
``add_subagent`` / ``remove_subagent``.

Each runtime registration method performs the associated registry, lifecycle,
and prompt bookkeeping needed to make an extension immediately usable.
"""

from typing import Any

from kohakuterrarium.core.agent.given import check_plugins, check_tools
from kohakuterrarium.core.agent.observability import wire_plugin_failures
from kohakuterrarium.modules.output.base import OutputModule
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.tool.origin import RUNTIME_ORIGIN, ToolOrigin
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class AgentExtensionsMixin:
    """Mixin providing runtime extension registration for ``Agent``."""

    def add_tool(self, tool: Any, origin: ToolOrigin | None = None) -> None:
        """Register a tool instance — registry + executor + prompt.

        Idempotent on ``tool_name``: re-adding replaces the previous
        instance and its origin.  ``origin`` defaults to ``runtime``.  The
        system prompt's tool list is recomputed so the controller sees
        the new tool.
        """
        check_tools([tool])
        self.registry.register_tool(tool, origin=origin or RUNTIME_ORIGIN)
        self.executor.register_tool(tool)
        self.refresh_system_prompt()
        logger.info("Tool added at runtime", tool_name=tool.tool_name)

    async def add_plugin(self, plugin: Any, *, enabled: bool = True) -> None:
        """Register a plugin instance with full lifecycle wiring.

        The plugin joins the manager (created on demand), its hooks
        apply to the live controller, and — when the agent is already
        running — its ``on_load`` fires immediately (plugins registered
        after ``start()`` used to never receive it).  The aggregated
        system prompt is recomputed so a plugin's ``get_prompt_content``
        contribution enters the live prompt at once (it previously only
        appeared on the next unrelated refresh).
        """
        check_plugins([plugin])
        if self.plugins is None:
            self.plugins = PluginManager()
            self.plugins.bind_host(self)
            wire_plugin_failures(self)
            if hasattr(self, "controller") and self.controller is not None:
                self.controller.plugins = self.plugins
        name = getattr(plugin, "name", "")
        # Replacement keeps re-addition idempotent and removes stale disabled state.
        if name:
            self.plugins.unregister(name)
        self.plugins.register(plugin)
        if not enabled and name:
            self.plugins.disable(name)
        if enabled and self._running and name:
            # load_all already ran at start() — queue + drain on_load now.
            self.plugins._needs_load.add(name)
            await self.plugins.load_pending()
        # Prompt and command updates are atomic so collisions leave no partial install.
        try:
            self.refresh_plugin_tools()
            self.refresh_system_prompt()
            refresh_commands = getattr(self, "refresh_user_commands", None)
            if callable(refresh_commands):
                refresh_commands()
        except Exception:
            if name:
                self.plugins.unregister(name)
            self.refresh_plugin_tools()
            self.refresh_system_prompt()
            raise
        logger.info("Plugin added at runtime", plugin_name=name or "?")

    def add_subagent(self, config: Any) -> None:
        """Register a :class:`SubAgentConfig`; the model can call it next turn."""
        self.subagent_manager.register(config)
        self.refresh_system_prompt()
        logger.info(
            "Sub-agent added at runtime",
            subagent=getattr(config, "name", "?"),
        )

    def remove_subagent(self, name: str) -> bool:
        """Withdraw a sub-agent from the model; its running jobs finish.

        Returns whether it was registered.
        """
        removed = self.subagent_manager.unregister(name)
        if removed:
            self.refresh_system_prompt()
            logger.info("Sub-agent removed at runtime", subagent=name)
        return removed

    async def add_trigger(
        self, trigger: BaseTrigger, trigger_id: str | None = None
    ) -> str:
        """Add and start a trigger on a running agent.

        Returns:
            The trigger_id
        """
        return await self.trigger_manager.add(trigger, trigger_id=trigger_id)

    async def remove_trigger(self, trigger_id_or_trigger: str | BaseTrigger) -> bool:
        """Stop and remove a trigger.

        Args:
            trigger_id_or_trigger: Trigger ID string, or BaseTrigger instance
                                   (for backward compat, searches by identity)

        Returns:
            True if removed
        """
        if isinstance(trigger_id_or_trigger, str):
            return await self.trigger_manager.remove(trigger_id_or_trigger)

        # Legacy callers may pass an instance, which has no stable lookup key.
        for tid, t in self.trigger_manager._triggers.items():
            if t is trigger_id_or_trigger:
                return await self.trigger_manager.remove(tid)
        return False

    def set_output_handler(self, handler: Any, replace_default: bool = False) -> None:
        """Set a custom output handler callback for text chunks."""

        class CallbackOutput(OutputModule):
            def __init__(self, callback: Any):
                self._callback = callback

            async def start(self) -> None:
                pass

            async def stop(self) -> None:
                pass

            async def write(self, text: str) -> None:
                self._callback(text)

            async def write_stream(self, chunk: str) -> None:
                self._callback(chunk)

            async def flush(self) -> None:
                pass

            async def on_processing_start(self) -> None:
                pass

            async def on_processing_end(self) -> None:
                pass

            def on_activity(self, activity_type: str, detail: str) -> None:
                pass

        callback_output = CallbackOutput(handler)
        if replace_default:
            self.output_router.default_output = callback_output
        else:
            self.output_router.add_secondary(callback_output)
