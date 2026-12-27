"""What the file service of a machine refuses, and two who change the same files."""

import asyncio
import threading
from types import SimpleNamespace

import pytest

from kohakuterrarium.laboratory.file_limits import MAX_ONESHOT_BYTES
from kohakuterrarium.machines.answers.file_scopes import resolve_in_scope
from kohakuterrarium.machines.answers.terrarium import file_mutations
from kohakuterrarium.machines.answers.terrarium import files as mod
from kohakuterrarium.session.store import SessionStore
from tests.helpers.system.links import link_folder
from tests.unit.machines.files.file_mutation_enrollment_helpers import (
    assert_idle,
    b64,
    make_files_adapter,
    msg,
    sha,
)

SCOPE = "recipe://r"


@pytest.fixture
def adapter(monkeypatch, tmp_path):
    return make_files_adapter(monkeypatch, tmp_path)


async def _ask(adapter, type_, **body):
    return await adapter._dispatch(msg(type_, body))


def _bundle(entry):
    return ("push_bundle", {"scope": SCOPE, "files": {"a.txt": entry}})


@pytest.mark.parametrize(
    "type_, body, kind",
    [
        ("read", {"scope": "noslash"}, "invalid"),
        ("read", {"path": "x"}, "not_found"),
        ("read", {"scope": SCOPE, "path": "nope.txt"}, "not_found"),
        ("read", {"scope": SCOPE, "path": "sub"}, "invalid"),
        ("read", {"scope": SCOPE, "path": "big.bin"}, "invalid"),
        ("write", {"path": "f.txt", "bytes_b64": "@@@"}, "invalid"),
        ("write", {"path": "f.txt", "bytes_b64": 42}, "invalid"),
        (
            "write",
            {"path": "f.txt", "bytes_b64": b64(b"x" * (MAX_ONESHOT_BYTES + 1))},
            "invalid",
        ),
        (
            "write",
            {"path": "sub/f.txt", "bytes_b64": b64(b"new"), "expect_hash": "bogus"},
            "invalid",
        ),
        ("write_begin", {"path": "f.bin", "total_size": "8"}, "invalid"),
        ("push_bundle", {"files": []}, "invalid"),
        (*_bundle([1, 2, 3]), "invalid"),
        (*_bundle([1, "aGk="]), "invalid"),
        (*_bundle(["h", 1]), "invalid"),
        (*_bundle(["h", "@@@"]), "invalid"),
    ],
)
async def test_what_is_not_right_is_refused_and_changes_no_file(
    adapter, type_, body, kind
):
    root = resolve_in_scope(SCOPE, "", adapter._engine)
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "f.txt").write_bytes(b"old")
    (root / "big.bin").write_bytes(b"x" * (MAX_ONESHOT_BYTES + 1))
    if type_ != "read":
        body = {"scope": SCOPE, **body}
    out = await _ask(adapter, type_, **body)
    assert out["error"]["kind"] == kind, out
    assert {path.name for path in root.rglob("*")} == {"sub", "f.txt", "big.bin"}
    assert (root / "sub" / "f.txt").read_bytes() == b"old"


async def test_a_folder_of_a_scope_can_go_but_not_the_scope(adapter):
    root = resolve_in_scope(SCOPE, "", adapter._engine)
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "f.txt").write_bytes(b"x")
    for named in ({}, {"path": "."}):
        out = await _ask(adapter, "delete", scope=SCOPE, **named)
        assert out["error"]["kind"] == "invalid"
    assert (root / "sub" / "f.txt").exists()
    assert await _ask(adapter, "delete", scope=SCOPE, path="sub") == {}
    assert root.is_dir() and not (root / "sub").exists()


async def test_a_link_goes_and_not_what_it_leads_to(adapter):
    root = resolve_in_scope(SCOPE, "", adapter._engine)
    (root / "runs" / "5").mkdir(parents=True)
    link_folder(root / "latest", root / "runs" / "5")
    assert await _ask(adapter, "delete", scope=SCOPE, path="latest") == {}
    assert not (root / "latest").exists() and (root / "runs" / "5").is_dir()


@pytest.fixture
def session_file(tmp_path):
    path = tmp_path / "kt-config" / "resume" / "live.kohakutr"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"active")
    return path


