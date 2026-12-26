"""Another folder for a creature, for those with it, and for their session."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.node.sessions.changing.folder import set_folder
from kohakuterrarium.studio.sessions.registry import meta_for, session_pwd
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


async def _team(engine, folder):
    """lead and two others in one session, working in ``folder``."""
    lead = await engine.add_creature(
        AgentConfig(name="lead", agent_path=folder), pwd=str(folder), io="none"
    )
    others = [
        await engine.add_creature(
            AgentConfig(name=name, agent_path=folder),
            graph=lead.graph_id,
            pwd=str(folder),
            io="none",
        )
        for name in ("idle", "busy")
    ]
    meta_for(engine)[lead.graph_id] = {"pwd": str(folder)}
    return lead, *others


def _folders(*creatures):
    return [creature.agent.workspace.get() for creature in creatures]


@pytest.mark.parametrize("wrote", [True, False])
async def test_who_was_not_written_to_moves_along(tmp_path, wrote):
    """The session follows when that is everybody."""
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    was, now = str(old.resolve()), str(new.resolve())
    async with Terrarium() as engine:
        service = LocalTerrariumService(engine)
        lead, idle, busy = await _team(engine, old.resolve())
        if wrote:
            busy.agent.controller.conversation.append("user", "go")
        answer = await set_folder(
            service, creature_id=lead.creature_id, pwd=str(new), with_unused=True
        )
        moved = {"lead", "idle"} if wrote else {"lead", "idle", "busy"}
        assert (answer["pwd"], set(answer["creatures"])) == (now, moved)
        stays = was if wrote else now
        assert _folders(lead, idle, busy) == [now, now, stays]
        assert session_pwd(engine, lead.graph_id) == stays


async def test_a_move_that_fails_leaves_everybody_where_they_were(
    tmp_path, monkeypatch
):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    async with Terrarium() as engine:
        service = LocalTerrariumService(engine)
        team = await _team(engine, old)
        monkeypatch.setattr(team[2].agent, "running_turn", object())
        with pytest.raises(RuntimeError):
            await set_folder(
                service, creature_id=team[0].creature_id, pwd=str(new), with_unused=True
            )
        monkeypatch.undo()
        assert _folders(*team) == [str(old.resolve())] * 3
