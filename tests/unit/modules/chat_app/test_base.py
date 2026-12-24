"""``modules/chat_app/base.py``."""

import pytest

from kohakuterrarium.modules.chat_app import (
    FILES,
    REACT,
    REPLY,
    ChatApp,
    ChatFile,
    ChatRefused,
    NotNow,
)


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


def test_an_app_that_declares_nothing_keeps_what_it_has():
    """Classes written before ``can`` go on sending files and reactions."""

    class Reacting(Small):
        async def react(self, place, message, emoji): ...

    class Declared(Reacting):
        can = frozenset({REPLY})

    assert Small.can == {FILES} and Small.actions == ()
    assert Reacting.can == {FILES, REACT}
    assert Declared.can == {REPLY}, "what is declared counts"


def test_errors_say_what_to_do():
    assert str(ChatRefused("It is wrong.", "Click here.")) == "It is wrong. Click here."
    assert str(ChatRefused("It is wrong.")) == "It is wrong."
    assert NotNow().again_in is None and str(NotNow())
