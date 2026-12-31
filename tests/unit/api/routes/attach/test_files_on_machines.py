"""The file routes do the same for this server and for a connected machine.

Each test asks once without ``node`` and once for a worker over a link.
"""

import asyncio
import errno
import os
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.answers.errors import kt_error_handler
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.routes.attach import files as routes
from kohakuterrarium.errors import KTError
from kohakuterrarium.laboratory.delivery import pace
from kohakuterrarium.studio.attach.workspace import source as source_mod
from kohakuterrarium.studio.attach.workspace import machine, scoped
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import acting_as
from kohakuterrarium.terrarium.service.node import registry
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from kohakuterrarium.utils.limits import Limits
from tests.helpers.machines.node_link import WORKER, node_under_test

PLACES = ("here", "worker")


@pytest.fixture
def folders(tmp_path, monkeypatch):
    # First: what an earlier test left running writes to the folder of now.
    for name in ("work", "other", "config"):
        (tmp_path / name).mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    (tmp_path / "config" / "keys.json").write_text("SECRET", encoding="utf-8")
    monkeypatch.setattr(source_mod, "_HEAD_BYTES", 1000)
    monkeypatch.setattr(pace, "PIECE_BYTES", 1000)
    monkeypatch.setattr(pace, "_FEWEST_ON_THE_WAY", 3000)
    monkeypatch.setattr(pace, "_MOST_ON_THE_WAY", 3000)
    return SimpleNamespace(
        work=tmp_path / "work", other=tmp_path / "other", config=tmp_path / "config"
    )


class _Files:
    """The routes under ``/files``, asked for the files of one place."""

    def __init__(self, client, node, linked):
        self.client = client
        self.linked = linked
        self._node = {} if node == "_host" else {"node": node}

    async def get(self, what, **params):
        return await self.client.get(f"/files/{what}", params=params | self._node)

    async def post(self, what, **body):
        return await self.client.post(f"/files/{what}", params=self._node, json=body)

    async def upload(self, path, content, **params):
        return await self.client.post(
            "/files/upload",
            params={"path": str(path), **params, **self._node},
            content=content,
        )


class _OnlyWorkers:
    def __init__(self, service):
        self.list_creatures = service.list_creatures
        self.node_call = service.node_call
        self.node_stream = service.node_stream

    def connected_nodes(self):
        return [WORKER]


def _app(service, paths) -> FastAPI:
    app = FastAPI()
    app.include_router(routes.router, prefix="/files")
    app.add_exception_handler(KTError, kt_error_handler)
    app.dependency_overrides[get_service_factory] = lambda: lambda: service
    app.dependency_overrides[get_host_paths] = lambda: paths
    return app


@pytest.fixture
def caller():
    return HostPaths(everything=True)


@pytest.fixture(params=PLACES)
async def files(request, folders, caller):
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    agent = engine.get_creature("alice").agent
    agent.executor = SimpleNamespace(_working_dir=str(folders.work))
    way = "local" if request.param == "here" else "linked"
    async with node_under_test(engine, way) as linked:
        service = linked.service
        if way == "linked":
            # A server that runs no creatures itself, as with connected machines.
            service = _OnlyWorkers(service)
        transport = httpx.ASGITransport(app=_app(service, caller))
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as http:
            yield _Files(http, linked.node, linked)


