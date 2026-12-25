"""Files that a creature names: from its working directory on, and its session's artifacts."""

import os
import subprocess
import sys
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.laboratory.delivery import pace
from kohakuterrarium.studio.attach.workspace import scoped
from kohakuterrarium.studio.node.files import conversation
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import acting_as
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from kohakuterrarium.utils.limits import Limits
from tests.helpers.machines.node_link import WORKER, node_under_test
from tests.helpers.system.type_registry import written_types  # noqa: F401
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
            way=request.param,
            root=root,
            other=other,
            g1=engine.get_creature("alice").graph_id,
            g2=engine.get_creature("bob").graph_id,
        )


async def read_raw(service, *where, limit=scoped.MAX_SHOWN_BYTES, **rule):
    source = await scoped.open_file(service, *where, limit=limit, **rule)
    if source.path is not None:
        return source.path.read_bytes(), source.media_type
    return (
        b"".join([part async for part in source.read(0, source.size)]),
        source.media_type,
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
        read = read_raw
        data, mime = await read(world.service, world.g1, "alice", "pic.png")
        assert (data[:4], mime) == (b"\x89PNG", "image/png")
        assert (await read(world.service, world.g1, "alice", "page.html"))[
            1
        ] == "text/plain"

    async def test_html_is_text_whatever_the_registry_says(
        self, tmp_path, written_types  # noqa: F811
    ):
        (tmp_path / "page.html").write_text("<p>hi</p>", encoding="utf-8")
        agent = SimpleNamespace(
            executor=SimpleNamespace(_working_dir=str(tmp_path)), session_store=None
        )
        creature = SimpleNamespace(agent=agent)
        _, kind = conversation.find(creature, "page.html", None, lambda path: None)
        assert kind == "text/plain"

    async def test_a_limited_account_reads_only_its_folders(self, world):
        here = OpenFolders((str(world.root / "src"),))
        caller = CommandAuthority("user:1", False, {"_host": here, WORKER: here})
        with acting_as(lambda: caller, Limits(here.scope)):
            got = await scoped.read_file(world.service, world.g1, "alice", "src/a b.py")
            assert got["content"].splitlines() == ["x = 1"]
            assert await code_of(world, "page.html") == "denied"
            assert await code_of(world, "page.html", read=read_raw) == ("denied")
            for elsewhere in ("../work-secrets/key.txt", str(world.other / "key.txt")):
                assert await code_of(world, elsewhere) == "denied"
            url = "/api/sessions/g1/artifacts/img/x%20y.png"
            assert (await scoped.read_file(world.service, world.g1, "alice", url))[
                "content"
            ] == "mine"

    async def test_the_own_data_of_kt_is_closed_but_for_an_operator(
        self, world, monkeypatch
    ):
        data = world.root / "kt"
        (data / "users/1").mkdir(parents=True)
        (data / "keys.json").write_text("SECRET", encoding="utf-8")
        (data / "users/1/mine.txt").write_text("mine", encoding="utf-8")
        monkeypatch.setenv("KT_CONFIG_DIR", str(data))
        for read in (scoped.read_file, read_raw):
            for name in ("kt/keys.json", "src/../kt/keys.json", "kt/none.json"):
                assert await code_of(world, name, read=read) == "denied"
        where = (world.service, world.g1, "alice")
        got = await scoped.read_file(*where, "kt/keys.json", private_closed=False)
        assert got["content"] == "SECRET"
        assert await code_of(world, "kt/users/1/mine.txt") == "denied"
        here = {"own": [str(data / "users/1")], "private": [str(world.root / "src")]}
        own, closed = (
            partial(scoped.read_file, *where, name, here=here)
            for name in ("kt/users/1/mine.txt", "src/a b.py")
        )
        if world.way == "local":
            assert (await own())["content"] == "mine"
            with pytest.raises(WorkspaceFileError):
                await closed()
        else:  # The places of the host say nothing about another machine.
            with pytest.raises(WorkspaceFileError):
                await own()
            assert (await closed())["content"].splitlines() == ["x = 1"]

    async def test_own_artifact_only(self, world):
        read = read_raw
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
            "//evil.example/share/x.png",
            "\\\\evil.example\\share\\x.png",
            "//?/C:/Windows/win.ini",
            "\\\\.\\PhysicalDrive0",
        ],
    )
    async def test_a_share_or_device(self, world, path):
        assert await code_of(world, path) == "outside"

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

    async def test_no_refusal_for_a_file_elsewhere(self, world):
        link = world.root / "link"
        if sys.platform == "win32":
            subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(world.other)],
                check=True,
                capture_output=True,
            )
        else:
            link.symlink_to(world.other, target_is_directory=True)
        for path in (
            "link/key.txt",
            "../work-secrets/key.txt",
            str(world.other / "key.txt"),
        ):
            got = await scoped.read_file(world.service, world.g1, "alice", path)
            assert got["content"] == "SECRET"
            data, _ = await read_raw(world.service, world.g1, "alice", path)
            assert data == b"SECRET"

    async def test_missing_folder_binary_and_too_large(self, world, monkeypatch):
        assert await code_of(world, "src/none.py") == "missing"
        assert await code_of(world, "src") == "directory"
        assert await code_of(world, "pic.png") == "binary"
        monkeypatch.setattr(conversation, "MAX_TEXT_BYTES", 3)
        assert await code_of(world, "src/a b.py") == "too_large"

    async def test_creature_must_belong_to_the_session(self, world):
        assert await code_of(world, "key.txt", "bob") == "not_running"
        assert await code_of(world, "key.txt", "ghost") == "not_running"
        assert await code_of(world, "key.txt", "nowhere") == "missing"

    async def test_an_id_of_an_earlier_run_counts_in_its_own_session_only(self, world):
        world.engine.get_creature("alice").former_ids = ("alice_0",)
        read = await scoped.read_file(world.service, world.g1, "alice_0", "src/a b.py")
        assert read["content"].strip() == "x = 1"
        assert await code_of(world, "src/a b.py", "alice_0", world.g2) == "not_running"

    async def test_only_a_download_may_be_larger_than_what_is_shown(self, world):
        where = (world.service, world.g1, "alice", "page.html")
        with pytest.raises(WorkspaceFileError) as caught:
            await read_raw(*where, limit=17)
        assert caught.value.code == "too_large"
        for limit in (18, None):
            got = await read_raw(*where, limit=limit)
            assert got == (b"<script>1</script>", "text/plain")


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
    service = LocalTerrariumService(engine)
    rename_creature(engine, sam, "max")
    rename_creature(engine, rex, "sam")
    for shown, owner in (("sam", "rex"), ("max", "sam")):
        got = await scoped.read_file(service, sam.graph_id, shown, "who.txt")
        assert got["content"] == owner
        raw = await read_raw(service, sam.graph_id, shown, "who.txt")
        assert raw[0] == owner.encode()


