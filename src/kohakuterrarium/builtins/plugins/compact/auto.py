"""Trigger context compaction after high-token model calls."""

from typing import Any

from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext


class AutoCompactPlugin(BasePlugin):
    """Trigger the host compact manager after high-token LLM calls."""

    name = "compact.auto"
    listed = False
    priority = 30
    description = (
        "Starts to compact the conversation as soon as an answer leaves it too long, "
        "instead of at the end of the turn."
    )

    def __init__(self) -> None:
        super().__init__()
        self._context: PluginContext | None = None

    async def on_load(self, context: PluginContext) -> None:
        self._context = context

    async def post_llm_call(
        self,
        messages: list[dict],
        response: str,
        usage: dict,
        **kwargs: Any,
    ) -> None:
        manager = self._context.compact_manager if self._context else None
        if manager is not None:
            manager.compact_if_due()
