"""A settings file is written whole or not at all, and a weak promise is told."""

import errno
import os
import sys

import pytest

from kohakuterrarium.studio.identity.drive_settings import io as ds_io

# Sentinel directory fd distinct from any real descriptor, so injected
# fsync/close simulation targets only the directory barrier and never the
# temp file's real I/O.
_DIR_FD = -424242


def _patch_posix_dir(monkeypatch, *, open_error=None, fsync_error=None) -> None:
    """Force the POSIX directory-fsync path and inject open/fsync failures.

    Runs deterministically on Windows too: ``sys.platform`` is forced non-win32
    (real directory fds are not openable there) and the directory ``os.open``
    returns ``_DIR_FD``, so only that sentinel's fsync/close are simulated while
    the temp file's real writes and fsync are untouched."""
    real_open = os.open
    real_fsync = os.fsync
    real_close = os.close

    def fake_open(pathname, flags, *args, **kwargs):
        if os.path.isdir(pathname):
            if open_error is not None:
                raise open_error
            return _DIR_FD
        return real_open(pathname, flags, *args, **kwargs)

    def fake_fsync(fd) -> None:
        if fd == _DIR_FD:
            if fsync_error is not None:
                raise fsync_error
            return
        real_fsync(fd)

    def fake_close(fd) -> None:
        if fd != _DIR_FD:
            real_close(fd)

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(os, "open", fake_open)
    monkeypatch.setattr(os, "fsync", fake_fsync)
    monkeypatch.setattr(os, "close", fake_close)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "drive-settings.yaml"


def test_the_content_is_on_disk_before_it_takes_the_name(path, monkeypatch):
    done = []
    fsync, replace = os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", lambda fd: (done.append("sync"), fsync(fd)))
    monkeypatch.setattr(
        os, "replace", lambda src, dst: (done.append("name"), replace(src, dst))
    )
    ds_io._atomic_write(path, b"payload")
    assert path.read_bytes() == b"payload"
    # Windows has no way to flush a folder.
    assert done == ["sync", "name"] + ["sync"] * (sys.platform != "win32")
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("before", [b"previous", None])
@pytest.mark.parametrize("step", ["fsync", "replace", "open"])
def test_a_write_that_fails_leaves_what_was_there(path, monkeypatch, step, before):
    if before:
        path.write_bytes(before)

    def fail(*_):
        raise OSError("the disk said no")

    if step == "open":
        _patch_posix_dir(monkeypatch, open_error=OSError(errno.EACCES, "said no"))
    else:
        monkeypatch.setattr(os, step, fail)
    with pytest.raises(OSError, match="said no"):
        ds_io._atomic_write(path, b"new")
    assert [file.read_bytes() for file in path.parent.iterdir()] == (
        [before] if before else []
    )


def test_a_folder_that_was_not_flushed_is_told(path, monkeypatch):
    path.write_bytes(b"previous")
    _patch_posix_dir(monkeypatch, fsync_error=OSError(errno.EIO, "flush failed"))
    with pytest.raises(OSError, match="flush failed"):
        ds_io._atomic_write(path, b"new")
    # The name was given already: whole new content, no staged file beside it.
    assert [file.read_bytes() for file in path.parent.iterdir()] == [b"new"]


def test_a_file_system_that_cannot_flush_a_folder_is_a_weaker_promise(
    path, monkeypatch
):
    _patch_posix_dir(monkeypatch, fsync_error=OSError(errno.EINVAL, "unsupported"))
    assert ds_io._atomic_write(path, b"new") is False
    assert path.read_bytes() == b"new"
