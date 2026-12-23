"""Emoji by name: where a name is one, which names are told, and lost pictures."""

import pytest

from kohakuterrarium.modules.chat_app import ChatSymbol, replace_tokens
from kohakuterrarium.studio.chat.record import MINE, Place
from kohakuterrarium.studio.chat.symbols import shelf
from kohakuterrarium.studio.chat.symbols.shelf import SymbolShelf
from kohakuterrarium.testing.chat_app import FakeChatApp

CODES = {":cat:": "<:cat:1>", ":cat_2:": "<a:cat_2:2>", ":30:": "<:30:3>"}


@pytest.mark.parametrize(
    ("text", "sent"),
    [
        ("hi :cat:!", "hi <:cat:1>!"),
        (":cat::cat_2:", "<:cat:1><a:cat_2:2>"),
        ("看:cat:吧", "看<:cat:1>吧"),
        ("**:cat:** and [:cat:](https://a.b/:cat:)", None),
        ("at 10:30:00", "at 10:30:00"),
        ("`:cat:` ``a ` :cat:`` :dog:", "`:cat:` ``a ` :cat:`` :dog:"),
        ("```py\n:cat:\n```\n:cat:", "```py\n:cat:\n```\n<:cat:1>"),
        ("```\n:cat: is cut here", "```\n:cat: is cut here"),
        ("https://a.b/:cat:/x <:cat:9>", "https://a.b/:cat:/x <:cat:9>"),
    ],
)
def test_where_a_name_becomes_an_emoji(text: str, sent: str | None) -> None:
    if sent is None:
        sent = "**<:cat:1>** and [<:cat:1>](https://a.b/:cat:)"
    assert replace_tokens(text, CODES) == sent


def _place() -> Place:
    return Place(link="l", id="1", address="dm", where="", kind=MINE)


async def test_the_names_told_change_only_with_the_emoji(tmp_path, monkeypatch) -> None:
    """Using one must not rewrite the prompt, or every message misses the cache."""
    monkeypatch.setattr(shelf, "TOLD", 2)
    app, kept, place = FakeChatApp("t"), SymbolShelf(tmp_path), _place()
    there = [ChatSymbol(f":{name}:", name) for name in "cab"]
    assert kept.offer("fake", app, place, there)
    assert place.names == [":a:", ":b:"]
    await kept.take("fake", app, there[0])
    assert not kept.offer("fake", app, place, there[::-1])
    assert place.names == [":a:", ":b:"]
    assert kept.offer("fake", app, place, [*there, ChatSymbol(":d:", "d")])
    assert place.names == [":a:", ":c:"], "the used one is among the first"


async def test_a_picture_that_cannot_be_had_leaves_the_name(tmp_path) -> None:
    app, kept = FakeChatApp("t"), SymbolShelf(tmp_path)
    app.chat.pictures.clear()
    symbol = ChatSymbol("[sticker: Wave]", "s1", ref="s1", about="Wumpus waves")
    row = await kept.take("fake", app, symbol)
    assert (row["token"], row["view"]) == ("[sticker: Wave]", "")
    assert row["about"] == "Wumpus waves"
    assert kept.show() == []
