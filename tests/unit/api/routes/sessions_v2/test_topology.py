"""Channels and merges of running sessions."""

import pytest


async def _json(asked, status=200):
    answer = await asked
    assert answer.status_code == status, answer.text
    return answer.json()


@pytest.fixture
async def team(kt):
    """alice and bob in one session, joined by the channel ``chat``."""
    kt.session = await kt.start("alice")
    other = await kt.start("bob")
    kt.alice, kt.bob = kt.engine.list_creatures()
    merged = await _json(
        kt.http.post(
            f"/topology/{kt.session}/merge/{other}", params={"channel": "chat"}
        )
    )
    assert merged["merged"]
    kt.session = merged["session_id"]
    kt.url = f"/topology/{kt.session}"
    return kt


async def test_a_change_of_a_channel_touches_only_what_it_names(team):
    http, work = team.http, f"{team.url}/channels/work"
    body = {"name": "work", "description": "old"}
    await _json(http.post(f"{team.url}/channels", json=body))
    wire = f"{team.url}/creatures/{team.bob.creature_id}/wire"
    await _json(http.post(wire, json={"channel": "work", "direction": "listen"}))
    closed = await _json(http.patch(work, json={"closed": True}))
    assert (closed["closed"], closed["description"]) == (True, "old")
    await _json(http.patch(work, json={"description": "new"}))
    one = await _json(http.get(work))
    assert (one["closed"], one["description"]) == (True, "new")
    assert [(line["name"], line["joined"]) for line in one["attendance"]] == [
        ("bob", True)
    ]
    assert (await _json(http.delete(work)))["removed"] == "work"
    await _json(http.delete(work), 404)
    await _json(http.patch(work, json={}), 404)


async def test_a_new_name_for_a_channel(team):
    await team.engine.add_channel(team.session, "private", direct=True)
    http, url = team.http, f"{team.url}/channels/chat/rename"
    for bad in ("", "   ", "a:b", "x" * 65):
        await _json(http.post(url, json={"name": bad}), 400)
    for taken in ("private", "bob"):
        refused = await _json(http.post(url, json={"name": taken}), 409)
        assert refused["code"] == "name_taken" and "detail" in refused
    for name in ("chat", " news "):
        assert await _json(http.post(url, json={"name": name})) == {
            "name": name.strip()
        }
    assert "news" in team.bob.listen_channels
    await _json(http.post(url, json={"name": "other"}), 404)
    direct = http.post(f"{team.url}/channels/private/rename", json={"name": "other"})
    assert (await _json(direct, 409))["code"] == "direct_channel_unsupported"


async def test_a_message_of_several_parts_and_an_answer_to_it(team):
    url = f"{team.url}/channels/chat"
    parts = [
        {"type": "text", "text": "look at this"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
    ]
    first = await _json(
        team.http.post(f"{url}/send", json={"content": parts, "sender": "human"})
    )
    assert first["status"] == "sent"
    body = {"content": "seen", "sender": "human", "reply_to": first["message_id"]}
    await _json(team.http.post(f"{url}/send", json=body))
    channel = team.engine._environments[team.session].shared_channels.get("chat")
    picture, answer = channel.history[-2:]
    assert picture.content[0] == parts[0]
    assert picture.content[1]["image_url"]["url"].startswith("data:")
    assert answer.reply_to == first["message_id"]


async def test_joining_and_parting(kt):
    first, _ = await kt.start("alice"), await kt.start("bob")
    alice, bob = (one.creature_id for one in kt.engine.list_creatures())
    pair = {"sender": alice, "receiver": bob}
    # A creature of another session is reached by its id, never by its name.
    named = {**pair, "receiver": "bob"}
    await _json(kt.http.post(f"/topology/{first}/connect", json=named), 404)
    await _json(kt.http.post(f"/topology/{first}/disconnect", json=pair), 404)
    joined = await _json(
        kt.http.post(f"/topology/{first}/connect", json={**pair, "channel": "link"})
    )
    assert joined["channel"] == "link"
    [session] = {one.graph_id for one in kt.engine.list_creatures()}
    parted = await _json(kt.http.post(f"/topology/{session}/disconnect", json=pair))
    assert parted["channels"] == ["link"]
    assert len({one.graph_id for one in kt.engine.list_creatures()}) == 2


async def test_one_creature_comes_to_a_channel_of_another_session(team):
    """Only it is wired, and only the way that was asked."""
    guest_of = await team.start("carol")
    [carol] = [one for one in team.engine.list_creatures() if one.name == "carol"]
    asked = {"channel": "chat", "creature": carol.creature_id, "direction": "listen"}
    url = f"/topology/{team.session}/merge/{guest_of}"
    before = [
        (one.listen_channels[:], one.send_channels[:]) for one in (team.alice, team.bob)
    ]
    assert (await _json(team.http.post(url, params=asked)))["merged"]
    assert ("chat" in carol.listen_channels, "chat" in carol.send_channels) == (
        True,
        False,
    )
    after = [(one.listen_channels, one.send_channels) for one in (team.alice, team.bob)]
    assert after == before
    await _json(team.http.post(url, params={"creature": "carol"}), 400)
