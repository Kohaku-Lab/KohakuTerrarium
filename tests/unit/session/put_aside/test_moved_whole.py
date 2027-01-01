"""Files that are put aside, or come back, are in one place afterwards, whatever happens."""

import errno
import os
from pathlib import Path

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.put_aside import files as put_aside
from kohakuterrarium.session.put_aside.files import (
    Family,
    bring_back,
    drop,
    entries,
    label_of,
    put,
)

NAMES = ("a.kohakutr", "a.kohakutr-v4", "a.kohakutr-v4-wal", "a.kohakutr-v4.drives")
FAMILY = Family("a", NAMES[1], (NAMES[0],), (*NAMES[2:], "a.kohakutr.artifacts"))


class Killed(BaseException):
    """The process ends here."""


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(put_aside, "_RENAME_PAUSE_S", 0)
    for name in NAMES:
        (tmp_path / name).write_text(name)
    (tmp_path / "a.kohakutr.artifacts").mkdir()
    (tmp_path / "a.kohakutr.artifacts" / "cat.png").write_text("cat")
    return tmp_path


def there(folder: Path) -> dict[str, str]:
    """The files of the session that lie in ``folder`` itself."""
    return {
        file.relative_to(folder).as_posix(): file.read_text()
        for file in folder.rglob("*")
        if file.is_file() and file.relative_to(folder).parts[0].startswith("a.")
    }


def stops_at(monkeypatch, number: int, error: BaseException) -> None:
    """Have the ``number``-th file that moves, and those after it, end in ``error``."""
    rename, count = Path.rename, iter(range(1, 1000))

    def moved(self: Path, target: Path) -> Path:
        if next(count) >= number:
            raise error
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", moved)


@pytest.mark.parametrize(
    "comes_back, number",
    [*((False, at) for at in range(1, 6)), *((True, at) for at in range(1, 7))],
)
def test_a_move_that_was_killed_is_finished(root, monkeypatch, comes_back, number):
    """All of it follows the file in use, so nothing of a conversation is lost."""
    before, shelf = there(root), root / "Shelf"
    if comes_back:
        entry = put(shelf, "one", [FAMILY], {})
    with monkeypatch.context() as patch:
        stops_at(patch, number, Killed())
        with pytest.raises(Killed):
            bring_back(entry) if comes_back else put(shelf, "one", [FAMILY], {})
    found = entries(shelf)
    folders = [root, *(one.folder for one in found)]
    assert sorted(map(len, map(there, folders)))[-1] == len(before)
    assert [there(folder) for folder in folders if there(folder)] == [before]
    if found:
        bring_back(found[0])
        assert there(root) == before and entries(shelf) == []


@pytest.mark.parametrize("number", [1, 2, 5])
def test_a_file_that_is_held_leaves_all_where_they_were(root, monkeypatch, number):
    """As on Windows, where a file that somebody reads cannot be renamed."""
    before, rename = there(root), Path.rename
    order = [NAMES[0], *NAMES[1:], "a.kohakutr.artifacts"]
    held = order[number - 1]

    def moved(self: Path, target: Path) -> Path:
        if self.name == held:
            raise PermissionError(13, "in use")
        return rename(self, target)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", moved)
        with pytest.raises(PermissionError):
            put(root / "Shelf", "one", [FAMILY], {})
    assert there(root) == before and entries(root / "Shelf") == []
    entry = put(root / "Shelf", "one", [FAMILY], {})
    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", moved)
        with pytest.raises(PermissionError):
            bring_back(entry)
    assert there(root) == {}
    [entry] = entries(root / "Shelf")
    bring_back(entry)
    assert there(root) == before


def test_a_folder_on_another_disk_is_copied_whole(root, monkeypatch):
    """As where ``mirror/`` is a link: the system renames nothing from disk to disk."""
    before, rename = there(root), Path.rename

    def moved(self: Path, target: Path) -> Path:
        if self.parent != target.parent:
            raise OSError(errno.EXDEV, "another disk")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", moved)
    entry = put(root / "Shelf", "one", [FAMILY], {})
    assert (there(root), there(entry.folder)) == ({}, before)
    bring_back(entry)
    assert there(root) == before and entries(root / "Shelf") == []


def test_a_full_disk_loses_nothing_and_gives_everything_back(root, monkeypatch):
    """It takes no note any more, whichever is the first that it refuses."""
    before, shelf, write = there(root), root / "Shelf", put_aside.write_json

    def full_after(patch, notes: int) -> None:
        left = iter(range(notes))

        def written(path, about) -> None:
            if next(left, None) is None:
                raise OSError(errno.ENOSPC, "no room")
            write(path, about)

        patch.setattr(put_aside, "write_json", written)

    with monkeypatch.context() as patch:
        full_after(patch, 0)
        with pytest.raises(OSError, match="no room"):
            put(shelf, "one", [FAMILY], {})
        assert there(root) == before and entries(shelf) == []
    with monkeypatch.context() as patch:
        full_after(patch, 1)
        put(shelf, "one", [FAMILY], {})
        [entry] = entries(shelf)
        assert there(root) == {} and there(entry.folder) == before
        assert bring_back(entry) == {"a": root / NAMES[1]}
        assert there(root) == before and entries(shelf) == []


def test_a_name_that_is_taken_is_left_to_who_has_it(root):
    entry = put(root / "Shelf", "one", [FAMILY], {})
    (root / "mirror").mkdir()
    (root / "a-2.kohakutr").write_text("another")
    (root / "mirror" / "a.kohakutr").write_text("new")
    assert bring_back(entry) == {"a": root / "a-3.kohakutr-v4"}
    assert (root / "a-3.kohakutr.artifacts" / "cat.png").read_text() == "cat"
    assert (root / "mirror" / "a.kohakutr").read_text() == "new"
    with pytest.raises(NotFoundError):
        bring_back(entry)


def test_who_moves_the_conversation_back_by_hand_gets_the_rest(root):
    before = there(root)
    entry = put(root / "Shelf", "one", [FAMILY], {})
    os.replace(entry.folder / NAMES[1], root / NAMES[1])
    assert entries(root / "Shelf") == [] and there(root) == before
    assert not entry.folder.exists()


def test_an_entry_names_no_place_outside(root):
    entry = put(root / "Shelf", "one", [FAMILY], {})
    about = (entry.folder / put_aside.ABOUT).read_text()
    for place in ("../b", "/b", "C:/b", "x\\\\..\\\\b"):
        said = about.replace(NAMES[1], place)
        (entry.folder / put_aside.ABOUT).write_text(said)
        assert entries(root / "Shelf") == []


def test_labels_are_names_that_every_disk_takes(root):
    at = 1_700_000_000.0
    label = label_of(at, 'a/b: "c" <d>|?*\u202e\n ' + "x" * 80 + ". ")
    assert not set(label) & set('<>:"/\\|?*\n\u202e') and len(label) <= 60
    first = put(root / "Shelf", label, [FAMILY], {})
    assert first.folder.name == label
    drop(first)
    assert entries(root / "Shelf") == [] and there(root) == {}
