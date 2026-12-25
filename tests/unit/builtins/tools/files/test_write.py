"""``write`` replaces a file whole or not at all."""

import os
import stat

import pytest

from kohakuterrarium.builtins.tool_words import said_error
from kohakuterrarium.builtins.tools.files import read as read_module
from kohakuterrarium.builtins.tools.files import write as write_module
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.core.config.words import in_all_languages
from kohakuterrarium.utils.wording.language import LANGUAGES


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("content", ["中文🙂\nnext\n", "中文🙂\r\nnext\r\n", ""])
async def test_the_answer_names_the_size_on_the_disk(run, tmp_path, content, existing):
    path, reference = tmp_path / "target.txt", tmp_path / "reference.txt"
    reference.write_bytes(expected := content.encode())
    if existing:
        path.write_text("original", encoding="utf-8")
        await run(ReadTool(), path="target.txt")
    result = await run(WriteTool(), path="target.txt", content=content)
    assert result.error is None and f", {len(expected)} bytes" in result.output
    # The fault: an existing file is emptied and nobody notices.
    assert ("had 8 bytes" in result.output) is existing
    assert path.read_bytes() == expected
    modes = [stat.S_IMODE(file.stat().st_mode) for file in (path, reference)]
    assert modes[0] == modes[1]
    assert not list(tmp_path.glob(".kt-write-*"))


async def test_a_failure_keeps_the_old_file(run, tmp_path, monkeypatch):
    path = tmp_path / "target.txt"
    path.write_text("original", encoding="utf-8")
    await run(ReadTool(), path="target.txt")

    def fail(_source, _target):
        raise OSError("replace failed")

    monkeypatch.setattr(write_module.os, "replace", fail)
    result = await run(WriteTool(), path="target.txt", content="replacement")
    assert result.error == "replace failed"
    assert path.read_text(encoding="utf-8") == "original"
    assert not list(tmp_path.glob(".kt-write-*"))


@pytest.mark.parametrize("existing", [True, False])
async def test_what_a_command_wrote_meanwhile_is_not_lost(
    run, tmp_path, monkeypatch, existing
):
    path = tmp_path / "target.txt"
    if existing:
        path.write_text("original", encoding="utf-8")
        await run(ReadTool(), path="target.txt")
    change = write_module.text_change

    def with_a_command_beside(*args):
        path.write_text("by the command", encoding="utf-8")
        return change(*args)

    monkeypatch.setattr(write_module, "text_change", with_a_command_beside)
    result = await run(WriteTool(), path="target.txt", content="replacement")
    said = "modified since last read" if existing else "has not been read yet"
    assert said in result.error
    assert path.read_text(encoding="utf-8") == "by the command"
    assert not list(tmp_path.glob(".kt-write-*"))


async def test_what_changed_while_it_was_read_counts_as_not_read(
    run, tmp_path, monkeypatch
):
    path = tmp_path / "target.txt"
    path.write_text("original", encoding="utf-8")
    os.utime(path, (1, 1))
    lines_of = read_module._lines_of

    def with_a_command_beside(*args):
        found = lines_of(*args)
        path.write_text("by the command", encoding="utf-8")
        return found

    monkeypatch.setattr(read_module, "_lines_of", with_a_command_beside)
    assert "original" in (await run(ReadTool(), path="target.txt")).output
    result = await run(WriteTool(), path="target.txt", content="replacement")
    assert "modified since last read" in result.error


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such permissions")
async def test_the_permissions_of_a_file_stay(run, tmp_path):
    path = tmp_path / "target.txt"
    path.write_text("original", encoding="utf-8")
    path.chmod(0o640)
    await run(ReadTool(), path="target.txt")
    assert (await run(WriteTool(), path="target.txt", content="new")).error is None
    assert stat.S_IMODE(path.stat().st_mode) == 0o640


@pytest.mark.skipif(os.name != "nt", reason="the names Windows does not take")
@pytest.mark.parametrize(
    "name", ["nul", "a:b", "sub/a:b.txt", "notes.txt:x", "q?.txt", "a\nb.txt"]
)
async def test_a_name_windows_refuses_is_told_in_every_language(run, tmp_path, name):
    """Fault: "WinError 123" about a temporary file, or an unread file that nobody made."""
    result = await run(WriteTool(), path=name, content="x")
    assert "WinError" not in result.error and "read tool" not in result.error
    assert len(in_all_languages(result.error)) == 5
    said = {said_error(result.error, "write", one) for one in LANGUAGES}
    assert len(said) == len(LANGUAGES) and "" not in said
    assert not [one for one in tmp_path.rglob("*") if one.is_file()]


@pytest.mark.skipif(os.name != "nt", reason="Windows leaves the end of a name out")
async def test_the_name_windows_made_of_it_is_told(run, tmp_path):
    result = await run(WriteTool(), path="report.", content="x")
    assert f"{tmp_path / 'report'} was written" in result.output
