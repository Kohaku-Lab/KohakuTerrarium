"""What a creature says about itself to the code inside it."""

from kohakuterrarium.terrarium.creature.info import creature_info
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from kohakuterrarium.utils.moved import tell_moved
from kohakuterrarium.utils.project_key import project_key


async def test_a_creature_keeps_its_first_name_and_config(tmp_path, monkeypatch):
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

        # A path names the same creature from every folder, also after a move.
        (tmp_path / "otter" / "swe").mkdir(parents=True)
        monkeypatch.chdir(tmp_path / "otter")
        creature.config_ref = "./swe"
        first = creature_info(creature.agent, tmp_path).config_ref
        assert first == str(tmp_path / "otter" / "swe")
        monkeypatch.chdir(tmp_path)
        (tmp_path / "otter").rename(tmp_path / "heron")
        tell_moved(str(tmp_path / "otter"), str(tmp_path / "heron"))
        creature.config_ref = str(tmp_path / "heron" / "swe")
        assert creature_info(creature.agent, tmp_path).config_ref == first
    finally:
        await engine.shutdown()
