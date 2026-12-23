"""Unit tests for :mod:`kohakuterrarium.studio.attach.workspace.files`."""

import asyncio
import errno
import sys
import threading
from pathlib import Path

import pytest

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio.attach.workspace import files as wf
from tests.helpers.fake_drives import FakeDrives
from tests.helpers.loop_witness import LoopWitness
from tests.helpers.waiting import wait_until

# ── pure helpers ────────────────────────────────────────────


class TestValidatePath:
    def test_valid(self, tmp_path):
        out = wf._validate_path(str(tmp_path))
        assert out == tmp_path.resolve()

    def test_file_uri_is_the_named_path(self, tmp_path, monkeypatch):
        cwd = tmp_path / "cwd"
        cwd.mkdir()
        monkeypatch.chdir(cwd)
        out = wf._validate_path(tmp_path.resolve().as_uri())
        assert out == tmp_path.resolve()
        assert not (cwd / "file:").exists()


class TestParentDirectory:
    def test_normal(self, tmp_path):
        out = wf._parent_directory(tmp_path / "x")
        assert out == str(tmp_path)

    def test_root_returns_none(self):
        # Filesystem root has no parent (parent == itself).
        if sys.platform == "win32":
            root = Path("C:/")
        else:
            root = Path("/")
        # parent of "/" is "/" itself.
        out = wf._parent_directory(root)
        assert out is None


class TestShouldSkip:
    def test_known_skip(self):
        assert wf._should_skip(".git")
        assert wf._should_skip("__pycache__")
        assert wf._should_skip("node_modules")

    def test_egg_info_suffix(self):
        assert wf._should_skip("project.egg-info")

    def test_not_skipped(self):
        assert not wf._should_skip("src")


class TestDirEntry:
    def test_directory(self, tmp_path):
        out = wf._dir_entry(tmp_path)
        assert out["type"] == "directory"

    def test_file(self, tmp_path):
        f = tmp_path / "x.txt"
        f.write_text("x")
        out = wf._dir_entry(f)
        assert out["type"] == "file"


class TestHasVisibleChildren:
    def test_empty(self, tmp_path):
        assert wf._has_visible_children(tmp_path) is False

    def test_has_child(self, tmp_path):
        (tmp_path / "f.txt").write_text("x")
        assert wf._has_visible_children(tmp_path) is True

    def test_all_skipped(self, tmp_path):
        (tmp_path / ".git").mkdir()
        (tmp_path / "__pycache__").mkdir()
        assert wf._has_visible_children(tmp_path) is False


class TestBuildTree:
    def test_file_node(self, tmp_path):
        f = tmp_path / "x.txt"
        f.write_text("hello")
        out = wf._build_tree(f, depth=2)
        assert out["type"] == "file"
        assert out["size"] == 5

    def test_dir_node_depth_zero(self, tmp_path):
        out = wf._build_tree(tmp_path, depth=0)
        assert "children" not in out

    def test_dir_with_children(self, tmp_path):
        (tmp_path / "f.txt").write_text("x")
        (tmp_path / "sub").mkdir()
        out = wf._build_tree(tmp_path, depth=2)
        assert "children" in out
        assert out["has_children"] is True

    def test_skips_filtered_entries(self, tmp_path):
        (tmp_path / "real.txt").write_text("x")
        (tmp_path / ".git").mkdir()
        out = wf._build_tree(tmp_path, depth=1)
        names = [c["name"] for c in out["children"]]
        assert ".git" not in names
        assert "real.txt" in names


class TestDetectLanguage:
    def test_python(self):
        assert wf.detect_language(Path("x.py")) == "python"

    def test_yaml(self):
        assert wf.detect_language(Path("x.yaml")) == "yaml"

    def test_dockerfile(self):
        assert wf.detect_language(Path("Dockerfile")) == "dockerfile"

    def test_makefile(self):
        assert wf.detect_language(Path("makefile")) == "makefile"

    def test_cmake(self):
        assert wf.detect_language(Path("CMakeLists.txt")) == "cmake"

    def test_unknown(self):
        assert wf.detect_language(Path("x.foobar")) == "plaintext"


# ── async handlers ──────────────────────────────────────────


class TestGetFileTree:
    async def test_not_directory(self, tmp_path):
        f = tmp_path / "x.txt"
        f.write_text("x")
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.get_file_tree(str(f))
        assert exc.value.code == "not_a_folder"

    async def test_depth_floor(self, tmp_path):
        # depth < 1 → coerced to 1.
        out = await wf.get_file_tree(str(tmp_path), depth=0)
        assert out["type"] == "directory"

    async def test_normal(self, tmp_path):
        (tmp_path / "f.txt").write_text("x")
        out = await wf.get_file_tree(str(tmp_path))
        assert any(c["name"] == "f.txt" for c in out["children"])


