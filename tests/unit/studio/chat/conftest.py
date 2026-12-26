"""A door with a stand-in for the creature behind it, and the chat app in memory."""

import asyncio
import time

import pytest

from kohakuterrarium.studio.chat import connections, delivery, record
from kohakuterrarium.studio.chat.door import ChatDoor
from kohakuterrarium.utils.timing.clock import Clock

from tests.helpers.managers.fake_chat import install_fake_chat, until


class Listener:
    """The creature: writes down what it hears; ``trouble`` is raised instead."""

    def __init__(self):
        self.heard = []
        self.trouble = None
        self.opens_turn = True

    async def hear(self, place, heard):
        if self.trouble:
            raise self.trouble
        texts = [message["text"] for message in heard.messages]
        self.heard.append((place.address, texts, heard.begun))
        return self.opens_turn


class House:
    """One creature with a door, that can be left and entered again."""

    def __init__(self, folder, chat):
        self.folder, self.chat = folder, chat
        self.listener = Listener()
        self.clock = Clock()
        self.door = None

    async def enter(self):
        self.door = ChatDoor(self.folder, self.listener, self.clock)
        await self.door.start()
        return self.door

    async def link(self, token="token-1"):
        """Link a bot and wait until it hears what is written."""
        link = await self.door.add_link("fake", token)
        await until(lambda: self.door._wires[link.id].state == "connected")
        return link

    async def leave(self):
        await self.door.stop()

    def write(self, place, author, text, **more):
        return self.chat.write(place, author, text, at=time.time(), **more)

    def finish(self, *, failed=False):
        """The creature has read everything that was given to it, and answered."""
        for heard in self.door.record.heard:
            if heard.handed:
                self.door.inbox.began(heard.key)
        self.door.inbox.ended(failed=failed)


def collect(monkeypatch, seconds):
    """Let every place without a time of its own collect that long."""
    monkeypatch.setattr(
        record, "COLLECT_S", {record.MINE: seconds, record.GROUP: seconds}
    )


@pytest.fixture
def chat(monkeypatch):
    # What a test before this one left connected is no fault of this one.
    monkeypatch.setattr(connections, "_open", {})
    for module in (connections, delivery):
        monkeypatch.setattr(module, "FIRST_WAIT_S", 0.05)
    collect(monkeypatch, 0.05)
    chat = install_fake_chat(monkeypatch)
    chat.bot("token-1", "Ruby", "ann")
    chat.place("dm", alone=True)
    chat.place("#work", alone=False, where="Office")
    return chat


@pytest.fixture
async def house(tmp_path, chat):
    house = House(tmp_path / "chat", chat)
    await house.enter()
    yield house
    await house.leave()
    assert connections._open == {}, "nobody listens, so nothing is connected"
    await asyncio.sleep(0)
