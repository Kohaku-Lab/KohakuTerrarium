"""What an error of the computer means: which file, and why."""

import ctypes
import errno
import os
import sqlite3
import string
from pathlib import Path

import pytest

from kohakuterrarium.core.config.words import in_all_languages
from kohakuterrarium.errors import ComputerRefusedError, ConfigNotFoundError
from kohakuterrarium.terrarium.service.node.link import pack_error, unpack_error
from kohakuterrarium.utils.file.computer import computer_refusal

FILE = "/home/ann/kt/keys.yaml"


@pytest.mark.parametrize(
    "error, code",
    [
        (OSError(errno.ENOSPC, "No space left on device", FILE), "no_space"),
        (OSError(errno.EACCES, "Permission denied", FILE), "denied"),
        (OSError(errno.EACCES, "no", FILE + ".x1y2.kt-tmp"), "denied"),
        (OSError(errno.EACCES, "no", FILE + ".x1y2.kt-tmp", None, FILE), "denied"),
        (OSError(errno.EACCES, "no", FILE + ".lock"), "denied"),
        (OSError(errno.EROFS, "Read-only file system", FILE), "read_only"),
        (OSError(errno.EIO, "Input/output error", FILE), "broken"),
        (OSError(errno.ENAMETOOLONG, "File name too long", FILE), "too_long"),
        (sqlite3.OperationalError("database or disk is full"), "no_space"),
        (sqlite3.OperationalError("database is locked"), "held"),
    ],
)
def test_a_refusal_names_the_file_in_every_language_and_crosses_a_link(
    error, code, tmp_path
):
    file = FILE
    if isinstance(error, sqlite3.Error):
        file = str(tmp_path / "a.kohakutr")
        Path(file).touch()
    refusal = computer_refusal(error, "" if file == FILE else file)
    assert refusal.code == code
    assert file in str(refusal)
    assert ".kt-tmp" not in str(refusal) and ".lock" not in str(refusal)
    said = in_all_languages(str(refusal))
    assert len({*said.values(), str(refusal)}) == 6

    there = unpack_error(pack_error(refusal))
    assert isinstance(there, ComputerRefusedError)
    assert (there.code, str(there)) == (code, str(refusal))


@pytest.mark.skipif(os.name != "nt", reason="the errors of Windows")
def test_what_windows_says_of_a_name_and_of_a_file_in_the_cloud(tmp_path):
    """Python makes "Invalid argument" of most of them."""
    away = OSError(errno.EINVAL, "The cloud file provider is not running", FILE, 362)
    assert computer_refusal(away).code == "in_cloud"
    for name, code in (("a?b.txt", "bad_name"), ("x" * 300, "too_long")):
        for act in (Path.touch, Path.mkdir, Path.read_bytes):
            with pytest.raises(OSError) as refused:
                act(tmp_path / name)
            refusal = computer_refusal(refused.value, tmp_path / name)
            assert refusal.code == code, act
            assert len(in_all_languages(str(refusal))) == 5


@pytest.mark.skipif(os.name != "nt", reason="only Windows has drives")
def test_a_drive_that_is_not_there_is_named():
    """Letters are compared with all that Windows knows, network drives included."""
    known = ctypes.windll.kernel32.GetLogicalDrives()
    letters = [c for i, c in enumerate(string.ascii_uppercase) if not known >> i & 1]
    if not letters:
        pytest.skip("every letter is taken")
    drive = f"{letters[-1]}:\\"
    for path in (drive, f"{drive}kt\\keys.yaml"):
        error = FileNotFoundError(errno.ENOENT, "No such file", path)
        refusal = computer_refusal(error)
        assert refusal.code == "no_drive" and str(refusal).count(drive) in (1, 2)
        assert len(in_all_languages(str(refusal))) == 5


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError(errno.ENOENT, "No such file", __file__ + ".gone"),
        ConnectionResetError(errno.ECONNRESET, "Connection reset"),
        ConfigNotFoundError("no config"),
        ValueError("permission denied"),
    ],
)
def test_other_errors_are_left_as_they_are(error):
    assert (
        computer_refusal(error, FILE if isinstance(error, ValueError) else "") is None
    )
