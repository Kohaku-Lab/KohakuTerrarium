"""Starts on a worker whose line breaks before they are answered."""

import asyncio

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import UnansweredError
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.creature import ctl
from kohakuterrarium.studio.setup.approvals import choose as choose_approvals
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.creature.host import Creature
from tests.helpers.machines.host_and_worker import host_and_worker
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


def _changed_requests(one, monkeypatch, change):
    """Every request of the server goes out as ``change(type, request)`` leaves it."""
    ask = one.service.host.request

    async def request(**wanted):
        change(wanted["type"], wanted)
        return await ask(**wanted)

    monkeypatch.setattr(one.service.host, "request", request)


def _as_to_an_older_worker(_type, wanted):
    """An older one reads no module defaults: it only adds what it is to start."""
    for new in ("defaults", "start_prepared"):
        wanted["body"].pop(new, None)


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
    for listing in (await one.http.get("/sessions/active")).json():
        session = await lifecycle.get_session_async(one.service, listing["session_id"])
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


async def test_the_creature_an_older_worker_did_not_reach_can_be_started(
    tmp_path, monkeypatch, team
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        choose_approvals(ask=True)
        _changed_requests(one, monkeypatch, _as_to_an_older_worker)
        _cut_during_start(one, monkeypatch, name="one")
        with pytest.raises(UnansweredError):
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


def _saved(one):
    folders = (one.there, one.sessions)
    return {path for folder in folders for path in folder.rglob("*.kohakutr")}


async def _start(one, kind, team):
    if kind == "team":
        wanted = {"config_path": team, "on_node": "w1", "watched": True}
        return await lifecycle.start_terrarium(one.service, **wanted)
    config = AgentConfig(name="new")
    return await lifecycle.start_creature(
        one.service, config=config, on_node="w1", watched=True
    )


@pytest.mark.parametrize("kind", ["creature", "team"])
async def test_what_starts_after_the_line_broke_asks_before_changes(
    tmp_path, monkeypatch, team, kind
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        choose_approvals(ask=True)
        load, cut = PluginManager.load_pending, []

        async def cut_then_load(plugins):
            if not cut:
                cut.append(True)
                await one.leave()
            await load(plugins)

        monkeypatch.setattr(PluginManager, "load_pending", cut_then_load)
        with pytest.raises(UnansweredError):
            await _start(one, kind, team)
        await wait_until(lambda: _runs(one) and all(_runs(one).values()), timeout=10)
        for creature in one.engine.list_creatures():
            assert creature.agent.plugins.is_enabled("permgate")


@pytest.mark.parametrize("kind", ["creature", "team"])
async def test_a_start_that_cannot_ask_before_changes_leaves_nothing(
    tmp_path, monkeypatch, team, kind
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        choose_approvals(ask=True)

        async def fail(*_args):
            raise RuntimeError("no such plugin")

        monkeypatch.setattr(PluginManager, "load_pending", fail)
        with pytest.raises(Exception, match="no such plugin"):
            await _start(one, kind, team)
        await wait_until(lambda: not _saved(one), timeout=10)
        assert not _runs(one)
        # A worker that answers one reading of the list late is asked again by the next.
        async with asyncio.timeout(10):
            while await _listed(one):
                await asyncio.sleep(0.02)


@pytest.mark.parametrize("kind", ["creature", "team"])
async def test_a_worker_that_only_adds_starts_nothing_without_the_approvals(
    tmp_path, monkeypatch, team, kind
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        choose_approvals(ask=True)
        _changed_requests(one, monkeypatch, _as_to_an_older_worker)
        session = await _start(one, kind, team)
        assert all(_runs(one).values())
        await lifecycle.stop_session(one.service, session.session_id)
        toggle = one.service.toggle_plugin

        async def cut(*args, **how):
            await one.leave()
            return await toggle(*args, **how)

        monkeypatch.setattr(one.service, "toggle_plugin", cut)
        with pytest.raises(UnansweredError):
            await _start(one, kind, team)
        assert _runs(one) and not any(_runs(one).values())
        await one.come_back()
        await wait_until(lambda: not _runs(one), timeout=10)


@pytest.mark.parametrize("kind", ["creature", "team"])
async def test_a_start_that_takes_long_is_told_as_slow_and_listed_once_it_is_done(
    tmp_path, monkeypatch, team, kind
):
    def hurried(type_, wanted):
        if type_ in ("add_creature", "apply_recipe"):
            wanted["timeout"] = 0.5

    async with host_and_worker(tmp_path, monkeypatch) as one:
        really_start, go_on = Creature.start, asyncio.Event()

        async def start(creature):
            await go_on.wait()
            await really_start(creature)

        monkeypatch.setattr(Creature, "start", start)
        _changed_requests(one, monkeypatch, hurried)
        with pytest.raises(UnansweredError) as told:
            await _start(one, kind, team)
        assert told.value.payload()["code"] == "start_slow"
        assert str(told.value).startswith("w1 takes long to start this session")
        go_on.set()
        members = {"one": True, "two": True} if kind == "team" else {"new": True}
        await wait_until(lambda: _runs(one) == members, timeout=10)
        assert await _listed(one) == [members]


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
        with pytest.raises(UnansweredError) as told:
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
