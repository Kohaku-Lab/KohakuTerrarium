"""Unit tests for :mod:`kohakuterrarium.session.pearls.generated`."""

import hashlib

import pytest

from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.session.pearls.generated import content_digest, keep_generated
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.session.pearls.record import new_version, publish_version
from kohakuterrarium.session.store import SessionStore
from tests.helpers.pearl_agents import RecordedAgent


@pytest.fixture
def agent(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    yield RecordedAgent(store)
    store.close()


def _picture(store, body):
    digest = hashlib.sha256(body).hexdigest()
    rel = f"generated_images/{digest}/pic one.png"
    return digest, artifact_served_url(store, rel, store.write_artifact(rel, body))


async def _pearls(agent):
    await agent.recorder.drain()
    return list_pearls(agent.session_store, "alice")


async def test_a_picture_made_from_one_of_a_pearl_is_its_next_version(agent):
    store = agent.session_store
    first, url = _picture(store, b"one")
    assert content_digest(url) == first
    await keep_generated(agent, [url], "a  red\nfox " + "x" * 80)
    await keep_generated(agent, [_picture(store, b"two")[1]], "blue", [first])
    (pearl,) = await _pearls(agent)
    assert pearl["kind"] == "image" and pearl["surface"] == "chat"
    assert [v["change"]["kind"] for v in pearl["versions"]] == ["made", "edited"]
    made = pearl["versions"][0]
    assert made["title"].startswith("a red fox x") and len(made["title"]) == 60
    assert made["size"] == 3 and made["artifact"].endswith("pic one.png")


async def test_a_picture_made_from_one_on_the_canvas_leaves_it_there(agent):
    store = agent.session_store
    digest, url = _picture(store, b"one")
    rel = url.split("/artifacts/")[1].replace("%20", " ")
    made = new_version("i_1", "image", "a.png", rel, media_type="image/png")
    await publish_version(agent, made)
    await keep_generated(agent, [_picture(store, b"two")[1]], "blue", [digest])
    (pearl,) = await _pearls(agent)
    assert pearl["surface"] == "canvas" and len(pearl["versions"]) == 2


async def test_several_sources_or_results_and_unknown_ones_are_new_pearls(agent):
    store = agent.session_store
    first, url = _picture(store, b"one")
    await keep_generated(agent, [url], "one")
    others = [_picture(store, body)[1] for body in (b"2", b"3", b"4", b"5")]
    await keep_generated(agent, others[:2], "pair", [first])
    await keep_generated(agent, others[2:3], "mix", [first, first])
    await keep_generated(agent, others[3:], "", ["0" * 64])
    pearls = await _pearls(agent)
    assert [p["title"] for p in pearls] == ["one", "pair", "pair", "mix", "pic one.png"]


async def test_what_is_not_stored_is_left_alone(agent):
    await keep_generated(agent, ["data:image/png;base64,AA", "https://x/y.png"], "t")
    await keep_generated(agent, ["/api/sessions/s/artifacts/gone.png"], "t")
    assert await _pearls(agent) == []
    agent.session_store, store = None, agent.session_store
    await keep_generated(agent, ["/api/sessions/s/artifacts/a.png"], "t")
    agent.session_store = store
