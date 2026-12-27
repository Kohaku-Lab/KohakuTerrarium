"""``group_channel`` on a live engine: whose channel it is and who joins it."""

import asyncio
import base64
import re
from pathlib import Path

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.trigger.channel_text import said_in_channel
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from kohakuterrarium.terrarium.tools.messages_text import message_line
from tests.unit.terrarium.tools.team import call, context_of, family, graph_of


@pytest.fixture
async def engine():
    engine = await family(start=True)
    yield engine
    await engine.shutdown()


async def _channel(engine, caller, action, channel, **args):
    return await call(
        engine, caller, GroupChannelTool, action=action, channel=channel, **args
    )


async def _received(engine, name):
    await asyncio.sleep(0.02)
    events = engine.get_creature(name).agent.processed_events
    return [event.prompt_override for event in events]


async def test_the_creator_is_recorded_and_can_close_its_channel(engine):
    await _channel(engine, "lead", "create", "team", description="Work.", closed=True)
    info = graph_of(engine, "lead").channels["team"]
    assert (info.creator, info.closed, info.description) == ("lead", True, "Work.")

    _, error = await _channel(engine, "stranger", "wire", "team", direction="listen")
    assert "Channel `team` is closed. Ask `lead`" in error
    for owner, member in (("lead", "kid"), ("root", "stranger")):
        _, error = await _channel(
            engine, owner, "wire", "team", creature_id=member, direction="listen"
        )
        assert error is None

    body, _ = await _channel(
        engine, "lead", "update", "team", description="Open now.", closed=False
    )
    assert body == {"updated": "team", "description": "Open now.", "closed": False}
    graph_id = engine.get_creature("lead").graph_id
    live = engine._environments[graph_id].shared_channels.get("team")
    assert live.description == "Open now."
    # What is not named stays as it is.
    for given in ({"closed": True}, {"description": "Closed again."}):
        await _channel(engine, "lead", "update", "team", **given)
    info = graph_of(engine, "lead").channels["team"]
    assert (info.closed, info.description) == (True, "Closed again.")
    await _channel(engine, "lead", "update", "team", description="Open now.")
    info = graph_of(engine, "lead").channels["team"]
    assert (info.closed, info.creator) == (True, "lead")
    await _channel(engine, "lead", "update", "team", closed=False)
    _, error = await _channel(engine, "aide", "wire", "team", direction="both")
    assert error is None
    assert engine.get_creature("aide").listen_channels == ["team"]

    # Among several, one that nobody has here keeps all of them out.
    both = {"creature_ids": ["aide", "nobody"], "direction": "both"}
    await _channel(engine, "root", "create", "later")
    _, error = await _channel(engine, "root", "wire", "later", **both)
    assert "nobody" in error
    assert engine.get_creature("aide").listen_channels == ["team"]


async def test_any_creature_joins_an_open_channel_with_its_team(engine):
    body, error = await _channel(
        engine,
        "lead",
        "wire",
        "shared",
        creature_ids=["lead", "kid"],
        direction="both",
    )
    assert error is None and len(body["edges"]) == 4
    assert graph_of(engine, "kid").listen_edges["kid"] == {"shared"}


async def test_an_outsider_is_never_pulled_in(engine):
    await _channel(engine, "lead", "create", "team")
    _, error = await _channel(
        engine,
        "lead",
        "wire",
        "team",
        creature_ids=["kid", "stranger"],
        direction="listen",
    )
    assert "`stranger` is not in your team; it has to join `team` itself" in error
    assert engine.get_creature("kid").listen_channels == []


async def test_a_channel_of_others_is_not_changed_or_deleted(engine):
    await _channel(engine, "lead", "wire", "shared", direction="listen")
    for action, args in (
        ("update", {"closed": True}),
        ("delete", {}),
        ("unwire", {"creature_id": "stranger", "direction": "listen"}),
    ):
        _, error = await _channel(engine, "lead", action, "shared", **args)
        assert "your team did not make" in error, action
    info = graph_of(engine, "root").channels["shared"]
    assert info.closed is False
    assert "stranger" in {
        cid for cid, names in graph_of(engine, "root").listen_edges.items() if names
    }


async def test_a_channel_only_the_own_team_uses_is_the_teams(engine):
    graph_id = graph_of(engine, "root").graph_id
    await engine.add_channel(graph_id, "old")
    _, error = await _channel(engine, "lead", "delete", "old")
    assert "your team did not make it." in error
    await _channel(engine, "lead", "wire", "old", creature_id="kid", direction="both")
    body, error = await _channel(engine, "lead", "delete", "old")
    assert error is None and body["deleted"] == "old"
    assert engine.get_creature("kid").listen_channels == []


