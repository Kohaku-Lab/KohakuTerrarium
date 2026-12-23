"""``group_wire`` on a live engine."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.terrarium.tools.wire import GroupWireTool
from tests.unit.terrarium.tools.team import call, family


@pytest.fixture
async def engine():
    engine = await family()
    yield engine
    await engine.shutdown()


async def _wire(engine, caller, **args):
    return await call(engine, caller, GroupWireTool, **args)


async def test_a_creator_wires_its_child_to_itself_and_removes_the_wire(engine):
    body, error = await _wire(
        engine,
        "lead",
        action="add",
        to="lead",
        prompt="Done: {{ content }}",
        prompt_format="jinja",
        **{"from": "kid"},
    )
    assert error is None
    wires = engine.list_output_wiring("kid")
    assert [(w["id"], w["to"], w["prompt_format"]) for w in wires] == [
        (body["edge_id"], "lead", "jinja")
    ]
    _, error = await _wire(
        engine, "lead", action="remove", edge_id=body["edge_id"], **{"from": "kid"}
    )
    assert error is None
    assert engine.list_output_wiring("kid") == []


async def test_a_wire_to_or_from_a_stranger_is_refused(engine):
    _, error = await _wire(engine, "lead", action="add", to="stranger")
    assert "`stranger` is none of these" in error
    _, error = await _wire(
        engine, "lead", action="add", to="lead", **{"from": "stranger"}
    )
    assert "`stranger` is not in your team" in error
    assert engine.list_output_wiring("lead") == []
    assert engine.list_output_wiring("stranger") == []


async def test_a_wire_that_ends_at_the_own_team_can_be_taken_off(engine):
    to_kid = await engine.wire_output("stranger", {"to": "kid"})
    to_root = await engine.wire_output("stranger", {"to": "root"})
    source = {"from": "stranger"}
    _, error = await _wire(engine, "lead", action="remove", edge_id=to_root, **source)
    assert "not in your team" in error
    _, error = await _wire(engine, "lead", action="remove", edge_id=to_kid, **source)
    assert error is None
    assert [w["id"] for w in engine.list_output_wiring("stranger")] == [to_root]


async def test_bad_calls_name_what_is_wrong(engine, monkeypatch):
    for args, reason in (
        ({"action": "add"}, "'to' is required"),
        ({"action": "add", "to": "ghost"}, "not a creature in caller"),
        ({"action": "add", "from": "ghost", "to": "kid"}, "not a creature in caller"),
        ({"action": "remove"}, "'edge_id' is required"),
        ({"action": "burn"}, "unknown action"),
    ):
        _, error = await _wire(engine, "root", **args)
        assert reason in error, args

    async def broken(*_args):
        raise RuntimeError("nope")

    monkeypatch.setattr(engine, "wire_output", broken)
    monkeypatch.setattr(engine, "unwire_output", broken)
    _, error = await _wire(engine, "root", action="add", to="kid")
    assert "wire_output failed" in error
    _, error = await _wire(engine, "root", action="remove", edge_id="e")
    assert "unwire_output failed" in error


async def test_no_graph_context_is_an_error():
    result = await GroupWireTool()._execute(
        {"action": "add"}, context=SimpleNamespace(environment=None, creature_id="x")
    )
    assert "environment" in result.error
