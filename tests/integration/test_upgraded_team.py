"""A team that an older KT saved goes on in the new format and changes then."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.studio import Studio
from kohakuterrarium.terrarium import Terrarium
from tests.helpers.session_formats import store_whole

pytestmark = pytest.mark.timeout(60)


def _config(name, folder):
    return AgentConfig(
        name=name,
        system_prompt=f"You are {name}.",
        agent_path=folder,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
    )


@pytest.mark.parametrize("change", ["join", "divide"])
async def test_a_team_changes_after_the_upgrade(tmp_path, monkeypatch, change):
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        for name in ("alice", "bob"):
            await engine.add_creature(_config(name, tmp_path), creature_id=name)
        await engine.connect("alice", "bob", channel="talk")
        alice = engine.get_creature("alice")
        await alice.agent.run("said before")
        graph = alice.graph_id
    old = folder / f"{graph}.kohakutr"
    store_whole(old, version=3)
    saved = old.read_bytes()

    async with Terrarium(session_dir=str(folder), pwd=str(tmp_path)) as engine:
        assert await engine.adopt_session(old) == graph
        if change == "join":
            await engine.add_creature(_config("carol", tmp_path), creature_id="carol")
            await engine.connect("alice", "carol", channel="more")
        else:
            await engine.disconnect("alice", "bob", channel="talk")
        alice = engine.get_creature("alice")
        await alice.agent.run("said after")
        now = alice.graph_id

    # The session is where the list opens it, once, and the older file is as it was.
    async with Studio() as studio:
        rows = studio.persistence.list(refresh=True)
        assert [row["name"] for row in rows].count(now) == 1
        path = studio.persistence.resolve_path(now)
        said = str(studio.persistence.history(path, "alice"))
        assert "said before" in said and "said after" in said
    assert old.read_bytes() == saved
