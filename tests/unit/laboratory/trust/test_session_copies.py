"""Whose copy of a session the host lets a worker write, through real sockets."""

import pytest

from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import SessionMirrorWriter
from tests.helpers.machines.lab_sockets import laboratory

pytestmark = pytest.mark.timeout(60)


async def tell(worker, kind, **body):
    await worker.notify(
        to_node=HOST_NODE_ID,
        namespace="terrarium.session.sync",
        type=kind,
        body={"session_id": "s1", **body},
    )


async def say(worker, number, text):
    data = {"type": "text", "content": text}
    await tell(worker, "event", key=f"cat:e{number:06d}", data=data)


async def held_by(worker):
    """What the host answers about its copy, once all sent before was handled."""
    answer = await worker.request(
        to_node=HOST_NODE_ID,
        namespace="terrarium.session.sync",
        type="ends",
        body={"session_id": "s1"},
        timeout=10,
    )
    return answer["ends"]


def texts(store):
    return [event["content"] for event in store.get_events("cat")]


async def test_a_copy_is_written_by_the_worker_the_session_runs_on(tmp_path):
    async with laboratory("home", "other") as (host, home, other):
        writer = SessionMirrorWriter(host, tmp_path / "mirror")
        try:
            await tell(home, "meta", meta={"name": "talk"})
            await say(home, 0, "one")
            assert (await held_by(home))["cat"][0] == 1

            await tell(other, "meta", meta={"name": "taken", "on_node": "other"})
            await say(other, 1, "forged")
            assert await held_by(other) is None
            await say(home, 1, "two")
            assert (await held_by(home))["cat"][0] == 2
            store = writer.store_for("s1")
            assert texts(store) == ["one", "two"]
            assert (store.meta["name"], store.meta["on_node"]) == ("talk", "home")
        finally:
            writer.close()


async def test_a_resumed_session_is_written_by_its_new_worker(tmp_path):
    saved = tmp_path / "s1.kohakutr"
    store = SessionStore(saved)
    store.init_meta("s1", "agent", "", "", ["cat"])
    store.meta["on_node"] = "old"
    store.close()

    async with laboratory("old", "new") as (host, old, new):
        writer = SessionMirrorWriter(host, tmp_path / "mirror")
        try:
            resume = object()
            writer.continue_in("s1", saved)
            writer.hand_over("s1", "new", by=resume)
            await say(new, 0, "from the new one")
            assert (await held_by(new))["cat"][0] == 1
            await say(old, 0, "from the old one")
            assert await held_by(old) is None

            # Without a new name in the file, the session is the old worker's again.
            writer.settle(resume)
            await say(new, 1, "too late")
            assert await held_by(new) is None
            await say(old, 1, "still here")
            assert (await held_by(old))["cat"][0] == 2
            assert texts(writer.store_for("s1")) == ["from the new one", "still here"]
        finally:
            writer.close()


async def test_a_session_that_is_being_deleted_is_not_opened_again(tmp_path):
    async with laboratory("home") as (host, home):
        writer = SessionMirrorWriter(host, tmp_path / "mirror")
        try:
            await tell(home, "meta", meta={"name": "talk"})
            await say(home, 0, "one")
            assert (await held_by(home))["cat"][0] == 1
            before = writer.store_for("s1")

            writer.drop(["s1"])
            await tell(home, "meta", meta={"name": "late"})
            await say(home, 1, "late")
            await tell(home, "withdraw", names=["cat"])
            assert await held_by(home) is None
            assert writer.path_of("s1").exists()

            # It could not be deleted, so it is there with all it had.
            writer.take_again(["s1"])
            after = writer.store_for("s1")
            assert after is not before
            assert (texts(after), after.meta["name"]) == (["one"], "talk")
        finally:
            writer.close()
