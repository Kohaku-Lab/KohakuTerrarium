"""Unit tests for the chunked ``terrarium.files`` write_stream.

Covers both halves of the "pack system": the worker-side streaming
ops on :class:`TerrariumFilesAdapter` (``write_begin`` / ``write_chunk``
/ ``write_commit`` / ``write_abort``) and the host-side driver
:func:`kohakuterrarium.laboratory.file_transfer.stream_write_file`.
They are one feature — a chunk written by the driver is only meaningful
against the ops that reassemble it — so they are exercised together.
"""

import asyncio
import base64
import hashlib
import os

import pytest
from aiofiles.base import AiofilesContextManager
from aiofiles.threadpool.binary import AsyncBufferedReader

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory.file_limits import STREAM_CHUNK_BYTES
from kohakuterrarium.laboratory.file_transfer import (
    FileTransferSourceError,
    stream_write_file,
    stream_write_path,
)
from kohakuterrarium.machines.answers.terrarium.files import TerrariumFilesAdapter


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _msg(type_, body):
    return AppMessage(
        namespace=TerrariumFilesAdapter.NAMESPACE,
        type=type_,
        body=body,
        sender_node="ctrl",
        request_id=None,
        in_reply_to=None,
    )


class _FakeNode:
    def __init__(self):
        self.registered = {}
        self.unregistered = []

    def register_app_extension(self, ns, handler):
        self.registered[ns] = handler

    def unregister_app_extension(self, ns):
        self.unregistered.append(ns)
        self.registered.pop(ns, None)


class _FakeEngine:
    pass


def _reads(stream, source):
    """Whether an open stream is on the file ``source``."""
    return os.path.samestat(os.fstat(stream.fileno()), source.stat())


class _FakeSender:
    """A Lab ``request`` surface that routes straight into one adapter.

    Mirrors how a real ``HostEngine.request`` reaches a worker's
    ``terrarium.files`` handler — only without the wire — so the
    host-side driver and worker-side ops are tested against each
    other exactly as they run in production.
    """

    def __init__(self, adapter: TerrariumFilesAdapter):
        self._adapter = adapter
        self.calls: list[str] = []

    async def request(self, *, to_node, namespace, type, body, timeout):
        self.calls.append(type)
        return await self._adapter._dispatch(_msg(type, body))


@pytest.fixture
def adapter(monkeypatch, tmp_path):
    # ``recipe://`` resolves under KT_CONFIG_DIR — isolate it per test.
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt-config"))
    return TerrariumFilesAdapter(_FakeEngine(), _FakeNode())


# ── worker-side streaming ops ─────────────────────────────────────


class TestStreamWriteOps:

    async def test_chunk_out_of_order_aborts_transfer(self, adapter):
        begin = await adapter._dispatch(
            _msg(
                "write_begin",
                {"scope": "recipe://r2", "path": "f.bin", "total_size": 10},
            )
        )
        tid = begin["transfer_id"]
        # seq 1 before seq 0 — rejected, and the transfer is discarded.
        out = await adapter._dispatch(
            _msg(
                "write_chunk",
                {"transfer_id": tid, "seq": 1, "bytes_b64": _b64(b"xxxxx")},
            )
        )
        assert out["error"]["kind"] == "invalid"
        assert tid not in adapter._transfers
        # A follow-up chunk on the dead transfer is not_found, not a
        # silent corruption.
        out2 = await adapter._dispatch(
            _msg(
                "write_chunk",
                {"transfer_id": tid, "seq": 0, "bytes_b64": _b64(b"abc")},
            )
        )
        assert out2["error"]["kind"] == "not_found"

    @pytest.mark.parametrize(
        "data, declared, told",
        [
            (b"short", {"total_size": 100}, "incomplete"),
            (b"too-long", {"total_size": 4}, "overran"),
            (b"bytes", {"total_size": 5, "sha256": _sha(b"others")}, "sha256 mismatch"),
        ],
    )
    async def test_a_stream_that_is_not_what_was_declared_is_dropped(
        self, adapter, tmp_path, data, declared, told
    ):
        where = {"scope": "recipe://r3", "path": "f.bin", **declared}
        begin = await adapter._dispatch(_msg("write_begin", where))
        named = {"transfer_id": begin["transfer_id"]}
        piece = {**named, "seq": 0, "bytes_b64": _b64(data)}
        out = await adapter._dispatch(_msg("write_chunk", piece))
        if "error" not in out:
            out = await adapter._dispatch(_msg("write_commit", named))
        assert out["error"]["kind"] == "invalid" and told in out["error"]["message"]
        assert not list((tmp_path / "kt-config/recipes/r3").iterdir())

    async def test_detach_cleans_orphan_transfers(self, adapter):
        begin = await adapter._dispatch(
            _msg(
                "write_begin",
                {"scope": "recipe://r7", "path": "f.bin", "total_size": 9},
            )
        )
        staging = adapter._transfers[begin["transfer_id"]].staging
        assert staging.exists()
        adapter.detach()
        # A never-committed transfer leaves no staging file behind.
        assert not staging.exists()
        assert adapter._transfers == {}


