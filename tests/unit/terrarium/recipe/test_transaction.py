"""Unit tests for recipe apply transaction rollback."""

import asyncio

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium.recipe.transaction import (
    RecipeApplyTransaction,
    rollback_shielded,
)
from kohakuterrarium.testing.llm import ScriptedLLM


async def test_rollback_restores_temporary_chat_routing(tmp_path):
    provider = ScriptedLLM(["ok"])
    provider.prompt_cache_key = None
    async with Terrarium() as engine:
        creature = await engine.add_creature(
            AgentConfig(name="chat"),
            llm=provider,
            session=False,
            io="headless",
        )
        transaction = RecipeApplyTransaction(engine)
        transaction.snapshot_existing_members(creature.graph_id)
        await engine.attach_session(creature.graph_id, tmp_path / "candidate.kohakutr")
        assert provider.prompt_cache_key == creature.agent.session_store.session_id
        await transaction.rollback()
        assert creature.agent.session_store is None
        assert provider.prompt_cache_key is None


class _Engine:
    def __init__(self, creature_ids: list[str]) -> None:
        self._creatures = {creature_id: object() for creature_id in creature_ids}
        self.removed: list[str] = []
        self.remove_started = asyncio.Event()
        self.allow_remove = asyncio.Event()
        self.block_remove = False

    async def remove_creature(self, creature_id: str, *, split: bool) -> None:
        self.remove_started.set()
        if self.block_remove:
            await self.allow_remove.wait()
        self.removed.append(creature_id)
        self._creatures.pop(creature_id)


async def test_a_rollback_removes_only_its_own_that_are_still_there():
    engine = _Engine(["existing", "new-a", "new-b"])
    transaction = RecipeApplyTransaction(engine)  # type: ignore[arg-type]
    for name in ("new-a", "removed-elsewhere", "new-b"):
        transaction.record_creature(name)

    await transaction.rollback()

    assert engine.removed == ["new-b", "new-a"]
    assert set(engine._creatures) == {"existing"}


@pytest.mark.asyncio
async def test_recipe_transaction_rollback_survives_caller_cancellation() -> None:
    engine = _Engine(["new-a"])
    engine.block_remove = True
    transaction = RecipeApplyTransaction(engine)  # type: ignore[arg-type]
    transaction.record_creature("new-a")

    rollback_task = asyncio.create_task(rollback_shielded(transaction))
    await engine.remove_started.wait()
    rollback_task.cancel()
    engine.allow_remove.set()

    with pytest.raises(asyncio.CancelledError):
        await rollback_task

    assert engine.removed == ["new-a"]
    assert engine._creatures == {}
