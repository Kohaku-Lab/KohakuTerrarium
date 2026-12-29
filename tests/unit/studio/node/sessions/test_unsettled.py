"""A creature whose process ends between its record in the session and its settings.

The session file is copied each time the session is saved, and every copy is opened by
another engine, as after a restart. Whoever added a creature, wherever it was cut: the
creatures that are there ask before they change something, as was chosen.
"""

import shutil
from pathlib import Path

import pytest

from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.studio.sessions.lifecycle import (
    add_creature,
    start_creature,
    start_terrarium,
)
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.commands.spawn import SpawnCommand
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.session.observers import observe_session_stores
from kohakuterrarium.terrarium.tools.spawn.spawn import GroupAddNodeTool
from tests.unit.studio.sessions.conftest import creature_dir, scripted  # noqa: F401


@pytest.fixture
async def service(tmp_path):
    approvals.choose(True)
    (tmp_path / "sessions").mkdir()
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    yield LocalTerrariumService(engine)
    await engine.shutdown()


@pytest.fixture
def left_behind(service, tmp_path):
    """The session file as it was at each save."""
    kept: list[Path] = []

    def copy(file, folder):
        # SQLite makes the shared memory anew after a forced end.
        folder.mkdir()
        for part in (file, file.with_name(f"{file.name}-wal")):
            if part.exists():
                shutil.copy(part, folder)

    def keep(_graph_id, store):
        store.flush()
        file, folder = Path(store.path), tmp_path / f"left-{len(kept)}"
        # A copy that fails is missed when it is opened.
        kept.append(folder / file.name)
        # The log is moved into the file on this thread, so not during the copy.
        store.submit(copy, file, folder).result(timeout=30)

    observe_session_stores(service.engine, lambda *_: None, saved=keep)
    return kept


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


def _who_asks(engine) -> dict[str, bool]:
    creatures = engine.list_creatures()
    return {c.name: c.agent.plugins.is_enabled("permgate") for c in creatures}


async def _all_ask(files, tmp_path, names):
    """Each file opens with creatures that all ask, the last one with ``names``."""
    told = {}
    assert files
    for file in files:
        assert file.is_file()
        # Opened twice: what the first engine gave them is saved.
        for _ in range(2):
            engine = Terrarium(session_dir=str(tmp_path / "later"))
            try:
                await engine.adopt_session(file)
                told = _who_asks(engine)
            finally:
                await engine.shutdown()
            assert all(told.values()), (file.parent.name, told)
    assert told.keys() == names


@pytest.mark.parametrize("add", [_by_the_user, _by_a_creature, _by_command])
async def test_an_added_creature(
    service, scripted, creature_dir, left_behind, tmp_path, add  # noqa: F811
):
    session = await start_creature(
        service, config_path=str(creature_dir), name="lead", watched=True
    )
    before = len(left_behind)
    await add(service, session, creature_dir)
    assert _who_asks(service.engine) == {"lead": True, "kid": True}
    await _all_ask(left_behind[before:], tmp_path, {"lead", "kid"})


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
    assert _who_asks(service.engine) == dict.fromkeys(names, True)
    await _all_ask(left_behind, tmp_path, names)
