"""One conversation whose surroundings change: what the model was sent stays as it was."""

import json
from pathlib import Path
from typing import Any

import pytest

from kohakuterrarium.builtins.user_commands.system_prompt import SystemPromptCommand
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.llm.message import ADDED_TOOLS_KEY, ImagePart, TextPart
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.modules.tool.function import tool
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.waiting import wait_until

PLUGIN = """
from kohakuterrarium.modules.plugin.base import BasePlugin


class House(BasePlugin):
    name = "house"
    rule = "wipe your feet."

    def get_prompt_content(self, context):
        rules = "## House rules\\n\\nHOUSE-RULE: " + self.rule
        return {"rules": rules, "garden": "## Garden\\n\\nGARDEN-RULE: water it."}
"""
CONFIG = """
name: keeper
system_prompt: You keep the house.
tool_format: native
tools: [{name: read, type: builtin}, {name: tree, type: builtin}]
plugins:
  - {name: house, type: custom, module: ./house.py, class: House}
input: {type: none}
output: {type: none}
"""


class Mind(ScriptedLLM):
    """Turns a scripted ``CALL name {json}`` into a native call, and keeps every request."""

    provider_name = "scripted"
    last_tool_calls = ()
    # Runs once while the model answers.
    during = None

    async def chat(self, messages, **kwargs):
        text = "".join([part async for part in super().chat(messages, **kwargs)])
        if self.during is not None:
            self.during()
            self.during = None
        self.last_tool_calls = []
        if text.startswith("CALL "):
            _, name, arguments = text.split(" ", 2)
            self.last_tool_calls = [
                NativeToolCall(id=f"n{self.call_count}", name=name, arguments=arguments)
            ]
        else:
            yield text

    def say(self, *answers: str) -> None:
        done = [ScriptEntry("ok")] * self.call_count
        self.script = [*done, *map(ScriptEntry, answers)]


def _goes_on(llm: Mind, before: int = -2) -> bool:
    """Whether the newest request begins with every byte of an earlier one."""
    earlier, newest = llm.call_log[before], llm.call_log[-1]
    same = json.dumps(newest[: len(earlier)]) == json.dumps(earlier)
    return same and llm.tool_log[before] == llm.tool_log[-1]


def _newest(llm: Mind) -> str:
    return str(llm.call_log[-1][-1]["content"])


def _prompt(llm: Mind) -> str:
    return str(llm.call_log[-1][0]["content"])


async def _compact(agent: Any) -> None:
    manager = agent.compact_manager
    manager.config.keep_recent_turns = 1
    manager._llm = ScriptedLLM(["WHAT HAPPENED"])
    manager._last_compact_time = 0
    assert manager.trigger_compact()
    await manager.wait_for_current()


