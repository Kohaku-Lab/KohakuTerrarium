"""Prompt Injector Plugin — inject context into every LLM call.

Demonstrates:
  - pre_llm_call: modify the messages list before it reaches the LLM
  - Dynamic context: inject timestamps, scratchpad data, or environment info
  - Message format: how to add a message to one request

Usage in config.yaml:
    plugins:
      - name: prompt_injector
        type: custom
        module: ./plugins/prompt_injector.py
        class: PromptInjectorPlugin
        options:
          rules:
            - "Always respond in formal English."
            - "Include source references when making factual claims."
          inject_timestamp: true
          inject_cwd: true
"""

import time

from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class PromptInjectorPlugin(BasePlugin):
    """Inject configured rules and runtime context into each LLM request."""

    name = "prompt_injector"
    priority = 90  # Late execution places this context after earlier plugin additions.

    def __init__(
        self,
        rules: list[str] | None = None,
        inject_timestamp: bool = False,
        inject_cwd: bool = False,
    ):
        super().__init__()
        self._rules = rules or []
        self._inject_timestamp = inject_timestamp
        self._inject_cwd = inject_cwd
        self._ctx: PluginContext | None = None

    async def on_load(self, context: PluginContext) -> None:
        self._ctx = context

    async def pre_llm_call(self, messages: list[dict], **kwargs) -> list[dict] | None:
        """Add one message with the enabled rules and context at the end."""
        parts: list[str] = []

        if self._rules:
            parts.append("Rules:\n" + "\n".join(f"- {r}" for r in self._rules))

        if self._inject_timestamp:
            parts.append(f"Current time: {time.strftime('%Y-%m-%d %H:%M:%S %Z')}")
        if self._inject_cwd and self._ctx:
            parts.append(f"Working directory: {self._ctx.working_dir}")

        if not parts:
            return None

        note = {
            "role": "user",
            "content": "[Plugin: prompt_injector]\n" + "\n".join(parts),
        }
        logger.debug("Injected context", parts=len(parts))
        # Everything before the note stays as it was, so the provider's cache holds.
        return [*messages, note]
