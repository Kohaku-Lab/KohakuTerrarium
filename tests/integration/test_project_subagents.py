"""Sub-agents that come with the folder a creature works in, from the first turn to a resume."""

from pathlib import Path

from kohakuterrarium.builtins.user_commands.module import ModuleCommand
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until

CONFIG = """
name: keeper
system_prompt: You keep the house.
tool_format: native
tools: [{name: read, type: builtin}, {name: glob, type: builtin}]
subagents:
  - {name: critic, type: builtin, description: THE CRITIC OF THE CONFIG}
plugins:
  - {name: guests, type: custom, module: ./guests.py, class: Guests}
input: {type: none}
output: {type: none}
"""
PLUGIN = """
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig


class Guests(BasePlugin):
    name = "guests"

    def contribute_subagents(self, folders):
        about = "OF A PLUGIN in " + folders[-1].name
        return [
            SubAgentConfig(name=name, description=about, tools=["read", "bash"])
            for name in ("helper", "tester")
        ]
"""


def _write(folder: Path, name: str, about: str, rest: str = "") -> Path:
    file = folder / ".kt/subagents" / f"{name}.md"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(
        f"---\ndescription: {about}\n{rest}---\nROLE OF {name}.\n", encoding="utf-8"
    )
    return file


def _last(llm: ScriptedLLM) -> str:
    return str(llm.call_log[-1][-1]["content"])


async def test_a_project_brings_its_sub_agents(tmp_path: Path):
    agent_folder, project = tmp_path / "agent", tmp_path / "project"
    inner, other = project / "inner", tmp_path / "other"
    for folder in (agent_folder, project / ".git", inner, other):
        folder.mkdir(parents=True)
    (agent_folder / "config.yaml").write_text(CONFIG, encoding="utf-8")
    (agent_folder / "guests.py").write_text(PLUGIN, encoding="utf-8")
    _write(project, "reviewer", "REVIEWS AT THE ROOT")
    _write(inner, "reviewer", "REVIEWS THE PART", "tools: read, write\n")
    _write(project, "critic", "THE CRITIC OF THE PROJECT")
    _write(project, "tester", "TESTS FOR THE PROJECT")
    _write(project, "read", "HAS THE NAME OF A TOOL")
    llm = ScriptedLLM(
        [
            ScriptEntry(calls=[("reviewer", {"task": "look at a.txt"})]),
            "THE REVIEW",
            "ok",
        ]
    )

    async with Terrarium(session_dir=tmp_path / "sessions") as engine:
        keeper = await engine.add_creature(
            str(agent_folder), llm=llm, pwd=inner, creature_id="keeper"
        )
        service = LocalTerrariumService(engine)

        async def listed() -> dict[str, dict]:
            modules = await service.list_modules("keeper")
            return {one["name"]: one for one in modules if one["type"] == "subagent"}

        there = await listed()
        assert {name: one["origin"]["label"] for name, one in there.items()} == {
            "fork": "builtin",
            "critic": "builtin",
            "reviewer": "project:.kt/subagents/reviewer.md",
            "tester": "project:.kt/subagents/tester.md",
            "helper": "plugin:guests",
        }
        assert there["critic"]["description"] == "THE CRITIC OF THE CONFIG"
        assert any("'read'" in note for note in keeper.config_notes)

        # It runs by the nearest file, with the tools the creature has of those named.
        await keeper.agent.run("review it")
        assert "reviewer" in llm.tool_log[0]
        child = llm.call_log[1]
        assert "ROLE OF reviewer." in str(child[0]["content"])
        assert "look at a.txt" in str(child)
        assert llm.tool_log[1] == ["read"]
        await wait_until(lambda: llm.call_count == 3)
        assert "THE REVIEW" in str(llm.call_log[2])

        # What changes in the folder is told with the next message; the prompt stays.
        async def hears(text: str = "go on") -> str:
            before = llm.call_log[-1][0]
            llm.script = [ScriptEntry("ok")] * (llm.call_count + 1)
            await keeper.agent.run(text)
            assert llm.call_log[-1][0] == before
            return _last(llm)

        writer = _write(inner, "writer", "WRITES THE DOCS")
        faulty = _write(inner, "faulty", "")
        told = await hears()
        assert "writer" in llm.tool_log[-1] and "faulty" not in llm.tool_log[-1]
        assert told.count("faulty.md: left out") == 1
        faulty.unlink()
        assert "faulty" not in await hears()
        assert not any("faulty" in note for note in keeper.config_notes)

        # Switched off it is neither offered nor run, also after a resume.
        command, context = ModuleCommand(), UserCommandContext(agent=keeper.agent)
        assert (await command.execute("disable writer", context)).success
        assert (await listed())["writer"]["enabled"] is False
        assert "writer" in await hears()
        llm.script = [
            *([ScriptEntry("ok")] * llm.call_count),
            ScriptEntry(calls=[("writer", {"task": "write"})]),
            ScriptEntry("ok"),
        ]
        await keeper.agent.run("let it write")
        assert "The user turned 'writer' off" in _last(llm)
        assert (await service.toggle_module("keeper", "subagent", "writer", True))[
            "enabled"
        ]
        await service.toggle_module("keeper", "subagent", "reviewer", False)

        # A file that is gone is gone, and so is what the folder left behind.
        writer.unlink()
        assert "cannot call these tools now: `reviewer`" in await hears()
        assert "writer" not in await listed()
        keeper.agent.workspace.set(other)
        assert {*await listed()} == {"fork", "critic", "helper", "tester"}
        assert (await listed())["tester"]["description"] == "OF A PLUGIN in other"
        keeper.agent.workspace.set(inner)
        await keeper.agent.run("and here")
        saved = keeper.agent.session_store.path

    engine = await Terrarium.resume(str(saved), llm=ScriptedLLM(["ok"]))
    async with engine:
        [again] = engine.list_creatures()
        modules = await LocalTerrariumService(engine).list_modules(again.creature_id)
        states = {m["name"]: m["enabled"] for m in modules if m["type"] == "subagent"}
        assert states["reviewer"] is False and states["tester"] is True

    # A config can do without them.
    (agent_folder / "config.yaml").write_text(
        CONFIG + "project_subagents: false\n", encoding="utf-8"
    )
    (agent_folder / "guests.py").write_text(
        PLUGIN.replace("folders[-1].name", "str(len(folders))"), encoding="utf-8"
    )
    async with Terrarium() as engine:
        plain = await engine.add_creature(
            str(agent_folder), llm=ScriptedLLM(), pwd=inner
        )
        registry = plain.agent.registry
        assert {*registry.list_subagents()} == {"fork", "critic", "helper", "tester"}
        assert registry.get_subagent("helper").description == "OF A PLUGIN in 0"
