"""Unit tests for :mod:`kohakuterrarium.session.sync`."""

import asyncio
import base64
import json
import logging
import threading
from pathlib import Path

import pytest
from kohakuvault import DataPacker

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.session.machines import given_to
from kohakuterrarium.session.resume.target import SUCCESSOR_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    require_writable_format,
)
from kohakuterrarium.session.json_safe import json_safe
from kohakuterrarium.session.sync import (
    NAMESPACE,
    SessionEventTee,
    SessionMirrorWriter,
    _agent_from_key,
    _is_file_name,
    withdraw_session,
)
from tests.helpers.waiting import wait_until

# ── helpers ───────────────────────────────────────────────────────


class TestAgentFromKey:
    def test_normal_key(self):
        assert _agent_from_key("alice:e000003") == "alice"

    def test_no_colon_returns_unknown(self):
        assert _agent_from_key("garbage") == "unknown"


class TestJsonSafe:
    def test_primitives_passthrough(self):
        assert json_safe(None) is None
        assert json_safe(1) == 1
        assert json_safe(1.5) == 1.5
        assert json_safe(True) is True
        assert json_safe("hi") == "hi"

    def test_bytes_b64_wrapped(self):
        out = json_safe(b"raw")
        assert out == {"__bytes_b64__": base64.b64encode(b"raw").decode("ascii")}

    def test_dict_recurses(self):
        out = json_safe({"k": b"v"})
        assert out["k"]["__bytes_b64__"] == base64.b64encode(b"v").decode("ascii")

    def test_list_recurses(self):
        out = json_safe([b"a", "b", 3])
        assert out[0]["__bytes_b64__"] == base64.b64encode(b"a").decode("ascii")
        assert out[1] == "b"
        assert out[2] == 3

    def test_tuple_becomes_list(self):
        out = json_safe(("x", 1))
        assert out == ["x", 1]

    def test_unknown_type_repr(self):
        class _Junk:
            def __repr__(self):
                return "_Junk()"

        out = json_safe(_Junk())
        assert out == "_Junk()"


# ── SessionMirrorWriter ───────────────────────────────────────────


class _FakeNode:
    """Stands in for a Lab host or client node."""

    def __init__(self):
        self.registered: dict[str, callable] = {}
        self.unregistered: list[str] = []
        self.client_id = "_host"

    def register_app_extension(self, namespace, handler):
        self.registered[namespace] = handler

    def unregister_app_extension(self, namespace):
        self.unregistered.append(namespace)
        self.registered.pop(namespace, None)

    async def notify(self, *, to_node, namespace, type, body):
        # Recorded but no-op.
        return None


