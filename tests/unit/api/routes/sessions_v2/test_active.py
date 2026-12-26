"""Sessions that run: found, refused, and how many a creature in one may spawn."""

import pytest


async def _json(asked, status=200):
    answer = await asked
    assert answer.status_code == status, answer.text
    return answer.json()


async def test_a_session_is_found_by_its_id_and_by_that_of_its_creature(kt):
    session = await kt.start("alice")
    [alice] = kt.engine.list_creatures()
    for named in (session, alice.creature_id):
        assert (await _json(kt.http.get(f"/active/{named}")))["session_id"] == session
        old = await _json(kt.http.get(f"/active/agents/{named}"))
        assert old["agent_id"] == alice.creature_id


@pytest.mark.parametrize(
    "url", ["creature", "terrarium", "agents", "terrariums", "{}/creatures"]
)
async def test_what_cannot_be_started_is_a_400(kt, tmp_path, url):
    session = await kt.start("alice")
    for path in ("none", "broken"):
        (tmp_path / "broken").mkdir(exist_ok=True)
        (tmp_path / "broken" / "config.yaml").write_text("tools: [7, {}]\n")
        body = {"config_path": str(tmp_path / path), "name": "x"}
        await _json(kt.http.post(f"/active/{url.format(session)}", json=body), 400)
    assert len(kt.engine.list_creatures()) == 1


async def test_how_many_a_creature_may_spawn(kt):
    session = await kt.start("alice")
    [alice] = kt.engine.list_creatures()
    alice.is_privileged = False
    url = f"/active/{session}/creatures/{alice.creature_id}/spawn"
    changed = await _json(kt.http.put(url, json={"limit": 5, "ratio": 0.25}))
    assert changed["spawn"] == {
        "generation": 1,
        "limit": 5,
        "child_limit": 4,
        "first": 16,
        "ratio": 0.25,
    }
    for said, limit in (("unlimited", None), ("default", 16)):
        answer = await _json(kt.http.put(url, json={"limit": said}))
        assert answer["spawn"]["limit"] == limit
    await _json(kt.http.put(url, json={}), 400)
    for bad in ({"limit": -1}, {"first": "many"}, {"ratio": 1.5}):
        await _json(kt.http.put(url, json=bad), 422)
    alice.is_privileged = True
    await _json(kt.http.put(url, json={"limit": 3}), 400)
