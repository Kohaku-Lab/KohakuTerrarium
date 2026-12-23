"""Reads confined to one creature: working directory plus its session's artifacts."""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio.attach.workspace import files as workspace_files
from kohakuterrarium.studio.attach.workspace import scoped
from kohakuterrarium.studio.node.creature import files
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import acting_as
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from kohakuterrarium.utils.limits import Limits
from tests.helpers.node_link import WORKER, node_under_test
from tests.helpers.waiting import wait_until

windows_only = pytest.mark.skipif(os.name != "nt", reason="Windows path forms")


def _work_in(engine, name, root, artifacts=None):
    agent = engine.get_creature(name).agent
    agent.executor = SimpleNamespace(_working_dir=str(root) if root else "")
    if artifacts:
        agent.session_store = SimpleNamespace(artifacts_dir=artifacts)


@pytest.fixture(params=("local", "cluster"))
async def world(request, tmp_path):
    """Two sessions, on this machine and on a worker: alice and nowhere, and bob."""
    root = tmp_path / "work"
    other = tmp_path / "work-secrets"
    for folder in (root / "src", root / "報告", other):
        folder.mkdir(parents=True)
    (root / "src/a b.py").write_text("x = 1\n", encoding="utf-8")
    (root / "報告/說明.md").write_text("# hi\n", encoding="utf-8")
    (root / "page.html").write_text("<script>1</script>", encoding="utf-8")
    (root / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\n\0\xff")
    (other / "key.txt").write_text("SECRET", encoding="utf-8")
    mine, theirs = tmp_path / "g1.artifacts", tmp_path / "g2.artifacts"
    for folder, text in ((mine, "mine"), (theirs, "SECRET")):
        (folder / "img").mkdir(parents=True)
        (folder / "img/x y.png").write_text(text, encoding="utf-8")
    (theirs / "img/only.png").write_text("SECRET", encoding="utf-8")
    engine = await (
        TestTerrariumBuilder()
        .with_creature("alice")
        .with_creature("nowhere")
        .with_creature("bob")
        .with_separate_graphs()
        .with_connection("alice", "nowhere")
        .build()
    )
    _work_in(engine, "alice", root, mine)
    _work_in(engine, "bob", other, theirs)
    _work_in(engine, "nowhere", None)
    async with node_under_test(engine, request.param) as node:
        yield SimpleNamespace(
            engine=engine,
            service=node.service,
            root=root,
            other=other,
            g1=engine.get_creature("alice").graph_id,
            g2=engine.get_creature("bob").graph_id,
        )


async def code_of(world, path, creature_id="alice", session=None, read=None):
    with pytest.raises(WorkspaceFileError) as caught:
        await (read or scoped.read_file)(
            world.service, session or world.g1, creature_id, path
        )
    assert "SECRET" not in str(caught.value)
    return caught.value.code


@pytest.mark.asyncio
class TestReads:
    async def test_relative_absolute_and_inner_dotdot(self, world):
        for path in (
            "src/a b.py",
            "./src/../src/a b.py",
            str(world.root / "src/a b.py"),
            (world.root / "src/a b.py").as_posix(),
        ):
            got = await scoped.read_file(world.service, world.g1, "alice", path)
            assert got["content"].splitlines() == ["x = 1"]
            assert got["language"] == "python"
        got = await scoped.read_file(world.service, world.g1, "alice", "報告/說明.md")
        assert got["content"].startswith("# hi")

    async def test_raw_serves_images_as_is_and_html_as_text(self, world):
        read = scoped.read_file_raw
        data, mime = await read(world.service, world.g1, "alice", "pic.png")
        assert (data[:4], mime) == (b"\x89PNG", "image/png")
        assert (await read(world.service, world.g1, "alice", "page.html"))[
            1
        ] == "text/plain"

    async def test_a_limited_account_reads_only_its_folders(self, world):
        here = OpenFolders((str(world.root / "src"),))
        caller = CommandAuthority("user:1", False, {"_host": here, WORKER: here})
        with acting_as(lambda: caller, Limits(here.scope)):
            got = await scoped.read_file(world.service, world.g1, "alice", "src/a b.py")
            assert got["content"].splitlines() == ["x = 1"]
            assert await code_of(world, "page.html") == "denied"
            assert await code_of(world, "page.html", read=scoped.read_file_raw) == (
                "denied"
            )
            url = "/api/sessions/g1/artifacts/img/x%20y.png"
            assert (await scoped.read_file(world.service, world.g1, "alice", url))[
                "content"
            ] == "mine"

    async def test_a_check_sees_the_resolved_file_before_it_is_read(self, world):
        def check(path):
            raise PermissionError(str(path))

        for read in (scoped.read_file, scoped.read_file_raw):
            for name in ("report/../src/a b.py", "src/not there.py"):
                with pytest.raises(PermissionError) as refused:
                    await read(world.service, world.g1, "alice", name, check=check)
                expected = (world.root / name).resolve()
                assert str(refused.value) == str(expected)
        url = "/api/sessions/g1/artifacts/img/x%20y.png"
        got = await scoped.read_file_raw(
            world.service, world.g1, "alice", url, check=check
        )
        assert got[0] == b"mine"

    async def test_own_artifact_only(self, world):
        read = scoped.read_file_raw
        for session in ("g1", "g2", "parent-of-a-fork"):
            url = f"/api/sessions/{session}/artifacts/img/x%20y.png"
            assert (await read(world.service, world.g1, "alice", url))[0] == b"mine"
        for url in (
            "/api/sessions/g2/artifacts/img/only.png",
            "/api/sessions/g1/artifacts/../g2.artifacts/img/only.png",
            "/api/sessions/g1/artifacts/%2e%2e/g2.artifacts/img/only.png",
            "/api/sessions/g1/artifacts/..%5Cg2.artifacts%5Cimg%5Conly.png",
        ):
            assert await code_of(world, url, read=read) == "missing", url


@pytest.mark.asyncio
class TestRefusals:
    @pytest.mark.parametrize(
        "path",
        [
            "../work-secrets/key.txt",
            "src/../../work-secrets/key.txt",
            "//evil.example/share/x.png",
            "\\\\evil.example\\share\\x.png",
            "//?/C:/Windows/win.ini",
            "\\\\.\\PhysicalDrive0",
        ],
    )
    async def test_outside(self, world, path):
        assert await code_of(world, path) == "outside"

    async def test_the_callers_check_sees_the_resolved_path_first(self, world):
        class Refused(Exception):
            pass

        def check(path):
            seen.append(path)
            if path.parent.name == "src":
                raise Refused

        for read in (scoped.read_file, scoped.read_file_raw):
            for name in ("報告/../src/a b.py", "src/missing.py"):
                seen = []
                with pytest.raises(Refused):
                    await read(world.service, world.g1, "alice", name, check=check)
                assert seen == [(world.root / name).resolve()]
            assert await read(
                world.service, world.g1, "alice", "page.html", check=check
            )

    async def test_absolute_outside_and_name_prefix_sibling(self, world):
        assert await code_of(world, str(world.other / "key.txt")) == "outside"
        assert await code_of(world, "~/.ssh/id_rsa") == "outside"

    async def test_share_is_refused_before_the_filesystem_is_touched(
        self, world, monkeypatch
    ):
        def touched(self, *a, **k):
            raise AssertionError(f"resolved {self}")

        monkeypatch.setattr(Path, "resolve", touched)
        assert await code_of(world, "//evil.example/share/x.png") == "outside"
        assert await code_of(world, "\\\\evil.example\\s\\x.png") == "outside"

    @pytest.mark.parametrize(
        "path",
        ["", "  ", "a\0b", "file:///etc/passwd", "https://evil.example/x", "data:,x"],
    )
    async def test_not_a_path(self, world, path):
        assert await code_of(world, path) == "invalid"

    @windows_only
    async def test_alternate_streams(self, world):
        assert await code_of(world, "src/a b.py:hidden") == "invalid"
        assert await code_of(world, "src/a b.py::$DATA") == "invalid"

    async def test_link_to_the_outside(self, world):
        link = world.root / "link"
        if sys.platform == "win32":
            subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(world.other)],
                check=True,
                capture_output=True,
            )
        else:
            link.symlink_to(world.other, target_is_directory=True)
        assert (link / "key.txt").read_text() == "SECRET"
        assert await code_of(world, "link/key.txt") == "outside"

    async def test_missing_folder_binary_and_too_large(self, world, monkeypatch):
        assert await code_of(world, "src/none.py") == "missing"
        assert await code_of(world, "src") == "directory"
        assert await code_of(world, "pic.png") == "binary"
        monkeypatch.setattr(files, "MAX_TEXT_BYTES", 3)
        monkeypatch.setattr(files, "MAX_RAW_BYTES", 3)
        assert await code_of(world, "src/a b.py") == "too_large"
        assert (
            await code_of(world, "src/a b.py", read=scoped.read_file_raw) == "too_large"
        )

    async def test_creature_must_belong_to_the_session(self, world):
        assert await code_of(world, "key.txt", "bob") == "not_running"
        assert await code_of(world, "key.txt", "ghost") == "not_running"
        assert await code_of(world, "key.txt", "nowhere") == "missing"

    async def test_an_id_of_an_earlier_run_counts_in_its_own_session_only(self, world):
        world.engine.get_creature("alice").former_ids = ("alice_0",)
        read = await scoped.read_file(world.service, world.g1, "alice_0", "src/a b.py")
        assert read["content"].strip() == "x = 1"
        assert await code_of(world, "src/a b.py", "alice_0", world.g2) == "not_running"


