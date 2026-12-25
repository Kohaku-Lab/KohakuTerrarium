"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.pages.graph.facts`."""

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.types import SpawnConfig
from kohakuterrarium.terminal.ktui.pages.graph.facts import (
    about,
    brief,
    sentence,
    session,
)
from kohakuterrarium.terminal.ktui.pages.graph.team import Spot, read
from kohakuterrarium.terminal.ktui.remote.absence import Absence
from kohakuterrarium.terrarium.graph.topology import ChannelInfo
from tests.unit.builtins.ktui.pages.graph.shell import entry, shell


@pytest.fixture
def here():
    return shell(
        entry("lead", privileged=True),
        entry("coder"),
        entry("kid"),
        send_edges={"lead": {"tasks"}, "coder": {"review"}},
        listen_edges={"lead": {"tasks"}, "kid": {"review"}},
        parent_links={"kid": "coder"},
    )


@pytest.mark.parametrize(
    "row, column, said",
    [
        ("channel:tasks", "lead", "lead sends to and listens to #tasks."),
        ("channel:review", "coder", "coder sends to #review and does not listen."),
        ("channel:review", "kid", "kid listens to #review and cannot send."),
        ("channel:tasks", "coder", "coder is not on #tasks."),
        ("channel:tasks", None, ""),
        (None, "lead", ""),
        ("direct:lead", None, "lead can message everyone here without a channel."),
        ("direct:coder", "coder", "coder can message without a channel: kid."),
        ("direct:coder", "kid", "coder can message kid directly, and kid can answer."),
        ("direct:coder", "lead", "coder cannot message lead directly."),
    ],
)
def test_the_cell_in_a_sentence(here, row, column, said):
    assert sentence(read(here), Spot(row, column)) == said


@pytest.mark.parametrize(
    "held, then",
    [
        ("", []),
        ("pause", [("then", "pauses once it is back")]),
        ("stop", [("then", "stops once it is back")]),
    ],
)
def test_one_whose_machine_is_away_is_told_since_when_and_what_waits(held, then):
    left = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    away = Absence("desk", left.timestamp(), held)
    here = shell(entry("lead"), entry("far", absence=away))
    team, at = read(here), Spot(None, "far")
    (_, rows), *_rest = about(here, team, at)
    assert rows[: 2 + len(then)] == [
        ("state", "away since 00:00"),
        ("machine", "desk"),
        *then,
    ]
    first = " ".join(brief(here, team, at))
    assert "away since 00:00" in first and "on desk" in first


def test_a_cell_is_told_as_its_channel_and_its_creature(here):
    here.entries["coder"].agent.remote_memory = {
        "notes": [{"name": "plan", "text": "one\ntwo", "where": "kept"}]
    }
    team = read(here)
    told = about(here, team, Spot("channel:review", "coder"))
    assert [title for title, _ in told] == ["# review", "coder", "Memory"]
    assert told[2][1] == [("plan (kept)", "one")]
    assert told[0][1] == [
        ("sends", "coder"),
        ("listens", "kid"),
        ("created by", "you or the recipe"),
    ]
    facts = dict(told[1][1])
    assert (facts["sends"], facts["listens"]) == ("#review", "none")
    assert [t for t, _ in about(here, team, Spot("channel:review"))] == ["# review"]
    assert [t for t, _ in about(here, team, Spot("direct:lead"))] == ["lead"]
    assert brief(here, team, Spot("channel:review")) == [
        "#review  sends: coder  ·  listens: kid  ·  created by: you or the recipe"
    ]


def test_who_created_it_and_how_far_its_team_may_grow(here):
    channels = here.engine.graph.channels
    channels["review"] = ChannelInfo("review", creator="coder", closed=True)
    here.entries["kid"].creature.spawn = SpawnConfig(limit=0)
    team = read(here)

    def told(spot):
        return dict(about(here, team, spot)[0][1])

    review = told(Spot("channel:review"))
    assert review["created by"] == "coder" and "privileged" in review["closed"]
    assert "closed" not in told(Spot("channel:tasks"))
    assert told(Spot(None, "coder"))["created by"] == "you or the recipe"
    assert told(Spot(None, "coder"))["below it"] == "1 alive, at most 16"
    here.entries["coder"].creature.spawn = SpawnConfig(limit=1)
    assert told(Spot(None, "coder"))["below it"] == "1 alive, at most 1: full"
    assert told(Spot(None, "kid"))["created by"] == "coder"
    assert told(Spot(None, "kid"))["below it"] == "0 alive, at most 0"
    lead = told(Spot(None, "lead"))
    assert lead["below it"] == "0 alive, no limit"
    assert lead["new ones"] == "at most 16 below each"
    assert "new ones" not in told(Spot(None, "coder"))
    assert "created by: coder" in brief(here, team, Spot(None, "kid"))[-1]


def test_the_newest_messages_of_all_channels_are_below(here):
    at = datetime(2026, 1, 2, 10, 0)

    def said(minute, text, when=lambda t: t):
        stamp = when(at + timedelta(minutes=minute))
        return SimpleNamespace(sender="lead", content=text, timestamp=stamp)

    here.engine.history = {
        "review": [said(i, f"r{i}") for i in range(8)],
        # a server sends times as text
        "tasks": [said(30, [{"text": "last"}], datetime.isoformat)],
    }
    here.engine.keeps_running = False
    sections = dict(session(here, read(here), 0.0))
    latest = sections["Latest on the channels"]
    assert [text for _, text in latest] == ["last", "r7", "r6", "r5", "r4"]
    assert latest[0][0] == "10:30 lead → #tasks"
    here.engine.history = {}
    assert list(dict(session(here, read(here), 0.0))) == ["Session"]


def test_an_agent_outside_kt_has_no_model_or_tokens_to_tell():
    seat = entry("claude", guest={"waiting": True, "last_seen": 0})
    here = shell(entry("lead"), seat, send_edges={"claude": {"tasks"}})
    team, spot = read(here), Spot(None, "claude")
    ((title, rows),) = about(here, team, spot)
    told = dict(rows)
    assert (title, told["state"]) == ("claude", "waits for messages")
    assert (told["agent"], told["sends"]) == ("runs outside KT", "#tasks")
    assert not {"model", "provider", "context", "prompt"} & set(told)
    assert brief(here, team, spot)[0] == "claude · waits for messages · runs outside KT"
