"""An agent that changes a file of an installed package is told so by every file tool."""

import pytest

from kohakuterrarium.builtins.tools.files.edit import EditTool
from kohakuterrarium.builtins.tools.files.multi_edit import MultiEditTool
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.packages import locations
from kohakuterrarium.utils.file.guard import FileReadState

TWO = {"old": "two", "new": "TWO"}


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        (WriteTool, {"content": "one\nTWO\n"}),
        (EditTool, TWO),
        (EditTool, {"diff": "@@ -1,2 +1,2 @@\n one\n-two\n+TWO\n"}),
        (MultiEditTool, {"edits": [TWO]}),
    ],
)
async def test_the_answer_names_the_package(tmp_path, monkeypatch, tool, args):
    monkeypatch.setattr(locations, "PACKAGES_DIR", tmp_path / "packages")
    said = {}
    for folder in ("packages/crew", "elsewhere"):
        file = tmp_path / folder / "prompt.md"
        file.parent.mkdir(parents=True)
        file.write_text("one\ntwo\n", "utf-8")
        context = ToolContext(
            agent_name="helper",
            session=None,
            working_dir=tmp_path,
            file_read_state=FileReadState(),
        )
        assert (await ReadTool().execute({"path": str(file)}, context=context)).success
        result = await tool().execute({"path": str(file), **args}, context=context)
        assert result.error is None and "TWO" in file.read_text("utf-8")
        said[folder] = result.output
    assert "installed package crew" in said["packages/crew"]
    assert "package" not in said["elsewhere"].replace(str(tmp_path), "")