class TestSessionMirrorWriter:
    def test_init_registers_handler(self, tmp_path):
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        try:
            assert NAMESPACE in node.registered
            # A host without workers leaves no folder behind.
            assert not (tmp_path / "mirror").exists()
        finally:
            writer.close()

    def test_close_unregisters_and_idempotent(self, tmp_path):
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        writer.close()
        assert NAMESPACE in node.unregistered

    def test_store_for_opens_and_reuses(self, tmp_path):
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        try:
            s1 = writer.store_for("sess-1")
            s2 = writer.store_for("sess-1")
            # Same session id → the cached store is reused, not reopened.
            assert s1 is s2
            assert isinstance(s1, SessionStore)
            # The store is backed by a file inside the mirror dir.
            assert str(tmp_path / "mirror") in s1.path
        finally:
            writer.close()

    def test_lru_eviction(self, tmp_path):
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror", max_open_stores=2)
        try:
            s1 = writer.store_for("a")
            writer.store_for("b")
            # Third session evicts the oldest (a).
            writer.store_for("c")
            assert "a" not in writer._stores
            assert "b" in writer._stores
            assert "c" in writer._stores
            # New open for a — different object.
            s1_new = writer.store_for("a")
            assert s1_new is not s1
        finally:
            writer.close()

    async def test_continue_in_mirrors_into_a_saved_file(self, tmp_path):
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        saved = tmp_path / "saved.kohakutr"

        async def mirrored(text):
            await writer._dispatch(
                AppMessage(
                    namespace=NAMESPACE,
                    type="event",
                    body={
                        "session_id": "s1",
                        "key": "alice:e000001",
                        "data": {"type": "note", "content": text},
                    },
                    sender_node="w1",
                    request_id=None,
                    in_reply_to=None,
                )
            )

        def add(text):
            """Another writer of the same file, such as a local resume."""
            store = SessionStore(saved)
            store.append_event("alice", "note", {"content": text})
            store.close(update_status=False)

        for turn in ("one", "two"):
            add(f"local {turn}")
            writer.continue_in("s1", saved)
            await mirrored(f"worker {turn}")
            writer.checkpoint("s1")
        writer.close()
        store = SessionStore.open_readonly(saved)
        contents = [e["content"] for e in store.get_events("alice")]
        store.close(update_status=False)
        assert contents == ["local one", "worker one", "local two", "worker two"]
        assert not list((tmp_path / "mirror").glob("*.kohakutr*"))

    def test_max_open_stores_at_least_one(self, tmp_path):
        node = _FakeNode()
        # Passing 0 should be clamped to 1.
        writer = SessionMirrorWriter(node, tmp_path / "mirror", max_open_stores=0)
        try:
            assert writer._max_open_stores == 1
        finally:
            writer.close()

    async def test_dispatch_wrong_type_noop(self, tmp_path):
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        try:
            msg = AppMessage(
                namespace=NAMESPACE,
                type="other",
                body={"session_id": "s", "key": "alice:e000000", "data": {}},
                sender_node="w1",
                request_id=None,
                in_reply_to=None,
            )
            out = await writer._dispatch(msg)
            assert out["error"]["kind"] == "unknown_type"
            # No store opened.
            assert "s" not in writer._stores
        finally:
            writer.close()

    async def test_dispatch_malformed_body_noop(self, tmp_path):
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        try:
            msg = AppMessage(
                namespace=NAMESPACE,
                type="event",
                body={"session_id": 42, "key": "alice:e0", "data": {}},
                sender_node="w1",
                request_id=None,
                in_reply_to=None,
            )
            out = await writer._dispatch(msg)
            assert out is None
        finally:
            writer.close()

    async def test_dispatch_appends_event(self, tmp_path):
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        try:
            msg = AppMessage(
                namespace=NAMESPACE,
                type="event",
                body={
                    "session_id": "sess-1",
                    "key": "alice:e000000",
                    "data": {"type": "user_message", "content": "hi"},
                },
                sender_node="worker-1",
                request_id=None,
                in_reply_to=None,
            )
            out = await writer._dispatch(msg)
            assert out is None
            # Mirror store now contains an event.
            store = writer.store_for("sess-1")
            events = list(store.get_events("alice"))
            assert len(events) == 1
            assert events[0]["type"] == "user_message"
            assert events[0]["content"] == "hi"
        finally:
            writer.close()

    def test_real_vault_meta_setdefault_keeps_first_str(self, tmp_path):
        store = SessionStore(str(tmp_path / "canary.kohakutr"), writer_lock=True)
        try:
            assert store.meta.setdefault("on_node", "worker-1") == "worker-1"
            assert store.meta.setdefault("on_node", "worker-2") == "worker-1"
            assert store.meta["on_node"] == "worker-1"
        finally:
            store.close()

    async def test_dispatch_stamps_on_node_without_append_failure(self, tmp_path):
        # Records are filtered to this test's unique session id.
        session_id = "regress-on-node-7f3a"
        records: list[logging.LogRecord] = []

        class _Capture(logging.Handler):
            def emit(self, record):
                records.append(record)

        log = logging.getLogger("kohakuterrarium.session.sync")
        handler = _Capture(level=logging.WARNING)
        log.addHandler(handler)
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        try:
            msg = AppMessage(
                namespace=NAMESPACE,
                type="event",
                body={
                    "session_id": session_id,
                    "key": "alice:e000000",
                    "data": {"type": "user_message", "content": "hi"},
                },
                sender_node="worker-7",
                request_id=None,
                in_reply_to=None,
            )
            await writer._dispatch(msg)
            store = writer.store_for(session_id)
            assert [e["content"] for e in store.get_events("alice")] == ["hi"]
            assert store.load_meta().get("on_node") == "worker-7"
        finally:
            log.removeHandler(handler)
            writer.close()
        # Scoped to THIS session's id — deterministic under load.
        mine = [
            r.getMessage()
            for r in records
            if "append failed" in r.getMessage() and session_id in r.getMessage()
        ]
        assert not mine, mine

    async def test_dispatch_applies_meta(self, tmp_path):
        # A ``meta`` message initialises the mirror store's meta from
        # the worker's snapshot. Without this the mirror ``.kohakutr``
        # has no config_type / config_path and a resume off it fails
        # ("Session is a None, not an agent").
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        try:
            msg = AppMessage(
                namespace=NAMESPACE,
                type="meta",
                body={
                    "session_id": "sess-1",
                    "meta": {
                        "config_type": "agent",
                        "config_path": "/cfg",
                        "agents": ["alice"],
                    },
                },
                sender_node="worker-1",
                request_id=None,
                in_reply_to=None,
            )
            out = await writer._dispatch(msg)
            assert out is None
            store = writer.store_for("sess-1")
            meta = store.load_meta()
            assert meta["config_type"] == "agent"
            assert meta["config_path"] == "/cfg"
            assert meta["agents"] == ["alice"]
        finally:
            writer.close()

    async def test_dispatch_meta_malformed_noop(self, tmp_path):
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        try:
            msg = AppMessage(
                namespace=NAMESPACE,
                type="meta",
                body={"session_id": "sess-1", "meta": "not-a-dict"},
                sender_node="worker-1",
                request_id=None,
                in_reply_to=None,
            )
            out = await writer._dispatch(msg)
            assert out is None
            assert "sess-1" not in writer._stores
        finally:
            writer.close()

    async def test_dispatch_event_with_complex_payload_shapes(self, tmp_path):
        """Guard against the user-reported "session-sync mirror: append
        failed for graph_…/<name>:e000000" error.

        Exercises the wire-payload shapes most likely to trip up
        ``store.append_event`` on the controller mirror: nested dicts,
        mixed-type lists, ``None`` values, base64-wrapped bytes (the
        ``__bytes_b64__`` shape :func:`json_safe` produces), empty
        content.  Each dispatch must complete without raising and the
        event must land in the mirror store.
        """
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        try:
            cases = [
                {
                    "type": "user_message",
                    "content": "hi",
                    "ts": 1.0,
                    "nested": {"a": {"b": [1, "two", None]}},
                },
                {
                    "type": "tool_call",
                    "ts": 2.0,
                    "tool_name": "bash",
                    "args": {"cmd": ["ls", "-la"], "cwd": None},
                    "blob": {"__bytes_b64__": base64.b64encode(b"data").decode()},
                },
                {
                    "type": "text_chunk",
                    "ts": 3.0,
                    "content": "",
                    "tags": [],
                },
                {
                    "type": "topology_changed",
                    "ts": 4.0,
                    "old_graph_ids": [],
                    "new_graph_ids": ["g_abc"],
                    "affected": ["alpha", "bravo"],
                },
            ]
            for i, data in enumerate(cases):
                msg = AppMessage(
                    namespace=NAMESPACE,
                    type="event",
                    body={
                        "session_id": "sess-edge",
                        "key": f"alice:e{i:06d}",
                        "data": data,
                    },
                    sender_node="worker-1",
                    request_id=None,
                    in_reply_to=None,
                )
                out = await writer._dispatch(msg)
                assert out is None, f"dispatch returned non-None for case {i}: {out}"
            store = writer.store_for("sess-edge")
            events = list(store.get_events("alice"))
            # Every case stored; nothing silently dropped.
            assert len(events) == len(
                cases
            ), f"expected {len(cases)} events in mirror, found {len(events)}"
        finally:
            writer.close()

    def test_checkpoint_open_store(self, tmp_path):
        # ``checkpoint`` flushes an open mirror store so a raw byte read
        # (the resume route pushing a session to a worker) sees its
        # meta + events. No-op for an unknown session id.
        node = _FakeNode()
        writer = SessionMirrorWriter(node, tmp_path / "mirror")
        try:
            store = writer.store_for("sess-1")
            store.init_meta(
                session_id="sess-1",
                config_type="agent",
                config_path="/cfg",
                pwd="/work",
                agents=["alice"],
            )
            # Does not raise, and the on-disk file is readable fresh.
            writer.checkpoint("sess-1")
            writer.checkpoint("never-seen")  # unknown id → clean no-op
            reopened = SessionStore(store.path)
            try:
                assert reopened.load_meta()["config_type"] == "agent"
            finally:
                reopened.close()
        finally:
            writer.close()


