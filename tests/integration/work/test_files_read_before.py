"""What a creature has read it may write to: after a restart, in a copy, on another disk."""

from pathlib import Path

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

from tests.helpers.packages.git_tree import Tree

pytestmark = pytest.mark.timeout(60)

FILES = ("same.txt", "changed.txt", "touched.txt")


def _calls(tool: str, *names: str, **args: str) -> ScriptEntry:
    return ScriptEntry("", calls=[(tool, {"path": name, **args}) for name in names])


async def _write_all(creature, llm: ScriptedLLM) -> dict[str, str]:
    """What each of the files holds after the creature tried to write it."""
    await creature.agent.run("write them")
    folder = Path(creature.get_status()["pwd"])
    return {name: (folder / name).read_text("utf-8").strip() for name in FILES}


async def test_files_read_before_a_restart_are_known_after_it(tmp_path):
    project = Tree(tmp_path / "project")
    project.commit(**dict.fromkeys(FILES, "old\n"))
    where = {"session_dir": str(tmp_path / "s"), "pwd": str(project.root)}
    config = AgentConfig(
        name="ann",
        system_prompt="x",
        tools=[ToolConfigItem(name=name) for name in ("read", "write")],
    )
    writes = _calls("write", *FILES, content="new")

    llm = ScriptedLLM([_calls("read", *FILES), "read", *["ok"] * 3])
    async with Terrarium(**where) as engine:
        ann = await engine.add_creature(config, llm=llm, io="none")
        await ann.agent.run("read them")
        store = ann.agent.session_store
        await store.run(store.flush)
        saved = store.path

    project.write("changed.txt", "by somebody else\n")
    project.write("touched.txt", "old\n")
    llm = ScriptedLLM([writes, "done", writes, "done"])
    async with Terrarium(**where) as engine:
        await engine.adopt_session(saved, llm=llm)
        [ann] = engine.list_creatures()
        # Its files stand on the disk with another time, and hold the same.
        bee = await engine.bud(ann, name="bee")
        for one in (bee, ann):
            assert await _write_all(one, llm) == {
                "same.txt": "new",
                "changed.txt": "by somebody else",
                "touched.txt": "new",
            }
        refused = str(llm.call_log[-1])
        assert refused.count("modified since last read") == 1
        assert "has not been read yet" not in refused
