"""Runtime extension injection — ``add_tool`` / ``add_plugin`` /
``add_subagent`` / ``remove_subagent`` / ``refresh_system_prompt``.

Each runtime registration method performs the associated registry, lifecycle,
and prompt bookkeeping needed to make an extension immediately usable.
"""

from typing import Any

from kohakuterrarium.core.agent.mcp import sync_mcp_prompt_section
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
        if self.plugins is None:
            self.plugins = PluginManager()
            self.plugins.bind_host(self)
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

    def set_system_prompt_section(self, owner: str, content: str) -> None:
        """Set an owner-managed prompt suffix retained across runtime refreshes."""
        sections = getattr(self, "_managed_prompt_sections", {})
        if content:
            sections[owner] = content
        else:
            sections.pop(owner, None)
        self._managed_prompt_sections = sections
        self.refresh_system_prompt()

    def refresh_system_prompt(self) -> None:
        """Recompute the prompt now, or once when ``one_prompt_refresh`` ends."""
        if getattr(self, "_prompt_refresh_holds", 0):
            self._prompt_refresh_pending = True
            self._prompt_tool_key = None
            return
        self._rebuild_system_prompt()

    def _rebuild_system_prompt(self) -> None:
        """Build the prompt, retaining current owner-managed sections."""
        sync_mcp_prompt_section(self)
        system_prompt = getattr(self, "_system_prompt_override", None)
        if system_prompt is None:
            system_prompt = self._build_aggregated_prompt()
        for section in getattr(self, "_managed_prompt_sections", {}).values():
            system_prompt = system_prompt.rstrip() + "\n\n" + section
        for content in getattr(self, "_system_prompt_appends", []):
            system_prompt += "\n\n" + content
        self._controller_config.system_prompt = system_prompt
        self._prompt_refresh_pending = False
        self._prompt_tool_key = self._visible_tool_key()
        controller = getattr(self, "controller", None)
        conversation = getattr(controller, "conversation", None)
        if conversation is None:
            return
        get_system = getattr(conversation, "get_system_message", None)
        sys_msg = get_system() if callable(get_system) else None
        if sys_msg is not None:
            sys_msg.content = system_prompt

    def follow_working_folder(self) -> None:
        """Rebuild a system prompt that tells of another folder than the present one."""
        told = getattr(self, "_prompt_folder", None)
        if told is not None and told != str(self.executor._working_dir):
            self.refresh_system_prompt()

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