# ── SessionEventTee ───────────────────────────────────────────────


class _AsyncFakeNode:
    """A minimal LabNotifier — records notifies."""

    def __init__(self, fail=False):
        self.calls = []
        self._fail = fail

    async def notify(self, *, to_node, namespace, type, body):
        if self._fail:
            raise RuntimeError("link dead")
        self.calls.append((to_node, namespace, type, body))


class TestSessionEventTee:
    # ``attach`` resolves the event loop via ``get_running_loop()`` (it
    # spawns the pump task) — so these tests run inside a loop, matching
    # production where ``attach`` is called from the async runtime adapter.
    async def test_attach_idempotent(self, tmp_path):
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        node = _AsyncFakeNode()
        tee = SessionEventTee("sess", store, node)
        try:
            tee.attach()
            tee.attach()  # second call no-ops.
            assert tee._attached is True
        finally:
            tee.detach()
            store.close()

    async def test_detach_idempotent(self, tmp_path):
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        node = _AsyncFakeNode()
        tee = SessionEventTee("sess", store, node)
        try:
            tee.detach()  # no-op when not attached.
            tee.attach()
            tee.detach()
            tee.detach()  # extra detach no-op.
            assert tee._attached is False
        finally:
            store.close()

    async def test_meta_sent_first(self, tmp_path):
        # ``attach`` snapshots the store's meta and enqueues it BEFORE
        # subscribing, so the controller's mirror store is initialised
        # with config_type / config_path / agents ahead of any event.
        # Without this the mirror ``.kohakutr`` has empty meta and a
        # resume off it fails ("Session is a None, not an agent").
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        store.init_meta(
            session_id="sess",
            config_type="agent",
            config_path="/cfg/path",
            pwd="/work",
            agents=["alice"],
        )
        node = _AsyncFakeNode()
        tee = SessionEventTee("sess", store, node)
        try:
            tee.attach()
            for _ in range(20):
                await asyncio.sleep(0.01)
                if node.calls:
                    break
            assert len(node.calls) >= 1
            to_node, namespace, type_, body = node.calls[0]
            assert namespace == NAMESPACE
            assert type_ == "meta", "meta snapshot must be the first wire message"
            assert body["session_id"] == "sess"
            assert body["meta"]["config_type"] == "agent"
            assert body["meta"]["config_path"] == "/cfg/path"
            assert body["meta"]["agents"] == ["alice"]
        finally:
            tee.detach()
            store.close()

    async def test_event_forwarded(self, tmp_path):
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        node = _AsyncFakeNode()
        tee = SessionEventTee("sess", store, node)
        try:
            tee.attach()
            store.append_event("alice", "user_message", {"content": "hi"})
            # Pump runs on the loop — give it a tick. The meta snapshot
            # is wire message #0, the event follows it.
            for _ in range(40):
                await asyncio.sleep(0.01)
                if len(node.calls) >= 2:
                    break
            assert len(node.calls) >= 2
            assert node.calls[0][2] == "meta", "meta must precede events"
            to_node, namespace, type_, body = node.calls[1]
            assert namespace == NAMESPACE
            assert type_ == "event"
            assert body["session_id"] == "sess"
            assert body["key"].startswith("alice:e")
        finally:
            tee.detach()
            store.close()