async def chunks(*parts):
    for part in parts:
        yield part


@pytest.mark.asyncio
class TestAttachments:
    async def test_a_file_lands_in_the_attachments_folder_and_replaces_nothing(
        self, world
    ):
        async def save(name):
            return await scoped.save_new_file(
                world.service,
                world.g1,
                "alice",
                name,
                chunks(b"ab", b"cd"),
                folder="attachments",
            )

        folder = world.root / "attachments"
        first, second = await save("log.txt"), await save("log.txt")
        assert Path(first["path"]) == folder / "log.txt"
        assert Path(second["path"]) == folder / "log-2.txt"
        assert (folder / "log-2.txt").read_bytes() == b"abcd" and first["size"] == 4
        for name in ("../../x.txt", "C:\\a\\x.txt", "..", "", "a:b.txt", "."):
            saved = Path((await save(name))["path"])
            assert saved.parent == folder and saved.read_bytes() == b"abcd", name

    async def test_a_folder_of_the_working_directory_can_be_named(self, world):
        async def save(folder):
            saved = await scoped.save_new_file(
                world.service, world.g1, "alice", "a.md", chunks(b"x"), folder=folder
            )
            return Path(saved["path"]).relative_to(world.root).as_posix()

        assert [await save("."), await save("."), await save("")] == [
            "a.md",
            "a-2.md",
            "a-3.md",
        ]
        assert await save("out/pages") == "out/pages/a.md"
        for outside in ("..", "../elsewhere", str(world.root.parent)):
            with pytest.raises(WorkspaceFileError) as caught:
                await save(outside)
            assert caught.value.code == "outside", outside
        assert not (world.root.parent / "a.md").exists()

    async def test_a_large_file_arrives_whole_in_parts(self, world, monkeypatch):
        monkeypatch.setattr(pace, "PIECE_BYTES", 1000)
        data = os.urandom(50_123)
        saved = await scoped.save_new_file(
            world.service,
            world.g1,
            "alice",
            "big.bin",
            chunks(data[:7], data[7:]),
            folder="attachments",
        )
        assert Path(saved["path"]).read_bytes() == data

    async def test_an_upload_that_breaks_off_leaves_nothing(self, world, monkeypatch):
        monkeypatch.setattr(pace, "PIECE_BYTES", 2)
        folder = world.root / "attachments"

        def kept():
            return list(folder.iterdir()) if folder.exists() else []

        async def broken():
            yield b"half"
            await wait_until(kept)
            raise ConnectionResetError("the browser left")

        with pytest.raises(ConnectionResetError):
            await scoped.save_new_file(
                world.service,
                world.g1,
                "alice",
                "x.txt",
                broken(),
                folder="attachments",
            )
        await wait_until(lambda: not kept())

    async def test_a_refused_creature_keeps_nothing(self, world, monkeypatch):
        monkeypatch.setenv("KT_CONFIG_DIR", str(world.root))
        with pytest.raises(WorkspaceFileError) as caught:
            await scoped.save_new_file(
                world.service,
                world.g1,
                "alice",
                "x",
                chunks(b"a"),
                folder="attachments",
            )
        assert caught.value.code == "denied"
        assert not (world.root / "attachments").exists()
        for cid, code in (("nowhere", "missing"), ("nobody", "not_running")):
            with pytest.raises(WorkspaceFileError) as caught:
                await scoped.save_new_file(
                    world.service,
                    world.g1,
                    cid,
                    "x",
                    chunks(b"a"),
                    folder="attachments",
                )
            assert caught.value.code == code

    async def test_a_limited_account_attaches_only_in_its_folders(self, world):
        here = OpenFolders((str(world.root / "src"),))
        caller = CommandAuthority("user:1", False, {"_host": here, WORKER: here})
        with acting_as(lambda: caller, Limits(here.scope)):
            with pytest.raises(WorkspaceFileError) as caught:
                await scoped.save_new_file(
                    world.service,
                    world.g1,
                    "alice",
                    "x",
                    chunks(b"a"),
                    folder="attachments",
                )
        assert caught.value.code == "denied"
        assert not (world.root / "attachments").exists()