class TestBrowseDirectories:
    async def test_no_path_returns_roots(self):
        out = await wf.browse_directories(None)
        assert out["current"] is None
        assert out["roots"]

    async def test_unknown_path(self, tmp_path):
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.browse_directories(str(tmp_path / "ghost"))
        assert exc.value.code == "missing"

    async def test_not_directory(self, tmp_path):
        f = tmp_path / "x.txt"
        f.write_text("x")
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.browse_directories(str(f))
        assert exc.value.code == "not_a_folder"

    async def test_with_path(self, tmp_path):
        (tmp_path / "sub1").mkdir()
        (tmp_path / "sub2").mkdir()
        (tmp_path / "file.txt").write_text("x")
        out = await wf.browse_directories(str(tmp_path))
        names = [d["name"] for d in out["directories"]]
        assert "sub1" in names
        assert "file.txt" not in names


def _drive_letters(listing: dict) -> list[str]:
    return [root["path"][0] for root in listing["roots"]]


class TestBrowseDirectoriesWithSlowDrives:
    @pytest.mark.parametrize("stuck_path", [None, "X:/"])
    async def test_stuck_drive_leaves_other_requests_alone(self, tmp_path, stuck_path):
        (tmp_path / "sub").mkdir()
        with FakeDrives("CD", stuck="X") as drives:
            waiting = asyncio.create_task(wf.browse_directories(stuck_path))
            await wait_until(lambda: "X" in drives.looks, what="a look at X:")
            out = await wf.browse_directories(str(tmp_path))
            assert drives.still_stuck
            assert [d["name"] for d in out["directories"]] == ["sub"]
        await asyncio.gather(waiting, return_exceptions=True)

    async def test_other_drives_are_listed_while_one_is_stuck(self):
        with FakeDrives("CD", stuck="X") as drives:
            out = await wf.browse_directories(None)
            assert drives.still_stuck
        assert set("CD") <= set(_drive_letters(out))
        assert all(root["type"] == "directory" for root in out["roots"])

    async def test_one_broken_drive_does_not_hide_the_others(self):
        with FakeDrives("CD", broken="L"):
            out = await wf.browse_directories(None)
        assert _drive_letters(out) == ["C", "D"]

    async def test_browsing_a_folder_looks_at_no_drive(self, tmp_path):
        with FakeDrives("CD", empty="E") as drives:
            await wf.browse_directories(None)
            drives.looks.clear()
            out = await wf.browse_directories(str(tmp_path))
            assert drives.looks == []
        assert _drive_letters(out) == ["C", "D"]
        assert out["current"]["path"] == str(tmp_path)


class TestReadFile:
    async def test_not_found(self, tmp_path):
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.read_file(str(tmp_path / "ghost"))
        assert exc.value.code == "missing"

    async def test_not_file(self, tmp_path):
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.read_file(str(tmp_path))
        assert exc.value.code == "directory"

    async def test_binary_rejected(self, tmp_path):
        f = tmp_path / "img.bin"
        f.write_bytes(b"\xff\xfe\xfd\xfc")
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.read_file(str(f))
        assert exc.value.code == "binary"

    async def test_normal(self, tmp_path):
        f = tmp_path / "x.txt"
        f.write_text("hello", encoding="utf-8")
        out = await wf.read_file(str(f))
        assert out["content"] == "hello"
        assert out["language"] == "plaintext"


class TestWriteFile:
    async def test_writes(self, tmp_path):
        target = tmp_path / "sub" / "x.txt"
        out = await wf.write_file(str(target), "hello")
        assert out["success"] is True
        assert target.read_text() == "hello"

    async def test_file_uri_writes_to_the_named_path(self, tmp_path, monkeypatch):
        cwd = tmp_path / "cwd"
        cwd.mkdir()
        monkeypatch.chdir(cwd)
        target = tmp_path / "real" / "x.txt"
        out = await wf.write_file(target.resolve().as_uri(), "hello")
        assert out["success"] is True
        assert target.read_text() == "hello"
        assert not (cwd / "file:").exists()


class TestRenameFile:
    async def test_source_missing(self, tmp_path):
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.rename_file(str(tmp_path / "ghost"), str(tmp_path / "new"))
        assert exc.value.code == "missing"

    async def test_dest_exists(self, tmp_path):
        a = tmp_path / "a.txt"
        a.write_text("x")
        b = tmp_path / "b.txt"
        b.write_text("y")
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.rename_file(str(a), str(b))
        assert exc.value.code == "exists"

    async def test_success(self, tmp_path):
        a = tmp_path / "a.txt"
        a.write_text("x")
        b = tmp_path / "b.txt"
        out = await wf.rename_file(str(a), str(b))
        assert out["success"]
        assert b.exists()