def _message(type_, body, sender="w1"):
    return AppMessage(
        namespace=NAMESPACE,
        type=type_,
        body=body,
        sender_node=sender,
        request_id=None,
        in_reply_to=None,
    )


class _Link:
    """Hands notifications to the mirror as the host does; closed, it holds them back."""

    def __init__(self, mirror):
        self.mirror = mirror
        self.open = asyncio.Event()
        self.metas = []
        self.running = set()
        # Whether what is sent passes through the packing of the wire.
        self.packed = False

    async def notify(self, *, to_node, namespace, type, body):
        await self.open.wait()
        if type == "meta":
            self.metas.append(body["meta"])
        if self.packed:
            wire = DataPacker("msgpack")
            body = wire.unpack(wire.pack(body), 0)
        task = asyncio.create_task(self.mirror._dispatch(_message(type, body)))
        self.running.add(task)
        task.add_done_callback(self.running.discard)


class TestMirrorCatchesUp:
    """The mirror gets every event, also those the queue never carried."""

    @pytest.fixture
    def pair(self, tmp_path):
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        store.init_meta(
            session_id="s", config_type="agent", config_path="", pwd="", agents=["a"]
        )
        mirror = SessionMirrorWriter(_FakeNode(), tmp_path / "mirror")
        yield store, mirror, _Link(mirror)
        mirror.close()
        store.close()

    @staticmethod
    def _said(store, name="a"):
        return [e.get("content") for e in store.get_events(name)]

    async def test_a_full_queue_loses_nothing(self, pair):
        store, mirror, link = pair
        tee = SessionEventTee("s", store, link)
        tee.attach()
        # Two namespaces, more than twice what the queue holds, link down.
        for n in range(1300):
            store.append_event("a", "note", {"content": f"a{n}"})
            store.append_event("b", "note", {"content": f"b{n}"})
        await asyncio.sleep(0)
        store.meta["title"] = "kept too"
        tee.send_meta()
        link.open.set()
        store.append_event("a", "note", {"content": "last"})
        await wait_until(
            lambda: len(self._said(mirror.store_for("s"))) >= 1301,
            timeout=20,
            what="mirror",
        )
        store.append_event("b", "note", {"content": "after"})
        await wait_until(
            lambda: self._said(mirror.store_for("s"), "b")[-1:] == ["after"],
            timeout=5,
            what="live events after catching up",
        )
        for name in ("a", "b"):
            assert self._said(mirror.store_for("s"), name) == self._said(store, name)
        assert mirror.store_for("s").meta["title"] == "kept too"
        tee.detach()

    @pytest.mark.parametrize("live", [True, False])
    async def test_keys_arrive_in_the_order_they_had(self, pair, live):
        store, mirror, link = pair
        link.packed = True
        asked = {"pattern": "x", "path": ".", "glob": {"b": 1, "a": 2}}
        block = {"type": "tool_use", "id": "c1", "input": asked}
        message = {"role": "assistant", "content": "", "blocks": [block]}

        def record():
            store.append_event("a", "tool_call", {"args": asked})
            store.append_event("a", "assistant_message", {"message": message})

        if not live:
            record()
        tee = SessionEventTee("s", store, link, held=None if live else {})
        tee.attach()
        link.open.set()
        if live:
            record()
        copy = mirror.store_for("s")
        await wait_until(lambda: len(copy.get_events("a")) == 2, what="mirror")
        tee.detach()
        call, answer = copy.get_events("a")
        assert json.dumps(call["args"]) == json.dumps(asked)
        assert json.dumps(answer["message"]["blocks"]) == json.dumps([block])

    @pytest.mark.parametrize("count", [1024, 1025, 1500, 3000])
    async def test_a_burst_that_finds_the_sender_idle_arrives_whole(self, pair, count):
        store, mirror, link = pair
        link.open.set()
        tee = SessionEventTee("s", store, link)
        tee.attach()
        await wait_until(lambda: link.metas, timeout=5, what="first metadata")
        # No await in between, so the sender sees none of them arrive.
        for n in range(count):
            store.append_event("a", "note", {"content": n})
        expected = list(range(count))
        copy = mirror.store_for("s")
        try:
            await wait_until(
                lambda: len(self._said(copy)) >= count, timeout=10, what="mirror"
            )
        finally:
            assert self._said(copy) == expected
        tee.detach()

    async def test_waiting_events_are_written_together_and_in_order(
        self, pair, monkeypatch
    ):
        _, mirror, _ = pair
        copy = mirror.store_for("s")
        commits = []
        commit = copy._flush._commit
        monkeypatch.setattr(
            copy._flush, "_commit", lambda: (commits.append(1), commit())
        )

        def event(n):
            data = {"type": "note", "content": n, "event_id": n + 1}
            body = {"session_id": "s", "key": f"a:e{n:06d}", "data": data}
            return mirror._dispatch(_message("event", body))

        # The writer is busy until every event waits.
        busy = threading.Event()
        copy.submit(busy.wait, 10)
        tasks = [asyncio.create_task(event(n)) for n in range(600)]
        await asyncio.sleep(0)
        assert not any(task.done() for task in tasks)
        busy.set()
        await asyncio.gather(*tasks)
        assert self._said(copy) == list(range(600))
        assert [e["event_id"] for e in copy.get_events("a")] == list(range(1, 601))
        assert len(commits) <= 10

    async def test_an_answer_counts_the_events_that_waited_before_it(self, pair):
        _, mirror, _ = pair
        copy = mirror.store_for("s")
        tasks = [
            asyncio.create_task(
                mirror._dispatch(
                    _message(
                        "event",
                        {
                            "session_id": "s",
                            "key": f"a:e{n:06d}",
                            "data": {"type": "note", "content": n},
                        },
                    )
                )
            )
            for n in range(300)
        ]
        await asyncio.sleep(0)
        copy.meta["on_node"] = "w1"
        answer = await mirror._ends("s", "w1")
        assert answer["ends"]["a"][0] == 300
        await asyncio.gather(*tasks)

    async def test_saves_while_the_link_is_down_never_fill_the_queue(self, pair):
        store, mirror, link = pair
        tee = SessionEventTee("s", store, link)
        tee.attach()
        await asyncio.sleep(0)
        for n in range(2500):
            store.meta["counter"] = n
            store.meta[f"key {n % 7}"] = n
            tee.send_meta()
        store.append_event("a", "note", {"content": "after"})
        link.open.set()
        copy = mirror.store_for("s")
        await wait_until(lambda: self._said(copy), timeout=10, what="mirror")
        assert self._said(copy) == ["after"]
        assert {key: copy.meta[key] for key in store.meta} == dict(store.meta.items())
        tee.detach()

    async def test_earlier_events_are_sent_from_a_closed_file(self, pair):
        store, mirror, link = pair
        for n in range(600):
            store.append_event("a", "note", {"content": n})
        mirror.store_for("s").append_event("a", "note", {"content": 0})
        tee = SessionEventTee("s", store, link, held={"a": 1})
        tee.attach()
        store.close()
        link.open.set()
        await wait_until(
            lambda: len(self._said(mirror.store_for("s"))) >= 600,
            timeout=20,
            what="mirror",
        )
        assert self._said(mirror.store_for("s")) == list(range(600))
        await wait_until(lambda: tee.held == {"a": 600}, timeout=5, what="held")
        tee.detach()

    async def test_events_recorded_before_are_not_sent_again(self, pair):
        store, mirror, link = pair
        link.open.set()
        store.append_event("a", "note", {"content": "the mirror has this"})
        tee = SessionEventTee("s", store, link)
        tee.attach()
        store.append_event("a", "note", {"content": "new"})
        await wait_until(
            lambda: self._said(mirror.store_for("s")), timeout=5, what="mirror"
        )
        assert self._said(mirror.store_for("s")) == ["new"]
        tee.detach()

    async def test_only_changed_metadata_is_sent(self, pair):
        """What the controller wrote into its copy is not overwritten."""
        store, mirror, link = pair
        link.open.set()
        store.meta["cluster_members"] = ["stale"]
        tee = SessionEventTee("s", store, link)
        tee.attach()
        await wait_until(lambda: link.metas, timeout=5, what="first metadata")
        mirror.store_for("s").meta["cluster_members"] = ["current"]
        tee.send_meta()
        store.meta["agents"] = ["a", "b"]
        tee.send_meta()
        await wait_until(lambda: len(link.metas) > 1, timeout=5, what="metadata")
        assert link.metas[1:] == [{"agents": ["a", "b"]}]
        assert mirror.store_for("s").meta["cluster_members"] == ["current"]
        tee.detach()

    async def test_a_controller_that_knows_no_format_4_can_go_on(self, pair):
        """It gives its copy the format it is told, and refuses one it does not know."""
        store, _mirror, link = pair
        link.open.set()
        store.meta["format_version"] = 4
        tee = SessionEventTee("s", store, link)
        tee.attach()
        await wait_until(lambda: link.metas, timeout=5, what="metadata")
        assert link.metas[0]["format_version"] == 3
        tee.detach()

    async def test_attached_agents_keep_their_own_namespace(self, pair):
        store, mirror, link = pair
        link.open.set()
        tee = SessionEventTee("s", store, link)
        tee.attach()
        store.append_event("a:attached:helper:0", "note", {"content": "helper"})
        store.append_event("a", "note", {"content": "host"})
        await wait_until(
            lambda: self._said(mirror.store_for("s")), timeout=5, what="mirror"
        )
        copy = mirror.store_for("s")
        assert self._said(copy) == ["host"]
        assert self._said(copy, "a:attached:helper:0") == ["helper"]
        tee.detach()