async def test_every_action(files, folders):
    note, moved = folders.work / "a" / "note.txt", folders.work / "b.txt"
    for what, body in (
        ("mkdir", {"path": str(folders.work / "a")}),
        ("write", {"path": str(note), "content": "hello"}),
    ):
        answer = await files.post(what, **body)
        assert answer.status_code == 200, answer.text
    read = (await files.get("read", path=str(note))).json()
    assert (read["content"], read["language"]) == ("hello", "plaintext")
    tree = (await files.get("tree", root=str(folders.work))).json()
    assert [child["name"] for child in tree["children"]] == ["a"]
    listed = (await files.get("browse", path=str(folders.work))).json()
    assert [one["name"] for one in listed["directories"]] == ["a"]
    assert listed["parent"] == str(folders.work.parent)
    assert (await files.get("browse")).json()["roots"]

    renamed = await files.post("rename", old_path=str(note), new_path=str(moved))
    assert renamed.json() == {"success": True} and moved.read_text() == "hello"
    assert (await files.post("delete", path=str(note.parent))).status_code == 200
    assert [p.name for p in folders.work.iterdir()] == ["b.txt"]
    space = (await files.get("space", path=str(folders.work / "new"))).json()
    assert space["free"] > 0


async def test_errors_read_the_same(files, folders):
    (folders.work / "bin").write_bytes(b"\0\xff")
    (folders.work / "a").write_text("a")
    gone = str(folders.work / "gone")
    for answer, status, code in (
        (await files.get("read", path=gone), 404, "missing"),
        (await files.get("raw", path=gone), 404, "missing"),
        (await files.get("read", path=str(folders.work / "bin")), 415, "binary"),
        (await files.get("tree", root=str(folders.work / "a")), 400, "not_a_folder"),
        (await files.post("mkdir", path=str(folders.work)), 409, "exists"),
        (await files.post("delete", path=gone), 404, "missing"),
        (await files.upload(folders.work / "a", b"x"), 409, "exists"),
    ):
        assert (answer.status_code, answer.json().get("code")) == (status, code)


@pytest.mark.parametrize("size", [0, 1, 1000, 12_345])
async def test_bytes_of_any_length_go_up_and_down(files, folders, size):
    data = os.urandom(size)

    async def body():
        # Pieces of the network do not line up with the parts of a link.
        for start in range(0, size, 777):
            yield data[start : start + 777]

    target = folders.work / "new" / "a.bin"
    sent = await files.upload(target, body())
    assert sent.json() == {"success": True, "size": size}
    assert target.read_bytes() == data
    assert [p.name for p in target.parent.iterdir()] == ["a.bin"]
    raw = await files.get("raw", path=str(target))
    assert raw.content == data
    assert raw.headers["content-length"] == str(size)
    again = await files.upload(target, b"x", replace="true")
    assert again.json()["size"] == 1 and target.read_bytes() == b"x"


class _FillsUp:
    """A file on a disk that has room for two more writes."""

    def __init__(self, handle):
        self._handle = handle
        self._room = 2

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self._handle.close()

    def write(self, data):
        if not self._room:
            raise OSError(errno.ENOSPC, "No space left on device")
        self._room -= 1
        return self._handle.write(data)


async def test_a_full_disk_ends_the_upload(files, folders, monkeypatch):
    """The disk fills up while the client still sends."""
    really_open = Path.open

    def open_(self, *args, **kwargs):
        handle = really_open(self, *args, **kwargs)
        return _FillsUp(handle) if self.suffix == ".upload" else handle

    monkeypatch.setattr(Path, "open", open_)
    asked = []

    async def body():
        for _ in range(50):
            asked.append(1)
            yield bytes(1000)

    answer = await files.upload(folders.work / "big", body())
    assert (answer.status_code, answer.json()["code"]) == (507, "no_space")
    assert list(folders.work.iterdir()) == []
    assert len(asked) < 12, "the rest of the file is not sent for nothing"


async def test_a_client_that_leaves_leaves_no_file(files, folders):
    async def body():
        yield bytes(2500)
        raise RuntimeError("the browser was closed")

    with pytest.raises(RuntimeError):
        await files.upload(folders.work / "half", body())
    for _ in range(1500):
        if not list(folders.work.iterdir()):
            break
        await asyncio.sleep(0.02)
    assert list(folders.work.iterdir()) == []


