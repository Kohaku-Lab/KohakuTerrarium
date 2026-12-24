"""Who may do what to whom: :mod:`kohakuterrarium.terrarium.tools.permission`."""

import pytest

from kohakuterrarium.terrarium.tools import permission
from kohakuterrarium.terrarium.tools.context import resolve_group_context
from tests.unit.terrarium.tools.team import context_of, family


@pytest.fixture
async def engine():
    engine = await family()
    yield engine
    await engine.shutdown()


def _as(engine, caller):
    return resolve_group_context(context_of(engine, caller))


@pytest.mark.parametrize(
    ("caller", "own"),
    [
        ("root", {"root", "boss", "lead", "kid", "aide", "stranger"}),
        ("lead", {"lead", "kid"}),
        ("kid", {"kid"}),
        ("stranger", {"stranger"}),
    ],
)
async def test_own_creatures_are_the_line_below_or_the_graph(engine, caller, own):
    assert permission.own_ids(_as(engine, caller)) == own


async def test_a_privileged_creature_sends_on_every_channel_and_others_where_wired(
    engine,
):
    graph_id = engine.get_creature("root").graph_id
    await engine.add_channel(graph_id, "plans", creator="lead", closed=True)
    everything = {"shared", "plans"}
    # ``boss`` only listens to ``shared``; nobody is wired to ``plans``.
    for caller in ("root", "boss"):
        assert permission.sendable_channels(_as(engine, caller)) == everything
    for caller in ("lead", "stranger"):
        assert permission.sendable_channels(_as(engine, caller)) == set()


@pytest.mark.parametrize(
    ("caller", "target", "reason"),
    [
        ("root", "lead", ""),
        ("root", "kid", ""),
        ("root", "stranger", ""),
        ("root", "aide", ""),
        ("boss", "lead", ""),
        ("root", "boss", "`boss` is privileged; only the user can stop it."),
        ("root", "root", "You cannot stop yourself."),
        ("lead", "kid", ""),
        ("lead", "root", "is privileged"),
        ("lead", "stranger", "`stranger` is not in your team."),
        ("lead", "aide", "`aide` is not in your team."),
        ("kid", "lead", "`lead` is not in your team."),
        ("lead", "lead", "You cannot stop yourself."),
    ],
)
async def test_lifecycle_reaches_the_own_line_and_never_a_privileged_one(
    engine, caller, target, reason
):
    refusal = permission.lifecycle_refusal(
        _as(engine, caller), engine.get_creature(target), "stop"
    )
    assert (
        refusal.startswith(reason) if reason and reason[0] == "`" else reason in refusal
    )
    assert bool(refusal) is bool(reason)


@pytest.mark.parametrize(
    ("caller", "source", "target", "allowed"),
    [
        ("lead", "kid", "lead", True),
        ("lead", "lead", "kid", True),
        ("lead", "kid", "root", True),
        ("lead", "kid", "boss", True),
        ("lead", "kid", "stranger", False),
        ("lead", "stranger", "lead", False),
        ("kid", "kid", "lead", True),
        ("root", "stranger", "aide", True),
        ("root", "boss", "kid", True),
    ],
)
async def test_wires_start_at_own_creatures_and_end_in_the_line(
    engine, caller, source, target, allowed
):
    refusal = permission.add_wire_refusal(
        _as(engine, caller), engine.get_creature(source), engine.get_creature(target)
    )
    assert (refusal == "") is allowed


async def test_a_wire_that_ends_at_an_own_creature_may_be_removed(engine):
    stranger = engine.get_creature("stranger")
    lead = _as(engine, "lead")
    assert permission.remove_wire_refusal(lead, stranger, "kid") == ""
    assert "not in your team" in permission.remove_wire_refusal(lead, stranger, "root")


@pytest.mark.parametrize(
    ("caller", "holder", "below"),
    [
        ("root", "kid", True),
        ("lead", "kid", True),
        ("lead", "lead", False),
        ("kid", "lead", False),
        ("lead", "aide", False),
    ],
)
async def test_a_drive_below_is_one_a_creature_of_the_team_has(
    engine, caller, holder, below
):
    assert permission.holds_drive_below(_as(engine, caller), {holder}) is below


async def test_messages_are_readable_on_own_channels_only(engine):
    assert permission.readable_channels(_as(engine, "stranger")) == {"shared"}
    assert permission.readable_channels(_as(engine, "lead")) == set()
    assert permission.readable_channels(_as(engine, "root")) == {"shared"}


async def test_a_privileged_creature_reads_every_channel_and_others_their_own(engine):
    graph_id = engine.get_creature("root").graph_id
    await engine.add_channel(graph_id, "plans", creator="stranger", closed=True)
    for caller, channels in (
        ("root", {"shared", "plans"}),
        ("boss", {"shared", "plans"}),
        ("stranger", {"shared"}),
        ("lead", set()),
    ):
        assert permission.readable_channels(_as(engine, caller)) == channels


async def test_the_owner_of_a_channel_is_its_creators_line(engine):
    graph = engine.get_graph(engine.get_creature("root").graph_id)
    await engine.add_channel(graph.graph_id, "kids", creator="kid")
    owners = {
        name: permission.owns_channel(_as(engine, name), "kids")
        for name in ("root", "boss", "lead", "kid", "stranger")
    }
    assert owners == {
        "root": True,
        "boss": True,
        "lead": True,
        "kid": True,
        "stranger": False,
    }
