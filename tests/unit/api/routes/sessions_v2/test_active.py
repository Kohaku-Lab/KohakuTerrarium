"""Sessions that run: started, listed in the old and the new form, changed, stopped."""

import asyncio

import pytest

from kohakuterrarium.api.deps import resolve_request_session_dir
from kohakuterrarium.api.routes.persistence.resume.coordinator import (
    conversation_coordination_key,
    resume_coordinator,
)
from kohakuterrarium.studio.persistence.live import ask_live


async def _json(asked, status=200):
    answer = await asked
    assert answer.status_code == status, answer.text
    return answer.json()


async def test_a_session_from_its_start_to_its_end(kt):
    http = kt.http
    started = await _json(
        http.post("/active/agents", json={"config_path": kt.config("alice")})
    )
    session, alice = started["session_id"], started["agent_id"]
    [agent] = await _json(http.get("/active/agents"))
    assert (agent["agent_id"], agent["graph_id"]) == (alice, session)
    assert await _json(http.get("/active/terrariums")) == []

    # By the id of the session or of the creature it is the same one.
    for named in (session, alice):
        assert (await _json(http.get(f"/active/{named}")))["session_id"] == session
        old = await _json(http.get(f"/active/agents/{named}"))
        assert (old["agent_id"], old["graph_creature_count"]) == (alice, 1)

    added = await _json(
        http.post(
            f"/active/{session}/creatures",
            json={"name": "bob", "config_path": kt.config("bob")},
        )
    )
    bob = added["creature_id"]
    assert await _json(http.get("/active/agents")) == []
    [team] = await _json(http.get("/active/terrariums"))
    assert team["terrarium_id"] == session and set(team["creatures"]) == {
        "alice",
        "bob",
    }

    for url in (f"agents/{bob}", f"{session}/creatures/{bob}"):
        name = url.split("/")[0]
        renamed = await _json(http.post(f"/active/{url}/rename", json={"name": name}))
        assert (renamed["creature_id"], renamed["name"]) == (bob, name)
    renamed = await _json(
        http.post(f"/active/terrariums/{session}/rename", json={"name": "Team"})
    )
    assert renamed == {"session_id": session, "name": "Team"}
    assert [row["name"] for row in await _json(http.get("/active"))] == ["Team"]

    gone = await _json(http.delete(f"/active/{session}/creatures/{bob}"))
    assert gone == {"status": "removed", "waiting": []}
    listed = await _json(http.get(f"/active/{session}/creatures"))
    assert [row["creature_id"] for row in listed] == [alice]
    assert (await http.delete(f"/active/{session}/creatures/{bob}")).status_code == 404

    stopped = await _json(http.delete(f"/active/agents/{alice}"))
    assert stopped == {"status": "stopped", "waiting": []}
    assert await _json(http.get("/active")) == []


@pytest.mark.parametrize("url", ["{}", "terrariums/{}"])
async def test_a_session_is_stopped_once(kt, url):
    session = await kt.start("alice")
    address = "/active/" + url.format(session)
    assert (await _json(kt.http.delete(address)))["status"] == "stopped"
    await _json(kt.http.delete(address), 404)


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


@pytest.mark.parametrize("inline", ["a: [", "- a", "channels: [{name: c}]"])
async def test_a_creature_written_in_the_request(kt, inline):
    session = await kt.start("alice")
    url = f"/active/{session}/creatures"
    body = {"name": "bob", "config_yaml": inline}
    await _json(kt.http.post(url, json=body), 400)
    body["config_yaml"] = "name: other\ninput: {type: none}\n"
    made = await _json(kt.http.post(url, json=body))
    bob = kt.engine.get_creature(made["creature_id"])
    # Who adds a creature here is the user.
    assert bob.name == "bob" and bob.is_privileged


async def test_the_model_of_the_creature_that_leads_a_team(kt, tmp_path):
    kt.config("boss")
    recipe = tmp_path / "team"
    recipe.mkdir()
    (recipe / "terrarium.yaml").write_text(
        "name: team\nroot: {name: boss, base_config: ../creatures/boss}\n"
        "creatures:\n  - {name: aide, base_config: ../creatures/boss}\n"
    )
    made = await _json(
        kt.http.post("/active/terrariums", json={"config_path": str(recipe)})
    )
    old = await _json(kt.http.get(f"/active/terrariums/{made['terrarium_id']}"))
    boss = old["creatures"]["root"]
    assert old["has_root"] and old["running"]
    assert old["root_context_window"] == boss["context_window"]
    assert old["root_max_context"] == boss["max_context"] > 0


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


async def test_nothing_is_stopped_while_its_conversation_is_being_opened(kt, tmp_path):
    session = await kt.start("alice")
    conversation = await ask_live(kt.service, "sessions.conversation_id", session)
    app = kt.http._transport.app
    app.dependency_overrides[resolve_request_session_dir] = lambda: tmp_path
    started, release = asyncio.Event(), asyncio.Event()

    async def resume():
        started.set()
        await release.wait()

    key = conversation_coordination_key(conversation or session, tmp_path)
    opening = asyncio.create_task(
        resume_coordinator.run(key, resume, intent="resume:_host")
    )
    await started.wait()
    try:
        await _json(kt.http.delete(f"/active/{session}"), 409)
        assert kt.engine.list_creatures()
    finally:
        release.set()
        await opening