def _event(session_id, name, content="hi"):
    data = {"type": "note", "content": content}
    return {"session_id": session_id, "key": f"{name}:e000000", "data": data}


class TestWithdraw:
    """A worker that deletes a session has its own mirror deleted, nothing else."""

    @pytest.fixture
    def mirror(self, tmp_path):
        mirror = SessionMirrorWriter(_FakeNode(), tmp_path / "mirror")
        yield mirror
        mirror.close()

    @staticmethod
    async def _ask(mirror, names, sender="w1", session_id="s"):
        class Node:
            async def notify(self, *, to_node, namespace, type, body):
                await mirror._dispatch(_message(type, body, sender))

        await withdraw_session(Node(), session_id, names)

    async def test_only_a_mirror_of_the_named_creatures_goes(self, mirror, tmp_path):
        folder = tmp_path / "mirror"
        await self._ask(mirror, ["a"])
        assert not list(folder.glob("s.kohakutr*"))
        for name in ("a", "guest"):
            await mirror._dispatch(_message("event", _event("s", name)))
        await self._ask(mirror, ["a"])
        assert mirror.store_for("s").get_events("guest")
        await self._ask(mirror, ["a", "guest"])
        assert not list(folder.glob("s.kohakutr*"))

    @pytest.mark.parametrize("empty", [True, False])
    async def test_only_the_worker_it_came_from_can_withdraw_it(
        self, mirror, tmp_path, empty
    ):
        copy = tmp_path / "mirror" / "s.kohakutr"
        meta = {"agents": ["a"], "former_nodes": ["w9"]}
        body = {"session_id": "s", "meta": meta}
        await mirror._dispatch(_message("meta", body, "w1"))
        assert "former_nodes" not in mirror.store_for("s").meta
        if not empty:
            await mirror._dispatch(_message("event", _event("s", "a"), "w1"))
        # Claiming to be its home does not help.
        claim = {"session_id": "s", "meta": {"on_node": "w2"}}
        await mirror._dispatch(_message("meta", claim, "w2"))
        await self._ask(mirror, ["a"], "w2")
        assert copy.exists() and mirror.store_for("s").meta["on_node"] == "w1"
        await self._ask(mirror, ["a"], "w1")
        assert not copy.exists()

    async def test_a_mirror_of_unknown_origin_stays(self, mirror, tmp_path):
        mirror.store_for("s")
        await self._ask(mirror, ["a"])
        assert (tmp_path / "mirror" / "s.kohakutr").exists()

    @pytest.mark.parametrize("theirs", [2, 3, FORMAT_VERSION + 1])
    @pytest.mark.parametrize("own", [None, 3])
    async def test_a_mirror_keeps_the_format_of_its_own_file(
        self, mirror, tmp_path, theirs, own
    ):
        copy = tmp_path / "mirror" / "s.kohakutr"
        if own is not None:
            store = SessionStore(str(copy))
            store.meta["format_version"] = own
            store.close()
        body = {"session_id": "s", "meta": {"agents": ["a"], "format_version": theirs}}
        await mirror._dispatch(_message("meta", body, "w1"))
        await mirror._dispatch(_message("event", _event("s", "a"), "w1"))
        store = mirror.store_for("s")
        assert store.meta["format_version"] == (own or FORMAT_VERSION)
        assert len(store.get_events("a")) == 1
        mirror.close()
        # Opened for writing later, by the KT that made it.
        require_writable_format(copy)

    @pytest.mark.parametrize("elsewhere", [False, True])
    async def test_a_converted_session_is_known_by_its_newest_file(
        self, tmp_path, elsewhere
    ):
        """This machine took the session of w1 over, converted it and restarted."""
        folder = tmp_path if elsewhere else tmp_path / "mirror"
        old = folder / "s.kohakutr"
        new = old.with_name(f"{old.name}-v{FORMAT_VERSION}")
        for path, version, meta in (
            (old, 3, given_to({}, "w1")),
            (new, FORMAT_VERSION, given_to(given_to({}, "w1"), "_host")),
        ):
            path.parent.mkdir(exist_ok=True)
            store = SessionStore(str(path))
            store.meta.update({**meta, "format_version": version})
            store.append_event("a", "user_message", {"content": "hi"})
            store.close()
        mirror = SessionMirrorWriter(_FakeNode(), tmp_path / "mirror")
        if elsewhere:
            mirror.continue_in("s", old)
        assert mirror.path_of("s") == new
        assert mirror.owner_of("s") == "_host"
        await mirror._dispatch(_message("event", _event("s", "a"), "w1"))
        assert len(mirror.store_for("s").get_events("a")) == 1, "w1 has lost it"
        mirror.hand_over("s", "w1", by=self)
        await mirror._dispatch(_message("event", _event("s", "a"), "w1"))
        mirror.close()
        for path, count in ((old, 1), (new, 2)):
            store = SessionStore(str(path), read_only=True)
            assert len(store.get_events("a")) == count
            store.close()

    async def test_a_saved_file_stays(self, mirror, tmp_path):
        saved = tmp_path / "s.kohakutr"
        SessionStore(str(saved)).close()
        mirror.continue_in("s", saved)
        body = {"session_id": "s", "meta": {"agents": ["a"]}}
        await mirror._dispatch(_message("meta", body, "w1"))
        # A resume that is undone must leave no trace of the worker in it.
        assert mirror.store_for("s").meta.get("on_node") is None
        await self._ask(mirror, ["a"])
        assert saved.exists()


