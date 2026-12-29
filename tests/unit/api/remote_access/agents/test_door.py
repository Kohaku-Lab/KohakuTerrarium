"""The agents' door for whoever was not allowed, and the crowd in front of it."""

import pytest
from starlette.responses import JSONResponse

from kohakuterrarium.api.remote_access.agents.agents import Agents
from kohakuterrarium.api.remote_access.agents.desk import EXPECT_SECONDS, AgentDesk
from kohakuterrarium.api.remote_access.entrance.address import Address

from tests.helpers.network.entrance import Entrance

SIGN_IN = {"redirect_uris": ["https://b.example/back"], "client_name": "Claude"}


async def _kt(scope, receive, send):
    await JSONResponse({"kt": True})(scope, receive, send)


@pytest.fixture
def entrance(tmp_path):
    entrance = Entrance(
        _kt, tmp_path, Address("https://a.example", "https://a.example")
    )
    agents = Agents(tmp_path, lambda: None, lambda: pytest.fail("no manager"))
    entrance.is_on = True
    entrance.gate = _Behind(
        agents.door(entrance.gate, "ngrok", lambda: entrance.is_on), entrance
    )
    return entrance


class _Behind:
    """The door in the place of the gate, with the address the helper asks for."""

    def __init__(self, door, entrance) -> None:
        self.address, self._door = entrance.gate.address, door

    async def __call__(self, scope, receive, send):
        await self._door(scope, receive, send)


def test_a_body_of_a_stranger_is_short(entrance):
    with entrance.client() as client:
        assert client.post("/agents/register", json=SIGN_IN).status_code == 201
        long = {**SIGN_IN, "client_uri": "https://b.example/" + "x" * 20_000}
        assert client.post("/agents/register", json=long).status_code == 413
        assert client.post("/agents/token", content=b"x" * 20_000).status_code == 413


def test_without_a_proof_an_agent_hears_where_to_sign_in_and_nothing_else(entrance):
    paired = entrance.pair()
    with entrance.client() as client:
        for headers in ({}, {"Authorization": "Bearer made-up"}, paired):
            answer = client.post("/agents/mcp", json={}, headers=headers)
            assert answer.status_code == 401
            assert "resource_metadata=" in answer.headers["www-authenticate"]
        wrong = client.post("/agents/mcp/made-up", json={})
        assert wrong.status_code == 401 and "www-authenticate" not in wrong.headers
        # A name that is not this address, and a door that is closed, are the gate's.
        other = client.get("/allow-agent", headers={"Host": "evil.example"})
        assert other.status_code == 401
        entrance.is_on = False
        for path in ("/agents/mcp", "/agents/register", "/allow-agent/wait"):
            assert client.post(path, json=SIGN_IN).json() == {
                "detail": {
                    "error": "pairing_required",
                    "message": "this device is not paired",
                }
            }


def test_a_crowd_does_not_grow_and_a_refusal_keeps_the_user_waiting_for_theirs():
    now = [0.0]
    desk = AgentDesk(lambda: None, lambda: now[0])
    desk.expect()
    crowd = [
        desk.knock(f"a{n}", "b.example", None, "https://a.example") for n in range(30)
    ]
    waiting = desk.waiting()
    assert len(waiting) == 10 and waiting[-1] is crowd[-1]
    assert desk.look(crowd[0].ticket) is None

    assert desk.answer(waiting[0].id, False)
    assert desk.look(waiting[0].ticket).answer == "refused"
    assert desk.look(waiting[0].ticket) is None, "an answer is handed out once"
    assert desk.seconds_expected() == EXPECT_SECONDS
    assert desk.answer(waiting[1].id, True) and desk.look(waiting[1].ticket)
    assert desk.seconds_expected() == 0

    now[0] = 601
    assert desk.waiting() == [] and not desk.answer(waiting[2].id, True)
