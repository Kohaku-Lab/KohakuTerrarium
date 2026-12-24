"""``write`` replaces a file whole or not at all."""

import os
import stat

import pytest

from kohakuterrarium.builtins.tools.files import write as write_module
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.files.write import WriteTool


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("content", ["中文🙂\nnext\n", "中文🙂\r\nnext\r\n", ""])
async def test_the_answer_names_the_size_on_the_disk(run, tmp_path, content, existing):
    path, reference = tmp_path / "target.txt", tmp_path / "reference.txt"
    reference.write_text(content, encoding="utf-8")
    if existing:
        path.write_text("original", encoding="utf-8")
        await run(ReadTool(), path="target.txt")
    result = await run(WriteTool(), path="target.txt", content=content)
    expected = reference.read_bytes()
    assert result.error is None and f", {len(expected)} bytes)" in result.output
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


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such permissions")
async def test_the_permissions_of_a_file_stay(run, tmp_path):
    path = tmp_path / "target.txt"
    path.write_text("original", encoding="utf-8")
    path.chmod(0o640)
    await run(ReadTool(), path="target.txt")
    assert (await run(WriteTool(), path="target.txt", content="new")).error is None
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
