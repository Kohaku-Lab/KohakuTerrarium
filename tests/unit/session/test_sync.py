"""The copy that the controller keeps of a session running on a worker."""

import asyncio
import json
import logging
import threading
from pathlib import Path

import pytest
from kohakuvault import DataPacker

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.session.json_safe import json_safe
from kohakuterrarium.session.machines.holder import given_to
from kohakuterrarium.session.mirror.files import is_file_name
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    require_writable_format,
)
from kohakuterrarium.session.sync import (
    NAMESPACE,
    SessionEventTee,
    SessionMirrorWriter,
    withdraw_session,
)
from tests.helpers.sessions.wal import wal_commits
from tests.helpers.waiting import wait_until


class _Junk:
    def __repr__(self):
        return "_Junk()"


@pytest.mark.parametrize(
    "value, sent",
    [
        *((plain, plain) for plain in (None, 1, 1.5, True, "hi")),
        (b"raw", {"__bytes_b64__": "cmF3"}),
        ({"k": [b"raw", ("x", 1)]}, {"k": [{"__bytes_b64__": "cmF3"}, ["x", 1]]}),
        (_Junk(), "_Junk()"),
    ],
)
def test_every_recorded_value_can_be_sent(value, sent):
    assert json_safe(value) == sent
    json.dumps(sent)


class _FakeNode:
    """A host that no worker is connected to."""

    client_id = "_host"

    def register_app_extension(self, namespace, handler):
        assert namespace == NAMESPACE

    def unregister_app_extension(self, namespace):
        assert namespace == NAMESPACE


def _message(type_, body, sender="w1"):
    return AppMessage(
        namespace=NAMESPACE,
        type=type_,
        body=body,
        sender_node=sender,
        request_id=None,
        in_reply_to=None,
    )


def _event(session_id, name, content="hi"):
    data = {"type": "note", "content": content}
    return {"session_id": session_id, "key": f"{name}:e000000", "data": data}


class TestSessionMirrorWriter:
    @pytest.fixture
    def folder(self, tmp_path):
        return tmp_path / "mirror"

    @pytest.fixture
    def mirror(self, folder):
        mirror = SessionMirrorWriter(_FakeNode(), folder)
        yield mirror
        mirror.close()

    def test_a_host_without_workers_leaves_no_folder(self, mirror, folder):
        mirror.close()
        assert not folder.exists()

    @pytest.mark.parametrize("limit, still_open", [(2, "bc"), (0, "c")])
    async def test_a_copy_that_was_closed_for_others_goes_on(
        self, folder, limit, still_open
    ):
        mirror = SessionMirrorWriter(_FakeNode(), folder, max_open_stores=limit)
        try:
            for session_id in "abc":
                await mirror._dispatch(_message("event", _event(session_id, "x", 1)))
            files = {name: folder / f"{name}.kohakutr" for name in "abc"}
            assert "".join(n for n, f in files.items() if live_store_for(f)) == (
                still_open
            )
            await mirror._dispatch(_message("event", _event("a", "x", 2)))
            events = mirror.store_for("a").get_events("x")
            assert [event["content"] for event in events] == [1, 2]

            # Closed for the next one while its first event is still being written.
            told = []
            mirror.on_event = lambda session_id, _type: told.append(session_id)
            sent = [mirror._dispatch(_message("event", _event(n, "x"))) for n in "defg"]
            await asyncio.gather(*sent)
            assert sorted(told) == [*"defg"]
            for name in "defg":
                assert mirror.store_for(name).meta["on_node"] == "w1"
                assert len(mirror.store_for(name).get_events("x")) == 1
        finally:
            mirror.close()

    async def test_continue_in_mirrors_into_a_saved_file(self, mirror, tmp_path):
        saved = tmp_path / "saved.kohakutr"
        for turn in ("one", "two"):
            # Another writer of the same file, such as a local resume.
            store = SessionStore(saved)
            store.append_event("alice", "note", {"content": f"local {turn}"})
            store.close(update_status=False)
            mirror.continue_in("s1", saved)
            body = _event("s1", "alice", f"worker {turn}")
            await mirror._dispatch(_message("event", body))
            mirror.checkpoint("s1")
        mirror.close()
        store = SessionStore.open_readonly(saved)
        contents = [e["content"] for e in store.get_events("alice")]
        store.close(update_status=False)
        assert contents == ["local one", "worker one", "local two", "worker two"]
        assert not list((tmp_path / "mirror").glob("*.kohakutr*"))

    @pytest.mark.parametrize(
        "kind, change, error",
        [
            ("other", {}, "unknown_type"),
            ("event", {"session_id": 42}, None),
            ("event", {"key": 7}, None),
            ("meta", {"meta": "no-dict"}, None),
        ],
    )
    async def test_what_makes_no_sense_makes_no_copy(
        self, mirror, folder, kind, change, error
    ):
        answer = await mirror._dispatch(_message(kind, _event("s", "alice") | change))
        assert (answer and answer["error"]["kind"]) == error
        assert not folder.exists()

    async def test_a_copy_has_the_metadata_a_resume_needs(self, mirror):
        meta = {"config_type": "agent", "config_path": "/cfg", "agents": ["alice"]}
        body = {"session_id": "s", "meta": meta}
        assert await mirror._dispatch(_message("meta", body, "w7")) is None
        await mirror._dispatch(_message("event", _event("s", "alice"), "w7"))
        saved = mirror.store_for("s").load_meta()
        assert saved["on_node"] == "w7"
        assert {key: saved[key] for key in meta} == meta

    async def test_a_worker_never_changes_what_the_host_knows_better(self, mirror):
        """Where a session runs and ran, its team, its deletions, its own file."""
        await mirror._dispatch(_message("event", _event("s", "alice"), "w7"))
        of_the_host = {
            "on_node": "w7",
            "former_nodes": ["w1"],
            "former_ends": {"w1": {"alice": 3}},
            "hidden_pearls": ["p1"],
            "cluster_members": [{"node": "w2", "session_id": "s2"}],
            "converted_from": {"old.kohakutr": {}},
            "part_of": {"session_id": "whole", "id": "s"},
            "part_complete": True,
        }
        mirror.store_for("s").meta.update(of_the_host)
        said = {**dict.fromkeys(of_the_host, "of the worker"), "title": "new"}
        body = {"session_id": "s", "meta": {**said, "format_version": 9}}
        assert await mirror._dispatch(_message("meta", body, "w7")) is None
        meta = mirror.store_for("s").load_meta()
        assert meta["title"] == "new" and meta.items() >= of_the_host.items()
        assert meta["format_version"] != 9

    @pytest.mark.parametrize(
        "data",
        [
            {"type": "user_message", "nested": {"a": {"b": [1, "two", None]}}},
            {"type": "tool_call", "args": {"cmd": ["ls"], "cwd": None}, "ts": 2.0},
            {"type": "tool_result", "blob": {"__bytes_b64__": "cmF3"}},
            {"type": "text_chunk", "content": "", "tags": []},
        ],
        ids=lambda data: data["type"],
    )
    async def test_an_event_is_kept_as_it_was_sent(self, mirror, data):
        body = {"session_id": "s", "key": "alice:e000000", "data": data}
        await mirror._dispatch(_message("event", body))
        [event] = mirror.store_for("s").get_events("alice")
        assert {key: event[key] for key in data} == data

    async def test_a_checkpoint_puts_everything_into_the_file(self, mirror, tmp_path):
        await mirror._dispatch(_message("event", _event("s", "alice")))
        mirror.checkpoint("s")
        mirror.checkpoint("never seen")
        alone = tmp_path / "alone.kohakutr"
        alone.write_bytes((tmp_path / "mirror" / "s.kohakutr").read_bytes())
        store = SessionStore.open_readonly(alone)
        try:
            assert store.get_events("alice")[0]["content"] == "hi"
        finally:
            store.close(update_status=False)


