"""Turn Journal Plugin: one line per finished turn, kept beside the project.

Demonstrates:
  - PluginContext.conversation: what was said and done, without tool output
  - PluginContext.background_model / record_usage: a model request of the
    plugin's own, counted in the session under its own role
  - PluginContext.creature / data_dir: a file that outlives the session, one
    per project and creature

Usage in config.yaml:
    plugins:
      - name: turn_journal
        type: custom
        module: ./plugins/turn_journal.py
        class: TurnJournalPlugin
"""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.plugin import (
    BasePlugin,
    ConversationRecord,
    PluginContext,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

INSTRUCTIONS = "Say in one line what happened. Name files and decisions."


class TurnJournalPlugin(BasePlugin):
    """Write down what every turn was about."""

    name = "turn_journal"

    def __init__(self, options: dict[str, Any] | None = None):
        super().__init__()
        self._ctx: PluginContext | None = None
        self._last_event = 0
        self._writing: asyncio.Task | None = None

    async def on_load(self, context: PluginContext) -> None:
        self._ctx = context

    async def on_turn_end(self, event: Any, interrupted: bool) -> None:
        """Start writing about the turn; the user does not wait for it."""
        if self._writing is not None:
            await self._writing
        self._writing = asyncio.create_task(self._write_down())

    async def on_agent_stop(self) -> None:
        if self._writing is not None:
            await self._writing

    def journal(self) -> Path:
        """The file of this creature in this project."""
        creature = self._ctx.creature
        folder = self._ctx.data_dir() / creature.project_key
        folder.mkdir(exist_ok=True)
        return folder / f"{creature.name}.md"

    async def _write_down(self) -> None:
        try:
            records = await self._ctx.conversation()
            new = [r for r in records if r.event_id > self._last_event]
            if not new:
                return
            line = await self._summarize(new)
            with self.journal().open("a", encoding="utf-8") as file:
                file.write(f"- {line}\n")
            self._last_event = new[-1].event_id
        except Exception as exc:
            logger.warning("Turn was not written down", error=str(exc))

    async def _summarize(self, records: list[ConversationRecord]) -> str:
        """One line about ``records``, by a small model when there is one."""
        said = "\n".join(f"{r.sender} {r.name}: {r.text}" for r in records)
        model = self._ctx.background_model()
        if model is None:
            return records[0].text.splitlines()[0]
        try:
            reply = await model.llm.chat_complete(
                [
                    {"role": "system", "content": INSTRUCTIONS},
                    {"role": "user", "content": said},
                ]
            )
        finally:
            await model.llm.close()
        self._ctx.record_usage("journal", reply.usage, model.llm)
        return " ".join(reply.content.split())
