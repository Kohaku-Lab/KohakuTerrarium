"""Prompt Injector Plugin — tell the model more than its prompt file does.

Demonstrates:
  - get_prompt_content: text for the system prompt; when it changes, KT tells the
    model the difference beside the newest message
  - pre_llm_call: change the messages of one request

Providers cache a conversation from its beginning, so whatever changes often must
stand at the end. That is why the time is not part of the prompt.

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
          rules_file: RULES.md      # read again before each request
          inject_timestamp: true
"""

import time
from pathlib import Path

from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext


class PromptInjectorPlugin(BasePlugin):
    """Add rules to the prompt and the time to each request."""

    name = "prompt_injector"
    priority = 90  # Late execution places this text after that of other plugins.

    def __init__(
        self,
        rules: list[str] | None = None,
        rules_file: str = "",
        inject_timestamp: bool = False,
    ):
        super().__init__()
        self._rules = rules or []
        self._rules_file = rules_file
        self._inject_timestamp = inject_timestamp

    def get_prompt_content(self, context: PluginContext) -> str | None:
        """The rules as they are now; the same text while nothing changed."""
        lines = [f"- {rule}" for rule in self._rules]
        if self._rules_file:
            path = Path(context.working_dir) / self._rules_file
            if path.is_file():
                lines.append(path.read_text(encoding="utf-8").strip())
        return "## Rules\n\n" + "\n".join(lines) if lines else None

    async def pre_llm_call(self, messages: list[dict], **kwargs) -> list[dict] | None:
        """Add the time behind the newest message, for this request only."""
        if not self._inject_timestamp:
            return None
        now = time.strftime("%Y-%m-%d %H:%M:%S %Z")
        return [*messages, {"role": "user", "content": f"[Current time: {now}]"}]
