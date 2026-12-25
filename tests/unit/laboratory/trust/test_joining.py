"""Who may join a laboratory, and under which name, through real sockets."""

import asyncio

import pytest

import kohakuterrarium.serving.web as web
from kohakuterrarium.api.app import create_app
from kohakuterrarium.laboratory._internal.app.app import build_app_envelope
from kohakuterrarium.laboratory._internal.client import (
    AuthFailedError,
    ClientConnector,
    ClientError,
    NameConflictError,
)
from kohakuterrarium.laboratory._internal.control import build_subscribe
from kohakuterrarium.laboratory._internal.envelope import Envelope, EnvelopeKind
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketConnection
from kohakuterrarium.utils.config_dir import config_dir
from tests.helpers.machines.lab_sockets import Heard, connector, join, laboratory
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


@pytest.mark.parametrize(
    "name", ["_host", "_worker", "", " ", "worker ", "channel://news", "a\nb"]
)
async def test_a_name_of_the_framework_is_refused(name):
    async with laboratory() as (host,):
        with pytest.raises(ClientError, match="name"):
            await asyncio.wait_for(join(host, name), 5)
        assert host.alive_clients() == set()


async def test_a_name_in_use_stays_with_its_connection():
    async with laboratory("gpu box") as (host, first):
        heard = Heard(first, "terrarium.files")
        with pytest.raises(NameConflictError):
            await join(host, "gpu box")
        await host.request(to_node="gpu box", namespace="terrarium.files", type="read")
        assert len(heard.messages) == 1


async def test_a_machine_speaks_only_under_the_name_of_its_connection():
    async with laboratory("taken", "rogue") as (host, taken, rogue):
        heard = Heard(host, "my.app")
        host.rights.allow("host", "my.app", "say")
        for name in ("taken", HOST_NODE_ID, "nobody", ""):
            for build in (_say, _subscribe):
                await rogue.send(build(name))
        # What a machine says before it is let in is sent once it is, and not before.
        late = connector(host, "taken")
        await late.notify(to_node=HOST_NODE_ID, namespace="my.app", type="say")
        with pytest.raises(NameConflictError):
            await late.start()
        early = connector(host, "early")
        await early.notify(to_node=HOST_NODE_ID, namespace="my.app", type="say")
        await early.start()
        try:
            for one in (rogue, taken):
                await one.request(to_node=HOST_NODE_ID, namespace="my.app", type="say")
            await wait_until(lambda: len(heard.messages) >= 3, timeout=10)
        finally:
            await early.stop()
        assert sorted(one.sender_node for one in heard.messages) == [
            "early",
            "rogue",
            "taken",
        ]
        assert not host.addressing.listeners("secrets")


def _say(name):
    return build_app_envelope(
        from_node=name,
        to_node=HOST_NODE_ID,
        namespace="my.app",
        type="say",
        body={},
    )


def _subscribe(name):
    return build_subscribe(from_node=name, to_node=HOST_NODE_ID, channel="secrets")


async def test_one_of_two_that_join_at_once_gets_the_name(monkeypatch):
    send = WebSocketConnection.send_frame

    async def send_slowly(self, data):
        """Hold the welcome back long enough for the other hello to arrive."""
        if Envelope.decode(data).kind is EnvelopeKind.WELCOME:
            await asyncio.sleep(0.5)
        await send(self, data)

    monkeypatch.setattr(WebSocketConnection, "send_frame", send_slowly)
    async with laboratory() as (host,):
        outcomes = await asyncio.wait_for(
            asyncio.gather(
                join(host, "twin"), join(host, "twin"), return_exceptions=True
            ),
            10,
        )
        joined = [one for one in outcomes if isinstance(one, ClientConnector)]
        try:
            assert len(joined) == 1
            assert [type(one) for one in outcomes if one not in joined] == [
                NameConflictError
            ]
        finally:
            for client in joined:
                await client.stop()


async def test_a_host_without_a_token_listens_on_this_machine_only():
    async with laboratory(bind_host="0.0.0.0", token="") as (host,):
        assert host._server.local_addr[0] == "127.0.0.1"
        with pytest.raises(ValueError):
            host.set_token("")
    async with laboratory(bind_host="0.0.0.0") as (host,):
        assert host._server.local_addr[0] == "0.0.0.0"


async def test_a_host_makes_a_token_shows_it_and_keeps_it():
    def app_of(token=None):
        return create_app(lab_mode="lab-host", lab_bind="127.0.0.1:0", lab_token=token)

    app = app_of()
    async with app.router.lifespan_context(app):
        host = app.state.lab_door
        for wrong in ("", "guess"):
            with pytest.raises(AuthFailedError):
                await join(host, "worker", wrong)
        [command, *_] = web.worker_join_lines(app)
        token = command.rsplit("--token=", 1)[1]
        worker = await join(host, "worker", token)
        await worker.stop()
    assert len(token) >= 24
    assert (config_dir() / "host-token").read_text(encoding="utf-8").strip() == token
    # The next start asks for the same one; a token of the operator is not shown.
    assert app_of().state.lab_token == token
    assert app_of("given").state.lab_token == "given"
    assert web.worker_join_lines(app_of("given")) == []
    assert create_app().state.lab_token == ""
