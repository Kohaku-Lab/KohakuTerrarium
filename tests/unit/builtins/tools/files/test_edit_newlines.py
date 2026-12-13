"""Edits restore the file's line endings instead of converting the whole file."""

import pytest

from kohakuterrarium.builtins.tools.files.edit import EditTool
from kohakuterrarium.builtins.tools.files.multi_edit import MultiEditTool
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.utils.file.guard import FileReadState
from kohakuterrarium.utils.file.newline import CRLF, LF, detect_newline

CRLF_BYTES = b"\r\n"


def _context(tmp_path):
    return ToolContext(
        agent_name="newline-test",
        session=None,
        working_dir=tmp_path,
        file_read_state=FileReadState(),
    )


async def _read(target, context):
    result = await ReadTool().execute({"path": str(target)}, context=context)
    assert result.error is None
    return result


@pytest.mark.parametrize("ending", [CRLF_BYTES, b"\n"])
async def test_search_replace_keeps_line_endings(tmp_path, ending):
    """Editing one line must not rewrite the endings of every other line."""
    target = tmp_path / "file.txt"
    target.write_bytes(ending.join([b"one", b"two", b"three"]) + ending)
    context = _context(tmp_path)
    await _read(target, context)

    result = await EditTool().execute(
        {"path": str(target), "old": "two", "new": "TWO"}, context=context
    )

    assert result.error is None
    assert target.read_bytes() == ending.join([b"one", b"TWO", b"three"]) + ending


@pytest.mark.parametrize("ending", [CRLF_BYTES, b"\n"])
async def test_diff_edit_keeps_line_endings(tmp_path, ending):
    target = tmp_path / "file.txt"
    target.write_bytes(ending.join([b"one", b"two", b"three"]) + ending)
    context = _context(tmp_path)
    await _read(target, context)

    result = await EditTool().execute(
        {
            "path": str(target),
            "diff": "@@ -1,3 +1,3 @@\n one\n-two\n+TWO\n three\n",
        },
        context=context,
    )

    assert result.error is None
    assert target.read_bytes() == ending.join([b"one", b"TWO", b"three"]) + ending


@pytest.mark.parametrize("ending", [CRLF_BYTES, b"\n"])
async def test_multi_edit_keeps_line_endings(tmp_path, ending):
    target = tmp_path / "file.txt"
    target.write_bytes(ending.join([b"one", b"two", b"three"]) + ending)
    context = _context(tmp_path)
    await _read(target, context)

    result = await MultiEditTool().execute(
        {
            "path": str(target),
            "edits": [
                {"old": "one", "new": "ONE"},
                {"old": "three", "new": "THREE"},
            ],
        },
        context=context,
    )

    assert result.error is None
    assert target.read_bytes() == ending.join([b"ONE", b"two", b"THREE"]) + ending


async def test_crlf_in_replacement_is_not_doubled(tmp_path):
    """A replacement that carries CRLF still lands as one CRLF per line."""
    target = tmp_path / "file.txt"
    target.write_bytes(CRLF_BYTES.join([b"one", b"two"]) + CRLF_BYTES)
    context = _context(tmp_path)
    await _read(target, context)

    result = await EditTool().execute(
        {"path": str(target), "old": "two", "new": "TWO\r\nEXTRA"}, context=context
    )

    assert result.error is None
    assert target.read_bytes() == b"one\r\nTWO\r\nEXTRA\r\n"


@pytest.mark.parametrize(
    "content,expected",
    [
        (b"a\r\nb\r\n", CRLF),
        (b"a\nb\n", LF),
        (b"a\r\nb\n", CRLF),
        (b"a\nb\r\n", LF),
        (b"no line break", LF),
        (b"", LF),
        (b"x" * (70 * 1024) + b"\r\nsecond\r\n", CRLF),
    ],
)
def test_detect_newline(tmp_path, content, expected):
    target = tmp_path / "probe.bin"
    target.write_bytes(content)

    assert detect_newline(target) == expected
