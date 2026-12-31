"""Which laboratory versions fit together, through real sockets."""

import asyncio
from functools import partial

import httpx
import pytest
from fastapi import HTTPException

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.host_paths import HostPaths
from kohakuterrarium.api.caller.work_folders import WorkFolders
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal import client as client_module
from kohakuterrarium.laboratory._internal.app.rights import HOST, WorkerRights
from kohakuterrarium.laboratory._internal.client import (
    AuthFailedError,
    ProtocolMismatchError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory._internal.protocol import (
    LAB_PROTOCOL_VERSION,
    host_can_serve,
)
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.machines.answers import TerrariumEventsAdapter
from kohakuterrarium.studio.sessions.creature.asking import asking_of
from kohakuterrarium.studio.sessions.module_defaults import initialize_modules
from kohakuterrarium.terrarium.events import EventFilter, EventKind
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from tests.helpers.machines.lab_sockets import join, laboratory, make_older
from tests.helpers.machines.two_workers import read_by, team_of_two, two_workers
from tests.helpers.waiting import wait_for_answer, wait_until

pytestmark = pytest.mark.timeout(60)

MAJOR, MINOR = map(int, LAB_PROTOCOL_VERSION.split("."))
NEWER = f"{MAJOR}.{MINOR + 1}"


def test_a_worker_fits_a_host_that_is_as_new_or_newer():
    assert host_can_serve("1.1", "1.1")
    assert host_can_serve("1.9", "1.10")
    assert host_can_serve("1.9", "2.0")
    assert not host_can_serve("1.10", "1.9")
    assert not host_can_serve("2.0", "1.9")
    assert not host_can_serve("new", "1.9")


# What the hosts of a laboratory version let their workers ask for. A new entry goes
# below a new LAB_PROTOCOL_VERSION, or here when workers do without the answer.
ASKED_OF_HOSTS = {
    "1.1": {
        "studio.fork": "team",
        "studio.identity": "get_api_key get_codex_token get_compact_model"
        " get_default_model get_pictures get_profile get_session_summary note_key",
        "studio.sessions": "known",
        "terrarium.broadcast": "heard_in hears hears_less inject listeners subscribe"
        " unsubscribe",
        "terrarium.group": "act allow_more call_off drives files is_awaited machines models money"
        " parts release reserve send spawn",
        "terrarium.output_wire": "inject",
        "terrarium.session.sync": "artifact_end artifact_piece artifacts channel conversation"
        " conversation_piece drives drives_piece ends event meta part_done run_piece"
        " runs state state_piece withdraw",
        "terrarium.stream": "frame",
        "terrarium.team": "changed",
    }
}


def test_a_worker_asks_nothing_that_hosts_of_its_laboratory_version_lack():
    asked = {name: set(types) for name, types in WorkerRights().types_for(HOST).items()}
    known = ASKED_OF_HOSTS[LAB_PROTOCOL_VERSION]
    assert asked == {name: set(types.split()) for name, types in known.items()}


async def test_a_worker_with_an_older_kohakuterrarium_does_what_it_can(monkeypatch):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.05)
    async with two_workers() as (service, engines, w1, _w2):
        a, b = await team_of_two(service, engines)
        lacks = "switch_module", "hears", "browser.settings", "judge", "approvals.ended"
        make_older(w1, *lacks)

        # A module is switched, not flipped, although the worker can only flip.
        for wanted in (False, False, True):
            done = await service.toggle_module(a.creature_id, "plugin", "goal", wanted)
            assert done["enabled"] is wanted

        # A default that only a newer KohakuTerrarium knows is left out.
        saved = {"enabled": True, "options": {"not_known_there": 1}}
        await initialize_modules(service, a.creature_id, {"plugin": {"budget": saved}})
        rows = await service.list_modules(a.creature_id)
        assert [one["enabled"] for one in rows if one["name"] == "budget"] == [True]

        # Whether it asks is told, without what only a newer one keeps.
        told = await asking_of(service, a.creature_id)
        assert told["settings"] in (True, False) and told["ended"] is None

        # What it cannot do names the machine, and how to update it.
        ann = User(7, "ann", "user", True, "", None, "limited", ("w1: /srv",))
        folders = WorkFolders(HostPaths(7, limited=True), ann)
        cannot = (
            (NodeOperationError, service.node_call("browser.settings", {}, node="w1")),
            (HTTPException, folders.start_in(None, service=service, node="w1")),
        )
        for error, ask in cannot:
            with pytest.raises(error, match="'w1'.*`kt self-update`"):
                await ask

        # A message that had to wait for it arrives, once.
        await service.leave()
        news = b.agent.environment.shared_channels.get("news")
        said = ChannelMessage(sender="b", sender_id=b.creature_id, content="tea?")
        await news.send(said)
        await service.come_back()
        await wait_until(lambda: "tea?" in read_by(a), timeout=20)
        assert read_by(a).count("tea?") == 1


