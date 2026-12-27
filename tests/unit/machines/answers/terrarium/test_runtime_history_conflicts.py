"""A turn that is run again on another machine: as it was asked, or refused with the reason."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import HistoryMutationConflictError
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.terrarium.service.remote import RemoteTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.unit.machines.answers.terrarium.test_runtime_ops import (
    _FakeNode,
    _msg,
)


class _Client:
    """Requests of the host that go straight to the machine of ``alice``."""

    def __init__(self, engine):
        self._adapter = TerrariumRuntimeAdapter(engine, _FakeNode("w1"))

    async def request(self, *, to_node, namespace, type, body, timeout=None):
        return await self._adapter._dispatch(_msg(type, body))


@pytest.fixture
async def far():
    """The service of the host, and what the agent of ``alice`` is made of."""
    engine = await (
        TestTerrariumBuilder().with_creature("alice", responses=["hi"]).build()
    )
    agent = SimpleNamespace(is_running=False)
    engine.get_creature("alice").agent = agent
    yield RemoteTerrariumService(_Client(engine), "w1", demux=None), agent
    await engine.shutdown()


ASKED = {
    "turn_index": 3,
    "branch_view": {"2": 1},
    "request_id": "r1",
    "on_busy": "clear",
}


@pytest.mark.parametrize("verb", ["regenerate", "edit_message"])
@pytest.mark.parametrize("asked", [ASKED, {}])
async def test_it_runs_as_it_was_asked_and_tells_how_it_ended(far, verb, asked):
    service, agent = far
    got = {}

    async def runs(*args, **how):
        got.update(how, args=args)
        agent._branch_execution_error = (how["request_id"], "missing media")
        return True

    agent.regenerate_last_response = agent.edit_and_rerun = runs
    args = () if verb == "regenerate" else (2, "fixed")
    out = await getattr(service, verb)("alice", *args, **asked)
    assert out["status"] == "completed"
    assert out["execution_error"] == "missing media"
    assert got["args"] == args and out["request_id"] == got["request_id"]
    wanted = asked or {"turn_index": None, "branch_view": None, "on_busy": "reject"}
    assert {key: got[key] for key in wanted} == wanted


async def test_a_refusal_keeps_its_code_and_data(far):
    service, agent = far

    async def refuses(**_how):
        jobs = {"jobs": [{"id": "j1"}]}
        raise HistoryMutationConflictError("busy", code="jobs_running", data=jobs)

    agent.regenerate_last_response = refuses
    with pytest.raises(HistoryMutationConflictError) as refused:
        await service.regenerate("alice")
    assert refused.value.code == "jobs_running"
    assert refused.value.data == {"jobs": [{"id": "j1"}]}
