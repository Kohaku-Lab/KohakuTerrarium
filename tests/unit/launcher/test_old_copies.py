"""What an update leaves behind is removed only when nothing runs from it."""

import mmap
import sys

import pytest

from kohakuterrarium.launcher.old_copies import find_old_copies, remove_old_copies
from kohakuterrarium.launcher.paths import package_deps_prefix


@pytest.mark.skipif(sys.platform != "linux", reason="Linux says what is loaded")
def test_a_copy_in_use_behind_a_linked_home_stays(tmp_path, monkeypatch):
    """Fault: a home that is a link hides that a program still runs from the folder."""
    (tmp_path / "real").mkdir()
    (tmp_path / "home").symlink_to(tmp_path / "real")
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    former = package_deps_prefix().with_name("cp30")
    former.mkdir(parents=True)
    library = former / "library.so"
    library.write_bytes(b"code")
    (copy,) = find_old_copies()
    with (
        library.open("rb") as file,
        mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ),
    ):
        assert remove_old_copies([copy.id]) == ([copy], [copy.id])
        assert library.is_file()
    assert remove_old_copies([copy.id]) == ([], [])
    assert not former.exists()