class TestTheLastMetadata:
    """How the mirror of a session ends, as its worker describes it."""

    @pytest.fixture
    async def mirror(self, tmp_path):
        mirror = SessionMirrorWriter(_FakeNode(), tmp_path)
        for session_id, sender in (("old", "w1"), ("new", "w1"), ("other", "w2")):
            body = {"session_id": session_id, "meta": {"status": "running"}}
            await mirror._dispatch(_message("meta", body, sender))
        yield mirror
        mirror.close()

    @staticmethod
    async def _end(mirror, targets, session_id="old"):
        marker = {"kind": "merge", "state": "ready", "agents": [], "targets": targets}
        body = {
            "session_id": session_id,
            "meta": {"status": "completed", SUCCESSOR_KEY: marker},
            "last": True,
        }
        await mirror._dispatch(_message("meta", body))

    async def test_a_successor_is_a_copy_kept_here(self, mirror, tmp_path):
        target = {"session_id": "new", "conversation_id": "c", "path": "/etc/x"}
        await self._end(mirror, [target])
        assert mirror.store_for("old").meta[SUCCESSOR_KEY]["targets"] == [
            {"path": str(tmp_path / "new.kohakutr"), "conversation_id": "c"}
        ]

    @pytest.mark.parametrize(
        "targets",
        [
            [{"session_id": "other", "conversation_id": "c"}],
            [{"session_id": "unknown", "conversation_id": "c"}],
            [{"session_id": "../new", "conversation_id": "c"}],
            [{"path": "/etc/x", "conversation_id": "c"}],
            [],
            None,
        ],
    )
    async def test_no_other_successor_is_accepted(self, mirror, targets, caplog):
        with caplog.at_level(logging.WARNING, "kohakuterrarium.session.sync"):
            await self._end(mirror, targets)
        assert "refused" in caplog.text
        old = mirror.store_for("old")
        assert old.meta.get(SUCCESSOR_KEY) is None
        assert old.meta["status"] == "completed"

    async def test_a_deleted_copy_does_not_come_back(self, mirror, tmp_path):
        await self._end(mirror, [], session_id="gone")
        assert not (tmp_path / "gone.kohakutr").exists()

    async def test_only_its_worker_learns_what_a_copy_holds(self, mirror):
        await mirror._dispatch(_message("event", _event("old", "a")))

        async def ask(session_id, sender):
            body = {"session_id": session_id}
            return (await mirror._dispatch(_message("ends", body, sender)))["ends"]

        assert (await ask("old", "w1"))["a"][0] == 1
        assert await ask("new", "w1") == {}
        assert await ask("old", "w2") is await ask("unknown", "w1") is None

    @pytest.mark.parametrize("kind", ["meta", "event", "ends", "withdraw", "artifacts"])
    async def test_nothing_opens_a_copy_that_is_being_deleted(
        self, mirror, tmp_path, kind
    ):
        await mirror._dispatch(_message("event", _event("old", "a")))
        path, body = tmp_path / "old.kohakutr", _event("old", "a")
        body |= {"meta": {"title": "x"}, "names": ["a"], "files": []}
        mirror.drop(["old"])
        await mirror._dispatch(_message(kind, body))
        assert "old" not in mirror._stores and path.exists()
        # The deletion failed: the worker is answered again.
        mirror.take_again(["old"])
        answer = await mirror._dispatch(_message("ends", body))
        assert answer["ends"]["a"][0] == 1


