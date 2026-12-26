"""What a user has written by hand is replaced whole or not at all."""

import errno
import os

import pytest

from kohakuterrarium.studio.editors import creatures_crud, modules_crud


def _module(root, text):
    path = root / "tools" / "bell.py"
    data = {"mode": "raw", "raw_source": text}
    modules_crud.save_module(
        "tools", "bell", data, existing_path=path, fallback_path=path
    )
    return path


def _doc(root, text):
    path = root / "tools" / "bell.py"
    modules_crud.save_module_doc(path, text)
    return path.with_suffix(".md")


def _prompt(root, text):
    creatures_crud.write_prompt(root, "dev", "prompts/system.md", text)
    return root / "dev" / "prompts" / "system.md"


@pytest.mark.parametrize("save", [_module, _doc, _prompt])
def test_a_full_disk_leaves_the_file_as_it_was_and_its_line_ends_stay(
    tmp_path, monkeypatch, save
):
    path = save(tmp_path, "one = 1\n")
    path.write_bytes(b"one = 1\r\ntwo = 2\r\n")

    def full(_handle):
        raise OSError(errno.ENOSPC, "No space left on device")

    with monkeypatch.context() as disk:
        disk.setattr(os, "fsync", full)
        with pytest.raises(OSError, match="No space"):
            save(tmp_path, "one = 3\n")
    assert path.read_bytes() == b"one = 1\r\ntwo = 2\r\n"
    assert [file.name for file in path.parent.iterdir()] == [path.name]
    save(tmp_path, "one = 3\ntwo = 2\n")
    assert path.read_bytes() == b"one = 3\r\ntwo = 2\r\n"
