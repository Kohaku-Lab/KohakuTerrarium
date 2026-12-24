"""What a page may see and change of a creature's surroundings."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.studio.node.creature import state
from kohakuterrarium.terrarium import Terrarium


async def test_secrets_and_reserved_notes_stay_out_of_reach(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_PLAIN", "seen")
    for name in ("OPENAI_KEY", "MY_SECRET", "USER_PASSWORD"):
        monkeypatch.setenv(name, "hush-hush")
    config = AgentConfig(
        name="rex",
        system_prompt="Test.",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
    )
    async with Terrarium() as engine:
        rex = await engine.add_creature(config)
        where = (engine, rex.graph_id, rex.creature_id)
        env = state.get_env(*where)["env"]
        assert env["KT_PLAIN"] == "seen"
        assert "hush-hush" not in env.values()
        with pytest.raises(ValueError, match="Reserved"):
            state.patch_scratchpad(*where, {"__internal__": "x"})
        assert "__internal__" not in rex.agent.scratchpad.to_dict()
