"""A team built in Python from model and tool objects, closed and opened again."""

import json
import warnings

import pytest

from kohakuterrarium import tool
from kohakuterrarium.core.config.types import (
    AgentConfig,
    SubAgentConfigItem,
    ToolConfigItem,
)
from kohakuterrarium.core.recovery.missing_folder import MissingFolderWarning
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.profiles import api_keys
from kohakuterrarium.llm.profiles.removal import delete_backend
from kohakuterrarium.llm.profiles.resolve import (
    LLMBackend,
    LLMPreset,
    save_backend,
    save_profile,
    set_default_model,
)
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.summary.tracking import track
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.resume.not_restored import NotRestoredWarning
from kohakuterrarium.terrarium.tools.spawn.spawn import GroupAddNodeTool
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.llm_seam import real_llm_providers
from kohakuterrarium.testing.output import OutputRecorder
from tests.helpers.models.fake_model_server import fake_model_server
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
        await wait_until(lambda: GROUP in two.agent.get_system_prompt())
        await one.run("hello ann")
        await two.run("hello bob")
    (path,) = (tmp_path / "sessions").glob("*.kohakutr")
    return path


def _asked(creature) -> list[str]:
    messages = creature.agent.controller.conversation.to_messages()
    return [one["content"] for one in messages if one["role"] == "user"]


def _not_restored(told) -> str:
    """The one warning of KT; anything of Python may warn in the same moment."""
    [text] = {str(one.message) for one in told if one.category is NotRestoredWarning}
    return text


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
    text = _not_restored(told)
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
        await wait_until(lambda: "`later`" in ann.agent.get_system_prompt())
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
    text = _not_restored(told)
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


def _default_model_at(server) -> None:
    save_backend(LLMBackend("shop", "openai", base_url=server.base_url))
    api_keys.save_api_key("shop", "shop-key")
    save_profile(LLMPreset("usual", "shop-model", "shop"))
    set_default_model("shop/usual")


async def _compact_after(creature, said: str) -> None:
    await creature.run(said)
    before = creature.agent.compact_rounds
    assert creature.agent.compact_manager.trigger_compact()
    await wait_until(lambda: creature.agent.compact_rounds > before)


def _heard(server, text: str) -> bool:
    return any(text in str(chat["messages"]) for chat in server.chats)


async def _hire(engine, boss, path, name):
    """A creature that ``boss`` starts itself."""
    context = ToolContext(
        agent_name=boss.name,
        creature_id=boss.creature_id,
        session=None,
        working_dir=path.parent,
        environment=boss.agent.environment,
    )
    done = await GroupAddNodeTool()._execute(
        {"config_path": str(path), "name": name}, context=context
    )
    assert done.error is None, done.error
    return engine.get_creature(json.loads(done.output)["creature_id"])


@pytest.mark.parametrize("picked", [True, False], ids=["picked before", "default"])
async def test_nobody_but_the_given_model_hears_the_conversation(
    tmp_path, monkeypatch, picked
):
    """The default model and the one of the saved session have keys and stay unasked."""
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "llm")
    config = AgentConfig(
        name="ann",
        system_prompt="You are ann.",
        subagents=[SubAgentConfigItem(name="explore")],
        compact={"keep_recent_turns": 1, "cooldown_seconds": 0},
    )
    kid = tmp_path / "kid.yaml"
    kid.write_text("name: kid\nsystem_prompt: You are kid.\n", encoding="utf-8")
    with (
        real_llm_providers(),
        fake_model_server() as theirs,
        fake_model_server() as mine,
    ):
        _default_model_at(theirs)
        async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
            ann = await engine.add_creature(config, pwd=str(tmp_path))
            if picked:
                ann.agent.switch_model("shop/usual")
            for n in range(3):
                await ann.run(f"question {n}")
        (path,) = (tmp_path / "sessions").glob("*.kohakutr")
        assert len(theirs.chats) == 3
        theirs.requests.clear()

        given = OpenAIProvider(api_key="mine", base_url=mine.base_url, model="my-model")
        engine = await Terrarium.resume(path, llm=given)
        async with engine:
            track(engine)
            (ann,) = engine.list_creatures()
            await _compact_after(ann, "one more")
            await wait_until(lambda: _heard(mine, "You title chat sessions"))
            assert _heard(mine, "You are summarizing a conversation")
            job = await ann.agent.subagent_manager.spawn("explore", "look around")
            await ann.agent.subagent_manager.wait_for(job)
            assert _heard(mine, "look around")
            child = await _hire(engine, ann, kid, "first")
            await child.run("hello kid")
            assert _heard(mine, "hello kid")
            names = {ann.agent.llm_identifier(), child.agent.llm_identifier()}
            assert names == {"my-model"}
            assert theirs.chats == []
            assert {chat["model"] for chat in mine.chats} == {"my-model"}

            # A model picked from now on counts again, for new helpers too.
            mine.requests.clear()
            ann.agent.switch_model("shop/usual")
            await _compact_after(ann, "and now")
            await (await _hire(engine, ann, kid, "second")).run("hello second kid")
            assert _heard(theirs, "You are summarizing a conversation")
            assert _heard(theirs, "hello second kid")
            assert mine.chats == []