class TestDeleteFile:
    async def test_not_found(self, tmp_path):
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.delete_file(str(tmp_path / "ghost"))
        assert exc.value.code == "missing"

    async def test_delete_file(self, tmp_path):
        f = tmp_path / "x.txt"
        f.write_text("x")
        await wf.delete_file(str(f))
        assert not f.exists()

    async def test_delete_dir(self, tmp_path):
        d = tmp_path / "sub"
        d.mkdir()
        (d / "f.txt").write_text("x")
        await wf.delete_file(str(d))
        assert not d.exists()


class TestMakeDirectory:
    async def test_already_exists(self, tmp_path):
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.make_directory(str(tmp_path))
        assert exc.value.code == "exists"

    async def test_creates(self, tmp_path):
        new_dir = tmp_path / "newd"
        out = await wf.make_directory(str(new_dir))
        assert out["success"]
        assert new_dir.is_dir()

    async def test_file_uri_creates_the_named_directory(self, tmp_path, monkeypatch):
        cwd = tmp_path / "cwd"
        cwd.mkdir()
        monkeypatch.chdir(cwd)
        new_dir = tmp_path / "real" / "sessions"
        out = await wf.make_directory(new_dir.resolve().as_uri())
        assert out["success"]
        assert new_dir.is_dir()
        assert not (cwd / "file:").exists()


async def _chunks(*parts):
    for part in parts:
        if isinstance(part, OSError):
            raise part
        yield part


class TestUpload:
    @pytest.mark.parametrize(
        "error, code",
        [
            (OSError(errno.ENOSPC, "No space left on device"), "no_space"),
            (PermissionError("locked"), "denied"),
            (OSError("broken"), "failed"),
        ],
    )
    async def test_one_that_fails_leaves_what_was_there(self, tmp_path, error, code):
        target = tmp_path / "a.bin"
        target.write_bytes(b"old")
        with pytest.raises(WorkspaceFileError) as exc:
            await wf.upload_file(str(target), _chunks(b"new", error), replace=True)
        assert exc.value.code == code
        assert [p.name for p in tmp_path.iterdir()] == ["a.bin"]
        assert target.read_bytes() == b"old"

    async def test_never_replaces_unasked_nor_a_folder(self, tmp_path):
        (tmp_path / "a").write_text("x")
        (tmp_path / "folder").mkdir()
        for name, replace in (("a", False), ("folder", True)):
            with pytest.raises(WorkspaceFileError) as exc:
                await wf.upload_file(
                    str(tmp_path / name), _chunks(b"y"), replace=replace
                )
            assert exc.value.code == "exists"


class TestFilesystemWorkRunsOffTheLoop:
    async def test_every_operation_leaves_the_loop_free(self, tmp_path, monkeypatch):
        witness = LoopWitness(asyncio.get_running_loop())
        validate = wf._validate_path

        def observed_validate(path_str):
            witness.observe()
            return validate(path_str)

        monkeypatch.setattr(wf, "_validate_path", observed_validate)
        (tmp_path / "sub").mkdir()
        note = tmp_path / "note.txt"

        written = await wf.write_file(str(note), "hello")
        read = await wf.read_file(str(note))
        found = await wf.find_file(str(note))
        space = await wf.free_space(str(tmp_path / "not yet" / "there"))
        tree = await wf.get_file_tree(str(tmp_path), 2)
        browsed = await wf.browse_directories(str(tmp_path))
        made = await wf.make_directory(str(tmp_path / "made"))
        renamed = await wf.rename_file(str(note), str(tmp_path / "moved.txt"))
        deleted = await wf.delete_file(str(tmp_path / "sub"))
        sent = await wf.upload_file(str(tmp_path / "made" / "up"), _chunks(b"ab"))

        assert len(witness.results) == 11
        assert witness.never_blocked
        assert written == {"success": True, "size": 5}
        assert read["content"] == "hello"
        assert found == note.resolve()
        assert space["free"] > 0
        assert sent == {"success": True, "size": 2}
        assert [child["name"] for child in tree["children"]] == ["sub", "note.txt"]
        assert [entry["name"] for entry in browsed["directories"]] == ["sub"]
        assert made == renamed == deleted == {"success": True}
        assert sorted(p.name for p in tmp_path.iterdir()) == ["made", "moved.txt"]

    async def test_a_slow_read_does_not_delay_another_request(
        self, tmp_path, monkeypatch
    ):
        note = tmp_path / "note.txt"
        note.write_text("hello", encoding="utf-8")
        entered, release = threading.Event(), threading.Event()
        read_text = Path.read_text

        def slow_read_text(self, *args, **kwargs):
            if self == note:
                entered.set()
                release.wait(10)
            return read_text(self, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", slow_read_text)
        slow = asyncio.create_task(wf.read_file(str(note)))
        await asyncio.to_thread(entered.wait, 10)

        other = await wf.browse_directories(str(tmp_path))
        still_reading = not slow.done()
        release.set()

        assert still_reading
        assert other["current"]["path"] == str(tmp_path)
        assert (await slow)["content"] == "hello"
