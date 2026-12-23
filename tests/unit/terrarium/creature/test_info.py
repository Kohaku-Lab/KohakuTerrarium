"""What a creature says about itself to the code inside it."""

from pathlib import Path

from kohakuterrarium.terrarium.creature.info import creature_info
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder, _FakeAgent
from kohakuterrarium.utils.project_key import project_key


async def test_a_creature_keeps_its_first_name_and_config(tmp_path):
    engine = await TestTerrariumBuilder().with_creature("a").with_creature("b").build()
    try:
        creature = engine.get_creature("a")
        creature.config_name = "swe"
        assert creature_info(creature.agent, tmp_path).config_ref == "swe"

        creature.config_ref = "@kt-biome/creatures/swe"
        rename_creature(engine, creature, "Ann")
        info = creature_info(creature.agent, tmp_path)

        assert (info.name, info.config_ref) == ("a", "@kt-biome/creatures/swe")
        assert info.working_dir == tmp_path
        assert info.project_key == project_key(tmp_path)
        assert creature_info(engine.get_creature("b").agent, tmp_path).name == "b"
    finally:
        await engine.shutdown()


def test_an_agent_without_an_engine_has_the_name_of_its_config():
    info = creature_info(_FakeAgent(name="solo"), Path.cwd())

    assert (info.name, info.config_ref) == ("solo", "solo")