async def test_a_file_of_the_conversation_is_read_where_the_creature_runs(
    files, folders, monkeypatch
):
    (folders.work / "page.html").write_text("<b>hi</b>", encoding="utf-8")
    (folders.other / "x.txt").write_text("x", encoding="utf-8")
    at = {"session": files.linked.engine.get_creature("alice").graph_id}
    at["creature"] = "alice"
    client = files.client
    read = await client.get("/files/read", params={"path": "page.html", **at})
    assert read.json()["content"] == "<b>hi</b>"
    raw = await client.get("/files/raw", params={"path": "page.html", **at})
    assert raw.text == "<b>hi</b>"
    assert raw.headers["etag"] == f'"{read.json()["tag"]}"', "one state of one file"
    assert raw.headers["content-type"].startswith("text/plain")
    outside = {"path": str(folders.other / "x.txt"), **at}
    for what in ("read", "raw"):
        answer = await client.get(f"/files/{what}", params=outside)
        assert answer.is_success and "x" in answer.text
        stranger = {"path": "page.html", **at, "creature": "bob"}
        answer = await client.get(f"/files/{what}", params=stranger)
        assert (answer.status_code, answer.json()["code"]) == (404, "not_running")

    # What a page loads stays within its folder, "" being the one the creature works in.
    whole = {"path": str(folders.work / "page.html"), **files._node}
    for asked, folder, status in (
        ({"path": "page.html", **at}, "", 200),
        ({"path": "page.html", **at}, "site/", 403),
        (outside, "", 403),
        (whole, str(folders.work), 200),
        (whole, str(folders.other), 403),
    ):
        answer = await client.get("/files/raw", params={**asked, "within": folder})
        assert answer.status_code == status, (asked, folder)

    monkeypatch.setattr(scoped, "MAX_SHOWN_BYTES", 3)
    shown = {"path": "page.html", **at}
    answer = await client.get("/files/raw", params=shown)
    assert answer.json()["code"] == "too_large"
    answer = await client.get("/files/raw", params={**shown, "download": "true"})
    assert answer.text == "<b>hi</b>"


@pytest.mark.parametrize("caller", [HostPaths(1)])
async def test_only_an_operator_reaches_the_own_files_of_a_machine(files, folders):
    secret = folders.config / "keys.json"
    answers = [
        await files.get("read", path=str(secret)),
        await files.get("raw", path=str(secret)),
        await files.get("tree", root=str(folders.config)),
        await files.post("write", path=str(secret), content="x"),
        await files.post("delete", path=str(folders.config.parent)),
        await files.post("rename", old_path=str(secret), new_path=str(folders.work)),
        await files.upload(folders.config / "new", b"x"),
    ]
    assert [answer.status_code for answer in answers] == [403] * len(answers)
    assert secret.read_text() == "SECRET"
    above = (await files.get("tree", root=str(folders.config.parent))).json()
    assert [child["name"] for child in above["children"]] == ["other", "work"]
    allowed = await files.post("write", path=str(folders.other / "y"), content="y")
    assert allowed.status_code == 200, "every other folder is open to the account"


@pytest.mark.parametrize("files", ["worker"], indirect=True)
async def test_a_limited_account_works_in_its_folders_there(files, folders):
    authority = CommandAuthority(
        "user:1", False, {WORKER: OpenFolders((str(folders.work),))}
    )
    with acting_as(lambda: authority, Limits(OpenFolders().scope)):
        mine = await files.upload(folders.work / "a.txt", b"mine")
        assert mine.status_code == 200, mine.text
        raw = await files.get("raw", path=str(folders.work / "a.txt"))
        assert raw.content == b"mine"
        for path in ({}, {"path": str(folders.work)}):
            listed = (await files.get("browse", **path)).json()
            assert [one["path"] for one in listed["roots"]] == [str(folders.work)]
            assert listed["parent"] is None
        for answer in (
            await files.get("browse", path=str(folders.other)),
            await files.get("tree", root=str(folders.other)),
            await files.get("space", path=str(folders.other)),
            await files.upload(folders.other / "b", b"x"),
            await files.post("mkdir", path=str(folders.other / "c")),
            await files.post("delete", path=str(folders.work)),
        ):
            assert (answer.status_code, answer.json()["code"]) == (403, "denied")
    assert list(folders.other.iterdir()) == []


