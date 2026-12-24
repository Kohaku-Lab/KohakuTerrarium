"""A file is read although it was given its name only a moment ago.

Whoever renames a file on Windows has it open for that moment, and nobody else can open
it. A page that asks for a picture as soon as it is there meets this.
"""

import asyncio
import ctypes
import os
import time

import pytest

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio.attach.workspace.files import read_file
from kohakuterrarium.studio.attach.workspace.source import file_here, read_part

pytestmark = pytest.mark.skipif(os.name != "nt", reason="only Windows refuses")

_DELETE, _SHARE_ALL, _OPEN_EXISTING = 0x00010000, 7, 3

READERS = {
    "a picture of this machine": lambda path: file_here(path).size,
    "a part for another machine": lambda path: len(read_part(path, 0, 99)["data"]),
    "a text": lambda path: len(asyncio.run(read_file(str(path)))["content"]),
}


@pytest.fixture
def arriving(tmp_path):
    """A file as it is while it is renamed, and what ends that."""
    path = tmp_path / "new.png"
    path.write_bytes(b"picture")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    renaming = kernel.CreateFileW(
        ctypes.c_wchar_p(str(path)), _DELETE, _SHARE_ALL, None, _OPEN_EXISTING, 0, None
    )
    left = [renaming]

    def end():
        while left:
            kernel.CloseHandle(ctypes.c_void_p(left.pop()))

    yield path, end
    end()


@pytest.mark.parametrize("read", READERS.values(), ids=READERS)
def test_it_is_read_once_it_is_free(arriving, monkeypatch, read):
    path, end = arriving
    monkeypatch.setattr(time, "sleep", lambda _seconds: end())
    assert read(path) == len(b"picture")


def test_one_that_stays_closed_is_reported(arriving, monkeypatch):
    path, _end = arriving
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    with pytest.raises(WorkspaceFileError) as refused:
        file_here(path)
    assert refused.value.code == "denied"
