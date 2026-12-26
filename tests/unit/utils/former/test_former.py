"""What was written for 2.2 finds the parts of KT that are somewhere else now.

``named_in_2_2.json`` lists every import that the documents and examples of 2.2.7 show or
that a package of the market of December 2026 makes, below ``kohakuterrarium``.
"""

import importlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import kohakuterrarium
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.loader import ModuleLoader, OtherVersionError
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils import former

HERE = Path(__file__).parent
REPO = HERE.parents[3]
NAMED = json.loads((HERE / "named_in_2_2.json").read_text(encoding="utf-8"))
PLACES = former.places()
_DOTTED = re.compile(r"\bkohakuterrarium((?:\.\w+)+)")


def _taken(module: str, name: str):
    return getattr(__import__(module, fromlist=[name]), name)


@pytest.mark.parametrize("module", NAMED)
def test_an_import_that_2_2_showed_still_works(module):
    whole = f"kohakuterrarium.{module}".rstrip(".")
    importlib.import_module(whole)
    for name in NAMED[module]:
        _taken(whole, name)


def test_every_place_in_the_table_exists_and_no_former_one_does():
    here = Path(kohakuterrarium.__file__).parent
    for old, now in PLACES["modules"].items():
        assert former.module_now(old) == f"kohakuterrarium.{now}"
        assert importlib.util.find_spec(f"kohakuterrarium.{now}"), now
        place = here.joinpath(*old.split("."))
        assert not place.with_suffix(".py").exists(), old
        assert not (place / "__init__.py").exists(), old
    for module, names in PLACES["names"].items():
        for name in names:
            now = former.name_now(f"kohakuterrarium.{module}.{name}")
            home, _, there = now.rpartition(".")
            value = getattr(importlib.import_module(home), there)
            if not here.joinpath(*module.split(".")).with_suffix(".py").exists():
                assert _taken(f"kohakuterrarium.{module}", name) is value, now


def test_nothing_of_our_own_uses_a_former_place():
    # These pretend to be a package that was written for 2.2.
    pretend = {"test_first_package.py", "test_packages_between_people.py", HERE.name}
    found = {}
    for top in ("src/kohakuterrarium", "tests", "examples", "packaging", "scripts"):
        for file in (REPO / top).rglob("*.py"):
            if pretend & {file.name, file.parent.name}:
                continue
            text = file.read_text(encoding="utf-8", errors="replace")
            for dotted in {place[1:] for place in _DOTTED.findall(text)}:
                module, _, name = dotted.rpartition(".")
                if former.module_now(dotted) or name in PLACES["names"].get(module, ()):
                    found.setdefault(file.relative_to(REPO).as_posix(), []).append(
                        dotted
                    )
    assert found == {}


_PACK = """
from kohakuterrarium.browser.actions import parse_actions, run_batch
from kohakuterrarium.browser.actions.kinds import KINDS
from kohakuterrarium.browser.actions import KINDS as also
from kohakuterrarium.builtins.plugins.goal import GoalPlugin
from kohakuterrarium.builtins.plugins.goal.plugin import GoalPlugin as same
from kohakuterrarium.laboratory.adapters import StudioCatalogAdapter
from kohakuterrarium.terrarium.drive.goal_plugin import GoalPlugin as now

assert GoalPlugin is same is now and also is KINDS
"""
# What git leaves of a package that moved: its folders, with nothing but ``__pycache__``.
_LEFT = """
import kohakuterrarium.builtins.plugins, kohakuterrarium.laboratory
kohakuterrarium.builtins.plugins.__path__.append("left")
kohakuterrarium.laboratory.__path__.append("left")
import kohakuterrarium.builtins.plugins.goal, kohakuterrarium.laboratory.adapters
"""
# The Python of the Android app has a finder of its own in the place of the usual one.
_APP = """
from importlib.machinery import PathFinder
sys.meta_path[sys.meta_path.index(PathFinder)] = type("AppFinder", (PathFinder,), {})
"""


