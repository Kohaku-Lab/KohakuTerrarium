"""The text tools leave the files of a session closed, which they know by their names."""

import pytest

from kohakuterrarium.builtins.tools.files.edit import EditTool
from kohakuterrarium.builtins.tools.files.grep import GrepTool
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.utils.file.guard import FileReadState

OF_SESSIONS = [
    "s.kohakutr",
    "s.kohakutr-v4",
    "s.kohakutr.v2",
    "s.kt.v3",
    "s.KOHAKUTR-V4",
    "s.kohakutr-wal",
    "s.kohakutr-v4-shm",
    "s.kohakutr.drives",
    "s.kohakutr-v4.drives-wal",
    ".kt-index.kvault",
]
OTHERS = ["Main.kt", "s.kohakutr.md", "kohakutr-v4", "s.kohakutr-v4.txt"]


@pytest.mark.parametrize("name", OF_SESSIONS + OTHERS)
async def test_a_file_of_a_session_is_left_closed(tmp_path, name):
    """Text in it would be found and changed if the tools opened it."""
    file = tmp_path / name
    file.write_text("needle\n", encoding="utf-8")
    context = ToolContext(
        agent_name="a",
        session=None,
        working_dir=tmp_path,
        file_read_state=FileReadState(),
    )
    ours = name in OF_SESSIONS

    async def run(tool, **args):
        return await tool.execute(args, context=context)

    found = await run(GrepTool(), pattern="needle")
    assert (f"{name}:1: needle" in found.output) is not ours
    read = await run(ReadTool(), path=name)
    assert bool(read.error) is ours
    assert ("needle" in str(read.output)) is not ours
    edit = await run(EditTool(), path=name, old="needle", new="thread")
    assert bool(edit.error) is ours, edit.error
    assert file.read_text(encoding="utf-8") == ("needle\n" if ours else "thread\n")
