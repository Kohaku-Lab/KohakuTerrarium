"""Unit tests for atomic file replacement in ``WriteTool``."""

import os
import stat
import time
from pathlib import Path

import pytest

from kohakuterrarium.builtins.tool_words import said_error
from kohakuterrarium.builtins.tools.files import read as read_module
from kohakuterrarium.builtins.tools.files import write as write_module
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.core.config.words import in_all_languages
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.utils.file.guard import FileReadState
from kohakuterrarium.utils.language import LANGUAGES


def _context(tmp_path: Path, existing: Path | None = None) -> ToolContext:
    read_state = FileReadState()
    if existing is not None:
        read_state.record_read(
            str(existing), os.stat(existing).st_mtime_ns, False, time.time()
        )
    return ToolContext(
        agent_name="test",
        session=None,
        working_dir=tmp_path,
        file_read_state=read_state,
    )


class TestWriteToolAtomicReplace:
    @pytest.mark.parametrize(
        "content", ["中文🙂", "中文🙂\nnext\n", "中文🙂\r\nnext\r\n", ""]
    )
    @pytest.mark.parametrize("existing", [False, True])
    async def test_default_text_write_reports_disk_size(
        self, tmp_path, content, existing
    ):
        path = tmp_path / "target.txt"
        if existing:
            path.write_bytes(b"original")
        result = await WriteTool().execute(
            {"path": str(path), "content": content},
            context=_context(tmp_path, path if existing else None),
        )
        expected = content.encode()
        assert result.error is None
        assert f", {len(expected)} bytes" in result.output
        # The fault: an existing file is emptied and nobody notices.
        assert ("had 8 bytes" in result.output) == existing
        assert path.read_bytes() == expected

    async def test_success_replaces_content_and_removes_temp_file(self, tmp_path):
        path = tmp_path / "target.txt"
        reference = tmp_path / "reference.txt"
        reference.write_text("reference", encoding="utf-8")

        result = await WriteTool()._execute(
            {"path": str(path), "content": "complete"},
            context=_context(tmp_path),
        )

        assert result.exit_code == 0
        assert path.read_text(encoding="utf-8") == "complete"
        assert stat.S_IMODE(path.stat().st_mode) == stat.S_IMODE(
            reference.stat().st_mode
        )
        assert list(tmp_path.glob(".kt-write-*.tmp")) == []

    async def test_replace_failure_keeps_original_and_removes_temp_file(
        self, tmp_path, monkeypatch
    ):
        path = tmp_path / "target.txt"
        path.write_text("original", encoding="utf-8")

        def _fail_replace(_source, _target):
            raise OSError("replace failed")

        monkeypatch.setattr(write_module.os, "replace", _fail_replace)
        result = await WriteTool()._execute(
            {"path": str(path), "content": "replacement"},
            context=_context(tmp_path, path),
        )

        assert result.error == "replace failed"
        assert path.read_text(encoding="utf-8") == "original"
        assert list(tmp_path.glob(".kt-write-*.tmp")) == []

    @pytest.mark.skipif(
        os.name == "nt", reason="Windows does not preserve POSIX permission bits"
    )
    async def test_existing_permission_mode_is_preserved(self, tmp_path):
        path = tmp_path / "target.txt"
        path.write_text("original", encoding="utf-8")
        path.chmod(0o640)

        result = await WriteTool()._execute(
            {"path": str(path), "content": "replacement"},
            context=_context(tmp_path, path),
        )

        assert result.exit_code == 0
        assert stat.S_IMODE(path.stat().st_mode) == 0o640

    @pytest.mark.parametrize("existing", [True, False])
    async def test_what_a_command_wrote_meanwhile_is_not_lost(
        self, tmp_path, monkeypatch, existing
    ):
        path = tmp_path / "target.txt"
        if existing:
            path.write_text("original", encoding="utf-8")
        context = _context(tmp_path, path if existing else None)
        change = write_module.text_change

        def with_a_command_beside(*args):
            path.write_text("by the command", encoding="utf-8")
            return change(*args)

        monkeypatch.setattr(write_module, "text_change", with_a_command_beside)
        args = {"path": str(path), "content": "replacement"}
        result = await WriteTool()._execute(args, context=context)
        said = "modified since last read" if existing else "has not been read yet"
        assert said in result.error
        assert path.read_text(encoding="utf-8") == "by the command"
        assert list(tmp_path.glob(".kt-write-*.tmp")) == []

    async def test_what_changed_while_it_was_read_counts_as_not_read(
        self, tmp_path, monkeypatch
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
        context = _context(tmp_path)
        read = await read_module.ReadTool().execute(
            {"path": str(path)}, context=context
        )
        assert "original" in read.output
        args = {"path": str(path), "content": "replacement"}
        result = await WriteTool().execute(args, context=context)
        assert "modified since last read" in result.error


@pytest.mark.skipif(os.name != "nt", reason="the names Windows does not take")
@pytest.mark.parametrize(
    "name", ["nul", "a:b", "sub/a:b.txt", "notes.txt:x", "q?.txt", "a\nb.txt"]
)
async def test_a_name_windows_refuses_is_told_in_every_language(tmp_path, name):
    """Fault: "WinError 123" about a temporary file, or an unread file that nobody made."""
    result = await WriteTool().execute(
        {"path": name, "content": "x"}, context=_context(tmp_path)
    )
    assert "WinError" not in result.error and "read tool" not in result.error
    assert len(in_all_languages(result.error)) == 5
    said = {said_error(result.error, "write", one) for one in LANGUAGES}
    assert len(said) == len(LANGUAGES) and "" not in said
    assert not [one for one in tmp_path.rglob("*") if one.is_file()]


@pytest.mark.skipif(os.name != "nt", reason="Windows leaves the end of a name out")
async def test_the_name_windows_made_of_it_is_told(tmp_path):
    result = await WriteTool().execute(
        {"path": "report.", "content": "x"}, context=_context(tmp_path)
    )
    assert f"{tmp_path / 'report'} was written" in result.output
