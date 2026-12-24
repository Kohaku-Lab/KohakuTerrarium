"""A rename changes what a creature is called, not what it is recorded as."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.modules.trigger.channel import ChannelTrigger
from kohakuterrarium.terrarium.creature.host import apply_creature_name
from kohakuterrarium.terrarium.creature.naming import (
    claim_record_key,
    find_called,
    first_name,
    graph_members,
    is_renamed,
    record_key,
    rename_creature,
    saved_first_name,
    set_record_key,
)
from kohakuterrarium.terrarium.graph.identity import (
    TargetNotFoundError,
    ensure_graph_name_available,
    resolve_local_graph_target,
)
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


def _saved(**fields):
    base = {"creature_id": "bob_1a", "former_ids": (), "created_name": None}
    return SimpleNamespace(**{**base, "display_name": None, **fields})


@pytest.mark.parametrize(
    ("fields", "name"),
    [
        ({"name": "bob"}, "bob"),
        ({"name": "bob", "display_name": "Al"}, "bob"),
        ({"name": "bob_1a", "display_name": "bob"}, "bob"),
        ({"name": "bob_1a_2", "display_name": "bob"}, "bob"),
        ({"name": "x_9", "former_ids": ("x_9",), "display_name": "x"}, "x"),
        ({"name": "bob_1a", "display_name": "Al", "created_name": "bob"}, "bob"),
        ({"name": "bob_1a"}, "bob_1a"),
    ],
)
def test_the_first_name_of_a_saved_creature(fields, name):
    assert saved_first_name(_saved(**fields)) == name


async def test_the_first_name_outlives_renames():
    engine, alpha, _ = await _pair()
    assert first_name(alpha) == "alpha"

    rename_creature(engine, alpha, "alpha")
    rename_creature(engine, alpha, "gamma")
    rename_creature(engine, alpha, "delta")
    assert first_name(alpha) == "alpha"

    rename_creature(engine, alpha, "alpha")
    assert first_name(alpha) == "alpha"
    await engine.shutdown()


async def _pair():
    engine = (
        await TestTerrariumBuilder()
        .with_creature("c1")
        .with_creature("c2")
        .with_channel("news")
        .build()
    )
    alpha, beta = engine.get_creature("c1"), engine.get_creature("c2")
    apply_creature_name(alpha, "alpha")
    apply_creature_name(beta, "beta")
    for creature in (alpha, beta):
        creature.agent.config.output_wiring = []
    return engine, alpha, beta


def _wire(creature, *targets):
    creature.agent.config.output_wiring = [OutputWiringEntry(to=t) for t in targets]


def _targets(creature):
    return [entry.to for entry in creature.agent.config.output_wiring]


def _resolve(engine, caller, target):
    return resolve_local_graph_target(
        engine._topology,
        engine._creatures,
        caller_id=caller.creature_id,
        target=target,
    ).target_id


async def test_every_name_a_creature_had_means_it_until_another_takes_it():
    engine, alpha, beta = await _pair()
    _wire(beta, "alpha")
    for name in ("gamma", "delta"):
        rename_creature(engine, alpha, name)
    assert (alpha.name, record_key(alpha), is_renamed(alpha)) == (
        "delta",
        "alpha",
        True,
    )
    assert alpha.former_names == ["alpha", "gamma"]
    for name in ("alpha", "gamma", "delta"):
        assert _resolve(engine, beta, name) == alpha.creature_id
    # Nothing needs rewriting while the record key still means alpha.
    assert _targets(beta) == ["alpha"]

    ensure_graph_name_available(
        engine._topology,
        engine._creatures,
        graph_id=beta.graph_id,
        exclude_id=beta.creature_id,
        name="alpha",
    )
    rename_creature(engine, beta, "alpha")
    assert _resolve(engine, alpha, "alpha") == beta.creature_id
    assert _resolve(engine, beta, "gamma") == alpha.creature_id
    assert _targets(beta) == [alpha.creature_id]

    rename_creature(engine, beta, "beta")
    rename_creature(engine, alpha, "alpha")
    assert not is_renamed(alpha) and alpha.former_names == ["gamma", "delta"]
    assert _resolve(engine, beta, "alpha") == alpha.creature_id
    with pytest.raises(TargetNotFoundError):
        _resolve(engine, beta, "nobody")
    await engine.shutdown()


async def test_wiring_made_with_a_name_a_restart_forgets_is_pinned():
    engine, alpha, beta = await _pair()
    rename_creature(engine, alpha, "gamma")
    _wire(beta, "gamma", "beta", "root")
    rename_creature(engine, alpha, "delta")
    assert _targets(beta) == [alpha.creature_id, "beta", "root"]
    await engine.shutdown()


async def test_triggers_that_listen_to_one_sender_follow_the_name():
    engine, alpha, beta = await _pair()
    trigger = ChannelTrigger("news", filter_sender="alpha")
    other = ChannelTrigger("news", filter_sender="someone")
    beta.agent.trigger_manager._triggers = {"a": trigger, "b": other}
    rename_creature(engine, alpha, "gamma")
    assert (trigger.filter_sender, other.filter_sender) == ("gamma", "someone")
    await engine.shutdown()


async def test_a_newcomer_named_like_a_record_key_gets_its_own():
    engine, alpha, beta = await _pair()
    rename_creature(engine, alpha, "gamma")
    _wire(beta, "alpha")
    newcomer = SimpleNamespace(
        name="alpha",
        creature_id="alpha_1234",
        config=None,
        agent=SimpleNamespace(config=SimpleNamespace(name="alpha")),
    )
    claim_record_key(engine, newcomer, alpha.graph_id)
    assert (newcomer.name, record_key(newcomer)) == ("alpha", "alpha_1234")
    assert record_key(alpha) == "alpha"
    assert _targets(beta) == [alpha.creature_id]
    # An id that another member's records are kept under is no free key.
    set_record_key(beta, "alpha_5678")
    newcomer.creature_id = "alpha_5678"
    set_record_key(newcomer, "alpha")
    claim_record_key(engine, newcomer, alpha.graph_id)
    assert record_key(newcomer) == "alpha_5678_2"
    free = SimpleNamespace(
        name="omega",
        creature_id="omega_1",
        agent=SimpleNamespace(config=SimpleNamespace(name="omega")),
    )
    claim_record_key(engine, free, alpha.graph_id)
    assert record_key(free) == "omega"
    await engine.shutdown()


async def test_an_ambiguous_former_name_means_nobody():
    engine, alpha, beta = await _pair()
    for creature, name in ((alpha, "a2"), (beta, "b2")):
        rename_creature(engine, creature, "shared")
        rename_creature(engine, creature, name)
    members = graph_members(engine, alpha.graph_id)
    assert find_called(members, "shared") is None
    assert find_called(members, "a2") is alpha
    assert graph_members(engine, "no-such-graph") == []
    await engine.shutdown()


def test_a_spawn_name_reaches_loaded_plugins():
    seen = []
    agent = SimpleNamespace(
        config=SimpleNamespace(name="alpha"),
        plugins=SimpleNamespace(set_agent_name=seen.append),
    )
    creature = SimpleNamespace(name="alpha", config=None, agent=agent)
    apply_creature_name(creature, "beta")
    assert (creature.name, record_key(creature), seen) == ("beta", "beta", ["beta"])


@pytest.mark.parametrize(
    "sender,sender_id,skipped",
    [
        ("listener", "me", True),
        ("renamed", "me", True),
        ("listener", "someone-else", False),
        ("listener", None, True),
        ("other", None, False),
    ],
)
def test_a_listener_ignores_itself_and_nobody_who_took_its_name(
    sender, sender_id, skipped
):
    trigger = ChannelTrigger("news", ignore_sender="listener", ignore_sender_id="me")
    message = ChannelMessage(sender=sender, sender_id=sender_id, content="x")
    assert trigger._should_skip(message) is skipped
