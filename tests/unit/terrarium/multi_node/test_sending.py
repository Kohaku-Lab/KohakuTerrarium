"""Unit tests for :mod:`kohakuterrarium.terrarium.multi_node.sending`."""

import asyncio
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.laboratory.delivery.held import Delivery
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.multi_node import sending
from kohakuterrarium.terrarium.multi_node.sending import Message, MessagesToWorkers
from kohakuterrarium.terrarium.service.limited import rights_here
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from tests.helpers.system.power_cut import Disk
from tests.helpers.waiting import wait_until

ADMIN = CommandAuthority("user:1", True)


class _Worker:
    """Takes messages for the creatures it has, and notes with what rights."""

    def __init__(self, *creatures):
        self.creatures = set(creatures)
        self.asked = 0
        self.got = []
        self.rights = []
        self.failure = None

    def texts(self):
        return [text for _target, text in self.got]


@pytest.fixture(autouse=True)
def _kind(monkeypatch):
    async def send(worker, message):
        worker.asked += 1
        if worker.failure is not None:
            raise worker.failure
        if message.target not in worker.creatures:
            raise KeyError(message.target)
        worker.got.append((message.target, message.body["text"]))
        worker.rights.append((message.rights, rights_here().folders))

    monkeypatch.setitem(sending._SENDS, "note", send)


@asynccontextmanager
async def _process(tmp_path, workers, homes=None, renew=None):
    """A host process: its messages, which end with it but for what is on disk."""
    homes = {} if homes is None else homes
    messages = MessagesToWorkers(object(), workers, homes.get, retry=0.01)
    shelf = MessageShelf(tmp_path / "waiting.db")
    messages.line = shelf.line("typed")
    messages.keep_on(messages.line)
    messages.renew = renew
    try:
        yield messages
    finally:
        messages.close()
        shelf.close()
        await asyncio.sleep(0)


def _note(text, target="alice", rights=ADMIN, session_id="s1"):
    body = {"text": text, "session_id": session_id}
    return Message("note", target, body, "w1", rights)


async def test_what_waits_goes_on_in_the_next_process(tmp_path):
    channel = ("s1", "news")
    async with _process(tmp_path, {}) as messages:
        typed = [_note("one"), _note("two"), _note("to all", channel), _note("never")]
        for one in typed:
            assert await messages.put(one) is Delivery.HELD
        await wait_until(lambda: messages.withdraw(typed[-1]))

    workers = {}
    async with _process(tmp_path, workers) as messages:
        assert [m.body["text"] for m in messages.waiting("alice")] == ["one", "two"]
        assert [m.typed_at for m in messages.waiting("alice")] == [
            one.typed_at for one in typed[:2]
        ]
        # What is typed now comes after it.
        assert await messages.put(_note("three")) is Delivery.HELD
        worker = workers["w1"] = _Worker("alice", channel)
        await wait_until(lambda: len(worker.got) == 4)
        assert [t for target, t in worker.got if target == "alice"] == [
            "one",
            "two",
            "three",
        ]
        assert (channel, "to all") in worker.got
        # The machine has a message a moment before this one hears so.
        await wait_until(lambda: not messages.waiting())
        await wait_until(lambda: not messages.line.everything())
    async with _process(tmp_path, workers) as messages:
        assert messages.waiting() == []


@pytest.mark.parametrize("ticks", [True, False])
async def test_what_waited_arrives_in_the_order_it_was_typed(tmp_path, ticks):
    """Whoever it is for; only what its worker does not take is passed. Also when the
    clock stands still meanwhile, as that of Windows does for up to 15 ms."""
    workers = {}
    async with _process(tmp_path, workers) as messages:
        for text, target in (
            ("to all", ("s1", "news")),
            ("to nobody", "gone"),
            ("one", "alice"),
            ("to all again", ("s1", "news")),
            ("two", "alice"),
            ("to bob", "bob"),
        ):
            message = _note(text, target)
            if not ticks:
                message.typed_at = 1_000.0
            await messages.put(message)
        worker = workers["w1"] = _Worker("alice", "bob", ("s1", "news"))
        await wait_until(lambda: len(worker.got) == 5)
        assert worker.texts() == ["to all", "one", "to all again", "two", "to bob"]
        # The machine has the last one a moment before this one hears so.
        await wait_until(lambda: not messages.has_waiting("bob"))
        assert await messages.put(_note("three")) is Delivery.ARRIVED


