"""Unit tests for :mod:`kohakuterrarium.studio.node.sessions.changing.folder`."""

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


async def test_a_team_nobody_has_written_to_moves_together(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    was, now = str(old.resolve()), str(new.resolve())
    async with Terrarium() as engine:
        service = LocalTerrariumService(engine)
        lead, idle, busy = await _team(engine, old)
        busy.agent.controller.conversation.append("user", "go")
        answer = await set_folder(
            service, creature_id=lead.creature_id, pwd=str(new), with_unused=True
        )
        assert answer["pwd"] == now and set(answer["creatures"]) == {"lead", "idle"}
        assert _folders(lead, idle, busy) == [now, now, was]
        assert session_pwd(engine, lead.graph_id) == str(old), "one stayed behind"

        await set_folder(service, creature_id=busy.creature_id, pwd=str(new))
        assert _folders(busy) == [now]


async def test_the_session_follows_when_all_have_moved(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    async with Terrarium() as engine:
        service = LocalTerrariumService(engine)
        lead, *_ = await _team(engine, old)
        await set_folder(
            service, creature_id=lead.creature_id, pwd=str(new), with_unused=True
        )
        assert session_pwd(engine, lead.graph_id) == str(new.resolve())


async def test_a_move_that_fails_leaves_everybody_where_they_were(
    tmp_path, monkeypatch
):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    async with Terrarium() as engine:
        service = LocalTerrariumService(engine)
        team = await _team(engine, old)
        monkeypatch.setattr(team[2].agent, "_processing_task", object())
        with pytest.raises(RuntimeError):
            await set_folder(
                service, creature_id=team[0].creature_id, pwd=str(new), with_unused=True
            )
        monkeypatch.undo()
        assert _folders(*team) == [str(old.resolve())] * 3
