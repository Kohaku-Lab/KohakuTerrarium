"""What a script of a creature finds under a name is what the user would get."""

import shutil
import sys

import pytest

from kohakuterrarium.computer.windows.environment import of_a_shell_undone


@pytest.mark.skipif(sys.platform != "win32", reason="Windows keeps the paths")
def test_the_paths_of_the_shell_around_kt_are_gone(tmp_path):
    (tmp_path / "notepad.exe").write_bytes(b"")
    given = {"PATH": str(tmp_path), "USERPROFILE": "C:/me", "PSModulePath": "D:/other"}
    found = of_a_shell_undone(given)
    assert str(tmp_path) not in found["PATH"] and found["USERPROFILE"] == "C:/me"
    assert "D:/other" not in found.values()
    where = shutil.which("notepad", path=found["PATH"])
    assert where.lower().endswith(r"\windows\system32\notepad.exe")
