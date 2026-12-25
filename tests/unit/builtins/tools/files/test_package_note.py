"""An agent that changes a file of an installed package is told so by every file tool."""

import pytest

from kohakuterrarium.builtins.tools.files.edit import EditTool
from kohakuterrarium.builtins.tools.files.multi_edit import MultiEditTool
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.packages import locations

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
async def test_the_answer_names_the_package(run, tmp_path, monkeypatch, tool, args):
    monkeypatch.setattr(locations, "PACKAGES_DIR", tmp_path / "packages")
    said = {}
    for folder in ("packages/crew", "elsewhere"):
        file = tmp_path / folder / "prompt.md"
        file.parent.mkdir(parents=True)
        file.write_text("one\ntwo\n", "utf-8")
        assert (await run(ReadTool(), path=str(file))).success
        result = await run(tool(), path=str(file), **args)
        assert result.error is None and "TWO" in file.read_text("utf-8")
        said[folder] = result.output
    assert "installed package crew" in said["packages/crew"]
    assert "package" not in said["elsewhere"].replace(str(tmp_path), "")
