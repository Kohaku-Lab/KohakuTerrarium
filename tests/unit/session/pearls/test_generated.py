"""Unit tests for :mod:`kohakuterrarium.session.pearls.generated`."""

import hashlib

import pytest

from kohakuterrarium.session.pearls.generated import (
    Made,
    Place,
    keep_generated,
    place_of,
    short_title,
)
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.session.store import SessionStore
from tests.helpers.pearl_agents import RecordedAgent

HOUSE, CART, STRANGE = (hashlib.sha256(b).hexdigest() for b in (b"h", b"c", b"?"))


@pytest.fixture
def agent(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    yield RecordedAgent(store)
    store.close()


def _picture(store, body, name="pic one.png"):
    rel = f"generated_images/{hashlib.sha256(body).hexdigest()}/{name}"
    store.write_artifact(rel, body)
    return rel


async def _pearls(agent):
    await agent.recorder.drain()
    return list_pearls(agent.session_store, "alice")


@pytest.mark.parametrize(
    ("made", "of", "title"),
    [
        ({}, None, "in green"),
        ({"title": "Bell"}, None, "Bell"),
        # Named, it is that one, whatever else it was made from.
        ({"pearl": "cart"}, "cart", "Cart"),
        ({"pearl": "cart", "title": "Blue cart"}, "cart", "Blue cart"),
        ({"pearl": "cart", "sources": (CART, HOUSE)}, "cart", "Cart"),
        # Without a name or a title it goes by what it was made from.
        ({"sources": (CART,)}, "cart", "Cart"),
        ({"sources": (CART, STRANGE)}, "cart", "Cart"),
        ({"sources": (CART, HOUSE)}, None, "in green"),
        ({"sources": (STRANGE,)}, None, "in green"),
        # A title of its own makes a sibling: one icon after the look of another.
        ({"title": "Bell", "sources": (HOUSE,)}, None, "Bell"),
        ({"kind": "video", "sources": (HOUSE,)}, None, "in green"),
    ],
)
async def test_a_picture_is_the_next_version_or_a_new_one(agent, made, of, title):
    for body, name in ((b"h", "House"), (b"c", "Cart")):
        rel = _picture(agent.session_store, body)
        await keep_generated(agent, [rel], Place(name))
    ids = {p["title"].lower(): p["pearl_id"] for p in await _pearls(agent)}
    if "pearl" in made:
        made = {**made, "pearl": ids[made["pearl"]]}
    place = await place_of(agent, Made(prompt="in green", **made))
    assert (place.title, place.pearl_id) == (title, ids.get(of, ""))
    rel = _picture(agent.session_store, b"new")
    said = await keep_generated(agent, [rel], place)
    pearls = await _pearls(agent)
    assert len(pearls) == (2 if of else 3)
    [kept] = [p for p in pearls if p["versions"][-1]["artifact"] == rel]
    assert f'{kept["pearl_id"]} "{title}" version {len(kept["versions"])}' in said
    assert (agent.session_store.artifacts_dir / rel).as_posix() in said


async def test_several_at_once_are_a_pearl_each_and_what_is_gone_is_none(agent):
    store = agent.session_store
    pair = [_picture(store, b"1"), _picture(store, b"2"), "generated_images/gone.png"]
    said = await keep_generated(agent, pair, Place("pair"))
    assert [p["title"] for p in await _pearls(agent)] == ["pair", "pair"]
    assert said.count('"pair" version 1') == 2


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("  a red\n fox ", "a red fox"),
        ("four " * 11 + "ends, here", "four " * 11 + "ends"),
        ("x" * 90, "x" * 60),
        ("台北跨年音樂會" * 9, ("台北跨年音樂會" * 9)[:60]),
    ],
)
def test_a_title_ends_at_a_word(text, title):
    assert short_title(text) == title