class TestSessionIdsFromWorkers:
    """A session id names a file in the mirror folder and never one elsewhere."""

    @pytest.mark.parametrize(
        "session_id",
        ["/s", "C:s", "C:\\s", "\\\\host\\share\\s", "s\0", "s\n", " ", None, 7],
    )
    def test_names_that_are_no_file_names(self, session_id):
        assert not _is_file_name(session_id)

    @pytest.mark.parametrize("kind", ["meta", "event", "withdraw", "ends"])
    @pytest.mark.parametrize(
        "session_id", ["../s", "..\\s", "sub/s", "{here}/s", "s:stream", "", ".", ".."]
    )
    async def test_anything_but_a_file_name_is_refused(
        self, tmp_path, caplog, kind, session_id
    ):
        tmp_path /= "own"
        tmp_path.mkdir()
        session_id = session_id.format(here=tmp_path)
        victim = tmp_path / "s.kohakutr"
        store = SessionStore(str(victim))
        store.append_event("a", "note", {"content": "mine"})
        store.meta["on_node"] = "w1"
        store.close(update_status=False)
        (tmp_path / "mirror" / "sub").mkdir(parents=True)
        before = {p: p.stat().st_size for p in tmp_path.rglob("*")}
        mirror = SessionMirrorWriter(_FakeNode(), tmp_path / "mirror")
        body = _event(session_id, "a") | {"meta": {"title": "x"}, "names": ["a"]}
        with caplog.at_level(logging.WARNING, "kohakuterrarium.session.sync"):
            await mirror._dispatch(_message(kind, body))
        assert "refused" in caplog.text
        with pytest.raises(ValueError, match="session id"):
            mirror.store_for(session_id)
        mirror.close()
        assert {p: p.stat().st_size for p in tmp_path.rglob("*")} == before

    async def test_ordinary_names_are_accepted(self, tmp_path):
        mirror = SessionMirrorWriter(_FakeNode(), tmp_path)
        for session_id in (
            "graph_1f",
            "my notes.v2",
            "生態瓶",
            "a..b",
            "\U0001f469\u200d\U0001f52c",
        ):
            await mirror._dispatch(_message("event", _event(session_id, "a")))
            assert mirror.store_for(session_id).get_events("a")
            assert (tmp_path / f"{session_id}.kohakutr").exists()
        mirror.close()


class TestSavedFilesAcrossRestarts:
    def test_a_new_writer_continues_the_same_file(self, tmp_path):
        saved = tmp_path / "elsewhere" / "s.kohakutr"
        saved.parent.mkdir()
        SessionStore(str(saved)).close()
        for name in ("first", "second"):
            mirror = SessionMirrorWriter(_FakeNode(), tmp_path / "mirror")
            if name == "first":
                mirror.continue_in("s", saved)
            assert Path(mirror.store_for("s").path) == saved
            mirror.close()

    def test_a_damaged_list_is_read_as_empty(self, tmp_path):
        (tmp_path / "continued.json").write_text("[not json", encoding="utf-8")
        mirror = SessionMirrorWriter(_FakeNode(), tmp_path)
        assert Path(mirror.store_for("s").path) == tmp_path / "s.kohakutr"
        mirror.close()


# ── NAMESPACE constant ────────────────────────────────────────────


class TestModuleConstants:
    def test_namespace(self):
        assert NAMESPACE == "terrarium.session.sync"
