"""Prompt Injector Plugin — give the model rules and context.

Demonstrates:
  - get_prompt_content: text that always holds, in the system prompt
  - pre_llm_call: text that differs with every request, added at the end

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


class PromptInjectorPlugin(BasePlugin):
    """Tell the model configured rules, the working directory and the time."""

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

    def get_prompt_content(self, context: PluginContext) -> str | None:
        """What always holds, as a part of the system prompt."""
        parts = []
        if self._rules:
            parts.append("Rules:\n" + "\n".join(f"- {rule}" for rule in self._rules))
        if self._inject_cwd:
            parts.append(f"Working directory: {context.working_dir}")
        return "\n".join(parts) or None

    async def pre_llm_call(self, messages: list[dict], **kwargs) -> list[dict] | None:
        """Add the time, which differs with every request, at the end."""
        if not self._inject_timestamp:
            return None
        now = time.strftime("%Y-%m-%d %H:%M:%S %Z")
        # Everything before the note stays as it was, so the provider's cache holds.
        return [*messages, {"role": "user", "content": f"[Current time: {now}]"}]