async def test_what_is_told_to_wait_outlasts_a_power_cut(tmp_path, monkeypatch):
    """The first message finds its machine away, the second one waits behind it."""
    disk = Disk(tmp_path / "waiting.db", monkeypatch)
    async with _process(tmp_path, {}) as messages:
        for text in ("one", "two"):
            assert await messages.put(_note(text)) is Delivery.HELD
            after = tmp_path / f"after {text}"
            disk.cut().put_at(after / "waiting.db")
    async with _process(after, {}) as messages:
        assert [m.body["text"] for m in messages.waiting("alice")] == ["one", "two"]
    async with _process(tmp_path / "after one", {}) as messages:
        assert [m.body["text"] for m in messages.waiting("alice")] == ["one"]


async def test_a_message_that_was_kept_but_not_confirmed_is_sent(tmp_path):
    async with _process(tmp_path, {}) as messages:
        for text in ("open", "confirmed"):
            message = _note(text)
            messages.keep(message)
        messages.settle(message)
        assert messages.waiting() == []
    worker = _Worker("alice")
    async with _process(tmp_path, {"w1": worker}) as messages:
        messages.restore()
        await wait_until(lambda: worker.got)
        assert worker.texts() == ["open"]


async def test_a_message_that_fails_at_once_is_not_kept(tmp_path):
    async with _process(tmp_path, {"w1": _Worker()}) as messages:
        message = _note("one")
        assert await messages.put(message) is Delivery.LOST
        assert isinstance(message.failure, KeyError)
        assert messages.line.everything() == []


async def test_the_rights_are_those_of_now(tmp_path):
    folders = {"w1": OpenFolders(("D:/work",))}
    async with _process(tmp_path, {}) as messages:
        await messages.put(_note("one"))

    now, worker = {"rights": None}, _Worker("alice")
    async with _process(
        tmp_path, {"w1": worker}, renew=lambda had: now["rights"]
    ) as messages:
        # Nobody may send it now: it waits.
        messages.restore()
        await asyncio.sleep(0.1)
        assert worker.asked == 0 and len(messages.waiting("alice")) == 1
        now["rights"] = CommandAuthority("user:1", False, folders)
        await wait_until(lambda: worker.got)
        assert worker.rights == [(now["rights"], folders)]


async def test_rights_that_cannot_be_read_leave_it_waiting(tmp_path):
    def broken(_had):
        raise OSError("no account database")

    async with _process(tmp_path, {}) as messages:
        await messages.put(_note("one"))
    worker = _Worker("alice")
    async with _process(tmp_path, {"w1": worker}, renew=broken) as messages:
        messages.restore()
        await asyncio.sleep(0.1)
        assert worker.asked == 0 and len(messages.waiting()) == 1
        assert len(messages.line.everything()) == 1


async def test_two_processes_on_one_folder_send_it_once(tmp_path):
    async with _process(tmp_path, {}) as first:
        await first.put(_note("one"))
        workers = {}
        async with _process(tmp_path, workers) as second:
            assert len(second.waiting("alice")) == 1
            sent = first.waiting("alice")[0]
            await wait_until(lambda: first.withdraw(sent))
            assert second.waiting("alice") == []
            worker = workers["w1"] = _Worker("alice")
            await wait_until(lambda: not second.has_waiting("alice"))
            assert worker.asked == 0


async def test_a_worker_without_the_session_is_asked_now_and_then(
    tmp_path, monkeypatch
):
    workers, homes = {}, {}
    async with _process(tmp_path, workers, homes) as messages:
        await messages.put(_note("one"))
        worker = workers["w1"] = _Worker()
        await wait_until(lambda: worker.asked == 1)
        await asyncio.sleep(0.1)
        assert worker.asked == 1
        monkeypatch.setattr(sending, "ASK_AGAIN_SECONDS", 0.05)
        await wait_until(lambda: worker.asked >= 3)
        monkeypatch.setattr(sending, "ASK_AGAIN_SECONDS", 60.0)
        # Resumed elsewhere, it goes there at once.
        other = workers["w2"] = _Worker("alice")
        homes["alice"] = "w2"
        await wait_until(lambda: other.got)


async def test_messages_of_a_deleted_session_go_with_it(tmp_path):
    async with _process(tmp_path, {}) as messages:
        await messages.put(_note("one"))
        await messages.put(_note("other", "bob", session_id="s2"))
        await asyncio.sleep(0.02)
        await wait_until(
            lambda: messages.forget({"s1"}) or not messages.waiting("alice")
        )
        assert [m.body["text"] for m in messages.waiting()] == ["other"]
        assert len(messages.line.everything()) == 1


async def test_what_is_not_understood_stays_on_disk(tmp_path):
    shelf = MessageShelf(tmp_path / "waiting.db")
    shelf.put("typed", {"text": "of another version"})
    shelf.put("typed", _note("one").to_data() | {"kind": "unknown"})
    shelf.put("typed", _note("two").to_data())
    shelf.close()
    async with _process(tmp_path, {}) as messages:
        assert [m.body["text"] for m in messages.waiting()] == ["two"]
        assert len(messages.line.everything()) == 3
