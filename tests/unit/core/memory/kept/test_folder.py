"""Unit tests for :mod:`kohakuterrarium.core.memory.kept.folder`."""

import subprocess
import sys
import threading

import pytest

from kohakuterrarium.core.memory.kept import earlier
from kohakuterrarium.core.memory.kept import folder as module
from kohakuterrarium.core.memory.kept.folder import KeptFolder
from kohakuterrarium.core.memory.ids import new_id
from kohakuterrarium.core.memory.model import KEPT, NoteChange
from kohakuterrarium.utils.file.lock import FileLock

_ADD = """
import sys
from pathlib import Path
from kohakuterrarium.core.memory.kept.folder import KeptFolder
from kohakuterrarium.core.memory.ids import new_id
from kohakuterrarium.core.memory.model import NoteChange
folder = KeptFolder(Path(sys.argv[1]))
for i in range(15):
    line = f"{sys.argv[2]}{i}"
    folder.change("log", lambda now: NoteChange(
        name="log", text=f"{now.text}\\n{line}" if now else line, by="creature:x",
        where="kept", id=new_id("kept", "log")))
"""


def _set(text, name="plan", at=1e9):
    return lambda now: NoteChange(
        name=name, text=text, by="user", where=KEPT, at=at, id=new_id(KEPT, name)
    )


@pytest.fixture
def folder(tmp_path):
    return KeptFolder(tmp_path / "kept", about="C:/work")


def _texts(folder):
    return {name: note.text for name, note in folder.notes().items()}


def test_a_folder_that_does_not_exist_has_no_notes_and_is_not_made(folder):
    assert folder.notes() == {}
    assert not folder.path.exists()


def test_what_a_note_said_before_stays_within_bounds(folder, monkeypatch):
    """Without a bound a note that grows all the time fills the disk, and a key that
    the user took out of a note lies on in the folder."""
    for number in range(30):
        folder.change("plan", _set(f"text {number}"))
    texts = [note.text for note in folder.earlier()["plan"].texts]
    assert texts == [f"text {number}" for number in range(9, 29)]
    folder.change("login", _set("password: hunter2hunter2", "login"))
    folder.change("login", _set("in the safe", "login"))
    folder.change("login", _set(None, "login"))
    past = folder.earlier()["login"]
    assert [note.text for note in past.texts] == ["in the safe"]
    assert past.ended_by == "user" and set(_texts(folder)) == {"plan"}

    monkeypatch.setattr(earlier, "MAX_BYTES", 5000)
    monkeypatch.setattr(earlier, "MAX_NOTES", 2)
    for name, size in (("log", 3000), ("log", 4000), ("log", 9000), ("log", 1)):
        folder.change(name, _set("x" * size, name))
    texts = [note.text for note in KeptFolder(folder.path).earlier()["log"].texts]
    assert texts == ["x" * 9000] and len(folder.earlier()) == 2


def test_notes_are_written_replaced_and_deleted(folder):
    folder.change("plan", _set("one", at=2e9))
    folder.change("計畫", _set("two", "計畫", at=1e9))
    assert _texts(KeptFolder(folder.path)) == {"計畫": "two", "plan": "one"}
    assert list(folder.notes()) == ["計畫", "plan"], "the oldest first"
    assert (folder.path / "folder.txt").read_text() == "C:/work\n"
    seen = []
    folder.change("plan", lambda now: seen.append(now.text))
    assert seen == ["one"] and _texts(folder)["plan"] == "one"
    folder.change("plan", _set(None))
    folder.change("ghost", _set(None, "ghost"))
    assert _texts(folder) == {"計畫": "two"}


def test_nothing_is_written_when_the_change_is_refused(folder):
    folder.change("plan", _set("one"))

    def refuse(now):
        raise ValueError(now.text)

    with pytest.raises(ValueError, match="one"):
        folder.change("plan", refuse)
    folder.change("plan", _set("two"))
    assert _texts(folder) == {"plan": "two"}


def test_names_that_differ_in_case_are_two_notes(folder):
    folder.change("Plan", _set("one", "Plan"))
    folder.change("plan", _set("two", "plan"))
    assert _texts(folder) == {"Plan": "one", "plan": "two"}


def test_files_of_people_are_read_and_never_replaced_unread(folder, monkeypatch):
    (folder.path / "docs").mkdir(parents=True)
    (folder.path / ".git").mkdir()
    (folder.path / ".git" / "hidden.md").write_text("x")
    (folder.path / "docs" / "setup.md").write_text("by hand")
    (folder.path / "other.txt").write_text("x")
    (folder.path / "bad.md").write_bytes(b"\xff\xfe\x00")
    assert _texts(folder) == {"docs/setup": "by hand"}
    folder.change("docs/setup", _set("new", "docs/setup"))
    folder.change("bad", _set("mine", "bad"))
    assert _texts(folder) == {"docs/setup": "new", "bad": "mine"}
    assert (folder.path / "bad.md").read_bytes() == b"\xff\xfe\x00"
    assert (folder.path / "docs" / "setup.md").read_text().endswith("new\n")

    monkeypatch.setattr(module, "MAX_FILES", 1)
    assert len(folder.notes()) == 1
    monkeypatch.setattr(module, "MAX_BYTES", 1)
    assert KeptFolder(folder.path).notes() == {}


def test_a_link_out_of_the_folder_is_not_followed(folder, tmp_path):
    (tmp_path / "secret").mkdir()
    (tmp_path / "secret" / "s.md").write_text("x")
    folder.path.mkdir()
    try:
        (folder.path / "s.md").symlink_to(tmp_path / "secret" / "s.md")
        (folder.path / "sub").symlink_to(tmp_path / "secret", target_is_directory=True)
    except OSError:
        pytest.skip("this account cannot make links")
    assert folder.notes() == {}


def test_a_change_waits_for_another_and_gives_up_in_the_end(folder, monkeypatch):
    folder.change("plan", _set("one"))
    lock = FileLock(folder.path / module.LOCK_NAME)
    lock.acquire()
    monkeypatch.setattr(module, "PATIENCE", 0.05)
    with pytest.raises(ValueError, match="another session"):
        folder.change("plan", _set("two"))
    monkeypatch.setattr(module, "PATIENCE", 10.0)
    threading.Timer(0.1, lock.release).start()
    folder.change("plan", _set("two"))
    assert _texts(folder) == {"plan": "two"}


def test_two_processes_lose_no_line_of_one_note(folder):
    command = [sys.executable, "-c", _ADD, str(folder.path)]
    runs = [subprocess.Popen([*command, who]) for who in "ab"]
    assert [run.wait(60) for run in runs] == [0, 0]
    lines = _texts(folder)["log"].splitlines()
    assert sorted(lines) == sorted(f"{who}{i}" for who in "ab" for i in range(15))
