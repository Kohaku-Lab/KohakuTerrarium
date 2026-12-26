"""Unit tests for :mod:`kohakuterrarium.utils.file.path`."""

import os
from pathlib import Path, PureWindowsPath

import pytest

from kohakuterrarium.utils.file.path import coerce_fs_path, real_path

NAMES = ["x.png", "a b.png", "日本語.png", "a%20b.png", "a%25b.png", "a%2Fb.png"]
WINDOWS = pytest.mark.skipif(os.name != "nt", reason="UNC paths require Windows")


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize(
    "folder", ["here", pytest.param("//server/share", marks=WINDOWS)]
)
def test_a_file_address_names_its_file(tmp_path, folder, name):
    target = (Path(folder) if folder[0] == "/" else tmp_path / folder) / name
    # ``str(Path(uri))`` loses slashes, and is what older settings hold.
    for written in (target.as_uri(), str(Path(target.as_uri()))):
        assert coerce_fs_path(written) == target


@pytest.mark.parametrize("name", NAMES)
def test_a_file_address_of_windows_is_read_on_every_system(name):
    target = PureWindowsPath("C:/Users/me") / name
    for written in (target.as_uri(), str(PureWindowsPath(target.as_uri()))):
        assert coerce_fs_path(written).as_posix() == target.as_posix()


@pytest.mark.skipif(os.name == "nt", reason="a share of Windows is a path there")
def test_a_file_of_another_computer_is_refused():
    with pytest.raises(ValueError, match="unsupported file URI"):
        coerce_fs_path("file://host/share/x.png")


def test_a_plain_path_stays_and_none_is_refused():
    assert coerce_fs_path("sub/file.txt") == Path("sub/file.txt")
    with pytest.raises(ValueError, match="non-empty"):
        coerce_fs_path("")


@pytest.mark.parametrize("written", ["C:/a/b", "//server/share/b"])
def test_a_real_path_has_no_long_path_prefix(written, monkeypatch):
    if os.name != "nt":
        pytest.skip("the prefix belongs to Windows")
    plain = Path(written)
    long = "\\\\?\\" + ("UNC\\" + str(plain)[2:] if written[0] == "/" else str(plain))
    monkeypatch.setattr(Path, "resolve", lambda self, *_args: Path(long))
    assert str(real_path(plain)) == str(plain)
    assert str(real_path(Path(long))) == long


def test_a_real_path_follows_links(tmp_path):
    folder = tmp_path / "folder"
    folder.mkdir()
    assert real_path(tmp_path / "x" / ".." / "folder") == folder.resolve()


@pytest.mark.skipif(os.name != "nt", reason="network paths of Windows")
def test_a_share_that_does_not_answer_keeps_its_path(monkeypatch):
    def gone(self, strict=False):
        raise OSError(22, "network name no longer available", str(self), 64)

    monkeypatch.setattr(Path, "resolve", gone)
    assert str(real_path(r"\\server\share\a.txt")) == r"\\server\share\a.txt"
    with pytest.raises(OSError):
        real_path(r"C:\a.txt")
