"""A recipe that is merged into a running session: whole, or nothing of it."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.machines.node_link import remote_service

# Its limit is for a session of its own.
RECIPE = """\
terrarium:
  name: merge-team
  max_creatures: 1
  channels: {link: {}}
  creatures:
    - {name: rex, system_prompt: You are rex., input: {type: none}}
    - {name: sam, system_prompt: You are sam., input: {type: none}}
"""


@pytest.fixture
async def session(tmp_path):
    """Its service and its creature, in the folder that has the recipe ``team``."""
    (tmp_path / "team").mkdir()
    (tmp_path / "team" / "terrarium.yaml").write_text(RECIPE, encoding="utf-8")
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        old = await engine.add_creature(
            AgentConfig(name="old", agent_path=tmp_path), pwd=str(tmp_path), io="none"
        )
        service = LocalTerrariumService(engine)
        meta_for(service)[old.graph_id] = {"pwd": str(tmp_path)}
        yield service, old


async def test_its_creatures_work_in_the_folder_and_file_of_the_session(session):
    service, old = session
    added = await lifecycle.apply_recipe_to_session(
        service, old.graph_id, config_path="team"
    )
    joined = [service.engine.get_creature(one) for one in added]
    assert [one.name for one in joined] == ["rex", "sam"]
    assert service.engine.get_graph(old.graph_id).max_creatures == 0
    for one in joined:
        assert one.is_running and one.graph_id == old.graph_id
        assert one.agent.workspace.get() == old.agent.workspace.get()
        assert one.agent.session_store is old.agent.session_store


async def test_nobody_stays_when_one_of_them_does_not_start(session, monkeypatch):
    service, old = session
    start = Creature.start

    async def sam_fails(creature):
        if creature.name == "sam":
            raise RuntimeError("no start")
        await start(creature)

    monkeypatch.setattr(Creature, "start", sam_fails)
    with pytest.raises(RuntimeError, match="no start"):
        await lifecycle.apply_recipe_to_session(
            service, old.graph_id, config_path="team"
        )
    assert service.engine.list_creatures() == [old] and old.is_running
    assert not service.engine.get_graph(old.graph_id).channels


async def test_a_session_on_a_worker_takes_none():
    service = remote_service()
    meta_for(service)["far"] = {"on_node": "worker-1"}
    with pytest.raises(InvalidRequestError, match="worker-hosted"):
        await lifecycle.apply_recipe_to_session(service, "far", config_path="team")
