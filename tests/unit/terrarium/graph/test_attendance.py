"""Who joined and left a channel, as the user is told."""

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium.channels.lifecycle import unwire_creature
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.terrarium.creature.ops import wire_creature_on_engine as wire
from kohakuterrarium.terrarium.graph import attendance
from kohakuterrarium.terrarium.graph.attendance import (
    attendance_now,
    attendance_rows,
    joined_info,
)
from kohakuterrarium.terrarium.graph.checkpoint import suppress
from kohakuterrarium.terrarium.graph.manifest import load_manifest
from kohakuterrarium.terrarium.graph.topology import Attendance, ChannelInfo


def _lines(engine, creature_id, channel):
    info = engine.get_graph(engine.get_creature(creature_id).graph_id).channels[channel]
    return [(line.name, line.joined) for line in info.attendance]


async def _team(engine, *names):
    first = None
    for name in names:
        creature = await engine.add_creature(
            AgentConfig(name=name, system_prompt="plain"),
            graph=first,
            creature_id=name,
            io="headless",
            is_privileged=True,
        )
        first = first or creature.graph_id
    return first


async def test_a_removal_that_splits_is_told_in_both_sessions_and_after_a_resume(
    tmp_path,
):
    async with Terrarium(session_dir=tmp_path) as engine:
        gid = await _team(engine, "keeper", "writer", "scout")
        for channel, members in {
            "design": ("keeper", "writer"),
            "findings": ("writer", "scout"),
        }.items():
            await engine.add_channel(gid, channel)
            await engine.connect(*members, channel=channel)
        for graph in engine._topology.graphs.values():
            graph.member_groups.clear()
        assert _lines(engine, "keeper", "design") == [
            ("keeper", True),
            ("writer", True),
        ]

        await engine.remove_creature("writer")

        assert engine.get_creature("scout").graph_id != gid or (
            engine.get_creature("keeper").graph_id != gid
        )
        assert _lines(engine, "keeper", "design")[-1] == ("writer", False)
        assert _lines(engine, "scout", "findings")[-1] == ("writer", False)
        keeper = engine.get_creature("keeper").graph_id
        saved = load_manifest(engine._session_stores[keeper])
        path = engine._session_stores[keeper].path
        said = engine.get_graph(keeper).channels["design"].attendance
        assert {c.name: c.attendance for c in saved.channels}["design"] == said

    async with Terrarium() as engine:
        resumed = await engine.adopt_session(path)
        graph = engine.get_graph(resumed)
        assert [
            (line.name, line.ts, line.joined)
            for line in graph.channels["design"].attendance
        ] == [(line.name, line.ts, line.joined) for line in said]


async def test_leaving_needs_both_ways_gone_and_a_rename_keeps_the_member():
    async with Terrarium() as engine:
        gid = await _team(engine, "a", "b")
        await engine.add_channel(gid, "room")
        await engine.connect("a", "b", channel="room")
        wire(engine, gid, "a", "room", "listen")
        await unwire_creature(engine, "a", "room", "send")
        assert _lines(engine, "a", "room") == [("a", True), ("b", True)]
        rename_creature(engine, engine.get_creature("a"), "ada")
        await unwire_creature(engine, "a", "room", "listen")
        # Only the room held a in the session; it stays with b.
        assert _lines(engine, "b", "room") == [
            ("ada", True),
            ("b", True),
            ("ada", False),
        ]
        gid = engine.get_creature("b").graph_id
        await engine.rename_channel(gid, "room", "hall")
        assert _lines(engine, "b", "hall")[-1] == ("ada", False)


async def test_a_compound_change_is_one_change():
    async with Terrarium() as engine:
        gid = await _team(engine, "a", "b")
        await engine.add_channel(gid, "room")
        await engine.connect("a", "b", channel="other")
        with suppress(engine):
            await engine.connect("a", "b", channel="room")
            await engine.disconnect("a", "b", channel="room")
        await engine.checkpoint_graph(gid)
        assert _lines(engine, "a", "room") == []


def test_members_of_an_unrecorded_channel_were_always_there():
    info = ChannelInfo("room")
    lines = attendance_now(info, {"a": "ada"}, 50.0)
    assert lines == (Attendance("a", "ada", 0, True),)
    known = ChannelInfo("room", attendance=attendance_now(info, {"a": "ada"}, 50.0))
    known = ChannelInfo("room", attendance=attendance_now(known, {}, 60.0))
    assert attendance_rows(known) == [
        {"creature_id": "a", "name": "ada", "ts": 60.0, "joined": False}
    ]


def test_a_long_record_forgets_only_who_is_gone(monkeypatch):
    monkeypatch.setattr(attendance, "KEPT", 4)
    info = ChannelInfo("room", attendance=())
    info = ChannelInfo("room", attendance=attendance_now(info, {"a": "a"}, 1.0))
    for at in range(2, 12, 2):
        for members in ({"a": "a", "b": "b"}, {"a": "a"}):
            lines = attendance_now(info, members, float(at))
            info = ChannelInfo("room", attendance=lines)
    assert len(info.attendance) == 4
    assert info.attendance[0] == Attendance("a", "a", 1.0, True)
    assert attendance_now(info, {"a": "a"}, 99.0) == info.attendance


def test_the_lines_of_two_machines_are_put_in_order():
    here = ChannelInfo("room", attendance=(Attendance("a", "a", 1.0, True),))
    there = ChannelInfo(
        "room",
        attendance=(Attendance("b", "b", 0.5, True), Attendance("a", "a", 1.0, True)),
    )
    joined = joined_info(here, there).attendance
    assert [line.creature_id for line in joined] == ["b", "a"]
    assert joined_info(here, ChannelInfo("room")) == here