# ── host-side driver ──────────────────────────────────────────────


class TestStreamWriteFile:
    @pytest.mark.parametrize("size", [0, 7, 2 * STREAM_CHUNK_BYTES + 19])
    async def test_path_transfer_reads_bounded_chunks_and_respects_worker_limit(
        self, adapter, tmp_path, monkeypatch, size
    ):
        payload = (bytes(range(256)) * (size // 256 + 1))[:size]
        source = tmp_path / "source.kohakutr"
        source.write_bytes(payload)
        reads, handles, sent = [], [], []
        read = AsyncBufferedReader.read
        dispatch = adapter._dispatch

        async def observe_read(stream, size=-1):
            if _reads(stream, source):
                reads.append(size)
                handles.append(stream)
            return await read(stream, size)

        async def lower_limit(msg):
            if msg.type == "write_chunk":
                sent.append(len(base64.b64decode(msg.body["bytes_b64"])))
            result = await dispatch(msg)
            if msg.type == "write_begin":
                result["chunk_size"] = 32768
            return result

        monkeypatch.setattr(AsyncBufferedReader, "read", observe_read)
        monkeypatch.setattr(adapter, "_dispatch", lower_limit)
        sender = _FakeSender(adapter)
        whole = {"written": size, "sha256": _sha(payload)}
        where = (sender, "worker-1", "recipe://path")
        assert await stream_write_file(*where, "bytes.bin", payload) == whole
        sent.clear()
        limit = {"chunk_size": 4 * STREAM_CHUNK_BYTES}
        assert (
            await stream_write_path(*where, "saved.kohakutr", source, **limit) == whole
        )
        folder = tmp_path / "kt-config/recipes/path"
        for name in ("bytes.bin", "saved.kohakutr"):
            assert (folder / name).read_bytes() == payload
        assert reads and all(0 < count <= STREAM_CHUNK_BYTES for count in reads)
        assert len({id(handle) for handle in handles}) == 1
        assert all(handle.closed for handle in handles)
        assert all(0 < count <= 32768 for count in sent)
        assert len(sent) == (size + 32767) // 32768
        assert adapter._transfers == {}

    @pytest.mark.parametrize("failure", ["cancel", "close_error"])
    async def test_source_close_failure_precedes_remote_commit(
        self, adapter, tmp_path, monkeypatch, failure
    ):
        source = tmp_path / "closing.bin"
        source.write_bytes(b"replacement")
        target = tmp_path / "kt-config/recipes/close/target.bin"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"original")
        sender = _FakeSender(adapter)
        entered = asyncio.Event()
        release = asyncio.Event()
        original_exit = AiofilesContextManager.__aexit__

        async def blocked_exit(manager, *args):
            if manager._obj is None or not _reads(manager._obj, source):
                return await original_exit(manager, *args)
            entered.set()
            try:
                await release.wait()
            finally:
                await original_exit(manager, *args)
            if failure == "close_error":
                raise OSError("source close failed")

        monkeypatch.setattr(AiofilesContextManager, "__aexit__", blocked_exit)
        task = asyncio.create_task(
            stream_write_path(
                sender, "worker-1", "recipe://close", "target.bin", source
            )
        )
        await entered.wait()
        if failure == "cancel":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            release.set()
            with pytest.raises(FileTransferSourceError, match="source close failed"):
                await task
        assert "write_commit" not in sender.calls
        assert sender.calls[-1] == "write_abort"
        assert target.read_bytes() == b"original"
        assert adapter._transfers == {}
        assert not list(target.parent.glob(".staging-stream-*"))
        source.unlink()

    @pytest.mark.parametrize("mutation", ["same_size", "truncate", "grow"])
    async def test_changed_source_aborts_without_replacing_target(
        self, adapter, tmp_path, monkeypatch, mutation
    ):
        source = tmp_path / "changing.bin"
        source.write_bytes(b"before" * 1024)
        target = tmp_path / "kt-config/recipes/change/target.bin"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"keep original target")
        dispatch = adapter._dispatch

        async def mutate(msg):
            result = await dispatch(msg)
            if msg.type == "write_begin":
                if mutation == "grow":
                    with source.open("ab") as file:
                        file.write(b"new suffix")
                else:
                    source.write_bytes(
                        b"after!" * (1024 if mutation == "same_size" else 2)
                    )
            return result

        monkeypatch.setattr(adapter, "_dispatch", mutate)
        sender = _FakeSender(adapter)
        with pytest.raises(RuntimeError, match="changed during transfer|overran"):
            await stream_write_path(
                sender, "worker-1", "recipe://change", "target.bin", source
            )
        assert sender.calls[-1] == "write_abort"
        assert "write_commit" not in sender.calls
        assert target.read_bytes() == b"keep original target"
        assert not list(target.parent.glob(".staging-stream-*"))
        assert adapter._transfers == {}

    @pytest.mark.parametrize("from_path", [False, True])
    @pytest.mark.parametrize("phase", ["write_chunk", "write_commit"])
    async def test_cancellation_discards_known_staging_and_preserves_target(
        self, adapter, tmp_path, monkeypatch, from_path, phase
    ):
        source = tmp_path / "cancel.bin"
        source.write_bytes(b"new content")
        target = tmp_path / "kt-config/recipes/cancel/target.bin"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"keep")
        dispatch = adapter._dispatch

        async def cancel(msg):
            if msg.type == phase:
                raise asyncio.CancelledError("transfer cancelled")
            return await dispatch(msg)

        monkeypatch.setattr(adapter, "_dispatch", cancel)
        sender = _FakeSender(adapter)
        write = stream_write_path if from_path else stream_write_file
        with pytest.raises(asyncio.CancelledError, match="transfer cancelled"):
            await write(
                sender,
                "worker-1",
                "recipe://cancel",
                "target.bin",
                source if from_path else b"new content",
            )
        assert sender.calls[-1] == "write_abort"
        assert adapter._transfers == {}
        assert not list(target.parent.glob(".staging-stream-*"))
        assert target.read_bytes() == b"keep"
        source.unlink()

    @pytest.mark.parametrize("after_begin", [False, True])
    async def test_source_read_errors_are_typed_and_cleanup_is_preserved(
        self, adapter, tmp_path, monkeypatch, after_begin
    ):
        source = tmp_path / "unreadable.bin"
        source.write_bytes(b"content")
        sender = _FakeSender(adapter)
        read = AsyncBufferedReader.read

        async def fail_read(stream, size=-1):
            if _reads(stream, source) and (
                not after_begin or "write_begin" in sender.calls
            ):
                raise OSError("source read failed")
            return await read(stream, size)

        monkeypatch.setattr(AsyncBufferedReader, "read", fail_read)
        with pytest.raises(FileTransferSourceError, match="source read failed"):
            await stream_write_path(
                sender, "worker-1", "recipe://failure", "target.bin", source
            )
        assert sender.calls == (["write_begin", "write_abort"] if after_begin else [])
        assert adapter._transfers == {}
        source.unlink()

    async def test_missing_source_never_starts_a_transfer(self, adapter, tmp_path):
        sender = _FakeSender(adapter)
        with pytest.raises(FileTransferSourceError):
            await stream_write_path(
                sender,
                "worker-1",
                "recipe://failure",
                "target.bin",
                tmp_path / "missing",
            )
        assert sender.calls == []

    async def test_driver_aborts_on_chunk_failure(self, adapter, monkeypatch):
        # Force a mid-stream chunk failure and assert the driver fires
        # write_abort, leaving the worker with no in-flight transfer.
        sender = _FakeSender(adapter)
        real_dispatch = adapter._dispatch
        state = {"fail_next_chunk": False}

        async def flaky(msg):
            if msg.type == "write_chunk" and state["fail_next_chunk"]:
                return {"error": {"kind": "files", "message": "disk full"}}
            if msg.type == "write_begin":
                state["fail_next_chunk"] = True
            return await real_dispatch(msg)

        monkeypatch.setattr(adapter, "_dispatch", flaky)
        with pytest.raises(RuntimeError, match="write_chunk failed"):
            await stream_write_file(
                sender, "worker-1", "recipe://flaky", "f.bin", b"some-bytes"
            )
        assert "write_abort" in sender.calls
        assert adapter._transfers == {}
