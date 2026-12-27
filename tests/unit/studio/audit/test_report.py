"""What a node leaves open, asked on this machine and over a link."""

import json

import pytest

import kohakuterrarium.builtins.plugins.permgate.asking as asking
import kohakuterrarium.builtins.plugins.permgate.remembered as remembered
import kohakuterrarium.builtins.plugins.sandbox.plugin as sandbox
import kohakuterrarium.studio.audit.machine as machine
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.studio.audit.report import on_node, report
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.machines.node_link import WAYS, node_under_test


async def _add(engine, name, *plugins, tools=("bash",), graph=None):
    config = AgentConfig(
        name=name,
        system_prompt="x",
        tool_format="native",
        tools=[ToolConfigItem(name=tool, type="builtin") for tool in tools],
        plugins=list(plugins),
    )
    return await engine.add_creature(
        config, llm=ScriptedLLM(["ok"]), io="none", graph=graph
    )


def _by_id(found):
    json.dumps(found)
    return {finding["id"]: finding for finding in found["findings"]}


def _labels(finding):
    return [item["label"] for item in finding["items"]] if finding else []


@pytest.fixture(params=WAYS)
def way(request):
    return request.param


async def test_creatures_are_named_where_something_is_open(way, tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "confinement_backend", lambda: None)
    approvals.choose(True)
    engine = Terrarium(session_dir=str(tmp_path))
    async with node_under_test(engine, way) as node:
        asks = await _add(engine, "asks", {"name": "permgate"})
        await _add(engine, "reader", tools=("read",))
        await _add(engine, "free", {"name": "sandbox"})
        browser = {"name": "browser"}
        await _add(engine, "surfer", {"name": "permgate"}, browser)
        strict = {"name": "sandbox", "options": {"os_enforce": "require"}}
        await _add(engine, "strict", {"name": "permgate"}, strict, browser)

        found = _by_id(await report(node.service))
        assert _labels(found["creatures.free"]) == ["reader", "free"]
        assert _labels(found["sandbox.commands"]) == ["free"]
        assert _labels(found["browser.own_servers"]) == ["surfer"]
        assert "approvals.off" not in found and "approvals.remembered" not in found

        # A yes in the chat of one creature counts for its whole team.
        await _add(engine, "checks", {"name": "permgate"}, graph=asks.graph_id)
        remembered.allow(remembered.context_of(asks.agent), "bash")
        found = _by_id(await report(node.service))
        (item,) = found["approvals.remembered"]["items"]
        assert (item["label"], item["detail"]) == ("bash", "asks, checks")
        assert item["session"] == asks.graph_id
        args = {"creature_id": item["creature"], "tool": item["tool"]}
        assert await on_node(node.service, "", "audit.forget", args) is True
        assert await on_node(node.service, "", "audit.forget", args) is False
        assert "approvals.remembered" not in _by_id(await report(node.service))

        # "Never ask again" frees every gate, and asking first ends it.
        asking.turn_off(asking.host_file())
        found = _by_id(await report(node.service))
        assert found["approvals.off"]["fix"] == "ask"
        assert _labels(found["creatures.free"]) == [
            "asks",
            "checks",
            "reader",
            "free",
            "surfer",
            "strict",
        ]
        await on_node(node.service, "", "audit.ask")
        found = _by_id(await report(node.service))
        assert "approvals.off" not in found
        assert _labels(found["creatures.free"]) == ["reader", "free"]


def test_packages_are_named_and_the_users_own_project_is_not(monkeypatch):
    packages = [{"name": "a"}, {"name": "b"}, {"name": "local", "local": True}]
    monkeypatch.setattr(machine, "list_packages", lambda: packages)
    notes = {"a": "", "b": "b 1 is not tried with this version", "local": "never asked"}
    monkeypatch.setattr(machine, "untried_note", notes.get)
    monkeypatch.setattr(machine, "is_as_brought", lambda name: name == "b")
    approvals.choose(True)
    found = {f.id: f.as_dict() for f in machine.machine_findings()}
    assert list(found) == ["packages.full_access", "packages.untried"]
    assert _labels(found["packages.full_access"]) == ["a", "b"]
    assert found["packages.untried"]["items"] == [{"label": "b", "brought": True}]
    assert found["packages.full_access"]["items"][0] == {"label": "a"}


async def test_a_host_of_machines_tells_which_one_is_open_and_which_is_silent():
    approvals.choose(False)
    calls = []
    here = LocalTerrariumService(Terrarium())

    class Host:
        node_id = "_host"

        def connected_nodes(self):
            return ("w1", "w2")

        async def node_call(self, name, args=None, *, node=None, timeout=None):
            if node == self.node_id:
                return await here.node_call(name, args)
            calls.append((name, args, node))
            if node == "w2":
                raise ConnectionError("gone")
            return [{"id": "creatures.free"}]

    host = Host()
    found = await report(host)
    assert found["silent"] == ["w2"]
    places = [(finding["id"], finding["node"]) for finding in found["findings"]]
    assert places == [("approvals.off", ""), ("creatures.free", "w1")]
    calls.clear()
    await on_node(host, "w1", "audit.ask")
    assert calls == [("audit.ask", None, "w1")] and approvals.asks() is False
    await on_node(host, "", "audit.ask")
    assert len(calls) == 1 and approvals.asks() is True


def test_an_audit_only_sandbox_promises_nothing_about_commands(monkeypatch):
    monkeypatch.setattr(sandbox, "confinement_backend", lambda: None)
    plugin = sandbox.SandboxPlugin
    assert plugin({"backend": "audit"}).leaves_commands_free() is False
    assert plugin({"backend": "off"}).leaves_commands_free() is False
    assert plugin({}).leaves_commands_free() is True
    monkeypatch.setattr(sandbox, "confinement_backend", lambda: "landlock")
    assert plugin({}).leaves_commands_free() is False
    assert plugin({"os_enforce": "off"}).leaves_commands_free() is True