async def test_outsiders_on_an_own_channel_are_told_when_they_lose_it(engine):
    await _channel(engine, "lead", "create", "team")
    for name in ("stranger", "aide", "kid"):
        await _channel(engine, name, "wire", "team", direction="listen")

    _, error = await _channel(
        engine, "lead", "unwire", "team", creature_id="stranger", direction="listen"
    )
    assert error is None
    assert engine.get_creature("stranger").listen_channels == ["shared"]
    told = await _received(engine, "stranger")
    assert len(told) == 1
    assert told[0].startswith(
        "[direct from lead] You no longer listen to channel `team`"
    )

    body, _ = await _channel(engine, "lead", "delete", "team")
    assert body["told"] == ["aide"]
    assert await _received(engine, "aide") == [
        "[direct from lead] I deleted channel `team`."
    ]
    # Its own creature and the one that had left already hear nothing.
    assert await _received(engine, "kid") == []
    assert len(await _received(engine, "stranger")) == 1


async def test_only_a_privileged_one_may_cut_the_group(engine):
    """``stranger`` hangs on ``root`` by the channel ``shared`` alone."""
    _, error = await _channel(
        engine, "stranger", "unwire", "shared", direction="listen"
    )
    assert "Leaving `shared` would cut the group in two" in error
    assert len(engine.list_graphs()) == 1
    body, error = await _channel(
        engine, "root", "unwire", "shared", creature_id="stranger", direction="listen"
    )
    assert error is None and body["delta_kind"] == "split"


async def test_leaving_a_channel_does_not_give_it_up(engine):
    await _channel(engine, "lead", "create", "team")
    for action in ("wire", "unwire"):
        _, error = await _channel(engine, "lead", action, "team", direction="both")
        assert error is None
    assert graph_of(engine, "lead").channels["team"].creator == "lead"


async def test_bad_calls_name_what_is_wrong(engine):
    for args, reason in (
        ({"action": "", "channel": "x"}, "action and channel are required"),
        ({"action": "burn", "channel": "x"}, "unknown action 'burn'"),
        ({"action": "create", "channel": "shared"}, "already exists"),
        ({"action": "delete", "channel": "nope"}, "not in your graph"),
        ({"action": "update", "channel": "nope", "closed": True}, "not in your graph"),
        ({"action": "update", "channel": "shared"}, "needs description or closed"),
        (
            {"action": "wire", "channel": "shared", "direction": "in"},
            "direction must be",
        ),
        (
            {"action": "unwire", "channel": "nope", "direction": "listen"},
            "does not exist",
        ),
        (
            {
                "action": "wire",
                "channel": "shared",
                "creature_id": "ghost",
                "direction": "send",
            },
            "there is no creature",
        ),
    ):
        _, error = await call(engine, "root", GroupChannelTool, **args)
        assert reason in error, args


async def _read(engine, caller, channel="shared", **args):
    """The text and the error of reading a channel."""
    result = await GroupChannelTool()._execute(
        {"action": "read", "channel": channel, **args},
        context=context_of(engine, caller),
    )
    return result.output, result.error


def _heard(engine, name):
    """What a creature is given of the messages sent on ``shared`` since last time."""
    creature = engine.get_creature(name)
    triggers = creature.agent.trigger_manager._triggers
    events = triggers[f"channel_{record_key(creature)}_shared"].drain_ready()
    return [event.prompt_override for event in events]


async def _say(engine, count, *, start=0):
    room = engine._environments[graph_of(engine, "root").graph_id].shared_channels
    for i in range(start, start + count):
        await room.get("shared").send(
            ChannelMessage("human", f"no {i}", message_id=f"msg_{i:06d}abcdef")
        )


async def test_a_picture_is_read_with_the_path_of_its_file(engine, tmp_path):
    graph = graph_of(engine, "root").graph_id
    store = SessionStore(tmp_path / "team.kohakutr")
    await engine.attach_session(graph, store)
    room = engine._environments[graph].shared_channels.get("shared")
    note = tmp_path / "plan.txt"
    note.write_text("plan", encoding="utf-8")

    def picture(url, name):
        meta = {"source_type": "attachment", "source_name": name}
        return {"type": "image_url", "image_url": {"url": url}, "meta": meta}

    inline = "data:image/png;base64," + base64.b64encode(b"\x89PNG map").decode()
    parts = [
        {"type": "text", "text": "Look:"},
        picture(inline, "map.png"),
        picture("/api/sessions/team/artifacts/gone.png", "gone.png"),
        picture("https://example.org/far.png", "far.png"),
        {"type": "file", "file": {"path": str(note), "name": "plan.txt"}},
        {"type": "file", "file": {"path": str(tmp_path / "no.txt"), "name": "no.txt"}},
    ]
    await room.send(ChannelMessage("human", parts))
    lines = []
    for _ in range(2):
        text, _ = await _read(engine, "root")
        lines.append(text.splitlines()[-1])
    kept = re.search(r"\[image map\.png: (.+?)\]", lines[0])[1]
    assert Path(kept).read_bytes() == b"\x89PNG map"
    assert Path(kept).is_relative_to(tmp_path / "team.artifacts")
    assert Path(kept).name == "map.png"
    assert lines[0].endswith(
        f"] Look: [image map.png: {kept}] [image gone.png] [image far.png] "
        f"[file plan.txt: {note}] [file no.txt]"
    )
    # Read again, it is the same file, and the record is as it was.
    assert lines[1] == lines[0]
    assert store.get_channel_messages("shared")[-1]["content"] == parts