async def test_a_helper_inherits_a_model_that_only_the_config_describes(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("HOUSE_KEY", "house")
    kid = tmp_path / "kid.yaml"
    kid.write_text("name: kid\nsystem_prompt: You are kid.\n", encoding="utf-8")
    with (
        real_llm_providers(),
        fake_model_server() as theirs,
        fake_model_server() as mine,
    ):
        _default_model_at(theirs)
        folder = tmp_path / "boss"
        folder.mkdir()
        (folder / "config.yaml").write_text(
            "name: boss\nsystem_prompt: 'You are boss on {{ model }}.'\ncontroller:\n"
            f"  model: house-model\n  base_url: {mine.base_url}\n"
            "  api_key_env: HOUSE_KEY\n",
            encoding="utf-8",
        )
        async with Terrarium() as engine:
            boss = await engine.add_creature(folder, pwd=str(tmp_path))
            child = await _hire(engine, boss, kid, "kid")
            await child.run("hello kid")
            await boss.run("hello boss")
            told = await LocalTerrariumService(engine).execute_command(
                boss.creature_id, "status"
            )
            assert "house-model" in told["output"]
        assert _heard(mine, "hello kid")
        assert _heard(mine, "You are boss on house-model.")
        assert theirs.chats == []


class _HandWritten:
    """A provider of the user's own that knows nothing of copies."""

    def __init__(self):
        self.closed = False
        self.asked = ScriptedLLM(["fine"] * 9)

    def __getattr__(self, name):
        return getattr(self.asked, name)

    async def chat(self, *args, **kwargs):
        assert not self.closed
        async for part in self.asked.chat(*args, **kwargs):
            yield part

    async def close(self):
        self.closed = True


async def test_a_hand_written_model_serves_its_creature_and_the_helpers(tmp_path):
    kid = tmp_path / "kid.yaml"
    kid.write_text("name: kid\nsystem_prompt: You are kid.\n", encoding="utf-8")
    config = AgentConfig(
        name="ann",
        system_prompt="You are ann.",
        compact={"keep_recent_turns": 1, "cooldown_seconds": 0},
    )
    model = _HandWritten()
    async with Terrarium() as engine:
        ann = await engine.add_creature(config, llm=model, pwd=str(tmp_path))
        child = await _hire(engine, ann, kid, "kid")
        await child.run("hello kid")
        assert "hello kid" in str(model.asked.last_messages)
        await engine.remove_creature(child.creature_id)
        await ann.run("still there?")
        await _compact_after(ann, "and now?")
        asked = str(model.asked.call_log)
        assert "You are summarizing a conversation" in asked
    assert model.closed


async def test_a_creature_that_waits_for_its_model_compacts_with_no_other(tmp_path):
    config = AgentConfig(
        name="ann",
        system_prompt="You are ann.",
        compact={"keep_recent_turns": 1, "cooldown_seconds": 0},
    )
    with (
        real_llm_providers(),
        fake_model_server() as theirs,
        fake_model_server() as mine,
    ):
        _default_model_at(theirs)
        save_backend(LLMBackend("house", "openai", base_url=mine.base_url))
        api_keys.save_api_key("house", "house-key")
        save_profile(LLMPreset("own", "house-model", "house"))
        async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
            ann = await engine.add_creature(config, pwd=str(tmp_path))
            ann.agent.switch_model("house/own")
            for n in range(3):
                await ann.run(f"question {n}")
        (path,) = (tmp_path / "sessions").glob("*.kohakutr")
        delete_backend("house")
        mine.requests.clear()
        theirs.requests.clear()

        engine = await Terrarium.resume(path)
        async with engine:
            (ann,) = engine.list_creatures()
            seen = OutputRecorder()
            ann.agent.output_router.add_secondary(seen)
            before = ann.agent.controller.conversation.snapshot_messages()
            assert ann.agent.compact_manager.trigger_compact()
            await wait_until(lambda: "compact_skipped" in seen.activity_types())
            assert "processing_error" in seen.activity_types()
            assert ann.agent.controller.conversation.snapshot_messages() == before
        assert theirs.chats == mine.chats == []


async def test_a_working_folder_that_is_not_there_is_named_at_the_start(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "helper.yaml").write_text("name: helper\nsystem_prompt: Help.\n")
    look = "[/glob]\n@@pattern=*.txt\n[glob/]"
    model = ScriptedLLM([look, "nothing there", look, "found it"])
    config = AgentConfig(name="ann", system_prompt="You are ann.")
    config.tools, config.tool_format = [ToolConfigItem(name="glob")], "bracket"
    async with Terrarium() as engine:
        with pytest.warns(MissingFolderWarning) as told:
            ann = await engine.add_creature(config, llm=model, pwd="workdir")
        (text,) = [str(one.message) for one in told]
        assert "'workdir'" in text and (tmp_path / "workdir").as_posix() in text
        assert (await ann.run("what is here?")).text.endswith("nothing there")

        # It works there from the moment the folder exists.
        (tmp_path / "workdir").mkdir()
        (tmp_path / "workdir" / "milk.txt").write_text("milk")
        await ann.run("and now?")
        assert "milk.txt" in str(model.call_log[-1])

        # A creature that starts another one reads the same in the result.
        context = ToolContext(
            agent_name=ann.name,
            creature_id=ann.creature_id,
            session=None,
            working_dir=tmp_path / "workdir",
            environment=ann.agent.environment,
        )
        args = {"config_path": str(tmp_path / "helper.yaml"), "pwd": "later"}
        with pytest.warns(MissingFolderWarning):
            added = await GroupAddNodeTool()._execute(args, context=context)
        later = (tmp_path / "workdir" / "later").as_posix()
        assert later in json.loads(added.output)["folder"]