LIVE = {"scope": "config://", "path": "resume/live.kohakutr"}
NEW = {"bytes_b64": b64(b"new"), "total_size": 3, "sha256": sha(b"new")}


class TestSessionThatRuns:
    """A file that a session of this machine works on is changed by nobody else."""

    @pytest.mark.parametrize(
        "type_, path",
        [
            ("write", LIVE["path"]),
            ("write_begin", LIVE["path"]),
            ("delete", LIVE["path"]),
            ("delete", "resume"),
        ],
    )
    async def test_it_is_neither_written_nor_deleted(
        self, adapter, session_file, type_, path
    ):
        session_file.unlink()
        store = SessionStore(session_file, writer_lock=True)
        store.init_meta("sid", "agent", "/p", "/w", ["alice"])
        adapter._engine._session_stores["sid"] = store
        try:
            out = await _ask(adapter, type_, **{**LIVE, **NEW, "path": path})
            assert out["error"]["kind"] == "invalid"
            assert "active session store" in out["error"]["message"]
            assert store.meta["session_id"] == "sid"
            # A file beside it is free.
            beside = {**LIVE, **NEW, "path": "resume/notes.txt"}
            assert (await _ask(adapter, "write", **beside))["written"] == 3
        finally:
            store.close()
        assert_idle(session_file)

    @pytest.mark.parametrize(
        ("type_", "waits"),
        [
            ("write", True),
            ("write_commit", True),
            ("write_commit", False),
            ("delete", True),
        ],
    )
    async def test_one_that_starts_while_a_change_waits_is_kept(
        self, adapter, monkeypatch, session_file, type_, waits
    ):
        body = {**LIVE, **NEW}
        if type_ == "write_commit":
            begin = await _ask(adapter, "write_begin", **body)
            body = {"transfer_id": begin["transfer_id"]}
            sent = await _ask(adapter, "write_chunk", **body, **NEW, seq=0)
            assert sent == {"received": 3}
        acquire = file_mutations.acquire_family

        def starts():
            live = SimpleNamespace(path=session_file)
            adapter._engine._session_stores["sid"] = live

        def starts_meanwhile(paths, label):
            lease = acquire(paths, label)
            starts()
            return lease

        if waits:
            monkeypatch.setattr(file_mutations, "acquire_family", starts_meanwhile)
        else:
            starts()
        out = await _ask(adapter, type_, **body)
        assert out["error"]["kind"] == "invalid"
        assert "active session store" in out["error"]["message"]
        assert [path.name for path in session_file.parent.iterdir()] == [
            "live.kohakutr"
        ]
        assert session_file.read_bytes() == b"active"
        assert_idle(session_file)


class TestSameBundleTwice:
    FILES = {name: [sha(b"same"), b64(b"same")] for name in ("a.txt", "b.txt")}
    PUSH = msg("push_bundle", {"scope": "recipe://twice", "files": FILES})

    async def test_the_second_waits_and_has_nothing_to_do(self, adapter, monkeypatch):
        begun, go_on = threading.Event(), threading.Event()
        replaced = []
        real = mod.replace_enrolled

        def held(src, dst):
            replaced.append(dst.name)
            begun.set()
            assert go_on.wait(20)
            real(src, dst)

        monkeypatch.setattr(mod, "replace_enrolled", held)
        first = asyncio.create_task(adapter._dispatch(self.PUSH))
        assert await asyncio.to_thread(begun.wait, 20)
        second = asyncio.create_task(adapter._dispatch(self.PUSH))
        # The second has looked at the folder by now if nothing held it back.
        await asyncio.wait({second}, timeout=0.3)
        go_on.set()
        assert await first == {"deployed": ["a.txt", "b.txt"], "conflicts": []}
        assert await second == {"deployed": [], "conflicts": []}
        assert replaced == ["a.txt", "b.txt"]

    async def test_a_file_another_process_put_there_is_done(self, adapter, monkeypatch):
        def taken(_src, dst):
            dst.write_bytes(b"same" if dst.name == "a.txt" else b"other")
            raise PermissionError(f"{dst.name} is in use")

        monkeypatch.setattr(mod, "replace_enrolled", taken)
        out = await adapter._dispatch(self.PUSH)
        assert (out["deployed"], out["remaining"]) == ([], ["b.txt"])
        assert "b.txt is in use" in out["error"]
