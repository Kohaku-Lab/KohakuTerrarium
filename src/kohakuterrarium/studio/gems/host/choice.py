"""Which model a Gem runs on."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.agent.history.selection import (
    load_model_selection,
    persist_model_selection,
)
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.token_ledger import context_figures
from kohakuterrarium.llm.create import create_llm_from_profile_name
from kohakuterrarium.llm.profiles.backend_registry import bound_backend
from kohakuterrarium.llm.profiles.compaction.length import split_length, with_context
from kohakuterrarium.llm.profiles.resolve import (
    resolve_controller_llm,
    unresolved_model,
)
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.terrarium.graph.checkpoint import checkpoint
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def check_model(model: str, *, starts: bool) -> None:
    """Raise when the model cannot be used. One that a program runs is only looked up for
    a session that ``starts`` with it; another session cannot go over to it."""
    profile = resolve_controller_llm({}, llm=model)
    if profile is None:
        raise unresolved_model(model)
    if not starts or bound_backend(profile.backend_type) is None:
        await create_llm_from_profile_name(model).close()


def _by_program(agent: Any) -> bool:
    """Whether a program runs the creature, which takes a model before its next turn."""
    return getattr(agent, "is_external_creature", False)


def _is_held(agent: Any) -> bool:
    """Whether a turn runs that would go on with another model."""
    return agent.in_turn and not _by_program(agent)


class GemModel:
    """The choice of the model of a Gem, and how long its conversation gets with it.

    The loaded session has the model, wherever it was chosen. ``Gem.model`` is what a new
    session starts with, and what the session takes next while ``GemState.model_waits``.
    The length is ``GemSettings.compact_at`` alone: a context that is chosen with a model
    goes there.
    """

    def __init__(
        self,
        engine: Any,
        gem: Gem,
        creature: Callable[[], Any],
        kind: Callable[[], str],
        save: Callable[[], None],
    ) -> None:
        self._engine = engine
        self._gem = gem
        # Its creature once the session is loaded, and what that is made of.
        self._creature = creature
        self._kind = kind
        self._save = save
        # What the session had when another one was chosen in the middle of a turn.
        self._then: str | None = None

    @property
    def chosen(self) -> str:
        """The model chosen for it, "" for that of its creature or the default one."""
        creature = self._creature()
        if creature is None or self._gem.state.model_waits is not False:
            return self._gem.model
        return creature.agent.chosen_model()

    def starts(self) -> str | None:
        """What a new session begins with."""
        self._gem.state.model_waits, self._then = False, None
        return self._gem.model or None

    async def choose(self, model: str) -> None:
        """Have it use another model from its next turn on; raises when it cannot."""
        model, length = await asyncio.to_thread(split_length, model)
        if model != self.chosen:
            await self._take(model)
        if length:
            self._hear_length(length)
            self.keep_length()

    async def _take(self, model: str) -> None:
        creature = self._creature()
        if creature is not None and not _is_held(creature.agent):
            await self._use(creature, model)
            self._gem.model, self._gem.state.model_waits = model, False
            return
        if model:
            is_new = creature is None and not self._gem.state.session_path
            await check_model(model, starts=is_new)
        self._then = creature.agent.chosen_model() if creature is not None else None
        self._gem.model, self._gem.state.model_waits = model, True

    def _hear_length(self, length: int) -> None:
        if length != self._gem.settings.compact_at:
            self._gem.settings.compact_at = length
            self._save()

    def keep_length(self) -> None:
        """Have the loaded session keep to the length of the settings from now on."""
        if (creature := self._creature()) is not None:
            length = self._gem.settings.compact_at
            creature.agent.keep_conversation_to(length, self._hear_length)

    async def change_length(self) -> None:
        """Follow the length that was just set, also where the model names a context."""
        self.keep_length()
        model, context = await asyncio.to_thread(split_length, self.chosen)
        length = self._gem.settings.compact_at
        if context and context != length:
            await self.choose(with_context(model, length))

    async def join_length(self) -> None:
        """Make one length of that of the settings and a context in the saved model.

        For a session that was loaded as it was saved, before it takes a turn.
        """
        creature = self._creature()
        if creature is None or _is_held(creature.agent):
            return
        own = creature.agent.chosen_model()
        try:
            model, context = await asyncio.to_thread(split_length, own)
            if not context:
                return
            self._gem.settings.join_context(context)
            self._save()
            self.keep_length()
            if model != own:
                creature.agent.switch_model(model)
        except Exception as exc:  # noqa: BLE001 - its next turn says what is wrong
            logger.warning(
                "The length of a Gems waits", gem=self._gem.name, error=str(exc)
            )

    @property
    def length_held(self) -> int:
        """How long its conversation gets with the model it has, 0 while that is not
        known."""
        creature = self._creature()
        if creature is None or creature.agent.compact_manager is None:
            return 0
        return context_figures(creature.agent)["context_limit"]

    async def follow(self, *, turn_ends: bool = False) -> None:
        """Have the loaded session take the model that waits for it, else note its own.

        One that was chosen in the session since then stays.
        """
        gem, state, creature = self._gem, self._gem.state, self._creature()
        if creature is None or (_is_held(creature.agent) and not turn_ends):
            return
        agent, before = creature.agent, (gem.model, state.model_waits)
        own, waits = agent.chosen_model(), state.model_waits
        if waits is None:
            waits = not load_model_selection(agent)
        if waits and own != gem.model and self._then in (None, own):
            try:
                await self._use(creature, gem.model)
            except Exception as exc:  # noqa: BLE001 - its next turn says it
                self._wait_for(agent, gem.model, str(exc))
        self._then, state.model_waits = None, False
        self.note()
        if before != (gem.model, False):
            self._save()

    def note(self) -> None:
        """Know the choice of the loaded session also without it."""
        if self._creature() is not None:
            self._gem.model = self.chosen

    async def _use(self, creature: Any, model: str) -> None:
        if model:
            creature.agent.switch_model(model)
            return
        kind = await asyncio.to_thread(self._kind)
        config = await asyncio.to_thread(load_agent_config, kind)
        creature.agent.use_own_model(config.llm_profile)
        await checkpoint(self._engine, creature.graph_id)

    def _wait_for(self, agent: Any, model: str, reason: str) -> None:
        logger.warning(
            "The model of a Gems cannot be used",
            gem=self._gem.name,
            model=model,
            error=reason,
        )
        if model and not _by_program(agent):
            persist_model_selection(agent, model)
            agent.wait_for_model(model, reason)


__all__ = ["GemModel", "check_model"]
