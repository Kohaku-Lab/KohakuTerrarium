"""What the config of a creature writes acts where it says, from the first turn on.

A creature with limits, a tool folder, a sub-agent with a prompt of its own and a
plugin option, and one whose model settings come from three places at once.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest
import yaml

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core import termination
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import (
    save_backend,
    save_profile,
    set_default_model,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.tools.spawn.spawn import GroupAddNodeTool
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)


def _write(folder, **config) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    whole = {
        "name": folder.name,
        "system_prompt": f"You are {folder.name}.",
        "input": {"type": "none"},
        "output": {"type": "none"},
        **config,
    }
    (folder / "config.yaml").write_text(yaml.safe_dump(whole), encoding="utf-8")
    return str(folder)


def _spends(text: str, tokens: int, match: str | None = None) -> ScriptEntry:
    usage = {"prompt_tokens": tokens - 1, "completion_tokens": 1}
    return ScriptEntry(text, match=match, usage=usage)


def _ends(result) -> list[dict]:
    """Why the creature ended in this turn, as the page reads it."""
    told = [one.metadata.get("stop_parts") for one in result.activities]
    return [parts for parts in told if parts]


async def test_the_tokens_of_everything_it_starts_count_to_its_limit(tmp_path):
    ann = _write(
        tmp_path / "ann",
        tool_format="bracket",
        subagents=[{"name": "explore"}],
        termination={"max_tokens": 1000},
        compact={"keep_recent_turns": 1, "cooldown_seconds": 0},
    )
    model = ScriptedLLM(
        [
            _spends("[/explore]survey[explore/]", 100, match="look around"),
            _spends("Two files.", 500, match="survey"),
            _spends("It has two files.", 100),
            _spends("Hello.", 50, match="say hello"),
            _spends("A short summary.", 200),
            _spends("Still here.", 100, match="and now"),
            _spends("From the start.", 100, match="once more"),
        ]
    )
    async with Terrarium() as engine:
        creature = await engine.add_creature(ann, llm=model, pwd=str(tmp_path))
        await creature.run("look around")
        await wait_until(
            lambda: "It has two files." in str(creature.agent.conversation_history),
            timeout=10,
        )
        assert creature.is_running
        assert not _ends(await creature.run("say hello"))

        before = creature.agent.compact_rounds
        assert creature.agent.compact_manager.trigger_compact()
        await wait_until(lambda: creature.agent.compact_rounds > before, timeout=10)

        # 700 + 50 + 200 so far: this turn goes past the limit and is still answered.
        last = await creature.run("and now")
        assert last.text == "Still here." and last.ok
        assert _ends(last) == [{"code": "max_tokens", "count": 1050, "limit": 1000}]
        assert not creature.is_running
        with pytest.raises(KTError):
            await creature.run("anyone?")

        # Started again it counts anew.
        await engine.start(creature)
        again = await creature.run("once more")
        assert again.text == "From the start." and not _ends(again)


async def test_a_message_that_finds_the_tokens_used_up_is_kept(tmp_path):
    ann = _write(
        tmp_path / "ann",
        termination={"max_tokens": 1000},
        compact={"keep_recent_turns": 1, "cooldown_seconds": 0},
    )
    model = ScriptedLLM([_spends("Hello.", 300), _spends("Hi.", 300)])
    model.script.append(_spends("A short summary.", 600))
    listens = ScriptedLLM(["Noted."])
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        creature = await engine.add_creature(ann, llm=model)
        await creature.run("say hello")
        await creature.run("and again")
        before = creature.agent.compact_rounds
        assert creature.agent.compact_manager.trigger_compact()
        await wait_until(lambda: creature.agent.compact_rounds > before, timeout=10)

        bob = await engine.add_creature(
            _write(tmp_path / "bob"), llm=listens, graph=creature.graph_id
        )
        await engine.wire_output(creature, OutputWiringEntry(to=bob.creature_id))
        calls = model.call_count
        await creature.run("water the moss", raise_on_error=False)
        assert model.call_count == calls and not creature.is_running
        await wait_until(lambda: listens.call_count == 1, timeout=10)
        assert "did not finish" in listens.last_user_message
        path = creature.agent.session_store.path

    async with await Terrarium.resume(path, llm=ScriptedLLM(["Done."])) as engine:
        (creature,) = [one for one in engine.list_creatures() if one.name == "ann"]
        assert "water the moss" in str(creature.agent.conversation_history)


@pytest.mark.parametrize(
    ("limits", "answer", "cut_short"),
    [
        ({"max_turns": 1}, "I look. [/dig][dig/]", True),
        ({"max_turns": 1}, "All is well.", False),
        ({"keywords": ["ALL DONE"]}, "ALL DONE [/dig][dig/]", False),
    ],
)
async def test_who_hears_of_an_ended_creature_knows_whether_it_finished(
    tmp_path, limits, answer, cut_short
):
    @kt_tool
    def dig() -> str:
        """Dig."""
        return "found"

    listens = ScriptedLLM(["Noted."])
    async with Terrarium() as engine:
        ann = await engine.add_creature(
            _write(tmp_path / "ann", tool_format="bracket", termination=limits),
            llm=ScriptedLLM([answer]),
            tools=[dig],
        )
        bob = await engine.add_creature(
            _write(tmp_path / "bob"), llm=listens, graph=ann.graph_id
        )
        await engine.wire_output(ann, OutputWiringEntry(to=bob.creature_id))
        await ann.run("look", raise_on_error=False)
        assert not ann.is_running
        await wait_until(lambda: listens.call_count == 1, timeout=10)
        assert ("did not finish" in listens.last_user_message) is cut_short


async def test_a_creature_ends_when_it_has_only_waited_for_its_idle_timeout(
    tmp_path, monkeypatch
):
    now = SimpleNamespace(at=0.0)
    monkeypatch.setattr(
        termination, "time", SimpleNamespace(monotonic=lambda: now.at), raising=True
    )
    begun, go = asyncio.Event(), asyncio.Event()

    @kt_tool
    async def dig() -> str:
        """Dig for a long time."""
        begun.set()
        await go.wait()
        return "found"

    ann = _write(
        tmp_path / "ann", tool_format="bracket", termination={"idle_timeout": 0.04}
    )
    model = ScriptedLLM(["[/dig][dig/]", "It is found."])
    async with Terrarium() as engine:
        creature = await engine.add_creature(
            ann, llm=model, tools=[dig], pwd=str(tmp_path)
        )
        told = []
        creature.on_turn = lambda *_: told.append(1)
        turn = asyncio.create_task(creature.run("dig"))
        await begun.wait()
        now.at += 3600
        go.set()
        result = await turn
        assert result.text.endswith("It is found.") and creature.is_running

        now.at += 3600
        await wait_until(lambda: not creature.is_running, timeout=10)
        assert creature.agent.ended_itself


def _relay(server) -> None:
    """A provider whose model has options for the speed, one of them the default."""
    save_backend(LLMBackend("relay", "openai", base_url=server.base_url))
    save_api_key("relay", "any")
    speeds = {
        "fast": {"extra_body.service_tier": "priority"},
        "slow": {"extra_body.service_tier": "batch"},
    }
    levels = {
        level: {"extra_body.reasoning": {"effort": level}} for level in ("low", "high")
    }
    save_profile(
        LLMPreset(
            name="one",
            provider="relay",
            model="test-model",
            max_context=100_000,
            temperature=0.5,
            variation_groups={"speed": speeds, "reasoning": levels},
        )
    )
    set_default_model("relay/one@speed=slow")


async def _asked_with(server, creature) -> tuple:
    await creature.run("hello")
    body = server.chats[-1]
    return body.get("temperature"), body.get("service_tier")


def _thought_with(server) -> str | None:
    return (server.chats[-1].get("reasoning") or {}).get("effort")


async def test_the_more_special_word_about_the_model_reaches_the_service(tmp_path):
    stated = {"temperature": 0, "service_tier": "flex", "reasoning_effort": "medium"}
    ann = _write(tmp_path / "ann", controller=stated)
    kid = _write(tmp_path / "kid", controller={"temperature": 0.9})
    with real_llm_providers(), fake_model_server() as server:
        _relay(server)
        async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
            plain = await engine.add_creature(_write(tmp_path / "bob"))
            assert await _asked_with(server, plain) == (0.5, "batch")
            assert _thought_with(server) is None

            creature = await engine.add_creature(ann, pwd=str(tmp_path))
            assert await _asked_with(server, creature) == (0, "flex")
            # The model has no medium: the nearest lower level it has.
            assert _thought_with(server) == "low"
            creature.agent.switch_model("relay/one@reasoning=high")
            await creature.run("hello")
            assert _thought_with(server) == "high"
            # The temperature goes along to a model picked later; the tier was
            # written for the one before.
            creature.agent.switch_model("relay/one")
            assert await _asked_with(server, creature) == (0, None)
            creature.agent.switch_model("relay/one@speed=fast")
            assert await _asked_with(server, creature) == (0, "priority")
            assert _thought_with(server) == "low"

            # Nobody picked the model of a child: what its own config writes counts.
            done = await GroupAddNodeTool()._execute(
                {"config_path": f"{kid}/config.yaml", "name": "kid"},
                context=ToolContext(
                    agent_name=creature.name,
                    creature_id=creature.creature_id,
                    session=None,
                    working_dir=tmp_path,
                    environment=creature.agent.environment,
                ),
            )
            assert done.error is None, done.error
            child = engine.get_creature(json.loads(done.output)["creature_id"])
            assert await _asked_with(server, child) == (0.9, "priority")
            path = creature.agent.session_store.path

        async with await Terrarium.resume(path) as engine:
            team = {one.name: one for one in engine.list_creatures()}
            assert await _asked_with(server, team["ann"]) == (0, "priority")
            assert await _asked_with(server, team["kid"]) == (0.9, "priority")


async def test_what_the_user_chose_goes_before_a_mere_default_of_the_config(
    tmp_path, monkeypatch
):
    """Faults: a creature whose config says ``${REASONING:low}`` thinks at low although the
    default model was chosen with more, a child does not think like its creator, and the
    answer to the creator names another effort than the one that runs."""
    monkeypatch.delenv("KT_TEST_REASONING", raising=False)
    mere = {"reasoning_effort": "${KT_TEST_REASONING:low}"}
    base = _write(tmp_path / "base", controller=mere)
    ann = _write(tmp_path / "ann", base_config=base)
    firm = {"base_config": base, "controller": {"reasoning_effort": "low"}}
    bob = _write(tmp_path / "bob", **firm)
    with real_llm_providers(), fake_model_server() as server:
        _relay(server)
        async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:

            async def thinks(creature) -> str | None:
                await creature.run("hello")
                return _thought_with(server)

            # Nobody chose an effort, so the one of the config counts.
            assert await thinks(await engine.add_creature(ann)) == "low"
            set_default_model("relay/one@reasoning=high,speed=slow")
            creature = await engine.add_creature(ann, pwd=str(tmp_path))
            assert await thinks(creature) == "high"
            assert await thinks(await engine.add_creature(bob)) == "low"
            path = creature.agent.session_store.path

            async def child(config: str, name: str) -> tuple[str, str | None]:
                done = await GroupAddNodeTool()._execute(
                    {"config_path": f"{config}/config.yaml", "name": name},
                    context=ToolContext(
                        agent_name=creature.name,
                        creature_id=creature.creature_id,
                        session=None,
                        working_dir=tmp_path,
                        environment=creature.agent.environment,
                    ),
                )
                assert done.error is None, done.error
                told = json.loads(done.output)
                made = engine.get_creature(told["creature_id"])
                return told["llm"], await thinks(made)

            runs_on = "relay/one@reasoning={},speed=slow"
            assert await child(ann, "one") == (runs_on.format("high"), "high")
            assert await child(bob, "two") == (runs_on.format("low"), "low")
            monkeypatch.setenv("KT_TEST_REASONING", "low")
            assert await child(ann, "three") == (runs_on.format("low"), "low")
            monkeypatch.delenv("KT_TEST_REASONING")

        async with await Terrarium.resume(path) as engine:
            [again] = [
                one for one in engine.list_creatures() if not one.parent_creature_id
            ]
            assert await thinks(again) == "high"


async def test_a_tool_folder_a_prompt_beside_its_module_and_a_changed_limit(tmp_path):
    work = tmp_path / "work"
    (work / "scripts").mkdir(parents=True)
    ann = tmp_path / "ann"
    helper = ann / "custom" / "helper.py"
    helper.parent.mkdir(parents=True)
    helper.write_text(
        "from kohakuterrarium.modules.subagent.config import SubAgentConfig\n"
        "HELPER = SubAgentConfig('helper', prompt_file='helper.md')\n"
        "LOST = SubAgentConfig('lost', prompt_file='lost.md')\n",
        encoding="utf-8",
    )
    (helper.parent / "helper.md").write_text("You count stones.", encoding="utf-8")
    config = {
        "controller": {"llm": "relay/one", "tool_format": "native"},
        "tools": [{"name": "python", "options": {"working_dir": "scripts"}}],
        "subagents": [
            {
                "name": name,
                "type": "custom",
                "module": "./custom/helper.py",
                "config": name.upper(),
            }
            for name in ("helper", "lost")
        ],
        "plugins": [{"name": "budget", "options": {"turn_budget": {"soft": 11}}}],
    }
    _write(ann, **config)
    code = "import os; print(os.getcwd())"
    with real_llm_providers(), fake_model_server() as server:
        _relay(server)
        async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
            creature = await engine.add_creature(str(ann), pwd=str(work))
            server.script += [
                Answer(call=("python", {"code": code})),
                Answer(call=("helper", {"task": "count", "run_in_background": False})),
            ]
            # The prompt of one is not there: that is said, and it works without it.
            [note] = [n for n in creature.agent.config_notes if "lost.md" in n]
            assert "helper.md" not in str(creature.agent.config_notes)
            await creature.run("where are you?")
            results = [
                one["content"]
                for chat in server.chats
                for one in chat["messages"]
                if one["role"] == "tool"
            ]
            assert str((work / "scripts").resolve()) in str(results[0])
            systems = [str(chat["messages"][0]["content"]) for chat in server.chats]
            assert any("You count stones." in text for text in systems)
            assert "7331" not in systems[0]

            task = {"task": "look for it", "run_in_background": False}
            server.script += [Answer(call=("lost", task)), Answer("Nothing there.")]
            await creature.run("what is lost?")
            assert "Nothing there." in str(server.chats[-1]["messages"])

            # The model hears of a changed option with the next request.
            creature.agent.plugin_options.set("budget", {"turn_budget": {"soft": 7331}})
            await creature.run("and now?")
            assert "7331" in str(server.chats[-1]["messages"])

            path = creature.agent.session_store.path

        async with await Terrarium.resume(path) as engine:
            (creature,) = engine.list_creatures()
            await creature.run("and after a while?")
            assert "7331" in str(server.chats[-1]["messages"])

            # A model that there is not is an error, with the one that was meant.
            with pytest.raises(KTError, match="relay/one"):
                await engine.add_creature(str(ann), llm="relay/onee", pwd=str(work))

            config["tools"][0]["options"]["working_dir"] = "gone"
            with pytest.raises(KTError, match="python"):
                await engine.add_creature(_write(ann, **config), pwd=str(work))