async def test_a_file_an_outside_agent_names_is_read_with_the_viewers_rights(
    files, folders
):
    (folders.work / "report.md").write_text("done", encoding="utf-8")
    (folders.other / "secret.md").write_text("told", encoding="utf-8")
    alice = files.linked.engine.get_creature("alice")
    alice.build_pwd = str(folders.work)
    seat = await files.linked.service.seat_guest(
        alice.creature_id, guest_id="guest_1", name="claude"
    )
    at = {"session": seat["graph_id"], "creature": seat["name"]}

    async def look(path):
        params = {"path": path, **at}
        return await files.client.get("/files/read", params=params)

    assert (await look("report.md")).json()["content"] == "done"
    elsewhere = await look(str(folders.other / "secret.md"))
    assert elsewhere.json()["content"] == "told"
    if files.linked.node == WORKER:
        authority = CommandAuthority(
            "user:1", False, {WORKER: OpenFolders((str(folders.other),))}
        )
        with acting_as(lambda: authority, Limits(OpenFolders().scope)):
            assert (await look("report.md")).status_code == 403


async def test_an_attachment_is_saved_where_the_creature_runs(files, folders):
    graph = files.linked.engine.get_creature("alice").graph_id
    at = {"session": graph, "creature": "alice"}
    folder = folders.work / "attachments"

    async def attach(name, content, **where):
        # As the composer asks: it does not name a machine.
        return await files.client.post(
            "/files/upload",
            params={"path": name, **at, **where},
            content=content,
        )

    big = os.urandom(12_345)
    for name, saved in (("log.txt", "log.txt"), ("../log.txt", "log-2.txt")):
        answer = await attach(name, big)
        assert answer.status_code == 200, answer.text
        assert answer.json()["size"] == len(big)
        assert Path(answer.json()["path"]) == folder / saved
        assert (folder / saved).read_bytes() == big
    assert (await attach("x", b"x", creature="bob")).json()["code"] == "not_running"
    assert len(list(folder.iterdir())) == 2


@pytest.mark.parametrize("files", ["worker"], indirect=True)
async def test_an_attachment_keeps_to_the_folders_of_the_account(files, folders):
    graph = files.linked.engine.get_creature("alice").graph_id
    at = {"path": "a.txt", "session": graph, "creature": "alice"}
    for open_folder, status in ((folders.other, 403), (folders.work, 200)):
        authority = CommandAuthority(
            "user:1", False, {WORKER: OpenFolders((str(open_folder),))}
        )
        with acting_as(lambda: authority, Limits(OpenFolders().scope)):
            answer = await files.client.post("/files/upload", params=at, content=b"a")
        assert answer.status_code == status, answer.text
        assert (folders.work / "attachments" / "a.txt").exists() == (status == 200)


@pytest.mark.parametrize("files", ["worker"], indirect=True)
async def test_a_machine_that_is_too_old_says_what_to_do(files, folders, monkeypatch):
    for known in (registry._operations, registry._streams):
        for name in [name for name in known if name.startswith("files.")]:
            monkeypatch.delitem(known, name)
    for answer in (
        await files.get("tree", root=str(folders.work)),
        await files.get("browse"),
        await files.upload(folders.work / "a", b"x"),
    ):
        assert (answer.status_code, answer.json()["code"]) == (409, "remote")
        assert "on machine 'w1' is too old" in answer.json()["detail"]