async def test_changes_are_told_beside_the_messages_until_the_next_compaction(
    tmp_path: Path,
):
    (tmp_path / "house.py").write_text(PLUGIN, encoding="utf-8")
    (tmp_path / "config.yaml").write_text(CONFIG, encoding="utf-8")
    (tmp_path / "a.txt").write_text("CONTENT OF A", encoding="utf-8")
    llm = Mind(["ok"])
    config = str(tmp_path / "config.yaml")

    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        keeper = await engine.add_creature(
            config, llm=llm, pwd=tmp_path, creature_id="keeper"
        )
        agent = keeper.agent

        async def turn(text: str, *answers: str) -> str:
            llm.say(*answers, "ok")
            assert (await keeper.run(text, timeout=20)).ok
            return _newest(llm)

        # What changes before the first request is simply in the prompt.
        agent.plugins.disable("house")
        agent.plugins.enable("house")
        await turn("one")
        sent = _prompt(llm)
        assert "HOUSE-RULE" in sent and "tree" in llm.tool_log[-1]
        assert await turn("two") == "two" and _goes_on(llm)

        # Eight creatures join: one addition, at the end, and only once.
        others = [
            await engine.add_creature(config, llm=Mind(["ok"]), pwd=tmp_path, name=name)
            for name in ("ada", "bob", "cy", "dee", "eve", "flo", "gus", "hal")
        ]
        for other in others:
            await engine.connect(keeper, other, channel=f"to-{other.name}")
        await wait_until(lambda: "to-hal" in agent.get_system_prompt())
        joined = await turn("three")
        assert joined.endswith("three") and "to-ada" in joined and "to-hal" in joined
        assert "HOUSE-RULE" not in joined
        assert await turn("four") == "four"
        assert _goes_on(llm) and _goes_on(llm, 0) and _prompt(llm) == sent
        history = json.dumps(keeper.agent.session_store.get_events("keeper"))
        assert joined.removesuffix("three").strip()[:40] in history

        # One more: only what is new about its place is told, not again how groups work.
        assert "## Working with the group" in joined
        ivy = await engine.add_creature(
            config, llm=Mind(["ok"]), pwd=tmp_path, name="ivy"
        )
        await engine.connect(keeper, ivy, channel="to-ivy")
        await wait_until(lambda: "to-ivy" in agent.get_system_prompt())
        joined = await turn("one more")
        assert "to-ivy" in joined and "## Working with the group" not in joined
        assert "## Your team" not in joined and _goes_on(llm)

        # Off and on again before the model hears of it: there is nothing to tell.
        agent.plugins.disable("house")
        agent.plugins.enable("house")
        assert await turn("five") == "five" and _goes_on(llm)

        # Off for a while; the model hears of the end and of the return in short.
        agent.plugins.disable("house")
        gone = await turn("six")
        assert "House rules" in gone and "HOUSE-RULE" not in gone
        assert "HOUSE-RULE" not in agent.get_system_prompt()
        agent.plugins.enable("house")
        back = await turn("seven")
        assert "House rules" in back and "HOUSE-RULE" not in back
        assert _goes_on(llm) and _prompt(llm) == sent

        # A plugin says something else from now on, and does not have to report it.
        house = agent.plugins.get_plugin("house")
        house.rule = "close the door."
        changed = await turn("seven and a half")
        assert "close the door." in changed and "GARDEN-RULE" not in changed
        assert await turn("nearly eight") == "nearly eight"
        assert _goes_on(llm) and _prompt(llm) == sent
        house.rule = "wipe your feet."

        # A tool goes off while the model calls it: the call does not run, the change is
        # told behind its result, and the list of tools stays the one that was sent.
        read = 'CALL read {"path": "a.txt"}'
        llm.during = lambda: agent.set_tool_enabled("read", False)
        await turn("eight", read)
        assert "Tools turned off" in _newest(llm)
        for text in ("eight", "eight again"):
            results = [m for m in llm.call_log[-1] if m["role"] == "tool"]
            assert "CONTENT OF A" not in str(results) and "The user turned" in str(
                results
            )
            assert "read" in llm.tool_log[-1] and _goes_on(llm) and _goes_on(llm, 0)
            await turn(text, read)
        agent.set_tool_enabled("read", True)
        assert "`read`" in await turn("nine")
        await turn("ten", read)
        assert "CONTENT OF A" in _newest(llm) and _goes_on(llm, 0)

        # Another answer to a message, and one from before the changes, read the same.
        request = llm.call_log[-1]
        llm.say("other")
        await agent.regenerate_last_response()
        assert _prompt(llm) == sent and _goes_on(llm, 0)
        assert request[0] == llm.call_log[-1][0]

        # The compaction makes the context new, and the prompt with it.
        agent.plugins.disable("house")
        await turn("eleven")
        assert _prompt(llm) == sent
        shown = await SystemPromptCommand().execute("", UserCommandContext(agent=agent))
        assert "HOUSE-RULE" not in shown.output and "House rules" in shown.output
        await _compact(agent)
        assert await turn("twelve") == "twelve"
        fresh = _prompt(llm)
        assert "HOUSE-RULE" not in fresh and "to-hal" in fresh and fresh != sent
        assert "system prompt" not in json.dumps(llm.call_log[-1][1:])
        assert agent.prompt_changes() == []
        agent.set_tool_enabled("tree", False)
        assert "`tree`" in await turn("thirteen")
        assert "tree" in llm.tool_log[-1] and _goes_on(llm)
        saved = llm.call_log[-1]
        path = str(agent.session_store.path)

    # A resumed session goes on with what was sent; a change in between is told.
    again = Mind(["ok"])
    async with await Terrarium.resume(path, llm=again, pwd=str(tmp_path)) as resumed:
        keeper = resumed.get_creature("keeper")
        toggle = keeper.agent.plugins.enable
        toggle("house")
        assert (await keeper.run("fourteen", timeout=20)).ok
        newest = _newest(again)
        assert "HOUSE-RULE" in newest and newest.endswith("fourteen")
        assert again.call_log[-1][: len(saved)] == saved
        assert again.tool_log[-1] == llm.tool_log[-1]

        # After a rest longer than any cache the prompt is built anew.
        again.cache_seconds = 0
        assert (await keeper.run("fifteen", timeout=20)).ok
        assert "HOUSE-RULE" in _prompt(again) and "tree" not in again.tool_log[-1]
        assert "HOUSE-RULE" not in json.dumps(again.call_log[-1][1:])


@tool
def clock() -> str:
    """Tell the time."""
    return "IT IS NOON"


