"""A creature whose process ends between its record in the session and its settings.

The session file as it is at that moment is opened again by another engine, as after a
restart. Whoever added the creature, it asks before it changes something, as its session
or its parent does.
"""

import shutil
from pathlib import Path

import pytest

import kohakuterrarium.terrarium.creature.settling as settling
from kohakuterrarium.builtins.user_commands.spawn import SpawnCommand
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.studio.sessions.lifecycle import (
    add_creature,
    start_creature,
    start_terrarium,
)
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.tools.spawn import GroupAddNodeTool
from tests.unit.studio.sessions.conftest import creature_dir, scripted  # noqa: F401


@pytest.fixture
def left_behind(tmp_path, monkeypatch):
    """The session file as it was when a creature was about to get its settings."""
    kept: list[Path] = []
    give = settling.give_settings

    async def dies_here(agent, settings):
        file = Path(agent.session_store.path)
        folder = tmp_path / f"left-{len(kept)}"
        folder.mkdir()
        for part in file.parent.glob(f"{file.name}*"):
            if part.suffix != ".lock":
                shutil.copy(part, folder)
        kept.append(folder / file.name)
        await give(agent, settings)

    monkeypatch.setattr(settling, "give_settings", dies_here)
    return kept


@pytest.fixture
async def service(tmp_path):
    approvals.choose(True)
    (tmp_path / "sessions").mkdir()
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    yield LocalTerrariumService(engine)
    await engine.shutdown()


async def _by_the_user(service, session, folder):
    config = CreatureConfig(
        name="kid", config_data={"base_config": str(folder)}, base_dir=folder
    )
    await add_creature(service, session.session_id, config, watched=True)


async def _by_a_creature(service, session, folder):
    lead = service.engine.get_creature(session.creatures[0]["creature_id"])
    environment = service.engine._environments[lead.graph_id]
    context = ToolContext(
        agent_name=lead.name,
        session=None,
        working_dir=folder,
        agent=lead.agent,
        environment=environment,
        creature_id=lead.creature_id,
    )
    args = {"config_path": str(folder), "name": "kid"}
    done = await GroupAddNodeTool()._execute(args, context)
    assert not done.error, done.error


async def _by_command(service, session, folder):
    lead = session.creatures[0]["creature_id"]
    config = folder.parent / "kid"
    shutil.copytree(folder, config)
    text = (config / "config.yaml").read_text(encoding="utf-8")
    (config / "config.yaml").write_text(
        text.replace("name: probe", "name: kid"), encoding="utf-8"
    )
    context = UserCommandContext(extra={"engine": service.engine, "creature_id": lead})
    done = await SpawnCommand()._execute(str(config), context)
    assert not done.error, done.error


async def _ask(engine, names):
    """Whether each creature of the one graph of ``engine`` asks before a change."""
    found = {
        c.name: c.agent.plugins.is_enabled("permgate")
        for c in engine._creatures.values()
    }
    return found == dict.fromkeys(names, True)


async def _opened_again(file, tmp_path, names):
    engine = Terrarium(session_dir=str(tmp_path / "later"))
    try:
        graph_id = await engine.adopt_session(file)
        assert await _ask(engine, names)
        manifest = engine._session_stores[graph_id].meta[MANIFEST_KEY]
        assert [c.get("unsettled") for c in manifest["creatures"]] == [None] * len(
            names
        )
    finally:
        await engine.shutdown()
    # They are given once: what the user changes later is not changed back.
    engine = Terrarium(session_dir=str(tmp_path / "later"))
    try:
        await engine.adopt_session(file)
        assert await _ask(engine, names)
    finally:
        await engine.shutdown()


@pytest.mark.parametrize("add", [_by_the_user, _by_a_creature, _by_command])
async def test_an_added_creature(
    service, scripted, creature_dir, left_behind, tmp_path, add  # noqa: F811
):
    session = await start_creature(
        service, config_path=str(creature_dir), name="lead", watched=True
    )
    await add(service, session, creature_dir)
    assert await _ask(service.engine, {"lead", "kid"})
    _start, file = left_behind
    await _opened_again(file, tmp_path, {"lead", "kid"})


@pytest.mark.parametrize("team", [False, True])
async def test_a_new_session(
    service, scripted, creature_dir, left_behind, tmp_path, team  # noqa: F811
):
    if team:
        recipe = creature_dir.parent / "team.yaml"
        recipe.write_text(
            "terrarium: {name: duo, creatures: ["
            "{name: x, base_config: ./probe}, {name: y, base_config: ./probe}]}",
            encoding="utf-8",
        )
        await start_terrarium(service, config_path=str(recipe), watched=True)
    else:
        await start_creature(
            service, config_path=str(creature_dir), name="x", watched=True
        )
    names = {"x", "y"} if team else {"x"}
    assert await _ask(service.engine, names)
    await _opened_again(left_behind[-1], tmp_path, names)