class _Link:
    """Hands notifications to the mirror as the host does; closed, it holds them back."""

    def __init__(self, mirror):
        self.mirror = mirror
        self.open = asyncio.Event()
        self.metas = []
        self.kinds = []
        self.running = set()
        # Whether what is sent passes through the packing of the wire.
        self.packed = False

    async def notify(self, *, to_node, namespace, type, body):
        await self.open.wait()
        self.kinds.append(type)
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

    async def test_a_tee_sends_the_metadata_and_every_event_once(self, pair):
        store, mirror, link = pair
        link.open.set()
        tee = SessionEventTee("s", store, link)
        tee.detach()
        tee.attach()
        tee.attach()
        store.append_event("a", "note", {"content": "one"})
        copy = mirror.store_for("s")
        await wait_until(lambda: self._said(copy), timeout=5, what="mirror")
        assert link.kinds[:2] == ["meta", "event"]
        assert copy.meta["config_type"] == "agent" and copy.meta["agents"] == ["a"]
        tee.detach()
        tee.detach()
        store.append_event("a", "note", {"content": "two"})
        again = SessionEventTee("s", store, link, held={"a": 1})
        again.attach()
        await wait_until(lambda: len(self._said(copy)) > 1, timeout=5, what="mirror")
        assert self._said(copy) == ["one", "two"]
        again.detach()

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

    @pytest.mark.parametrize("count", [1024, 1025, 3000])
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

    async def test_waiting_events_are_written_together_and_in_order(self, pair):
        _, mirror, _ = pair
        copy = mirror.store_for("s")
        commits = wal_commits(copy)

        def event(n):
            body = _event("s", "a", n)
            body["data"]["event_id"] = n + 1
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
        assert wal_commits(copy) - commits <= 30

    async def test_an_answer_counts_the_events_that_waited_before_it(self, pair):
        _, mirror, _ = pair
        copy = mirror.store_for("s")
        tasks = [
            asyncio.create_task(
                mirror._dispatch(_message("event", _event("s", "a", n)))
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

        def left():
            return {one.name for one in folder.glob("s.kohakutr*")} - {
                "s.kohakutr.lock"
            }

        await self._ask(mirror, ["a"])
        assert not left()
        for name in ("a", "guest"):
            await mirror._dispatch(_message("event", _event("s", name)))
        await self._ask(mirror, ["a"])
        assert mirror.store_for("s").get_events("guest")
        await self._ask(mirror, ["a", "guest"])
        assert not left()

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
        assert not is_file_name(session_id)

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
