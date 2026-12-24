"""Starts on a worker whose line breaks before they are answered."""

import asyncio

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import StartCutOffError
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.creature import ctl
from kohakuterrarium.studio.setup.approvals import choose as choose_approvals
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.creature.host import Creature
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


@pytest.fixture
def team(tmp_path):
    folder = tmp_path / "team"
    folder.mkdir()
    (folder / "team.yaml").write_text(
        "terrarium:\n  name: team\n  creatures:\n"
        "    - {name: one, system_prompt: x}\n"
        "    - {name: two, system_prompt: x}\n"
    )
    return str(folder / "team.yaml")


def _cut_during_start(one, monkeypatch, *, name):
    """The line breaks while the creature ``name`` is being started on the worker."""
    really_start, cut = Creature.start, []

    async def start(creature):
        if creature.name == name and not cut:
            cut.append(creature)
            await one.leave()
        await really_start(creature)

    monkeypatch.setattr(Creature, "start", start)


def _runs(one):
    return {c.name: c.is_running for c in one.engine.list_creatures()}


async def _listed(one):
    """Creatures of each session the server lists, and whether they run."""
    found = []
    for listing in lifecycle.list_sessions(one.service):
        session = await lifecycle.get_session_async(one.service, listing.session_id)
        found.append({c["name"]: c["running"] for c in session.creatures})
    return found


@pytest.mark.parametrize("watched", [True, False])
async def test_a_creature_that_did_start_is_there_when_its_machine_is_back(
    tmp_path, monkeypatch, watched
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        choose_approvals(ask=True)
        _cut_during_start(one, monkeypatch, name="new")
        folder = tmp_path / "new"
        folder.mkdir()
        (folder / "config.yaml").write_text("name: new\nsystem_prompt: x\n")
        wanted = {"config_path": str(folder), "on_node": "w1", "watched": watched}
        answer = await one.http.post("/sessions/active/creature", json=wanted)
        assert answer.status_code == 502
        told = answer.json()
        assert (told["code"], told["machine"]) == ("start_cut_off", "w1")
        assert "w1" in told["detail"]
        await one.come_back()
        await wait_until(lambda: lifecycle.list_sessions(one.service), timeout=10)
        assert await _listed(one) == [{"new": True}]


async def test_the_creature_a_cut_off_team_did_not_reach_can_be_started(
    tmp_path, monkeypatch, team
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        choose_approvals(ask=True)
        _cut_during_start(one, monkeypatch, name="one")
        with pytest.raises(StartCutOffError):
            await lifecycle.start_terrarium(
                one.service, config_path=team, on_node="w1", watched=True
            )
        await one.come_back()
        await wait_until(lambda: lifecycle.list_sessions(one.service), timeout=10)
        assert await _listed(one) == [{"one": True, "two": False}]
        [session] = lifecycle.list_sessions(one.service)
        two = next(c for c in one.engine.list_creatures() if c.name == "two")
        await ctl.start(one.service, session.session_id, two.creature_id)
        assert await _listed(one) == [{"one": True, "two": True}]


@pytest.mark.parametrize("kind", ["creature", "team"])
async def test_nothing_starts_later_without_the_approvals_it_was_to_get(
    tmp_path, monkeypatch, team, kind
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        choose_approvals(ask=True)
        toggle = one.service.toggle_plugin

        async def cut(*args):
            await one.leave()
            return await toggle(*args)

        monkeypatch.setattr(one.service, "toggle_plugin", cut)
        with pytest.raises(StartCutOffError):
            if kind == "team":
                await lifecycle.start_terrarium(
                    one.service, config_path=team, on_node="w1", watched=True
                )
            else:
                await lifecycle.start_creature(
                    one.service,
                    config=AgentConfig(name="new"),
                    on_node="w1",
                    watched=True,
                )
        assert _runs(one) and not any(_runs(one).values())
        await one.come_back()
        await wait_until(lambda: not _runs(one), timeout=10)


async def test_a_creature_joining_a_session_there_is_told_of_as_one(
    tmp_path, monkeypatch, team
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        session = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="first"), on_node="w1"
        )
        folder = tmp_path / "member"
        folder.mkdir()
        (folder / "config.yaml").write_text("name: second\nsystem_prompt: x\n")
        config = CreatureConfig(
            name="second",
            config_data={"name": "second", "base_config": str(folder)},
            base_dir=folder,
        )
        _cut_during_start(one, monkeypatch, name="second")
        with pytest.raises(StartCutOffError) as told:
            await lifecycle.add_creature(
                one.service, session.session_id, config, watched=True
            )
        assert told.value.payload()["code"] == "add_cut_off"
        await one.come_back()
        await wait_until(lambda: _runs(one).get("second"), timeout=10)
        await asyncio.sleep(0)
        assert await _listed(one) == [{"first": True, "second": True}]


async def test_a_machine_that_was_away_all_along_is_no_start_cut_off(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        await one.leave()
        with pytest.raises(KeyError):
            await lifecycle.start_creature(
                one.service, config=AgentConfig(name="new"), on_node="w1"
            )