@pytest.mark.parametrize("adds_tools", [True, False])
async def test_a_new_tool_and_an_edited_prompt(tmp_path: Path, adds_tools: bool):
    """A new tool comes with a message where the provider takes it, else with a new prompt."""
    (tmp_path / "house.py").write_text(PLUGIN, encoding="utf-8")
    (tmp_path / "config.yaml").write_text(CONFIG, encoding="utf-8")
    llm = Mind(["ok"])
    llm.adds_tools = adds_tools
    async with Terrarium() as engine:
        keeper = await engine.add_creature(
            str(tmp_path / "config.yaml"), llm=llm, pwd=tmp_path
        )
        agent = keeper.agent

        async def turn(text: str, *answers: str) -> str:
            llm.say(*answers, "ok")
            assert (await keeper.run(text, timeout=20)).ok
            return _newest(llm)

        await turn("one")
        first = _prompt(llm)
        agent.add_tool(clock)
        await turn("two", "CALL clock {}")
        assert "IT IS NOON" in _newest(llm)
        brought = [m[ADDED_TOOLS_KEY] for m in llm.call_log[-1] if ADDED_TOOLS_KEY in m]
        if adds_tools:
            assert _goes_on(llm, 0) and "clock" not in llm.tool_log[-1]
            assert [[one["name"] for one in tools] for tools in brought] == [["clock"]]
        else:
            assert "clock" in llm.tool_log[-1] and not brought

        # Who replaces the prompt wants the old one gone; what is added later is told.
        assert _prompt(llm) == first
        agent.update_system_prompt("GUARD THE DOOR.", replace=True)
        assert await turn("three") == "three"
        sent = _prompt(llm)
        assert sent.startswith("GUARD THE DOOR.")
        assert "You keep the house." not in json.dumps(llm.call_log[-1])
        agent.update_system_prompt("NEVER SLEEP.")
        assert "NEVER SLEEP." in await turn("and added")
        assert _prompt(llm) == sent and _goes_on(llm)
        agent.controller.pinned.pin("sign", "user", "MIND THE STEP.")
        assert "MIND THE STEP." in await turn("pinned")
        assert "MIND THE STEP." not in json.dumps(llm.call_log[-1][:-1])
        assert await turn("again") == "again" and _goes_on(llm)
        # Another model has no cache of this conversation.
        llm.model = "another"
        assert await turn("four") == "four"
        assert _prompt(llm).startswith("GUARD THE DOOR.")
        assert "You keep the house." not in json.dumps(llm.call_log[-1])
        assert llm.call_log[-1][1]["content"] == "MIND THE STEP."
        assert "MIND THE STEP." not in json.dumps(llm.call_log[-1][2:])
        assert "clock" in llm.tool_log[-1]

        # A picture cannot be told in words, so it brings a new prompt; then it stays.
        picture = ImagePart(url="data:image/png;base64,iVBORw0KGgo=")
        agent.controller.pinned.pin("photo", "user", [TextPart("A PHOTO"), picture])
        assert await turn("five") == "five"
        assert "A PHOTO" in json.dumps(llm.call_log[-1][2])
        assert await turn("six") == "six" and _goes_on(llm)


async def test_a_request_that_was_too_long_goes_again_with_the_tools_of_now(tmp_path):
    """The new prompt of the shortened request and its tool list say the same."""
    (tmp_path / "house.py").write_text(PLUGIN, encoding="utf-8")
    text = (
        f"{CONFIG}controller: {{llm: relay/one}}\ncompact: {{keep_recent_turns: 1}}\n"
    )
    (tmp_path / "config.yaml").write_text(text, encoding="utf-8")
    with real_llm_providers(), fake_model_server() as server:
        url = server.base_url
        save_backend(LLMBackend("relay", "openai", base_url=url))
        save_api_key("relay", "any")
        save_profile(LLMPreset("one", "m", provider="relay", max_context=100_000))

        def offered() -> list[list[str]]:
            return [
                [tool["function"]["name"] for tool in chat.get("tools") or ()]
                for chat in server.chats
            ]

        async with Terrarium() as engine:
            keeper = await engine.add_creature(str(tmp_path / "config.yaml"))
            for text in ("one", "two"):
                await keeper.run(text)
            keeper.agent.set_tool_enabled("tree", False)
            too_long = {"message": "Too long.", "code": "context_length_exceeded"}
            server.script += [Answer(status=400, error=too_long), Answer("SUMMARY")]
            asked = len(server.chats)
            assert (await keeper.run("three")).text == "ok"
            refused, again = offered()[asked], offered()[-1]
            assert "tree" in refused
            assert "tree" not in again and "read" in again
            assert "SUMMARY" in json.dumps(server.chats[-1]["messages"])