class _OtherEvents(TerrariumEventsAdapter):
    """A worker that lacks one kind of event and tells of one that nobody else knows."""

    telling = False

    async def _handle(self, msg):
        named = (msg.body.get("filter") or {}).get("kinds") or []
        if "creature_look" in named:
            raise ValueError("'creature_look' is not a valid EventKind")
        answer = await super()._handle(msg)
        event = {"kind": "of_another_version", "creature_id": "a"}
        frame = {"stream_id": msg.body["stream_id"], "event": event}
        await self._send_frame(msg.sender_node, frame)
        self.telling = True
        return answer


async def test_events_are_heard_from_a_worker_that_knows_other_ones():
    kinds = {EventKind.CREATURE_LOOK, EventKind.CREATURE_ADDED}
    heard = []

    async def listen(service):
        async for event in service.subscribe(EventFilter(kinds=kinds)):
            heard.append((event.kind, event.creature_id))

    async with two_workers() as (service, engines, w1, _w2):
        adapter = _OtherEvents(engines["w1"], w1)
        listening = asyncio.create_task(listen(service))
        await wait_until(lambda: adapter.telling)
        info = await service.add_creature(AgentConfig(name="ann"), on_node="w1")
        await service.stop_creature(info.creature_id)
        again = await service.add_creature(AgentConfig(name="ben"), on_node="w1")
        await wait_until(lambda: len(heard) >= 2)
        listening.cancel()
    added = EventKind.CREATURE_ADDED
    assert heard == [(added, info.creature_id), (added, again.creature_id)]


async def test_only_a_worker_with_a_newer_laboratory_is_refused(monkeypatch, caplog):
    async with laboratory() as (host,):
        monkeypatch.setattr(client_module, "LAB_PROTOCOL_VERSION", "1.0")
        older = await join(host, "older")
        monkeypatch.setattr(client_module, "LAB_PROTOCOL_VERSION", NEWER)
        with pytest.raises(ProtocolMismatchError) as refused:
            await join(host, "newer")
        assert host.alive_clients() == {"older"}
        assert "update KohakuTerrarium on the host" in str(refused.value)
        assert f"host {LAB_PROTOCOL_VERSION}, of this machine {NEWER}" in str(
            refused.value
        )
        assert "`kt self-update`" in str(refused.value)
        assert "update KohakuTerrarium here" in caplog.text
        await older.stop()


async def test_an_older_worker_is_not_waited_for_when_it_cannot_answer(monkeypatch):
    """A worker of laboratory 1.0 says nothing to a request it has no service for."""
    async with laboratory() as (host,):
        monkeypatch.setattr(client_module, "LAB_PROTOCOL_VERSION", "1.0")
        older = await join(host, "older")

        async def answer(message):
            return {"asked": message.type}

        async def silent(message):
            await asyncio.Event().wait()

        older.register_app_extension("terrarium.runtime", answer)
        older.register_app_extension("terrarium.node", silent)
        ask = partial(host.request, to_node="older", body={}, timeout=3600)
        assert await ask(namespace="terrarium.runtime", type="x") == {"asked": "x"}
        with pytest.raises(ServiceNotAvailableError, match="older.*update"):
            await asyncio.wait_for(ask(namespace="terrarium.node", type="call"), 30)
        await older.stop()


async def test_the_status_shows_the_versions_and_who_is_too_new_to_join(monkeypatch):
    app = create_app(lab_mode="lab-host", lab_bind="127.0.0.1:0", lab_token="t")
    async with app.router.lifespan_context(app):
        door = app.state.lab_door
        worker = await join(door, "w1", "t", kt_version="9.8.7")
        with monkeypatch.context() as newer:
            newer.setattr(client_module, "LAB_PROTOCOL_VERSION", NEWER)
            for name in ("desk", "lap"):
                with pytest.raises(ProtocolMismatchError):
                    await join(door, name, "t", kt_version="9.9")
            with pytest.raises(AuthFailedError):
                await join(door, "stranger", "wrong")
        lap = await join(door, "lap", "t")
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1"
            ) as page:

                async def ask() -> dict:
                    return (await page.get("/api/lab/status")).json()

                status = await wait_for_answer(
                    ask, lambda now: len(now["clients"]) == 2, what="both machines"
                )
        finally:
            await asyncio.gather(worker.stop(), lap.stop())
    assert status["newer"] == [{"node_id": "desk", "kt_version": "9.9"}]
    [_lap, row] = status["clients"]
    assert (row["lab_version"], row["kt_version"]) == (LAB_PROTOCOL_VERSION, "9.8.7")
    assert status["lab_version"] == LAB_PROTOCOL_VERSION
    assert status["kt_version"]
