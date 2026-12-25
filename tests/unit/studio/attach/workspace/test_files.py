"""The files of a folder that a page shows, writes, moves and deletes."""

import asyncio
import errno
import threading
from pathlib import Path

import pytest

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio.attach.workspace import files as wf
from kohakuterrarium.utils.file import atomic
from tests.helpers.system.fake_drives import FakeDrives
from tests.helpers.system.links import link_folder
from tests.helpers.loop_witness import LoopWitness
from tests.helpers.waiting import wait_until


@pytest.fixture
def folder(tmp_path):
    """A folder with one file, one folder with a file, and what no tree shows."""
    (tmp_path / "x.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "img.bin").write_bytes(b"\xff\xfe\xfd\xfc")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "f.txt").write_text("x")
    for hidden in (".git", "node_modules", "p.egg-info"):
        (tmp_path / "empty" / hidden).mkdir(parents=True)
    return tmp_path


async def _refused(asked) -> str:
    with pytest.raises(WorkspaceFileError) as refused:
        await asked
    return refused.value.code


async def test_the_tree_of_a_folder(folder):
    tree = await wf.get_file_tree(str(folder), 1)
    rows = {row["name"]: row for row in tree["children"]}
    assert sorted(rows) == ["empty", "img.bin", "sub", "x.txt"]
    assert (rows["x.txt"]["type"], rows["x.txt"]["size"]) == ("file", 5)
    assert rows["sub"]["type"] == "directory" and "children" not in rows["sub"]
    # What can be opened further: not a folder with only what the tree leaves out.
    assert (rows["sub"]["has_children"], rows["empty"]["has_children"]) == (True, False)


async def test_a_folder_that_may_not_be_read_is_an_empty_one(folder, monkeypatch):
    listed = Path.iterdir

    def iterdir(path):
        if path.name == "sub":
            raise PermissionError("locked")
        return listed(path)

    monkeypatch.setattr(Path, "iterdir", iterdir)
    tree = await wf.get_file_tree(str(folder), 3)
    rows = {row["name"]: row for row in tree["children"]}
    assert len(rows) == 4 and rows["sub"]["children"] == []
    browsed = await wf.browse_directories(str(folder / "sub"))
    assert browsed["directories"] == []


@pytest.mark.parametrize(
    "name, language",
    [
        ("x.py", "python"),
        ("x.yaml", "yaml"),
        ("Dockerfile", "dockerfile"),
        ("makefile", "makefile"),
        ("CMakeLists.txt", "cmake"),
        ("x.foobar", "plaintext"),
    ],
)
def test_the_language_of_a_file(name, language):
    assert wf.detect_language(Path(name)) == language


@pytest.mark.parametrize(
    "act, code",
    [
        (lambda at: wf.get_file_tree(f"{at}/x.txt"), "not_a_folder"),
        (lambda at: wf.browse_directories(f"{at}/ghost"), "missing"),
        (lambda at: wf.browse_directories(f"{at}/x.txt"), "not_a_folder"),
        (lambda at: wf.read_file(f"{at}/ghost"), "missing"),
        (lambda at: wf.read_file(str(at)), "directory"),
        (lambda at: wf.read_file(f"{at}/img.bin"), "binary"),
        (lambda at: wf.rename_file(f"{at}/ghost", f"{at}/new"), "missing"),
        (lambda at: wf.rename_file(f"{at}/img.bin", f"{at}/x.txt"), "exists"),
        (lambda at: wf.delete_file(f"{at}/ghost"), "missing"),
        (lambda at: wf.make_directory(f"{at}/sub"), "exists"),
        (lambda at: wf.upload_file(f"{at}/x.txt/a", _chunks(b"y")), "failed"),
        (lambda at: wf.upload_file(f"{at}/x.txt", _chunks(b"y")), "exists"),
        (
            lambda at: wf.upload_file(f"{at}/sub", _chunks(b"y"), replace=True),
            "exists",
        ),
    ],
)
async def test_what_cannot_be_done_has_a_reason_and_changes_nothing(folder, act, code):
    def everything():
        return {p: p.is_file() and p.read_bytes() for p in folder.rglob("*")}

    before = everything()
    assert await _refused(act(folder)) == code
    assert everything() == before


@pytest.mark.parametrize(
    "error, code",
    [(PermissionError(errno.EACCES, "no"), "denied"), (OSError("disk"), "failed")],
)
@pytest.mark.parametrize(
    "step, act",
    [
        ("open", lambda at: wf.read_file(f"{at}/x.txt")),
        ("open", lambda at: wf.write_file(f"{at}/x.txt", "new")),
        ("rename", lambda at: wf.rename_file(f"{at}/x.txt", f"{at}/y.txt")),
        ("unlink", lambda at: wf.delete_file(f"{at}/x.txt")),
        ("mkdir", lambda at: wf.make_directory(f"{at}/newd")),
    ],
)
async def test_what_the_system_refuses(folder, monkeypatch, step, act, error, code):
    def refuse(*_, **__):
        raise error

    monkeypatch.setattr(Path, step, refuse)
    monkeypatch.setattr(atomic, "PATIENCE_SECONDS", 0)
    assert await _refused(act(folder)) == code


async def test_a_link_goes_and_not_what_it_leads_to(tmp_path):
    data, project = tmp_path / "data", tmp_path / "project"
    data.mkdir()
    project.mkdir()
    (data / "big.bin").write_bytes(b"x")
    link_folder(project / "data", data)
    await wf.rename_file(str(project / "data"), str(project / "moved"))
    assert (project / "moved" / "big.bin").read_bytes() == b"x"
    await wf.delete_file(str(project / "moved"))
    assert not list(project.iterdir())
    assert (data / "big.bin").read_bytes() == b"x"


async def test_a_name_changes_only_its_letter_case(folder):
    await wf.rename_file(str(folder / "x.txt"), str(folder / "X.txt"))
    names = {path.name for path in folder.iterdir()}
    assert "X.txt" in names and "x.txt" not in names


async def test_a_file_address_means_the_path_it_names(tmp_path, monkeypatch):
    here = tmp_path / "here"
    here.mkdir()
    monkeypatch.chdir(here)
    real = tmp_path.resolve() / "real"
    await wf.make_directory((real / "sessions").as_uri())
    await wf.write_file((real / "sub" / "x.txt").as_uri(), "hello")
    assert (real / "sessions").is_dir()
    assert (real / "sub" / "x.txt").read_text() == "hello"
    assert list(here.iterdir()) == []


def _drive_letters(listing: dict) -> list[str]:
    """The letters of the drives; the home folder stands before them."""
    assert listing["roots"][0]["path"] == str(Path.home())
    return [root["path"][0] for root in listing["roots"][1:]]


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
            (PermissionError(errno.EACCES, "locked"), "denied"),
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


class TestFilesystemWorkRunsOffTheLoop:
    async def test_every_operation_leaves_the_loop_free(self, tmp_path, monkeypatch):
        witness = LoopWitness(asyncio.get_running_loop())
        validate = wf._validate_path

        def observed_validate(path_str, **how):
            witness.observe()
            return validate(path_str, **how)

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
        opened = Path.open

        def slow_open(self, *args, **kwargs):
            if self == note:
                entered.set()
                release.wait(10)
            return opened(self, *args, **kwargs)

        monkeypatch.setattr(Path, "open", slow_open)
        slow = asyncio.create_task(wf.read_file(str(note)))
        await asyncio.to_thread(entered.wait, 10)

        other = await wf.browse_directories(str(tmp_path))
        still_reading = not slow.done()
        release.set()

        assert still_reading
        assert other["current"]["path"] == str(tmp_path)
        assert (await slow)["content"] == "hello"
