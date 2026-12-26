"""The note that a worker was disconnected at its host."""

import os
import stat

import pytest

from kohakuterrarium.hosting.at_login.parted import FILE, Parted


@pytest.mark.skipif(os.name == "nt", reason="the permissions of POSIX")
def test_who_may_read_the_note_stays_when_somebody_else_asks_back(tmp_path):
    """``sudo kt service join`` writes it for a worker that runs as another user."""
    worker = Parted(tmp_path)
    worker.note("rack", "studio")
    note = tmp_path / FILE
    note.chmod(0o640)
    if as_root := os.geteuid() == 0:
        os.chown(note, 1234, 1234)
    assert Parted(tmp_path).ask_back()
    assert worker.wants_back()
    assert stat.S_IMODE(note.stat().st_mode) == 0o640
    if as_root:
        assert (note.stat().st_uid, note.stat().st_gid) == (1234, 1234)