@pytest.mark.parametrize("files", ["worker"], indirect=True)
async def test_a_file_that_changes_on_the_way_is_not_mixed(files, folders):
    target = folders.work / "log"
    target.write_bytes(b"a" * 2500)
    source = await machine.NodeFiles(
        files.linked.service, WORKER, private_closed=False
    ).open(str(target))
    parts = source.read(0, source.size)
    assert await anext(parts) == b"a" * 1000
    target.write_bytes(b"b" * 2500)
    os.utime(target, ns=(1, 1))
    with pytest.raises(KTError, match="changed"):
        await anext(parts)
    # A smaller file ends with an error too, never as a shorter one.
    parts = source.read(1200, source.size)
    target.write_bytes(b"")
    with pytest.raises(KTError, match="changed"):
        await anext(parts)


@pytest.mark.parametrize(
    "wanted, start, end",
    [
        ("bytes=0-", 0, 5000),
        ("bytes=0-0", 0, 1),
        ("bytes=900-3100", 900, 3101),
        ("bytes=4999-", 4999, 5000),
        ("bytes=2000-9999", 2000, 5000),
        ("bytes=-10", 4990, 5000),
        ("bytes=-9999", 0, 5000),
    ],
)
async def test_a_part_of_a_file_is_sent(files, folders, wanted, start, end):
    data = os.urandom(5000)
    target = folders.work / "film.mp4"
    target.write_bytes(data)
    params = {"path": str(target), **files._node}
    answer = await files.client.get(
        "/files/raw", params=params, headers={"Range": wanted}
    )
    assert answer.status_code == 206
    assert answer.headers["content-range"] == f"bytes {start}-{end - 1}/5000"
    assert answer.headers["content-length"] == str(end - start)
    assert answer.headers["content-type"] == "video/mp4"
    assert answer.content == data[start:end]


async def test_a_download_goes_on_only_with_the_same_file(files, folders):
    target = folders.work / "big.zip"
    target.write_bytes(b"a" * 4000)
    params = {"path": str(target), **files._node}

    async def ask(**headers):
        headers = {name.replace("_", "-"): value for name, value in headers.items()}
        return await files.client.get("/files/raw", params=params, headers=headers)

    whole = await ask()
    assert whole.headers["accept-ranges"] == "bytes"
    tag, changed = whole.headers["etag"], whole.headers["last-modified"]
    assert tag == f'"{(await files.get("read", path=str(target))).json()["tag"]}"'
    for known in (tag, changed):
        rest = await ask(Range="bytes=3000-", If_Range=known)
        assert (rest.status_code, rest.content) == (206, b"a" * 1000)
    past = await ask(Range="bytes=4000-")
    assert past.status_code == 416
    assert past.headers["content-range"] == "bytes */4000"

    target.write_bytes(b"b" * 4100)
    os.utime(target, (1, 1))
    for known in (tag, changed):
        anew = await ask(Range="bytes=3000-", If_Range=known)
        assert (anew.status_code, anew.content) == (200, b"b" * 4100)


@pytest.mark.parametrize("files", ["worker"], indirect=True)
async def test_nothing_is_read_far_ahead_of_who_takes_it(files, folders, monkeypatch):
    target = folders.work / "big"
    target.write_bytes(os.urandom(100_000))
    asked, call = [], files.linked.service.node_call

    async def counted(name, args, **where):
        asked.append(args["offset"])
        return await call(name, args, **where)

    monkeypatch.setattr(files.linked.service, "node_call", counted)
    source = await machine.NodeFiles(
        files.linked.service, WORKER, private_closed=False
    ).open(str(target))
    parts = source.read(0, source.size)
    await anext(parts)
    assert asked == [0]
    await anext(parts)
    for _ in range(100):
        await asyncio.sleep(0)
    assert len(asked) <= 5
    await parts.aclose()
    seen = len(asked)
    await asyncio.sleep(0.05)
    assert len(asked) == seen
    # What was on the way when the reader left does not keep the line busy.
    line = machine.pace_from(files.linked.service, WORKER)
    assert line._on_the_way == 0
