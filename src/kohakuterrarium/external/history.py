"""History edits and prompt refreshes for ``ExternalCreature``.

The harness owns the conversation, so regenerate / edit / rewind and
continuing from another branch are refused unless the subclass declares
``history_edit`` (and then overrides those methods itself). A prompt refresh
tells a ``system_prompt`` harness the new prompt.
"""

import asyncio
from typing import Any

from kohakuterrarium.core.conversation.continuation import (
    live_branch_path,
    normalize_branch_view,
)
from kohakuterrarium.errors import ExternalCreatureUnsupportedError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ExternalHistoryMixin:
    """Refuse KT-side history mutation; forward prompt refreshes."""

    config: Any

    def _init_external_history_state(self) -> None:
        self._external_prompt_seen: str | None = None
        self._prompt_change_tasks: set[asyncio.Task] = set()

    def _refuse_history(self, operation: str) -> ExternalCreatureUnsupportedError:
        return ExternalCreatureUnsupportedError(
            f"{operation} is not supported by this creature: "
            f"{self.config.name!r} is driven by an external harness that owns "
            "its conversation history"
        )

    async def regenerate_last_response(self, **kwargs: Any) -> None:
        raise self._refuse_history("Regenerate")

    async def edit_and_rerun(self, *args: Any, **kwargs: Any) -> bool:
        raise self._refuse_history("Editing a message")

    async def rewind_to(self, message_idx: int) -> None:
        raise self._refuse_history("Rewind")

    async def select_branch(
        self, turn_index: int | None = None, branch_id: int | None = None
    ) -> int:
        raise self._refuse_history("Switching branches")

    async def inject_input(self, content: Any, *args: Any, **kwargs: Any) -> bool:
        """Accept input on the live branch only; another branch is a history switch."""
        view = normalize_branch_view(kwargs.get("branch_view"))
        if view and not self.supports("history_edit"):
            current = live_branch_path(self)
            if any(current.get(turn) != branch for turn, branch in view.items()):
                raise self._refuse_history("Continuing from another branch")
        return await super().inject_input(content, *args, **kwargs)

    def refresh_system_prompt(self) -> None:
        before = self._external_prompt_seen
        super().refresh_system_prompt()
        if not self.supports("system_prompt") or getattr(self, "host", None) is None:
            return
        prompt = self.host.system_prompt()
        if prompt == before:
            return
        self._external_prompt_seen = prompt
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(self._notify_prompt_changed(prompt))
        self._prompt_change_tasks.add(task)
        task.add_done_callback(self._prompt_change_tasks.discard)

    async def _notify_prompt_changed(self, prompt: str) -> None:
        try:
            await self.system_prompt_changed(prompt)
        except Exception as exc:
            logger.warning(
                "system_prompt_changed() failed",
                creature=self.config.name,
                error=str(exc),
            )
