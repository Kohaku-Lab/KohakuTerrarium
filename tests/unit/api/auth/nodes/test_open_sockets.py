"""Sockets that the server ends, as when accounts are turned on."""

import asyncio
import logging
import socket

import pytest
import uvicorn
import websockets
from fastapi import FastAPI, HTTPException, WebSocket

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.gates.subprotocol import accept_with_auth_echo
from kohakuterrarium.api.auth.host_paths import HostPathMiddleware
from kohakuterrarium.api.auth.nodes.open_sockets import open_sockets
from kohakuterrarium.hosting.page_socket import PageSocket
from tests.helpers.waiting import wait_until


@pytest.mark.parametrize("refused", [False, True])
async def test_a_socket_ended_before_it_is_accepted_is_no_error(caplog, refused):
    """Fault: accounts turned on while a page opened a socket left a traceback in the log."""
    app = FastAPI()
    app.state.auth_config = AuthConfig()
    app.add_middleware(HostPathMiddleware)
    asked, answers = asyncio.Event(), asyncio.Event()

    @app.websocket("/ws/slow")
    async def slow(websocket: WebSocket):
        asked.set()
        await answers.wait()
        if refused:
            raise HTTPException(503, "no node now")
        await accept_with_auth_echo(websocket)

    listener = socket.create_server(("127.0.0.1", 0))
    config = uvicorn.Config(app, log_config=None, ws=PageSocket, lifespan="off")
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve([listener]))
    await wait_until(lambda: server.started)
    url = f"ws://127.0.0.1:{listener.getsockname()[1]}/ws/slow"
    page = asyncio.create_task(websockets.connect(url, proxy=None).__aenter__())
    await asyncio.wait_for(asked.wait(), 10)
    open_sockets(app).end_all()
    await asyncio.sleep(0)
    answers.set()
    with pytest.raises(websockets.InvalidStatus):
        await asyncio.wait_for(page, 10)
    server.should_exit = True
    await serving
    wrong = [one.getMessage() for one in caplog.records if one.levelno > logging.INFO]
    assert wrong == []
