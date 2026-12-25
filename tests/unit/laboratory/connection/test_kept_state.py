"""What a worker's creatures and their plugins keep reaches the controller's copy."""

import os
from contextlib import closing
from decimal import Decimal
from types import SimpleNamespace

import pytest

from kohakuterrarium.laboratory._internal.client import RequestFailedError
from kohakuterrarium.laboratory.adapters._worker_session import WorkerSessionAttacher
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.session.state_sync.values import MOST_BYTES, digest
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES
from kohakuterrarium.session.store.records.state_rows import rows_for_copy
from kohakuterrarium.session.sync import NAMESPACE, SessionMirrorWriter
from kohakuterrarium.session.vault.io import key_text
from kohakuterrarium.terrarium import Terrarium
from tests.helpers.lab_sockets import Wire, join, laboratory
from tests.helpers.waiting import wait_until
from tests.unit.laboratory.connection.test_artifacts import running

pytestmark = pytest.mark.timeout(60)

# What a copy makes for itself, reads out of the events or gets with them.
STAY = (
    "embedding_config",
    "summary:turns",
    "index:previous_removed",
    "alice:cursor:keywords",
    "alice:event_digest:turns:000001",
    "alice:snapshot_event_id",
    "alice:snapshot_branch",
    "alice:branch_snapshots",
    "alice:noted_damage",
    "alice:open_text",
    "alice:open_text:0",
    "team_note:abc",
)


def plugin(store: SessionStore, name: str = "computer") -> PluginContext:
    host = SimpleNamespace(session_store=store)
    return PluginContext("alice", _host_agent=host, _plugin_name=name)


@pytest.fixture
def at_host(tmp_path):
    """Reads what plugins keep out of the controller's copy."""

    def read(what=rows_for_copy):
        path = tmp_path / "mirror" / "s1.kohakutr"
        if not path.exists():
            return None
        store = SessionStore.open_readonly(path)
        try:
            return what(store)
        finally:
            store.close(update_status=False)

    return read


async def test_a_row_comes_as_it_was_kept_and_only_its_last_value(tmp_path, at_host):
    kept = {
        "text": "é\ud83d\ude00".encode("utf-16", "surrogatepass").decode("utf-16"),
        "nothing": None,
        "nested": {"b": [1, 2.5, None, {"due": 1e9}], "a": {"x": []}},
        "by number": {1: "one", (2, "b"): b"\x00\xff"},
        "names": {"grep", "read"},
        "infinite": float("inf"),
        "large": os.urandom(400_000).hex(),
    }
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        worker = await join(host, "w1", over=wire)
        async with running(tmp_path, worker) as (store, _):
            for key, value in kept.items():
                plugin(store).set_state(key, value)
            plugin(store, "permgate").set_session_state("allowed", ["bash"])
            await wait_until(lambda: at_host() == rows_for_copy(store), timeout=20)
            copy = mirror.store_for("s1")
            assert {key: plugin(copy).get_state(key) for key in kept} == kept
            assert plugin(copy, "permgate").get_session_state("allowed") == ["bash"]

            before = wire.carried
            for number in range(200):
                plugin(store).set_state("text", f"{number} " + "x" * 5000)
            await wait_until(lambda: at_host() == rows_for_copy(store))
            # Each value would be a million bytes, and the others another one.
            assert wire.carried - before < 100_000
        await worker.stop()
        mirror.close()


async def test_every_row_goes_but_those_that_belong_to_one_file(tmp_path, at_host):
    """However a row is written, and also one that no part of KT names yet."""
    async with laboratory("w1") as (host, worker):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        async with running(tmp_path, worker) as (store, _):

            async def agrees(goes: dict) -> None:
                await wait_until(lambda: at_host(_all_rows).items() >= goes.items())

            await wait_until(lambda: at_host() is not None)
            state = store.state
            state["alice:triggers"] = [{"trigger_id": "t"}]
            state.put_many([("alice:pinned_context", [1]), ("alice:new_kind", "x")])
            state.update({"alice:known_files": [["a.txt", True]]})
            state.setdefault("attach_seq:alice:critic", 2)
            state["run:alice"] = {"state": "stopped"}
            state["typed:alice"] = [{"content": "waits"}]
            for key in STAY:
                state[key] = ["of this file"]
            goes = {
                "alice:triggers": [{"trigger_id": "t"}],
                "alice:pinned_context": [1],
                "alice:new_kind": "x",
                "alice:known_files": [["a.txt", True]],
                "attach_seq:alice:critic": 2,
                "run:alice": {"state": "stopped"},
                "typed:alice": [{"content": "waits"}],
            }
            await agrees(goes)

            state.pop("alice:pinned_context")
            state["alice:new_kind"] = "y"
            await agrees({"alice:new_kind": "y"})
            await wait_until(lambda: "alice:pinned_context" not in at_host(_all_rows))
            here = at_host(_all_rows)
            assert ["of this file"] not in [here.get(key) for key in STAY]
        mirror.close()


