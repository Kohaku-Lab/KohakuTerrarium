"""A file keeps its encoding, its mark at the start and its line ends."""

import pytest

from kohakuterrarium.builtins.tools.files.edit import EditTool
from kohakuterrarium.builtins.tools.files.grep import GrepTool
from kohakuterrarium.builtins.tools.files.multi_edit import MultiEditTool
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.utils.file.guard import FileReadState
from kohakuterrarium.utils.file.text_form import CRLF, LF, read_form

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


@pytest.mark.parametrize("before", [b"a\r\nb\r\n", b"a\nb\n", b"a\rb\r", b"a", b""])
async def test_a_written_file_keeps_its_line_ends(tmp_path, before):
    target = tmp_path / "file.txt"
    target.write_bytes(before)
    context = _context(tmp_path)
    await _read(target, context)

    args = {"path": "file.txt", "content": "one\ntwo\n"}
    assert (await WriteTool().execute(args, context=context)).error is None

    end = b"\r\n" if b"\r\n" in before else b"\r" if b"\r" in before else b"\n"
    assert target.read_bytes() == b"one" + end + b"two" + end


@pytest.mark.parametrize("content", ["a\r\nb\r\n", "a\nb\n"])
async def test_a_new_file_is_written_as_given(tmp_path, content):
    args = {"path": "new.txt", "content": content}
    await WriteTool().execute(args, context=_context(tmp_path))
    assert (tmp_path / "new.txt").read_bytes() == content.encode()


CHINESE = "# 設定檔案的說明\n名稱 = 琥珀\n結束\n"


@pytest.mark.parametrize(
    ("codec", "bom", "text"),
    [
        ("utf-8", b"\xef\xbb\xbf", CHINESE),
        ("utf-16-le", b"\xff\xfe", CHINESE),
        ("utf-16-be", b"\xfe\xff", CHINESE),
        ("cp950", b"", CHINESE),
        ("cp1252", b"", "# Größe\nname = café\nEnde\n"),
    ],
)
async def test_a_file_is_read_and_changed_in_its_encoding(tmp_path, codec, bom, text):
    target = tmp_path / "file.txt"
    target.write_bytes(bom + text.encode(codec))
    context = _context(tmp_path)
    line = text.splitlines()[1]

    shown = (await _read(target, context)).output
    assert line in shown
    found = await GrepTool().execute({"pattern": line, "path": "."}, context=context)
    assert "file.txt:2" in found.output

    args = {"path": "file.txt", "old": line, "new": f"{line}!"}
    assert (await EditTool().execute(args, context=context)).error is None
    assert target.read_bytes() == bom + text.replace(line, f"{line}!").encode(codec)

    args = {"path": "file.txt", "edits": [{"old": f"{line}!", "new": line}]}
    assert (await MultiEditTool().execute(args, context=context)).error is None
    assert target.read_bytes() == bom + text.encode(codec)

    args = {"path": "file.txt", "content": text * 2}
    assert (await WriteTool().execute(args, context=context)).error is None
    assert target.read_bytes() == bom + (text * 2).encode(codec)


async def test_bytes_that_are_no_text_survive_an_edit(tmp_path):
    target = tmp_path / "log.txt"
    lines = ["第一行記錄\n".encode() * 20, b"broken \xff\xfe\x81 here\n", b"last\n"]
    target.write_bytes(b"".join(lines))
    context = _context(tmp_path)
    await _read(target, context)
    args = {"path": "log.txt", "old": "last", "new": "LAST"}
    assert (await EditTool().execute(args, context=context)).error is None
    assert target.read_bytes() == b"".join(lines[:2]) + b"LAST\n"


async def test_what_the_old_encoding_lacks_is_written_as_utf8_and_told(tmp_path):
    target = tmp_path / "file.txt"
    target.write_bytes("# Größe\ncafé\n".encode("cp1252"))
    context = _context(tmp_path)
    await _read(target, context)
    args = {"path": "file.txt", "content": "琥珀\n"}
    result = await WriteTool().execute(args, context=context)
    assert target.read_text(encoding="utf-8") == "琥珀\n"
    assert "UTF-8" in result.output


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"a\r\nb\r\n", CRLF),
        (b"a\nb\n", LF),
        (b"no line break", LF),
        (b"", LF),
        (b"x" * (70 * 1024) + b"\r\nsecond\r\n", CRLF),
    ],
)
def test_the_line_ends_of_a_file(tmp_path, content, expected):
    target = tmp_path / "probe.txt"
    target.write_bytes(content)
    text, form = read_form(target)
    assert form.newline == expected and "\r" not in text
    assert form.to_bytes(text) == content
