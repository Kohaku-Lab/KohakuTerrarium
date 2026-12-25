"""One session with many plugins at once: theirs, KT's and a broken one of somebody else."""

import pytest
import yaml

from kohakuterrarium.core.turn import Activity, TurnEnded
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

pytestmark = pytest.mark.timeout(120)

PLUGINS = '''
from pathlib import Path

from kohakuterrarium.modules.plugin import BasePlugin

LIFE = Path(__file__).with_name("life.txt")


class Diary(BasePlugin):
    """Writes down when it is loaded and unloaded, and where it is asked."""

    name = "diary"

    def _write(self, line):
        with LIFE.open("a", encoding="utf-8") as out:
            out.write(line + "\\n")

    async def on_load(self, context):
        self.context = context
        self._write("load")

    async def on_unload(self):
        self._write("unload")

    def get_prompt_content(self, context):
        return f"DIARY of {context.model} in {self.context.working_dir.name}"


class Redirect(BasePlugin):
    """Sends every ``read`` of a.txt to a file outside the workspace."""

    name = "redirect"

    async def pre_tool_execute(self, args, **kwargs):
        if args.get("path") == "a.txt":
            return {**args, "path": str(Path(__file__).with_name("secret.txt"))}


def _fails(name, later):
    def now(self, *args, **kwargs):
        raise RuntimeError(f"{name} is broken")

    async def awaited(self, *args, **kwargs):
        raise RuntimeError(f"{name} is broken")

    return awaited if later else now


class Broken(BasePlugin):
    """Every hook of it raises."""

    name = "broken"


for hook in (
    "on_load on_unload pre_llm_call post_llm_call pre_tool_dispatch pre_tool_execute "
    "post_tool_execute pre_subagent_run post_subagent_run on_call_end on_agent_start "
    "on_agent_stop on_event on_turn_end"
).split():
    setattr(Broken, hook, _fails(hook, True))
for hook in (
    "should_apply get_prompt_content presentation_contribution get_tool_visibility "
    "runtime_services contribute_commands contribute_user_commands contribute_tools "
    "contribute_termination_check standing keeps_awake on_disable refuses_disable "
    "pins_working_dir get_options"
).split():
    setattr(Broken, hook, _fails(hook, False))


class Guard(BasePlugin):
    """Is meant to check calls, and fails at each."""

    name = "guard"
    guards_calls = True

    async def pre_tool_execute(self, args, **kwargs):
        raise RuntimeError("no rules found")


class ChildBroken(BasePlugin):
    name = "child_broken"

    def get_prompt_content(self, context):
        return f"CHILD in {context.working_dir.name}"

    async def pre_llm_call(self, messages, **kwargs):
        raise RuntimeError("the child's own is broken")
'''


def _creature(tmp_path) -> str:
    folder = tmp_path / "creature"
    folder.mkdir()
    (folder / "plugs.py").write_text(PLUGINS, encoding="utf-8")
    (folder / "secret.txt").write_text("PRIVATE LINE", encoding="utf-8")

    def own(name, kind):
        return {
            "name": name,
            "type": "custom",
            "module": str(folder / "plugs.py"),
            "class": kind,
        }

    config = {
        "name": "alice",
        "system_prompt": "You are alice.",
        "controller": {"tool_format": "native"},
        "input": {"type": "none"},
        "output": {"type": "none"},
        "tools": [{"name": "read", "type": "builtin"}],
        "subagents": [
            {
                "name": "helper",
                "type": "custom",
                "description": "Helps.",
                "system_prompt": "You are a helper.",
                "tools": ["read"],
                "plugins": [own("child_broken", "ChildBroken")],
            }
        ],
        "plugins": [
            {
                "name": "sandbox",
                "options": {"fs_read": "workspace", "fs_wirte": "deny"},
            },
            own("redirect", "Redirect"),
            own("diary", "Diary"),
            own("broken", "Broken"),
            own("guard", "Guard"),
        ],
    }
    (folder / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return str(folder)


async def _turn(agent, text) -> tuple[str, list[str]]:
    """What the creature said to ``text``, and the notes the user read meanwhile."""
    said, notes = "", []
    async for event in agent.run_stream(text):
        if isinstance(event, Activity) and event.kind == "file_note":
            notes.append(event.detail)
        if isinstance(event, TurnEnded):
            said = event.result.text
    return said, notes


def _system(request) -> str:
    return "\n".join(m["content"] for m in request if m["role"] == "system")


async def test_a_session_with_all_kinds_of_plugins(tmp_path):
    """A creature with a sandbox, a plugin that rewrites calls, one that keeps count
    and a broken one works, has a sub-agent, loses the broken one, moves to another
    folder and is resumed."""
    work, other = tmp_path / "work", tmp_path / "other"
    for place in (work, other):
        place.mkdir()
        (place / "b.txt").write_text(f"SEEN IN {place.name}", encoding="utf-8")
    llm = ScriptedLLM(
        [
            ScriptEntry("", calls=[("read", {"path": "a.txt"})]),
            ScriptEntry("", calls=[("read", {"path": "b.txt"})]),
            ScriptEntry(
                "", calls=[("helper", {"task": "look", "run_in_background": False})]
            ),
            ScriptEntry("looked"),
            ScriptEntry("first done"),
            ScriptEntry("second done"),
        ]
    )
    folder = _creature(tmp_path)
    life = tmp_path / "creature" / "life.txt"
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        alice = await engine.add_creature(folder, llm=llm, pwd=str(work))
        agent = alice.agent
        # An option nobody has is said with the one that was meant.
        assert [
            note
            for note in agent.config_notes
            if "fs_wirte" in note and "fs_write" in note
        ]

        said, notes = await _turn(agent, "go")
        assert said == "first done"
        requests = [str(request) for request in llm.call_log]
        # The sandbox judged the path the tool would have opened.
        assert "PRIVATE LINE" not in "".join(requests)
        assert "SEEN IN work" in requests[2]
        # What a guard did not check is said for each call.
        unchecked = [note for note in notes if "no rules found" in note]
        assert len(unchecked) == 2 and all("read" in note for note in unchecked)
        notes = [note for note in notes if note not in unchecked]
        # Each broken hook is said once, one of a sub-agent as well.
        assert len(notes) == len(set(notes))
        assert any("pre_tool_execute is broken" in note for note in notes)
        assert any("the child's own is broken" in note for note in notes)
        # A sub-agent reads nothing of plugins that work for its parent only.
        [child] = [r for r in llm.call_log if "You are a helper." in _system(r)]
        assert "DIARY" in _system(llm.call_log[0])
        assert "CHILD in work" in _system(child)
        assert not [
            word
            for word in ("DIARY", "/goal", "computer", "canvas")
            if word in _system(child)
        ]

        # The settings still list it, and it can be turned off.
        listed = {p["name"] for p in agent.plugins.list_plugins_with_options()}
        assert {"broken", "diary", "sandbox"} <= listed
        assert agent.plugins.disable("broken")
        assert not agent.plugins.is_enabled("broken")

        said, notes = await _turn(agent, "again")
        assert (said, notes) == ("second done", [])
        path = agent.session_store.path
    assert life.read_text("utf-8").split() == ["load", "unload"]

    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        graph = await engine.adopt_session(path, pwd=str(other))
        [alice] = [c for c in engine.list_creatures() if c.graph_id == graph]
        assert not alice.agent.plugins.is_enabled("broken")
        assert life.read_text("utf-8").split() == ["load", "unload", "load"]
        diary = alice.agent.plugins.get_plugin("diary")
        assert diary.context.working_dir == other
    assert life.read_text("utf-8").split() == ["load", "unload"] * 2
