"""``modules/chat_app/base.py``."""

import pytest

from kohakuterrarium.modules.chat_app import ChatApp, ChatFile, ChatRefused, NotNow


class Small(ChatApp):
    """What a class has to bring at least."""

    async def check(self): ...

    def receive(self): ...

    async def send(self, place, message, key): ...

    async def history(self, place, after): ...


async def test_what_a_class_need_not_bring():
    app = Small("token")
    assert (await app.describe("p1")).name == "p1"
    assert not (await app.describe("p1")).alone, "unknown readers: not private"
    with pytest.raises(ChatRefused):
        await app.fetch(ChatFile("a.txt"))
    await app.typing("p1")
    await app.close()


def test_errors_say_what_to_do():
    assert str(ChatRefused("It is wrong.", "Click here.")) == "It is wrong. Click here."
    assert str(ChatRefused("It is wrong.")) == "It is wrong."
    assert NotNow().again_in is None and str(NotNow())