@pytest.mark.asyncio
async def test_a_name_taken_over_reads_the_folder_of_its_new_owner(tmp_path):
    """Chat text under "sam" belongs to the creature shown as sam, whatever its id."""
    engine = (
        await TestTerrariumBuilder().with_creature("sam").with_creature("rex").build()
    )
    sam, rex = engine.get_creature("sam"), engine.get_creature("rex")
    for member in (sam, rex):
        folder = tmp_path / member.creature_id
        folder.mkdir()
        (folder / "who.txt").write_text(member.creature_id, encoding="utf-8")
        member.agent.executor = SimpleNamespace(_working_dir=folder)
    rename_creature(engine, sam, "max")
    rename_creature(engine, rex, "sam")
    for shown, owner in (("sam", "rex"), ("max", "sam")):
        got = await scoped.read_file(engine, sam.graph_id, shown, "who.txt")
        assert got["content"] == owner
        raw = await scoped.read_file_raw(engine, sam.graph_id, shown, "who.txt")
        assert raw[0] == owner.encode()


async def chunks(*parts):
    for part in parts:
        yield part


@pytest.mark.asyncio
class TestAttachments:
    async def test_a_file_lands_in_the_attachments_folder_and_replaces_nothing(
        self, world, monkeypatch
    ):
        monkeypatch.setattr(workspace_files, "MAX_UPLOAD_BYTES", 1)

        async def save(name):
            return await scoped.save_attachment(
                world.service, world.g1, "alice", name, chunks(b"ab", b"cd")
            )

        folder = world.root / "attachments"
        first, second = await save("log.txt"), await save("log.txt")
        assert Path(first["path"]) == folder / "log.txt"
        assert Path(second["path"]) == folder / "log-2.txt"
        assert (folder / "log-2.txt").read_bytes() == b"abcd" and first["size"] == 4
        for name in ("../../x.txt", "C:\\a\\x.txt", "..", "", "a:b.txt", "."):
            saved = Path((await save(name))["path"])
            assert saved.parent == folder and saved.read_bytes() == b"abcd", name

    async def test_a_large_file_arrives_whole_in_parts(self, world, monkeypatch):
        monkeypatch.setattr(scoped, "PART_BYTES", 1000)
        data = os.urandom(50_123)
        saved = await scoped.save_attachment(
            world.service, world.g1, "alice", "big.bin", chunks(data[:7], data[7:])
        )
        assert Path(saved["path"]).read_bytes() == data

    async def test_an_upload_that_breaks_off_leaves_nothing(self, world, monkeypatch):
        monkeypatch.setattr(scoped, "PART_BYTES", 2)
        folder = world.root / "attachments"

        def kept():
            return list(folder.iterdir()) if folder.exists() else []

        async def broken():
            yield b"half"
            await wait_until(kept)
            raise ConnectionResetError("the browser left")

        with pytest.raises(ConnectionResetError):
            await scoped.save_attachment(
                world.service, world.g1, "alice", "x.txt", broken()
            )
        await wait_until(lambda: not kept())

    async def test_a_refused_creature_keeps_nothing(self, world):
        def check(path):
            raise PermissionError(str(path))

        with pytest.raises(PermissionError):
            await scoped.save_attachment(
                world.service, world.g1, "alice", "x", chunks(b"a"), check=check
            )
        assert not (world.root / "attachments").exists()
        for cid, code in (("nowhere", "missing"), ("nobody", "not_running")):
            with pytest.raises(WorkspaceFileError) as caught:
                await scoped.save_attachment(
                    world.service, world.g1, cid, "x", chunks(b"a")
                )
            assert caught.value.code == code

    async def test_only_the_attachments_folder_can_be_written(self, world):
        alice = world.engine.get_creature("alice").creature_id
        for path in ("src/new.py", str(world.other / "new.txt")):
            with pytest.raises(WorkspaceFileError):
                await world.service.node_stream(
                    "creatures.write_attachment",
                    {"creature_id": alice, "path": path},
                    creature=alice,
                )
        assert not (world.root / "src/new.py").exists()

    async def test_a_limited_account_attaches_only_in_its_folders(self, world):
        here = OpenFolders((str(world.root / "src"),))
        caller = CommandAuthority("user:1", False, {"_host": here, WORKER: here})
        with acting_as(lambda: caller, Limits(here.scope)):
            with pytest.raises(WorkspaceFileError) as caught:
                await scoped.save_attachment(
                    world.service, world.g1, "alice", "x", chunks(b"a")
                )
        assert caught.value.code == "denied"
        assert not (world.root / "attachments").exists()
