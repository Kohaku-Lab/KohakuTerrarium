"""A team on two machines as one thing: branched as a whole, and under the host's limits."""

import asyncio
import time
from pathlib import Path

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.teams.teams import parts_of
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.spawn import budget
from kohakuterrarium.terrarium.spawn.settings import SpawnSettings, save_settings
from kohakuterrarium.terrarium.tools.spawn.spawn import GroupAddNodeTool
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.machines.two_workers import read_by
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(90)


async def _team(one, folder: Path):
    """``lead`` here, privileged, and ``scout`` on w1, which it started."""
    folder.mkdir()
    (folder / "config.yaml").write_text("name: scout\n", encoding="utf-8")
    made = await lifecycle.start_creature(one.service, config=AgentConfig(name="lead"))
    lead = one.node.engine.get_creature(made.creatures[0]["creature_id"])
    context = ToolContext(
        agent_name="lead",
        creature_id=lead.creature_id,
        session=None,
        working_dir=None,
        environment=lead.agent.environment,
    )
    args = {"config_path": str(folder), "machine": "w1"}
    done = await GroupAddNodeTool()._execute(args, context=context)
    assert done.error is None, done.error
    [scout] = one.engine.list_creatures()
    await one.service.connect(lead.creature_id, scout.creature_id, channel="talk")
    return lead, scout


def _said(path: Path) -> list[str]:
    """What the user said in a saved session, in order."""
    store = SessionStore.open_to_read(path)
    try:
        return [
            str(event["content"])
            for _key, event in store.get_all_events()
            if event["type"] == "user_message"
        ]
    finally:
        store.close(update_status=False)


def _recorded(path: Path) -> list[dict]:
    """The creatures in the graph record of a saved session."""
    store = SessionStore.open_to_read(path)
    try:
        return store.meta["live_graph_manifest"]["creatures"]
    finally:
        store.close(update_status=False)


async def test_a_team_is_branched_as_a_whole(tmp_path, monkeypatch):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        lead, scout = await _team(one, tmp_path / "scout")
        for creature, text in (
            (lead, "plan the harbour"),
            (scout, "plan the pier"),
            (lead, "and the lighthouse"),
            (scout, "and the quay"),
        ):
            await creature.agent.run(text)
            # What came before what is told by the clock, which moves in steps.
            over = time.time() + 0.05
            await wait_until(lambda: time.time() > over)
        # Its name is that of its file, which the host has for the page.
        name = Path(lead.agent.session_store.path).name.split(".kohakutr")[0]

        async def fork(**at) -> dict[str, list[str]]:
            """By machine what the user had said in each part of the new team."""
            answer = await one.http.post(f"/sessions/{name}/fork", json=at)
            assert answer.status_code == 201, answer.text
            fork.made = answer.json()
            path = Path(fork.made["path"])
            parts = await asyncio.to_thread(parts_of, path, one.folders.exact)
            return {part.node: _said(part.path) for part in parts}

        assert await fork(at_turn=1) == {"_host": ["plan the harbour"], "w1": []}
        up_to_the_pier = {"_host": ["plan the harbour"], "w1": ["plan the pier"]}
        assert await fork(at_turn=1, agent="scout@w1") == up_to_the_pier
        assert fork.made["on_node"] == ""

        # Who is taken out right after a turn was there at its end, also when the clock
        # has not moved since.
        helper = await one.node.engine.add_creature(
            AgentConfig(name="helper"),
            graph=lead.graph_id,
            parent_creature_id=scout.creature_id,
        )
        await lead.agent.run("and the crane")
        await fork(at_turn=3)
        [end] = [
            event["ts"]
            for _key, event in lead.agent.session_store.get_all_events()
            if event["event_id"] == fork.made["fork_point"]
        ]
        with monkeypatch.context() as clock:
            clock.setattr(time, "time", lambda: end)
            await one.node.engine.remove_creature(helper)
        await fork(at_turn=3)
        team = {
            part.node: {one["name"]: one for one in _recorded(part.path)}
            for part in await asyncio.to_thread(
                parts_of, Path(fork.made["path"]), one.folders.exact
            )
        }
        assert list(team["_host"]) == ["lead", "helper"]
        creator = team["w1"]["scout"]["creature_id"]
        assert team["_host"]["helper"]["parent_elsewhere"] == creator
        assert await fork(at_turn=1, agent="scout@w1") == up_to_the_pier

        # The copy runs beside the first team, and each hears its own.
        before = {lead.creature_id, scout.creature_id}
        answer = await one.http.post(f"/sessions/{fork.made['name']}/resume", json={})
        assert answer.status_code == 200, answer.text
        everybody = {c.creature_id: c for c in await one.service.list_creatures()}
        copies = {c.name: c for cid, c in everybody.items() if cid not in before}
        assert set(copies) == {"lead", "scout"} and before < everybody.keys()
        assert copies["scout"].parent_creature_id == copies["lead"].creature_id
        engines = {"lead": one.node.engine, "scout": one.engine}
        lead2, scout2 = (
            engines[who].get_creature(copies[who].creature_id) for who in engines
        )
        for sender, text in ((lead, "to the first"), (lead2, "to the second")):
            await sender.agent.environment.shared_channels.get("talk").send(
                ChannelMessage(
                    sender="lead", sender_id=sender.creature_id, content=text
                )
            )
        await wait_until(lambda: "to the first" in read_by(scout), timeout=20)
        await wait_until(lambda: "to the second" in read_by(scout2), timeout=20)
        assert "to the second" not in read_by(scout)
        assert "to the first" not in read_by(scout2)

        # Also from what is saved, once nothing of it runs.
        await lifecycle.stop_session(one.service, lead.graph_id)
        await wait_until(
            lambda: scout.creature_id
            not in {c.creature_id for c in one.engine.list_creatures()},
            timeout=20,
        )
        whole = await fork(at_turn=2)
        assert whole == {
            "_host": ["plan the harbour", "and the lighthouse"],
            "w1": ["plan the pier"],
        }


async def test_the_limits_of_the_host_hold_on_a_worker(tmp_path, monkeypatch):
    # What the settings of the worker's own computer say.
    monkeypatch.setattr(budget, "load_settings", lambda: SpawnSettings(first=99))
    async with host_and_worker(tmp_path, monkeypatch) as one:
        _lead, scout = await _team(one, tmp_path / "scout")
        await wait_until(lambda: budget.spawn_limit(scout) == 16)
        save_settings({"first": 3})
        await wait_until(lambda: budget.spawn_limit(scout) == 3)
        # What is set while it is away holds as soon as it is back.
        await one.leave()
        save_settings({"first": 5})
        await one.come_back()
        await wait_until(lambda: budget.spawn_limit(scout) == 5)
