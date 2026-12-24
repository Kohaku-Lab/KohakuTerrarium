"""Edits hit the lines they name, keep the others as they are, or change nothing."""

from difflib import unified_diff

import pytest

from kohakuterrarium.builtins.tools.files.edit import (
    EditTool,
    apply_hunks,
    parse_unified_diff,
)
from kohakuterrarium.builtins.tools.files.multi_edit import MultiEditTool
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.parsing import ParserConfig, ToolCallEvent, parse_full


@pytest.fixture
def change(run, tmp_path):
    """Read a file of these bytes and edit it: the result and the bytes after."""

    async def change(tool, before, **args):
        target = tmp_path / "file.txt"
        target.write_bytes(before)
        assert (await run(ReadTool(), path="file.txt")).error is None
        result = await run(tool, path="file.txt", **args)
        return result, target.read_bytes()

    return change


@pytest.mark.parametrize(
    "old,new",
    [
        ("a\nb\nc\n", "NEW\na\nb\nc\n"),
        ("a\nb\nc\n", "a\nNEW\nb\nc\n"),
        ("a\nb\nc\n", "a\nb\nc\nNEW\n"),
        ("", "NEW\n"),
        ("a\n", ""),
        ("--old\nkeep\n", "++new\nkeep\n"),
        ("a\nb\nc\nd\ne\nf\n", "A\nb\nc\nd\ne\nF\n"),
        ("a\n\nb\n", "a\n\nB\n"),
    ],
)
@pytest.mark.parametrize("context", [0, 3])
def test_a_standard_diff_gives_the_new_text(old, new, context):
    lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
    diff = "".join(unified_diff(*lines, fromfile="a/f", tofile="b/f", n=context))
    assert apply_hunks(old, parse_unified_diff(diff)) == new


@pytest.mark.parametrize(
    ("after", "new"), [("\n\\ No newline at end of file\n", "new"), ("\n", "new\n")]
)
def test_the_end_of_a_file_without_a_newline(after, new):
    diff = f"@@ -1 +1 @@\n-old\n\\ No newline at end of file\n+new{after}"
    assert apply_hunks("old", parse_unified_diff(diff)) == new


@pytest.mark.parametrize(
    "diff",
    [
        "@@ -0,1 +1,1 @@\n-a\n+b\n",
        "@@ -9,0 +10,1 @@\n+x\n",
        "@@ -1,2 +1,1 @@\n-a\n+b\n",
        "@@ -1,1 +1,1 @@\n-a\n+b\n+c\n",
        "@@ -1,1 +1,1 @@\n a\n@@ -1,1 +1,1 @@\n a\n",
        "@@ -1,1 +1,1 @@\n-a\n+b\n--- a/other\n+++ b/other\n@@ -1 +1 @@\n-a\n+c\n",
    ],
)
async def test_a_wrong_diff_changes_nothing(change, diff):
    result, after = await change(EditTool(), b"a\n", diff=diff)
    assert result.error and "not been read" not in result.error
    assert after == b"a\n"


@pytest.mark.parametrize("end", [b"\r\n", b"\n"])
@pytest.mark.parametrize(
    ("tool", "args", "after"),
    [
        (EditTool, {"old": "two", "new": "TWO"}, b"one|TWO|three|"),
        (
            EditTool,
            {"diff": "@@ -1,3 +1,3 @@\n one\n-two\n+TWO\n three\n"},
            b"one|TWO|three|",
        ),
        (
            MultiEditTool,
            {"edits": [{"old": "one", "new": "1"}, {"old": "three", "new": "3"}]},
            b"1|two|3|",
        ),
    ],
)
async def test_an_edit_keeps_the_ends_of_the_lines(change, end, tool, args, after):
    result, written = await change(
        tool(), end.join([b"one", b"two", b"three", b""]), **args
    )
    assert result.error is None
    assert written == after.replace(b"|", end)


async def test_a_line_end_in_the_new_text_is_not_doubled(change):
    new = {"old": "two", "new": "2\r\nII"}
    _, written = await change(EditTool(), b"one\r\ntwo\r\n", **new)
    assert written == b"one\r\n2\r\nII\r\n"


async def test_an_svg_is_read_and_changed_as_text(run, tmp_path):
    icon = tmp_path / "icon.svg"
    icon.write_text("<svg>\n<circle r='4'/>\n</svg>\n", encoding="utf-8")
    whole = {"path": "icon.svg", "content": "<svg/>\n"}
    assert (await run(WriteTool(), **whole)).error, "it exists and was not read"
    assert "<circle r='4'/>" in (await run(ReadTool(), path="icon.svg")).output
    diff = "@@ -2,1 +2,1 @@\n-<circle r='4'/>\n+<circle r='9'/>\n"
    assert (await run(EditTool(), path="icon.svg", diff=diff)).error is None
    assert "r='9'" in icon.read_text(encoding="utf-8")
    assert (await run(WriteTool(), **whole)).error is None
    assert icon.read_text(encoding="utf-8") == "<svg/>\n"


@pytest.mark.parametrize(
    ("written", "after"),
    [("false", b"x = 1\nx = 1\n"), ("true", b"x = 2\nx = 2\n")],
)
async def test_replace_all_written_as_text(change, written, after):
    """A text format sends booleans as text; ``false`` must not replace all."""
    call = (
        "[/edit]\n@@path=file.txt\n@@old=x = 1\n@@new=x = 2\n"
        f"@@replace_all={written}\n[edit/]"
    )
    events = parse_full(call, ParserConfig(known_tools={"edit"}))
    (args,) = [event.args for event in events if isinstance(event, ToolCallEvent)]
    assert args.pop("path") == "file.txt"
    result, content = await change(EditTool(), b"x = 1\nx = 1\n", **args)
    assert content == after
    assert bool(result.error) == (written == "false")
