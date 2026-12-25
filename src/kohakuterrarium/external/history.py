"""History edits and prompt refreshes for ``ExternalCreature``.

The harness owns the conversation, so regenerate / edit / rewind and
continuing from another branch are refused unless the subclass declares
``history_edit`` (and then overrides those methods itself). A ``system_prompt``
harness hears of a new prompt when that is built anew.
"""

import asyncio
from typing import Any

from kohakuterrarium.core.conversation.sent_prompt import SentPrompt
from kohakuterrarium.errors import ExternalCreatureUnsupportedError
from kohakuterrarium.prompt.sections import Section, compose
from kohakuterrarium.session.conversation.continuation import (
    live_branch_path,
    normalize_branch_view,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ExternalHistoryMixin:
    """Refuse KT-side history mutation; forward a new system prompt."""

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

    def _sent_sections(self) -> list[Section]:
        host = getattr(self, "host", None)
        return host.prompt_sections() if host is not None else self._prompt_sections

    def _sent_prompt(self) -> SentPrompt | None:
        """The record of the prompt the harness has; none when it takes no prompt."""
        if not self.supports("system_prompt"):
            return None
        return super()._sent_prompt()

    def harness_prompt(self) -> str:
        """The prompt the harness works with, or takes when it opens."""
        if self._sent_prompt() is not None:
            prompt = self._system_message().content
        else:
            prompt = compose(self._sent_sections()).strip()
        self._external_prompt_seen = prompt
        return prompt

    def _told_sections(self) -> list[Section]:
        return self._sent_sections()

    def _live_schemas(self) -> list[Any]:
        return []

    def _native_names(self) -> list[str]:
        return []

    def _write_system_prompt(self) -> None:
        super()._write_system_prompt()
        message = self._system_message()
        prompt = message.content.strip()
        if message.content != prompt:
            self.controller.conversation.change(message, content=prompt)
        if not self.supports("system_prompt") or getattr(self, "host", None) is None:
            return
        if prompt == self._external_prompt_seen:
            return
        self._external_prompt_seen = prompt
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(self._notify_prompt_changed(prompt))
        self._prompt_change_tasks.add(task)
        task.add_done_callback(self._prompt_change_tasks.discard)

    async def _prompt_taken(self) -> None:
        """Wait until the harness has heard of a new prompt."""
        await asyncio.gather(*self._prompt_change_tasks)

    async def _notify_prompt_changed(self, prompt: str) -> None:
        try:
            await self.system_prompt_changed(prompt)
        except Exception as exc:
            logger.warning(
                "system_prompt_changed() failed",
                creature=self.config.name,
                error=str(exc),
            )
