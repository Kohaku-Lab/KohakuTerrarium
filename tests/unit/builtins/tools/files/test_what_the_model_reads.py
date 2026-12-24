"""An answer of a file tool says how to go on: the rest, the closest place, the path."""

import re
import sys

import pytest

from kohakuterrarium.builtins.tools.files.edit import EditTool
from kohakuterrarium.builtins.tools.files.glob import GlobTool
from kohakuterrarium.builtins.tools.files.grep import GrepTool
from kohakuterrarium.builtins.tools.files.multi_edit import MultiEditTool
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.files.tree import TreeTool
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.utils.file.guard import FileReadState

SOURCE = "class Box:\n    def size(self):\n        return 1\n\n    def name(self):\n"


@pytest.fixture
def call(tmp_path):
    context = ToolContext(
        agent_name="reader",
        session=None,
        working_dir=tmp_path,
        file_read_state=FileReadState(),
    )

    async def run(tool, **args):
        return await tool().execute(args, context=context)

    return run


async def test_a_long_file_is_read_to_its_end_by_what_each_answer_says(call, tmp_path):
    lines = [f"line {n} " + "x" * 200 for n in range(1, 4001)]
    (tmp_path / "long.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    offset, seen = 1, []
    for _ in range(20):
        output = (await call(ReadTool, path="long.txt", offset=offset)).output
        rows = re.findall(r"^\s*(\d+)→(.*)$", output, re.M)
        assert [int(n) for n, _ in rows] == list(range(offset, offset + len(rows)))
        seen += [text for _, text in rows]
        further = re.search(r"offset=(\d+) goes on", output)
        if further is None:
            break
        offset = int(further[1])
    assert seen == lines


async def test_the_line_number_of_a_match_is_the_offset_of_read(call, tmp_path):
    (tmp_path / "box.py").write_text(SOURCE, encoding="utf-8")
    found = (await call(GrepTool, pattern="def name", path=".")).output
    line = int(re.search(r"box\.py:(\d+)", found)[1])
    shown = (await call(ReadTool, path="box.py", offset=line, limit=1)).output
    assert "def name" in shown and "def size" not in shown


async def test_read_past_the_end_says_how_long_the_file_is(call, tmp_path):
    (tmp_path / "box.py").write_text(SOURCE, encoding="utf-8")
    result = await call(ReadTool, path="box.py", offset=90)
    assert "5 lines" in (result.output or "") + (result.error or "")


async def test_a_match_in_a_minified_file_is_shown_alone(call, tmp_path):
    text = "a" * 60_000 + "NEEDLE" + "b" * 60_000
    (tmp_path / "app.min.js").write_text(text, encoding="utf-8")
    output = (await call(GrepTool, pattern="NEEDLE", path=".")).output
    assert "NEEDLE" in output and len(output) < 1500


@pytest.mark.parametrize("tool", [EditTool, MultiEditTool])
async def test_text_that_is_not_there_is_answered_with_the_closest_place(
    call, tmp_path, tool
):
    target = tmp_path / "box.py"
    target.write_text(SOURCE, encoding="utf-8")
    await call(ReadTool, path="box.py")
    change = {"old": "  def size(self):\n    return 2", "new": "pass"}
    args = change if tool is EditTool else {"edits": [change]}
    result = await call(tool, path="box.py", **args)
    assert "2→    def size(self):" in result.error
    assert target.read_text(encoding="utf-8") == SOURCE


async def test_every_edit_that_fails_is_named_at_once(call, tmp_path):
    target = tmp_path / "box.py"
    target.write_text(SOURCE, encoding="utf-8")
    await call(ReadTool, path="box.py")
    edits = [{"old": old, "new": "x"} for old in ("gone", "return 1", "lost")]
    result = await call(MultiEditTool, path="box.py", edits=edits)
    assert "edit[0]" in result.error and "edit[2]" in result.error
    assert "edit[1]" not in result.error
    assert target.read_text(encoding="utf-8") == SOURCE


async def test_a_large_edit_is_not_repeated_whole(call, tmp_path):
    lines = [f"line {n}" for n in range(3000)]
    (tmp_path / "big.txt").write_text("\n".join(lines), encoding="utf-8")
    await call(ReadTool, path="big.txt")
    old, new = "\n".join(lines[:2000]), "\n".join(f"new {n}" for n in range(2000))
    edits = [{"old": old, "new": new}]
    output = (await call(MultiEditTool, path="big.txt", edits=edits)).output
    assert "new 0" in output and len(output) < 6000


async def test_a_tree_shows_the_whole_top_before_anything_deep(call, tmp_path):
    deep = tmp_path / "a_deep" / "one" / "two"
    deep.mkdir(parents=True)
    for n in range(300):
        (deep / f"f{n}.txt").touch()
    (tmp_path / "z_last.txt").touch()
    output = (await call(TreeTool, path=".", limit=30, depth=5)).output
    assert "z_last.txt" in output and "more" in output


async def test_glob_takes_a_whole_path_as_its_pattern(call, tmp_path):
    (tmp_path / "資料 夾").mkdir()
    target = tmp_path / "資料 夾" / "筆記.md"
    target.write_text("有內容\n", encoding="utf-8")
    pattern = f"{tmp_path.as_posix()}/**/*.md"
    output = (await call(GlobTool, pattern=pattern)).output
    path = next(row for row in output.splitlines() if row.endswith(".md")).strip()
    assert "有內容" in (await call(ReadTool, path=path)).output


@pytest.mark.skipif(sys.platform != "win32", reason="paths of Git Bash")
async def test_a_path_from_git_bash_is_understood(call, tmp_path):
    (tmp_path / "box.py").write_text(SOURCE, encoding="utf-8")
    drive, rest = tmp_path.as_posix().split(":", 1)
    path = f"/{drive.lower()}{rest}/box.py"
    assert "class Box" in (await call(ReadTool, path=path)).output