def test_every_table_is_sent_or_made_from_what_is_sent():
    """A new table needs a way into the copy, or a session comes back without it."""
    sent = {"meta", "events", "channels", "subagents", "state"}
    made_from_events = {"event_paths", "conversation", "messages", "turn_rollup"}
    assert set(TABLE_NAMES) == sent | made_from_events | {"jobs"}


def _all_rows(store: SessionStore) -> dict:
    return {key_text(key): store.state[key] for key in store.state.keys()}


async def test_a_message_passes_a_large_row(tmp_path, at_host):
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        wire.pace = (65536, 0.02)
        worker = await join(host, "w1", over=wire)
        async with running(tmp_path, worker) as (store, _):
            large = os.urandom(1_000_000).hex()
            plugin(store).set_state("large", large)
            await wait_until(lambda: wire.carried > len(large) / 4, timeout=20)
            store.append_event("alice", "user_message", {"content": "meanwhile"})
            await wait_until(lambda: at_host(lambda s: s.event_ends()) == {"alice": 1})
            assert at_host() == {}
            wire.cut()
            wire.repair()
            await wait_until(lambda: at_host() == rows_for_copy(store), timeout=30)
        await worker.stop()
        mirror.close()


@pytest.mark.parametrize(
    "stays",
    [lambda: {"price": Decimal("1.5")}, lambda: "x" * MOST_BYTES],
    ids=["no text for it", "too large"],
)
async def test_what_cannot_be_sent_is_told_and_keeps_nothing_else(
    tmp_path, at_host, caplog, stays
):
    async with laboratory("w1") as (host, worker):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        async with running(tmp_path, worker) as (store, _):
            plugin(store).set_state("before", 1)
            plugin(store).set_state("stays", stays())
            plugin(store).set_state("wakes", [1])
            others = {k: v for k, v in rows_for_copy(store).items() if "stays" not in k}
            await wait_until(lambda: at_host() == others)
        mirror.close()
    [told] = [r for r in caplog.records if "stays on this machine" in r.getMessage()]
    assert "stays" in str(told.__dict__)


async def test_the_end_of_a_session_brings_what_was_kept_without_a_line(
    tmp_path, at_host
):
    """The session ends while the controller is away, and its process as well."""
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        worker = await join(host, "w1", over=wire)
        async with running(tmp_path, worker, name="w1") as (store, attacher):
            plugin(store).set_state("wakes", [1])
            await wait_until(lambda: at_host() == rows_for_copy(store))
            wire.go_dead()
            plugin(store).set_state("wakes", [1, 2])
            store.append_event("alice", "user_message", {"content": "last"})
            last = rows_for_copy(store)
            await attacher.finish(0.2)
        wire.cut_at_worker()
        before = worker.link
        wire.repair()
        await wait_until(lambda: worker.link > before)
        assert at_host() != last
        again = WorkerSessionAttacher(
            Terrarium(), worker, session_dir=tmp_path / "w1", worker_name="w1"
        )
        again.catch_up()
        # A resume waits for this and reads the copy then.
        await again.records_sent("s1")
        assert at_host() == last
        again.close_all()
        await worker.stop()
        mirror.close()


@pytest.mark.parametrize(
    ("sender", "changed"),
    [
        ("w2", {}),
        ("w1", {"key": "alice:snapshot_event_id"}),
        ("w1", {"sha256": "0" * 64}),
        ("w1", {"size": MOST_BYTES + 1}),
    ],
    ids=["another worker", "another row", "other content", "too large"],
)
async def test_only_rows_for_a_copy_of_its_own_session_are_kept(
    tmp_path, sender, changed
):
    async with laboratory("w1", "w2") as (host, *workers):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        async with running(tmp_path, workers[0]):
            path = tmp_path / "mirror" / "s1.kohakutr"
            await wait_until(path.exists)
            text = '"mine"'
            body = {
                "session_id": "s1",
                "key": 'plugin-state:["alice","computer","desk"]',
                "size": len(text),
                "sha256": digest(text),
                "offset": 0,
                "data": text,
                **changed,
            }
            node = workers[sender == "w2"]
            try:
                answer = await node.request(
                    to_node="_host",
                    namespace=NAMESPACE,
                    type="state_piece",
                    body=body,
                )
                assert answer["kept"] is (changed.get("key") is not None)
            except RequestFailedError:
                pass
        mirror.close()
    with closing(SessionStore(path)) as store:
        assert "mine" not in [store.state.get(key) for key in store.state.keys()]
