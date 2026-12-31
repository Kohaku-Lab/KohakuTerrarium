"""What a creature is built from is read in a thread, and not by the event loop.

On a home that lies on a network share each access is a round trip, and a loop that waits
for hundreds of them answers nobody. The first creature of a process is the dearest one, so
each journey runs in a process of its own.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# Runs in the new process: counts what its loop's own thread asks of the disk.
_PROGRAM = """
import asyncio, json, os, sys, threading
from pathlib import Path

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

creature, how = Path(sys.argv[1]), sys.argv[2]
loop_thread, counting = threading.get_ident(), False
looks, imports = [], []


def note(found, what):
    if counting and threading.get_ident() == loop_thread:
        found.append(str(what))


def heard(event, args):
    if event == "open" and isinstance(args[0], (str, bytes)):
        note(looks, args[0])
    elif event in ("os.listdir", "os.scandir"):
        note(looks, args[0])
    elif event == "import" and args[0].split(".")[0] in ("kohakuterrarium", "tea_pack"):
        note(imports, args[0])


def counted(real):
    def ask(path, *args, **kwargs):
        note(looks, path)
        return real(path, *args, **kwargs)

    return ask


sys.addaudithook(heard)
for name in ("stat", "lstat"):
    setattr(os, name, counted(getattr(os, name)))


async def build():
    if how == "agent":
        return await Agent.build(creature, llm=ScriptedLLM(), io="headless")
    saved = how == "session"
    engine = Terrarium(session_dir="sessions" if saved else None)
    made = await engine.add_creature(
        creature,
        llm=ScriptedLLM(),
        io="headless",
        start=saved,
        session=None if saved else False,
    )
    return made.agent


async def main():
    global counting
    counting = True
    agent = await build()
    building = len(looks)
    looks.clear()
    agent.refresh_system_prompt()
    counting = False
    print(json.dumps({
        "building": building,
        "again": looks,
        "imports": imports,
        "prompt": agent.get_system_prompt(),
        "tools": agent.registry.list_tools(),
        "plugins": [one["name"] for one in agent.plugins.list_plugins()],
        "skills": [one.name for one in agent.skills.list_enabled()],
    }))


asyncio.run(main())
"""
# Without what is found ahead there are several hundred. A session that is opened and
# begun looks at its own file at each commit, and at the keys at each of its steps.
_FEW = {"agent": 60, "engine": 60, "session": 130}


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """A home with the browser opened and a package that has a plugin and a tool."""
    config = tmp_path / ".kohakuterrarium"
    pack = config / "packages" / "tea-pack"
    code = pack / "tea_pack"
    code.mkdir(parents=True)
    (config / "computer.json").write_text('{"browser": true}', encoding="utf-8")
    (pack / "kohaku.yaml").write_text(
        "name: tea-pack\n"
        "version: 1.0.0\n"
        "framework_hints:\n"
        "  framework.execution_model: Tea is served first.\n"
        "plugins:\n"
        "  - {name: tea, module: tea_pack.plugin, class: TeaPlugin}\n"
        "tools:\n"
        "  - {name: brew, module: tea_pack.tool, class: BrewTool}\n",
        encoding="utf-8",
    )
    (code / "__init__.py").write_text("", encoding="utf-8")
    (code / "plugin.py").write_text(
        "from kohakuterrarium.modules.plugin.base import BasePlugin\n"
        "class TeaPlugin(BasePlugin):\n"
        "    name = 'tea'\n",
        encoding="utf-8",
    )
    (code / "tool.py").write_text(
        "from kohakuterrarium.modules.tool.base import BaseTool, ToolResult\n"
        "class BrewTool(BaseTool):\n"
        "    tool_name = 'brew'\n"
        "    description = 'Brew a pot of tea.'\n"
        "    async def _execute(self, args, **kwargs):\n"
        "        return ToolResult(output='tea')\n",
        encoding="utf-8",
    )
    creature = pack / "creatures" / "host"
    skill = creature / "prompts" / "skills" / "pour"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: pour\ndescription: Pour the tea.\n---\nSlowly.\n", encoding="utf-8"
    )
    (creature / "system.md").write_text("You serve tea.", encoding="utf-8")
    (creature / "config.yaml").write_text(
        "name: host\n"
        "system_prompt_file: system.md\n"
        "tool_format: native\n"
        "tools:\n"
        "  - bash\n  - read\n  - web_fetch\n"
        "  - {name: brew, type: package}\n",
        encoding="utf-8",
    )
    return tmp_path


@pytest.mark.parametrize("how", list(_FEW))
def test_the_loop_reads_next_to_nothing_for_a_new_creature(home: Path, how: str):
    creature = home / ".kohakuterrarium/packages/tea-pack/creatures/host"
    work = home / "work"
    work.mkdir()
    done = subprocess.run(
        [sys.executable, "-c", _PROGRAM, str(creature), how],
        cwd=work,
        env={
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "KT_CONFIG_DIR": str(home / ".kohakuterrarium"),
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=100,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    told = json.loads(done.stdout.splitlines()[-1])

    # It is whole: everything that was found ahead has reached it.
    assert "You serve tea." in told["prompt"]
    assert "Tea is served first." in told["prompt"]
    assert {"bash", "read", "web_fetch", "brew", "memory"} <= set(told["tools"])
    assert {"tea", "browser", "ui.view"} <= set(told["plugins"])
    assert "pour" in told["skills"]

    assert told["building"] < _FEW[how]
    assert told["imports"] == []
    assert told["again"] == []