@pytest.mark.parametrize(
    ("python", "left"),
    [("", ""), ("", _LEFT), (_APP, "")],
    ids=["clean", "after a pull", "in the app of a phone"],
)
def test_a_former_place_gives_the_very_thing_and_is_told_once(python, left, tmp_path):
    """In a process of its own: nothing is read before somebody asks."""
    (tmp_path / "pack.py").write_text(_PACK, encoding="utf-8")
    for folder in ("goal", "adapters/studio"):
        (tmp_path / "left" / folder / "__pycache__").mkdir(parents=True)
    code = (
        f"import sys\n{python}\nimport kohakuterrarium.core.agent as first\n"
        "assert 'kohakuterrarium.utils.former' not in sys.modules\n"
        f"{left}\nimport pack"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env={
            **os.environ,
            "KT_LOG_STDERR": "1",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONPATH": str(Path(kohakuterrarium.__file__).parents[1]),
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert done.returncode == 0, done.stderr
    told = [line for line in done.stderr.splitlines() if "former place" in line]
    assert [line.count("terrarium.drive.goal_plugin") for line in told] == [0, 1, 1, 0]
    assert all("pack.py" in line for line in told)


GONE = {
    "from kohakuterrarium.builtins.tools.search_memory import SearchMemoryTool": (
        "kohakuterrarium.builtins.tools.search_history"
    ),
    "from kohakuterrarium.utils.async_utils import to_thread": "asyncio.to_thread",
    "from kohakuterrarium.mcp_server.workspaces import WorkspaceRegistration": (
        "kohakuterrarium.mcp_server.registry.WorkspaceRegistration"
    ),
}


@pytest.mark.parametrize("line", GONE)
def test_what_does_not_load_names_the_place_of_today(line, tmp_path):
    (tmp_path / "part.py").write_text(f"{line}\nclass Part: ...\n", encoding="utf-8")
    with pytest.raises(OtherVersionError, match=f"which is {re.escape(GONE[line])} in"):
        ModuleLoader(tmp_path).load_class("part.py", "Part")


def _metadata(event):
    return getattr(event, "metadata", None) or {}


HOOK = """
from kohakuterrarium.modules.plugin.base import BasePlugin

class Mine(BasePlugin):
    name = "mine"
    async def pre_llm_call(self, messages, **kwargs):
        from kohakuterrarium.{} import {}
"""


@pytest.mark.parametrize(
    ("module", "name", "tells"),
    [
        (
            "core.conversation.sanitize",
            "prune_orphan_tool_pairs",
            "core.conversation.sanitize, which this KohakuTerrarium does not have",
        ),
        (
            "utils.async_utils",
            "to_thread",
            "utils.async_utils.to_thread, which is asyncio.to_thread in this "
            "KohakuTerrarium",
        ),
    ],
)
async def test_a_hook_that_imports_what_is_gone_is_told_in_a_sentence(
    module, name, tells, tmp_path, caplog
):
    (tmp_path / "mine.py").write_text(HOOK.format(module, name), encoding="utf-8")
    plugin = ModuleLoader(tmp_path).load_class("mine.py", "Mine")()
    agent = await Agent.build(
        AgentConfig(name="a"),
        llm=ScriptedLLM(["an answer"]),
        io="headless",
        plugins=[plugin],
        pwd=str(tmp_path),
    )
    await agent.start()
    try:
        events = [event async for event in agent.run_stream("hello")]
    finally:
        await agent.stop()
    assert events[-1].result.text == "an answer"
    shown = [e.metadata["note"] for e in events if "note" in _metadata(e)]
    said = f"mine.py is written for an older KohakuTerrarium: it uses kohakuterrarium.{tells}"
    [told] = {note["error"]: note for note in shown if "error" in note}.values()
    assert told["error"] == said
    assert set(told["said"]) >= {"zh-TW", "zh-CN", "ja", "ko", "de"}
    logged = [one for one in caplog.records if one.message == "Plugin hook failed"]
    assert logged and not any(one.exc_info for one in logged)
