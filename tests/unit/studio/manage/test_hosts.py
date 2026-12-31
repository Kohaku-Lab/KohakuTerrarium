"""Unit tests for ``studio/manage/hosts.py``."""

import asyncio
from types import SimpleNamespace

import pytest

import kohakuterrarium.terrarium.service.node.registry as registry
from kohakuterrarium.studio.manage import ending
from kohakuterrarium.studio.manage.hosts import Hosts
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.file.scope import FolderScope

_ONE_THERE = {"answer": None, "living": 1, "asks": [], "calls": []}


class _Host:
    made: list["_Host"] = []

    def __init__(self, service, reach):
        self.reach, self.steps = reach, []
        self.made.append(self)

    def living(self):
        return self.everyone()

    def everyone(self):
        there = SimpleNamespace(calls=lambda: [])
        return [there] if "tend" in self.steps else []

    def asks(self):
        return []

    async def start(self):
        await asyncio.sleep(0.01)
        self.steps.append("start")

    async def stop(self):
        self.steps.append("stop")

    async def tend(self):
        self.steps.append("tend")


@pytest.fixture
async def services(monkeypatch):
    # The operations of the trial are gone after the test.
    monkeypatch.setattr(registry, "_operations", dict(registry._operations))
    kinds = []
    monkeypatch.setattr("kohakuterrarium.studio.manage.hosts.KINDS", kinds)
    monkeypatch.setattr(ending, "KINDS", kinds)
    hosts = Hosts("trial", _Host)

    @hosts.op("refuses")
    async def refuses(host, *, path):
        return host.reach.refuses(path)

    engines = [Terrarium(), Terrarium()]
    _Host.made.clear()
    yield [LocalTerrariumService(engine) for engine in engines]
    for engine in engines:
        await engine.shutdown()


def _account(folder, scope=None):
    return {"session_dir": str(folder), "folders": scope and scope.given}


async def test_every_engine_has_one_host_which_is_made_when_asked(services, tmp_path):
    account = _account(tmp_path)
    one, two = services
    asked = [one.node_call("trial.tend", {"account": account}) for _ in range(3)]
    assert await asyncio.gather(*asked) == [_ONE_THERE] * 3
    (host,) = _Host.made
    assert host.steps == ["start", "tend", "tend", "tend"]
    await two.node_call("trial.tend", {"account": account})
    assert len(_Host.made) == 2

    await one.node_call("trial.stop", {})
    await one.node_call("trial.stop", {})
    assert host.steps[-1] == "stop" and host.steps.count("stop") == 1
    assert "stop" not in _Host.made[1].steps
    await ending.stop_all(two.engine)
    assert _Host.made[1].steps[-1] == "stop"


async def test_the_folders_an_account_names_last_hold_for_the_host(services, tmp_path):
    own, other = tmp_path / "own", tmp_path / "other"
    own.mkdir(), other.mkdir()

    async def asks(path, scope):
        args = {"account": _account(tmp_path, scope), "path": str(path)}
        return (await services[0].node_call("trial.refuses", args))["answer"]

    assert not await asks(other, None)
    assert await asks(other, FolderScope([own]))
    assert not await asks(own, FolderScope([own]))
    assert not await asks(other, FolderScope([own, other]))
    assert len(_Host.made) == 1
