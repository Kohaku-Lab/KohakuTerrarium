"""Adding a creature to a session: whole, or not at all."""

from pathlib import Path

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.service.service import (
    CreatureInfo,
    LocalTerrariumService,
)
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder, _FakeAgent
from tests.helpers.node_link import remote_service


def _host_new(engine, graph_id):
    """Insert a creature the way ``engine.add_creature(start=False)`` does."""
    creature = Creature(creature_id="cid-new", name="new", agent=_FakeAgent(name="new"))
    creature.graph_id = graph_id
    engine._creatures[creature.creature_id] = creature
    return creature


class TestAddCreatureSuccess:

    async def test_a_creature_that_does_not_start_is_gone_again(
        self, tmp_path, monkeypatch
    ):
        async def no_start(creature):
            raise RuntimeError("boom")

        t = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            graph = t.get_graph(t.get_creature("alice").graph_id)
            monkeypatch.setattr(Creature, "start", no_start)
            with pytest.raises(RuntimeError, match="boom"):
                await lifecycle.add_creature(
                    LocalTerrariumService(t), graph.graph_id, _inline("new", tmp_path)
                )
            assert [c.name for c in t.list_creatures()] == ["alice"]
            assert [g.graph_id for g in t.list_graphs()] == [graph.graph_id]
        finally:
            await t.shutdown()

    async def test_failed_add_does_not_enroll(self, tmp_path):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            cfg = _inline("bad", tmp_path)
            cfg.listen_channels = ["no-such"]
            with pytest.raises(KeyError, match="no-such"):
                await lifecycle.add_creature(svc, gid, cfg)
            graph = t.get_graph(gid)
            assert t.get_graph(gid).creature_ids == {
                t.get_creature("alice").creature_id
            }
            assert graph.member_groups == {}
        finally:
            await t.shutdown()

    async def test_wires_listen_and_send_channels_before_start(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        calls, removed = [], []
        try:
            gid = t.get_creature("alice").graph_id

            async def _add(cfg, graph=None, **kw):
                return _host_new(t, gid)

            async def _start(cid):
                calls.append(("start", cid))

            async def _wire(graph_id, cid, channel, direction, *, enabled=True):
                if channel == "ghost":
                    raise KeyError(f"channel {channel!r} not in session")
                calls.append(("wire", graph_id, cid, channel, direction))

            async def _remove(cid, **kw):
                removed.append(cid)

            t.add_creature, t.start, t.remove_creature = _add, _start, _remove
            svc.wire_creature = _wire
            cfg = CreatureConfig(
                name="new",
                config_data={"name": "new"},
                base_dir=Path("."),
                listen_channels=["team"],
                send_channels=["out"],
            )
            assert await lifecycle.add_creature(svc, gid, cfg) == "cid-new"
            assert calls == [
                ("wire", gid, "cid-new", "team", "listen"),
                ("wire", gid, "cid-new", "out", "send"),
                ("start", "cid-new"),
            ]
            calls.clear()
            cfg.listen_channels = ["ghost"]
            with pytest.raises(KeyError, match="ghost"):
                await lifecycle.add_creature(svc, gid, cfg)
            assert calls == []
            assert removed == ["cid-new"]
        finally:
            await t.shutdown()

    async def test_worker_session_takes_path_form_only(self):
        svc = remote_service()
        captured = {}

        async def _remote_add(cfg, **kw):
            captured["cfg"], captured["kw"] = cfg, kw
            return CreatureInfo(
                creature_id="cid-r",
                name="r",
                graph_id="remote-g",
                is_running=True,
                is_privileged=True,
                parent_creature_id=None,
                listen_channels=(),
                send_channels=(),
            )

        svc.add_creature = _remote_add
        lifecycle.meta_for(svc)["remote-g"] = {"on_node": "w1", "pwd": "/srv/team"}
        path_cfg = CreatureConfig(
            name="r",
            config_data={"name": "r", "base_config": "@kt-biome/creatures/swe"},
            base_dir=Path("."),
        )
        out = await lifecycle.add_creature(
            svc, "remote-g", path_cfg, is_privileged=True
        )
        assert out == "cid-r"
        assert captured["cfg"] == "@kt-biome/creatures/swe"
        assert captured["kw"]["name"] == "r"
        assert captured["kw"]["on_node"] == "w1"
        assert captured["kw"]["pwd"] == "/srv/team"
        assert captured["kw"]["enroll"] is True
        inline = CreatureConfig(
            name="x",
            config_data={"name": "x", "system_prompt": "hi"},
            base_dir=Path("."),
        )
        with pytest.raises(InvalidRequestError, match="config path only"):
            await lifecycle.add_creature(svc, "remote-g", inline)
        wired = CreatureConfig(
            name="y",
            config_data={"name": "y", "base_config": "/abs/y"},
            base_dir=Path("."),
            listen_channels=["team"],
        )
        with pytest.raises(InvalidRequestError):
            await lifecycle.add_creature(svc, "remote-g", wired)


class TestFindCreatureRoot:

    async def test_root_falls_back_to_first_privileged(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            alice = t.get_creature("alice")
            alice.is_privileged = True
            # alice doesn't have creature_id="root" or name="root", so
            # the resolver should fall through to the sorted-first
            # privileged creature.
            c = lifecycle.find_creature(svc, gid, "root")
            assert c is alice
        finally:
            await t.shutdown()

    async def test_root_unknown_when_no_privileged(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            with pytest.raises(KeyError):
                lifecycle.find_creature(svc, gid, "root")
        finally:
            await t.shutdown()


class TestHotPluggedMembersStayInSession:
    async def test_channel_less_members_survive_an_unrelated_change(self, tmp_path):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            await t.add_channel(gid, "scratch")
            bob = await lifecycle.add_creature(svc, gid, _inline("bob", tmp_path))
            carol = await lifecycle.add_creature(svc, gid, _inline("carol", tmp_path))
            alice = t.get_creature("alice").creature_id
            assert t.get_graph(gid).creature_ids == {alice, bob, carol}

            await t.remove_channel(gid, "scratch")

            assert t.get_graph(gid).creature_ids == {alice, bob, carol}
            assert [g.graph_id for g in t.list_graphs()] == [gid]
        finally:
            await t.shutdown()


def _inline(name: str, base: Path) -> CreatureConfig:
    return CreatureConfig(
        name=name,
        config_data={
            "name": name,
            "system_prompt": f"You are {name}.",
            "tool_format": "bracket",
            "input": {"type": "none"},
            "output": {"type": "stdout"},
        },
        base_dir=base,
    )