@pytest.mark.parametrize("recorded", [True, False])
async def test_a_member_reads_what_was_said_before_it_came(engine, tmp_path, recorded):
    if recorded:
        store = SessionStore(tmp_path / "team.kohakutr")
        await engine.attach_session(graph_of(engine, "root").graph_id, store)
    await _say(engine, 30)
    _, error = await _read(engine, "lead")
    assert error == (
        "You are not on channel `shared`. Join it with action `wire` first."
    )
    # The first message, and only that one, says that there is more.
    await _channel(engine, "lead", "wire", "shared", direction="listen")
    await _say(engine, 2, start=30)
    first, second = _heard(engine, "lead")
    assert "no 30\n(Earlier messages in the channel: 30; read them with" in first
    assert second.endswith("no 31")
    assert said_in_channel(first) == "no 30"

    text, _ = await _read(engine, "lead")
    head, day, *lines = text.splitlines()
    assert head == "Channel `shared`, messages: 20. Older ones: before=000012."
    assert day.startswith("## 20")
    assert re.fullmatch(r"\[human #000012 \d\d:\d\d\] no 12", lines[0])
    assert [line.rpartition(" ")[2] for line in lines] == [
        str(i) for i in range(12, 32)
    ]
    text, _ = await _read(engine, "lead", before="#000012", limit=50)
    assert text.startswith("Channel `shared`, messages: 12. Newer ones: around=000011.")
    text, _ = await _read(engine, "lead", around="msg_000005abcdef", limit=4)
    assert [line.rpartition(" ")[2] for line in text.splitlines()[2:]] == [*"3456"]
    assert "Older ones: before=000003. Newer ones: around=000006." in text
    _, error = await _read(engine, "lead", around="nothere")
    assert error == "no message 'nothere' in channel 'shared'"
    _, error = await _read(engine, "lead", channel="nowhere")
    assert "channel 'nowhere' not in your graph" in error


@pytest.mark.parametrize("how", ["by the user", "connected"])
async def test_who_joins_in_another_way_is_told_too(engine, how):
    await _say(engine, 3)
    if how == "by the user":
        graph_id = graph_of(engine, "root").graph_id
        service = LocalTerrariumService(engine)
        await service.wire_creature(graph_id, "lead", "shared", "listen")
    else:
        await engine.connect("root", "lead", channel="shared")
    await _say(engine, 1, start=3)
    assert "Earlier messages in the channel: 3;" in _heard(engine, "lead")[0]


async def test_who_comes_from_another_graph_is_told_too():
    async with Terrarium() as engine:
        for name in ("root", "first", "late"):
            await engine.add_creature(
                AgentConfig(name=name), creature_id=name, start=False
            )
        await engine.connect("root", "first", channel="shared")
        await _say(engine, 3)
        assert graph_of(engine, "late") is not graph_of(engine, "root")
        await engine.connect("root", "late", channel="shared")
        await _say(engine, 1, start=3)
        assert "Earlier messages in the channel: 3;" in _heard(engine, "late")[0]


async def test_nothing_is_said_of_earlier_messages_where_there_are_none(engine):
    await _channel(engine, "lead", "wire", "shared", direction="listen")
    await _say(engine, 1)
    assert _heard(engine, "lead")[0].endswith("no 0")
    # Wired again it is no new member.
    await _channel(engine, "lead", "wire", "shared", direction="listen")
    await _say(engine, 1, start=1)
    assert _heard(engine, "lead")[0].endswith("no 1")


def test_pictures_and_answers_are_told_in_a_line():
    picture = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
    message = {
        "sender": "bob",
        "message_id": "msg_0a1b2c3d4e5f",
        "reply_to": "msg_ffffff000000",
        "content": [{"type": "text", "text": "see\nthis"}, picture],
    }
    assert message_line(message) == (
        "[bob #0a1b2c, reply to #ffffff] see\n  this [image]"
    )
