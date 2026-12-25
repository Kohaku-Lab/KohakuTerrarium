"""Journey: the check of a sandbox crashes while a creature works.

The call is refused, the creature reads that the sandbox itself is at fault, and the
warning stands until it works again or is switched off. A plugin that guards nothing
fails as before: the call goes on.
"""

import json
from pathlib import Path

from kohakuterrarium.cli.notes import tell_config_notes, tell_guards
from kohakuterrarium.core.agent.notes.standing import standing_of
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

PLUGINS = """
from pathlib import Path

from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.modules.plugin.base import BasePlugin

BROKEN = Path({broken!r})


class Strict(SandboxPlugin):
    name = "strict"

    async def pre_tool_execute(self, args, **kwargs):
        if BROKEN.exists():
            raise OSError("the rules cannot be read")
        return await super().pre_tool_execute(args, **kwargs)


class Diary(BasePlugin):
    name = "diary"

    async def pre_tool_execute(self, args, **kwargs):
        raise OSError("the diary is full")
"""


def _write(path: str) -> ScriptEntry:
    args = {"path": path, "content": "x"}
    return ScriptEntry(calls=[("write", args)])


def _guards(agent) -> list[tuple[str, str]]:
    found = standing_of(agent)
    return [(one["plugin"], one["error"]) for one in found if one["kind"] == "guard"]


def _tool_said(llm: ScriptedLLM) -> str:
    """The newest result of a tool that the model was sent."""
    return next(
        str(message["content"])
        for message in reversed(llm.call_log[-1])
        if message["role"] == "tool"
    )


async def test_calls_are_refused_while_the_sandbox_itself_fails(tmp_path: Path):
    broken, work = tmp_path / "broken", tmp_path / "work"
    bob = tmp_path / "bob"
    bob.mkdir()
    work.mkdir()
    (bob / "guards.py").write_text(PLUGINS.format(broken=str(broken)))
    plugins = [
        {"name": name, "type": "custom", "module": "./guards.py", "class": kind}
        for name, kind in (("strict", "Strict"), ("diary", "Diary"))
    ]
    config = {
        "name": "bob",
        "system_prompt": "You write notes.",
        "tool_format": "native",
        "tools": [{"name": "write", "type": "builtin"}],
        "plugins": plugins,
    }
    (bob / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
    script = [
        entry
        for name in ("a", "b", "c", "d")
        for entry in (_write(f"{name}.txt"), ScriptEntry("Done."))
    ]
    llm = ScriptedLLM(script)
    async with Terrarium(session_dir=str(tmp_path / "s"), pwd=str(work)) as engine:
        agent = (await engine.add_creature(str(bob), llm=llm)).agent

        # The diary fails at every call and stops none.
        await agent.run("Write a.")
        assert (work / "a.txt").exists() and _guards(agent) == []

        broken.touch()
        await agent.run("Write b.")
        assert not (work / "b.txt").exists()
        assert _guards(agent) == [("strict", "the rules cannot be read")]
        said = _tool_said(llm)
        assert "strict" in said and "the rules cannot be read" in said

        # It stands until the sandbox works again, and the creature hears of that.
        await agent.plugins.guards.check_again()
        assert _guards(agent)
        broken.unlink()
        await agent.plugins.guards.check_again()
        assert _guards(agent) == []
        await agent.run("Write c.")
        assert (work / "c.txt").exists()
        assert "strict" in json.dumps(llm.call_log[-1][-4:])

        # Switched off, it stands in nobody's way.
        broken.touch()
        agent.plugins.disable("strict")
        await agent.run("Write d.")
        assert (work / "d.txt").exists() and _guards(agent) == []


async def test_the_start_tells_a_sandbox_that_cannot_be_made_once(tmp_path, capsys):
    bob = tmp_path / "bob"
    bob.mkdir()
    plugins = [
        {"name": "sandbox", "options": {"fs_read": "nonsense"}},
        {"name": "budget", "options": {"turn_bugdet": 3}},
    ]
    config = {"name": "bob", "system_prompt": "You read.", "plugins": plugins}
    (bob / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
    async with Terrarium(session_dir=str(tmp_path / "s"), pwd=str(tmp_path)) as engine:
        creature = await engine.add_creature(
            str(bob), llm=ScriptedLLM(["ok"]), strict=False
        )
        tell_config_notes(engine.list_creatures())
        tell_guards(engine.list_creatures())
        # The page and ktui show these notes beside the guard, or after its switch.
        shown = [creature.get_status()["config_notes"]]
        assert "nonsense" in str(creature.get_status()["standing"])
        creature.agent.plugins.disable("sandbox")
        shown.append(creature.get_status()["config_notes"])
        assert ["nonsense" in str(notes) for notes in shown] == [False, False]
        assert all("turn_bugdet" in str(notes) for notes in shown)
    said = capsys.readouterr().err
    assert said.count("nonsense") == 1 and "/plugin disable sandbox" in said
    # Another fault of the same config is still told.
    assert "turn_bugdet" in said
