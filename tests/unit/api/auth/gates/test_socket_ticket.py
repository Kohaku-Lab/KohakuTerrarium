"""Unit tests for :mod:`kohakuterrarium.api.auth.gates.socket_ticket`."""

import asyncio
import logging
import socket

import pytest
import uvicorn
import websockets
from fastapi import Depends, WebSocket
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user, set_active
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.dependencies import get_optional_user, require_operator
from kohakuterrarium.api.auth.gates import socket_ticket
from kohakuterrarium.api.auth.host_paths import get_host_paths
from kohakuterrarium.api.deps import set_service

from tests.helpers.network.one_loop_client import one_loop_client

ME = "/ws/test/me"
OPERATOR = "/ws/test/operator"


@pytest.fixture
def ann(tmp_path, monkeypatch) -> dict[str, str]:
    """The headers of a signed-in user."""
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    ensure_migrated()
    with connection() as conn:
        user = create_user(conn, "ann", "x", bcrypt_rounds=4)
        token, _row = create_token(conn, user.id, "test")
    yield {"Authorization": f"Bearer {token}", "X-KT-Host-Token": "host"}
    set_service(None)
    _reset_migration_state_for_tests()


def _app(**auth):
    app = create_app()
    app.state.auth_config = AuthConfig(
        **{"multi_user": "required", "host_token": "host", "admin_token": "admin"}
        | auth,
        loopback_bypass=False,
    )

    async def me(
        websocket: WebSocket,
        user=Depends(get_optional_user),
        paths=Depends(get_host_paths),
    ):
        await websocket.accept()
        query = websocket.scope["query_string"].decode()
        name = user.username if user else None
        await websocket.send_json([name, paths.everything, query])
        await websocket.close()

    app.add_api_websocket_route(ME, me)
    app.add_api_websocket_route(OPERATOR, me, dependencies=[Depends(require_operator)])
    return app


def _ticket(client, headers, path=ME) -> str:
    answer = client.post(
        "/api/auth/socket-ticket", json={"path": path}, headers=headers
    )
    assert answer.status_code == 200, answer.text
    return answer.json()["ticket"]


def _open(client, path, ticket):
    joiner = "&" if "?" in path else "?"
    with client.websocket_connect(f"{path}{joiner}kt_ticket={ticket}") as ws:
        return ws.receive_json()


def _refused(client, path, ticket) -> bool:
    try:
        _open(client, path, ticket)
    except WebSocketDisconnect as closed:
        return closed.code == 4401
    return False


def test_a_ticket_opens_its_own_socket_once(ann, monkeypatch):
    with one_loop_client(_app()) as client:
        ticket = _ticket(client, ann, f"{ME}?agent=a")
        assert _open(client, f"{ME}?agent=a", ticket) == ["ann", False, "agent=a"]
        assert _refused(client, ME, ticket)

        assert _refused(client, OPERATOR, _ticket(client, ann))
        assert _refused(client, ME, "made-up")

        late = _ticket(client, ann)
        now = socket_ticket.time.monotonic()
        later = now + socket_ticket.TICKET_SECONDS + 1
        monkeypatch.setattr(socket_ticket.time, "monotonic", lambda: later)
        assert _refused(client, ME, late)


def test_a_ticket_is_only_for_who_may_ask(ann):
    with one_loop_client(_app()) as client:
        ask = {"url": "/api/auth/socket-ticket", "json": {"path": ME}}
        assert client.post(**ask).status_code == 401
        host_only = {"X-KT-Host-Token": "host"}
        assert client.post(**ask, headers=host_only).status_code == 401


def test_a_ticket_gives_no_more_than_the_request_had(ann):
    with one_loop_client(_app()) as client:
        with pytest.raises(Exception) as denied:
            _open(client, OPERATOR, _ticket(client, ann, OPERATOR))
        assert denied.value.status_code == 401

        operator = ann | {"X-Admin-Token": "admin"}
        opened = _open(client, OPERATOR, _ticket(client, operator, OPERATOR))
        assert opened == ["ann", True, ""]
        token_only = {"X-KT-Host-Token": "host", "X-Admin-Token": "admin"}
        opened = _open(client, OPERATOR, _ticket(client, token_only, OPERATOR))
        assert opened == [None, True, ""]


def test_a_ticket_of_an_account_disabled_meanwhile_opens_nothing(ann):
    with one_loop_client(_app()) as client:
        ticket = _ticket(client, ann)
        with connection() as conn:
            set_active(conn, 1, False)
        assert _refused(client, ME, ticket)


def test_a_host_without_accounts_needs_its_token_for_a_ticket(ann):
    with one_loop_client(_app(multi_user="off")) as client:
        opened = _open(client, ME, _ticket(client, {"X-KT-Host-Token": "host"}))
        assert opened == [None, True, ""]


@pytest.mark.parametrize("ws", ["websockets", "websockets-sansio", "wsproto"])
async def test_the_server_log_does_not_show_tickets(ann, caplog, ws):
    if ws == "wsproto":
        pytest.importorskip("wsproto")
    app = _app()
    tickets = app.state.socket_tickets
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    # The level of an earlier server in this process stays, so this one names its own.
    config = uvicorn.Config(
        app, log_config=None, log_level="info", ws=ws, lifespan="off"
    )
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve([listener]))
    good = tickets.issue(ME, None, admin_token=True)
    with caplog.at_level(logging.INFO):
        while not server.started:
            await asyncio.sleep(0.01)
        url = f"ws://127.0.0.1:{port}{ME}?agent=a&kt_ticket="
        async with websockets.connect(url + good) as opened:
            await opened.recv()
        with pytest.raises(websockets.InvalidStatus):
            await websockets.connect(url + "made-up")
        server.should_exit = True
        await serving
    lines = [r.getMessage() for r in caplog.records if ME in r.getMessage()]
    assert any("accepted" in line for line in lines) and len(lines) >= 2
    assert not [line for line in lines if "kt_ticket" in line or good in line]
