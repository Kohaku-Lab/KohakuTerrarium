"""A team built in Python from model and tool objects, closed and opened again."""

import warnings

import pytest

from kohakuterrarium import tool
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.resume.not_restored import NotRestoredWarning
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until

GROUP = "Working with the group"


@tool
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


async def _saved_team(tmp_path, *, inline: bool):
    folder = tmp_path / "ann"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: ann\nsystem_prompt: You are ann.\n"
        "controller: {llm: codex/gpt-6-sol}\n",
        encoding="utf-8",
    )
    ann = AgentConfig(name="ann", system_prompt="You are ann.") if inline else folder
    if inline:
        ann.llm_profile = "codex/gpt-6-sol"
    bob = AgentConfig(name="bob", system_prompt="You are bob, who counts.")
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        one = await engine.add_creature(
            ann, llm=ScriptedLLM(["ann heard"]), pwd=str(tmp_path)
        )
        two = await engine.add_creature(
            bob,
            llm=ScriptedLLM(["bob heard"]),
            tools=[add],
            pwd=str(tmp_path),
            graph=one.graph_id,
        )
        await engine.connect(one, two, channel="news")
        await wait_until(lambda: GROUP in two.agent.get_system_prompt(), timeout=5)
        await one.run("hello ann")
        await two.run("hello bob")
    (path,) = (tmp_path / "sessions").glob("*.kohakutr")
    return path


def _asked(creature) -> list[str]:
    messages = creature.agent.controller.conversation.to_messages()
    return [one["content"] for one in messages if one["role"] == "user"]


def _team(engine):
    return {one.name: one for one in engine.list_creatures()}


@pytest.mark.parametrize("inline", [False, True], ids=["folder", "inline"])
@pytest.mark.parametrize("saved_by", ["this KT", "an earlier KT", "an older format"])
async def test_a_team_given_objects_opens_again(tmp_path, inline, saved_by):
    path = await _saved_team(tmp_path, inline=inline)
    if saved_by != "this KT":
        store = SessionStore(path)
        if saved_by == "an older format":
            store.meta["format_version"] = 3
        store.meta[MANIFEST_KEY] = None
        store.close(update_status=False)

    with pytest.warns(NotRestoredWarning) as told:
        engine = await Terrarium.resume(path)
    async with engine:
        team = _team(engine)
        assert _asked(team["ann"]) == ["hello ann"]
        assert _asked(team["bob"]) == ["hello bob"]
        assert team["ann"].agent.llm_identifier() == "codex/gpt-6-sol"
        assert "You are bob, who counts." in team["bob"].agent.get_system_prompt()
        assert team["ann"].send_channels == ["news"]
        assert team["bob"].listen_channels == ["news"]
        assert "add" not in team["bob"].agent.registry.list_tools()
        # It is told of the group as that is now; what it was told then is not kept too.
        assert team["bob"].agent.get_system_prompt().count(GROUP) == 1
    text = str(told[0].message)
    assert "bob" in text
    if saved_by == "this KT":
        assert "ann" in text and "tools" in text

    # What was missing was said; the caller may give a model again.
    with warnings.catch_warnings():
        warnings.simplefilter("error", NotRestoredWarning)
        model = ScriptedLLM(["ann again"])
        engine = await Terrarium.resume(path, llm=model)
    try:
        ann = _team(engine)["ann"]
        assert (await ann.run("once more")).text == "ann again"
        assert _asked(ann) == ["hello ann", "once more"]
        # The model knows the group in the first turn, and what changes in it later.
        assert GROUP in str(model.call_log[0][0])
        await engine.connect(ann, _team(engine)["bob"], channel="later")
        await wait_until(lambda: "`later`" in ann.agent.get_system_prompt(), timeout=5)
    finally:
        await engine.shutdown()

    with pytest.warns(NotRestoredWarning, match="model"):
        engine = await Terrarium.resume(path)
    async with engine:
        assert _asked(_team(engine)["ann"]) == ["hello ann", "once more"]


async def test_a_model_given_again_is_not_said_to_be_missing(tmp_path):
    path = await _saved_team(tmp_path, inline=False)
    with pytest.warns(NotRestoredWarning) as told:
        engine = await Terrarium.resume(path, llm=ScriptedLLM(["ok"]))
    await engine.shutdown()
    text = str(told[0].message)
    assert "tools" in text
    assert "model" not in text


async def test_a_team_whose_recipe_is_gone_is_not_made_up(tmp_path):
    path = await _saved_team(tmp_path, inline=False)
    store = SessionStore(path)
    store.meta[MANIFEST_KEY] = None
    store.meta["config_path"] = str(tmp_path / "gone")
    store.close(update_status=False)
    with pytest.raises(FileNotFoundError):
        await Terrarium.resume(path)
    store = SessionStore(path)
    assert store.meta.get(MANIFEST_KEY) is None
    store.close(update_status=False)
