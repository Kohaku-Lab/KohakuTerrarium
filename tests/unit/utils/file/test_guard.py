"""What stands before a file tool: read before write, the working folder, binary files."""

import os
from pathlib import Path

import pytest

from kohakuterrarium.utils.file.guard import (
    FileReadState,
    PathBoundaryGuard,
    check_read_before_write,
    is_binary_file,
    noting_outside_paths,
)


def _read(state, path, **more):
    stamp = os.stat(path).st_mtime_ns
    state.record_read(
        str(path), **{"mtime_ns": stamp, "partial": False, "timestamp": 1.0, **more}
    )


def test_what_was_read_is_kept_by_its_real_path(tmp_path):
    path, state = tmp_path / "a.txt", FileReadState()
    path.write_text("x")
    assert state.get(str(path)) is None
    _read(state, path, mtime_ns=99, partial=True)
    kept = state.get(str(tmp_path / "sub" / ".." / "a.txt"))
    assert (Path(kept.path), kept.mtime_ns, kept.partial, kept.timestamp) == (
        *(path.resolve(), 99, True),
        1.0,
    )
    state.clear()
    assert state.get(str(path)) is None


def test_a_file_must_be_read_before_it_is_written(tmp_path):
    path, state = tmp_path / "a.txt", FileReadState()
    for new in (None, state):
        assert check_read_before_write(new, str(path)) is None
    path.write_text("body")
    for unread in (None, state):
        refused = check_read_before_write(unread, str(path))
        assert "has not been read yet" in refused
    _read(state, path)
    assert check_read_before_write(state, str(path)) is None
    later = os.stat(path).st_mtime_ns + 10_000_000
    os.utime(path, ns=(later, later))
    # Another time alone, as of a copy, is no other file.
    assert check_read_before_write(state, str(path)) is None
    path.write_text("another")
    # The clock of files is coarse: a write right after the first may get its time.
    for when in (later + 10_000_000, state.get(str(path)).mtime_ns):
        os.utime(path, ns=(when, when))
        refused = check_read_before_write(state, str(path))
        assert "modified since last read" in refused


class TestTheWorkingFolder:
    @pytest.mark.parametrize(
        "where, outside",
        [
            (".", False),
            ("inside.txt", False),
            ("sub/../inside.txt", False),
            ("../next.txt", True),
            # a folder whose name only starts with the same letters
            ("../work2/file.txt", True),
        ],
    )
    def test_what_is_outside(self, tmp_path, where, outside):
        work = tmp_path / "work"
        work.mkdir()
        path = str(work / where)
        guard = PathBoundaryGuard(work, mode="block")
        for _ in range(2):
            refused = guard.check(path)
            assert ("Access denied" in refused) if outside else refused is None
        assert PathBoundaryGuard(work, mode="off").check(path) is None
        with noting_outside_paths() as notes:
            assert PathBoundaryGuard(work, mode="warn").check(path) is None
        assert len(notes) == outside

    def test_the_root_of_a_disk_holds_everything_on_it(self):
        root = Path(Path.cwd().anchor)
        guard = PathBoundaryGuard(root, mode="block")
        assert guard.check(str(root / "kt-no-such-file")) is None

    def test_a_file_the_user_attached_is_allowed_until_that_is_taken_back(
        self, tmp_path
    ):
        work, attached = tmp_path / "work", tmp_path / "attached.txt"
        guard = PathBoundaryGuard(work, mode="block")
        guard.allow_session_path(attached)
        assert guard.check(str(attached)) is None
        assert guard.check(str(tmp_path / "beside.txt"))
        assert guard.session_allowed_paths == frozenset({str(attached.resolve())})
        guard.revoke_session_path(attached)
        assert guard.check(str(attached))

    def test_each_path_is_noted_once_and_only_to_a_tool_call(self, tmp_path):
        guard = PathBoundaryGuard(tmp_path, mode="warn")
        first, second = (str(tmp_path.parent / name) for name in ("a.txt", "b.txt"))
        guard.check(first)
        with noting_outside_paths() as notes:
            for path in (first, first, second):
                guard.check(path)
        assert [first in notes[0], second in notes[1]] == [True, True]
        with noting_outside_paths() as later:
            guard.check(first)
        assert (len(notes), later) == (2, [])


@pytest.mark.parametrize(
    "name, content, binary",
    [
        ("fake.png", None, True),
        ("text.png", b"not really a png", True),
        ("missing.unknown", None, False),
        ("a.txt", b"hello world\nline2\n", False),
        ("empty.dat", b"", False),
        ("null.dat", b"hello\x00world", True),
        ("control.dat", bytes(range(1, 8)) * 100, True),
        ("escape.dat", b"\x1b[31mred\x1b[0m\x07 text and more text\t\r\n\x0c", False),
        ("utf8.txt", "中文 cuộc 한국 🌸".encode(), False),
        ("big.dat", b"The quick brown fox jumps over the lazy dog.\n" * 200, False),
    ],
)
def test_binary_files(tmp_path, name, content, binary):
    path = tmp_path / name
    if content is not None:
        path.write_bytes(content)
    assert is_binary_file(path) is is_binary_file(str(path)) is binary
